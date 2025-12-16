Python VLC Media Player (Windows-first)
======================================

A simple Tkinter-based media player that uses `python-vlc` for playback. It focuses on two things:

- Resume playback: remembers where you stopped each video and resumes automatically.
- Group videos: organize videos into named groups/playlists you manage in-app.

Prerequisites
-------------
- Windows with VLC installed (needed for the VLC runtime and DLLs).
- Python 3.10+.
- Ensure the VLC installation directory is on your PATH or that `python-vlc` can find `libvlc.dll`. With the standard Windows installer this typically works automatically.

Bundling VLC (standalone)
-------------------------
You can ship VLC with the app so users install nothing else:

1) Download the official 64-bit VLC zip/SDK for Windows from videolan.org.  
2) Create a `vlc` folder next to `main.py` (or next to the PyInstaller EXE).  
3) Copy `libvlc.dll`, `libvlccore.dll`, and the `plugins/` folder into that `vlc` directory.  
4) Run the app; it will auto-load `vlc/libvlc.dll` without touching system PATH.  
   You can also point to a custom location via `VLC_SDK_PATH=<path-to-vlc-root>`.

If packaging with PyInstaller, include the VLC folder:  
`pyinstaller --noconsole --add-data "vlc;vlc" main.py`

Setup
-----
```
python -m venv .venv
.venv\Scripts\activate          # or source .venv/bin/activate on WSL
pip install -r requirements.txt
python main.py
```

How to use
----------
- Quick play: use **Play File...** to pick a single video without managing groups.
- Add group: click **Add Group**, enter a name.
- Add videos: select a group, click **Add Videos**, choose one or more files.
- Play: select a video and press **Play**. If a saved position exists, the player will seek to it.
- Pause/Resume: toggles playback.
- Stop: stops playback; the current position is saved.
- Remove group/video: selects the item then press the corresponding remove button.

Data storage
------------
- State file: `%LOCALAPPDATA%/PyMediaPlayer/state.json` (fallback `~/.pymediaplayer/state.json`).
- Stores groups and per-video last playback positions (in milliseconds).

Notes and tips
--------------
- Only common video/audio containers are shown in the file picker, but you can select any supported by VLC.
- If resume jumps to the very end, use **Restart** to clear the saved position for that video.
- On non-Windows systems the app still runs if VLC is available on PATH, but it is tuned for Windows.

