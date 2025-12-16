import json
import os
import sys
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Dict, List, Optional


def configure_vlc_path() -> None:
    """
    Allow a bundled VLC runtime so users do not need a system-wide install.
    Looks for a `vlc` directory next to the script or PyInstaller binary,
    or a path provided via VLC_SDK_PATH.
    """
    exe_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    candidates = [
        Path(os.getenv("VLC_SDK_PATH", "")),
        exe_dir / "vlc",
        exe_dir / "VLC",
    ]

    for path in candidates:
        # Skip empty/relative placeholders (e.g., ".") to avoid WinError 87.
        if not path or str(path) in ("", "."):
            continue
        plugins = path / "plugins"
        if path.exists():
            try:
                os.add_dll_directory(str(path))
            except (AttributeError, FileNotFoundError):
                # AttributeError: non-Windows; FileNotFoundError: path invalid
                continue
            if plugins.exists():
                os.environ.setdefault("VLC_PLUGIN_PATH", str(plugins))
            # Once we configure a valid path, stop searching.
            return


configure_vlc_path()

try:
    import vlc  # type: ignore
except Exception:
    print(
        "VLC runtime not found. Bundle a VLC 'vlc' folder next to the app "
        "or install VLC, then re-run.",
        file=sys.stderr,
    )
    raise


APP_DIR = Path(os.getenv("LOCALAPPDATA", Path.home() / ".pymediaplayer")) / "PyMediaPlayer"
STATE_FILE = APP_DIR / "state.json"


def ensure_app_dir() -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)


def normalize(path: str) -> str:
    return str(Path(path).expanduser().resolve())


@dataclass
class Group:
    name: str
    videos: List[str] = field(default_factory=list)


class StateStore:
    def __init__(self) -> None:
        ensure_app_dir()
        self.state: Dict[str, object] = {"groups": [], "positions": {}}
        self.load()

    def load(self) -> None:
        if STATE_FILE.exists():
            try:
                self.state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except Exception:
                # fallback to empty state if file is corrupted
                self.state = {"groups": [], "positions": {}}

    def save(self) -> None:
        ensure_app_dir()
        STATE_FILE.write_text(json.dumps(self.state, indent=2), encoding="utf-8")

    @property
    def groups(self) -> List[Group]:
        return [Group(**g) for g in self.state.get("groups", [])]

    def set_groups(self, groups: List[Group]) -> None:
        self.state["groups"] = [group.__dict__ for group in groups]
        self.save()

    def get_position(self, path: str) -> int:
        positions: Dict[str, int] = self.state.get("positions", {})
        return int(positions.get(normalize(path), 0))

    def set_position(self, path: str, millis: int) -> None:
        positions: Dict[str, int] = self.state.setdefault("positions", {})  # type: ignore[assignment]
        if millis <= 0:
            positions.pop(normalize(path), None)
        else:
            positions[normalize(path)] = int(millis)
        self.save()


class MediaPlayerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Python VLC Media Player")
        self.root.geometry("900x520")

        self.store = StateStore()
        self.groups: List[Group] = self.store.groups
        self.selected_group_index: Optional[int] = None
        self.selected_video_index: Optional[int] = None

        self.vlc_instance = vlc.Instance()
        self.player = self.vlc_instance.media_player_new()
        self.current_media_path: Optional[str] = None
        self.after_id: Optional[str] = None

        self._build_ui()
        self.refresh_group_list()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self) -> None:
        main_frame = ttk.Frame(self.root, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(main_frame)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

        ttk.Label(left, text="Groups").pack(anchor="w")
        self.group_list = tk.Listbox(left, height=12)
        self.group_list.pack(fill=tk.Y, expand=True)
        self.group_list.bind("<<ListboxSelect>>", self.on_group_select)

        group_btns = ttk.Frame(left)
        group_btns.pack(fill=tk.X, pady=6)
        ttk.Button(group_btns, text="Add Group", command=self.add_group).pack(side=tk.LEFT, padx=2)
        ttk.Button(group_btns, text="Remove", command=self.remove_group).pack(side=tk.LEFT, padx=2)

        right = ttk.Frame(main_frame)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        ttk.Label(right, text="Videos in group").pack(anchor="w")
        self.video_list = tk.Listbox(right, height=12)
        self.video_list.pack(fill=tk.BOTH, expand=True)
        self.video_list.bind("<<ListboxSelect>>", self.on_video_select)

        video_btns = ttk.Frame(right)
        video_btns.pack(fill=tk.X, pady=6)
        ttk.Button(video_btns, text="Add Videos", command=self.add_videos).pack(side=tk.LEFT, padx=2)
        ttk.Button(video_btns, text="Remove", command=self.remove_video).pack(side=tk.LEFT, padx=2)

        controls = ttk.Frame(main_frame, padding=(0, 10, 0, 0))
        controls.pack(side=tk.BOTTOM, fill=tk.X)

        ttk.Button(controls, text="Play File...", command=self.play_file_dialog).pack(side=tk.LEFT, padx=2)
        self.play_btn = ttk.Button(controls, text="Play", command=self.play_selected)
        self.play_btn.pack(side=tk.LEFT, padx=2)
        self.pause_btn = ttk.Button(controls, text="Pause/Resume", command=self.toggle_pause)
        self.pause_btn.pack(side=tk.LEFT, padx=2)
        ttk.Button(controls, text="Stop", command=self.stop_playback).pack(side=tk.LEFT, padx=2)
        ttk.Button(controls, text="Restart", command=self.restart_video).pack(side=tk.LEFT, padx=2)

        self.position_scale = ttk.Scale(controls, from_=0, to=1000, orient=tk.HORIZONTAL, length=400, command=self.on_seek)
        self.position_scale.pack(side=tk.LEFT, padx=10, fill=tk.X, expand=True)
        self.time_label = ttk.Label(controls, text="00:00 / 00:00")
        self.time_label.pack(side=tk.LEFT)

    def refresh_group_list(self) -> None:
        self.group_list.delete(0, tk.END)
        for group in self.groups:
            self.group_list.insert(tk.END, group.name)
        if self.groups:
            self.group_list.select_set(0)
            self.on_group_select()

    def add_group(self) -> None:
        name = simpledialog.askstring("New group", "Group name:")
        if not name:
            return
        self.groups.append(Group(name=name.strip()))
        self.store.set_groups(self.groups)
        self.refresh_group_list()

    def remove_group(self) -> None:
        if self.selected_group_index is None:
            return
        self.groups.pop(self.selected_group_index)
        self.store.set_groups(self.groups)
        self.selected_group_index = None
        self.refresh_group_list()
        self.video_list.delete(0, tk.END)

    def on_group_select(self, event: Optional[tk.Event] = None) -> None:
        selection = self.group_list.curselection()
        if not selection:
            self.selected_group_index = None
            return
        self.selected_group_index = selection[0]
        self.refresh_video_list()

    def refresh_video_list(self) -> None:
        self.video_list.delete(0, tk.END)
        if self.selected_group_index is None:
            return
        for path in self.groups[self.selected_group_index].videos:
            self.video_list.insert(tk.END, Path(path).name)
        if self.groups[self.selected_group_index].videos:
            self.video_list.select_set(0)
            self.on_video_select()

    def add_videos(self) -> None:
        if self.selected_group_index is None:
            messagebox.showinfo("Select group", "Please select a group first.")
            return
        files = filedialog.askopenfilenames(
            title="Select videos",
            filetypes=[
                ("Video files", "*.mp4 *.mkv *.avi *.mov *.wmv *.flv"),
                ("All files", "*.*"),
            ],
        )
        if not files:
            return
        group = self.groups[self.selected_group_index]
        group.videos.extend([normalize(f) for f in files])
        group.videos = list(dict.fromkeys(group.videos))  # dedupe while preserving order
        self.store.set_groups(self.groups)
        self.refresh_video_list()

    def remove_video(self) -> None:
        if self.selected_group_index is None or self.selected_video_index is None:
            return
        group = self.groups[self.selected_group_index]
        removed_path = group.videos.pop(self.selected_video_index)
        self.store.set_groups(self.groups)
        self.store.set_position(removed_path, 0)
        self.refresh_video_list()

    def on_video_select(self, event: Optional[tk.Event] = None) -> None:
        selection = self.video_list.curselection()
        if not selection:
            self.selected_video_index = None
            return
        self.selected_video_index = selection[0]

    def play_selected(self) -> None:
        if self.selected_group_index is None or self.selected_video_index is None:
            messagebox.showinfo("Select video", "Please select a video to play.")
            return
        path = self.groups[self.selected_group_index].videos[self.selected_video_index]
        self.play_path(path)

    def play_file_dialog(self) -> None:
        file = filedialog.askopenfilename(
            title="Select video",
            filetypes=[
                ("Video files", "*.mp4 *.mkv *.avi *.mov *.wmv *.flv"),
                ("All files", "*.*"),
            ],
        )
        if not file:
            return
        self.current_media_path = None  # reset tracking before play
        self.play_path(file)

    def play_path(self, path: str) -> None:
        normalized = normalize(path)
        self.current_media_path = normalized
        media = self.vlc_instance.media_new_path(normalized)
        self.player.set_media(media)
        self.player.play()

        # Seek after playback starts; VLC needs a brief delay before seeking.
        resume_ms = self.store.get_position(normalized)
        if resume_ms > 0:
            self.root.after(300, lambda: self.seek_to(resume_ms))

        self.schedule_ui_update()

    def toggle_pause(self) -> None:
        if self.player.is_playing():
            self.player.pause()
        else:
            self.player.play()

    def stop_playback(self) -> None:
        self.save_current_position()
        self.player.stop()
        self.time_label.config(text="00:00 / 00:00")
        self.position_scale.set(0)

    def restart_video(self) -> None:
        if not self.current_media_path:
            return
        self.store.set_position(self.current_media_path, 0)
        self.play_path(self.current_media_path)

    def on_seek(self, _value: str) -> None:
        # User drags the slider; we only seek when a video is loaded.
        if not self.current_media_path:
            return
        length = self.player.get_length()
        if length <= 0:
            return
        target = (self.position_scale.get() / 1000.0) * length
        self.player.set_time(int(target))

    def seek_to(self, millis: int) -> None:
        self.player.set_time(int(millis))

    def schedule_ui_update(self) -> None:
        if self.after_id:
            self.root.after_cancel(self.after_id)
        self.after_id = self.root.after(500, self.update_ui)

    def update_ui(self) -> None:
        if not self.current_media_path:
            return
        length = self.player.get_length()
        current = self.player.get_time()

        if length > 0:
            self.position_scale.set((current / length) * 1000)
        self.time_label.config(text=f"{self._format_time(current)} / {self._format_time(length)}")

        if self.player.is_playing():
            self.schedule_ui_update()
        else:
            # save position when playback ends or pauses
            self.save_current_position()

    def save_current_position(self) -> None:
        if not self.current_media_path:
            return
        position = self.player.get_time()
        length = self.player.get_length()
        # Only persist if we have meaningful data and not at the very end.
        if length > 0 and position >= length - 1000:
            self.store.set_position(self.current_media_path, 0)
        else:
            self.store.set_position(self.current_media_path, position)

    def on_close(self) -> None:
        self.save_current_position()
        self.player.stop()
        self.root.destroy()

    @staticmethod
    def _format_time(ms: int) -> str:
        if ms <= 0:
            return "00:00"
        seconds = ms // 1000
        minutes, sec = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours:02d}:{minutes:02d}:{sec:02d}"
        return f"{minutes:02d}:{sec:02d}"


def main() -> None:
    root = tk.Tk()
    app = MediaPlayerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

