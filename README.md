# SuperBar


A lightweight app launcher for MATE that opens with the Super (Windows) key.

- Search installed apps and files in your home folder
- Pin apps with a right click, and see your most-used apps first
- Lock, sleep, restart and shut down from the same window
- Pickable text/background colors, saved per user


Built with Python 3 and GTK 4. Needs an X11 session. Tested on **MATE** in **Arch Linux** and **Linux Mint**, and it should work on any X11 desktop with GTK 4 and PyGObject.

## Requirements

- Python 3
- GTK 4 via PyGObject (`gi`)
- `python-xlib` (only for detecting the Super key)
- An X11 session — on Wayland the compositor owns the Super key and the launcher will not see it
- Tested on MATE (Arch Linux & Linux Mint) — other X11 desktops with GTK 4 and PyGObject should also work

## Install

### Arch Linux
![App launcher screenshot](screenshot.png)

```bash
git clone [https://github.com/NickAlexandris/MATE-LAUNCHER.git](https://github.com/NickAlexandris/MATE-LAUNCHER.git)
cd MATE-LAUNCHER
bash install.sh
```

### Linux Mint

![App launcher screenshot](screenshot3.png)

```bash
git clone [https://github.com/NickAlexandris/MATE-LAUNCHER.git](https://github.com/NickAlexandris/MATE-LAUNCHER.git)
cd MATE-LAUNCHER
chmod +x install.sh launcher.py
bash install.sh
```

Then log out and back in (or reboot), and tap the Super key.

`install.sh` will:

- check that `launcher.py` is next to it,
- check that the Python modules `gi` and `Xlib` import, and print the exact package command for your distro if they are missing,
- warn you if the session is not X11,
- create `~/.config/autostart/org.example.AppLauncher.desktop`,
- verify that the file actually exists and points at the `launcher.py` in this folder, and exit with an error if it does not.

Keep the folder where it is: the autostart entry points to that exact path. If you move or rename it, run `bash install.sh` again.

If the MATE menu also opens on Super, change or clear that menu's hotkey.

### Manual install

If you prefer not to use the script:

```bash
python3 launcher.py --install     # writes the autostart entry
python3 launcher.py --uninstall   # removes it again
```

## Uninstall

```bash
bash uninstall.sh
```

This stops a running instance (only if it is this launcher, identified by its own path), removes the autostart entry and deletes `~/.config/app-launcher.json` (your pins, usage counts and colors). It is safe to run when nothing is installed, and safe to run twice.

If you want to keep your settings, delete only the autostart entry instead — or back up `~/.config/app-launcher.json` first.

## Where things live

| What | Path |
| --- | --- |
| Autostart entry | `~/.config/autostart/org.example.AppLauncher.desktop` |
| Pins, usage counts and colors | `~/.config/app-launcher.json` |

## Troubleshooting

**"Missing Python module(s): gi Xlib"**
Install the bindings for your distro:

- Arch Linux:

```bash
sudo pacman -S --needed python-gobject python-xlib
```

- Linux Mint / Debian / Ubuntu:

```bash
sudo apt install python3-gi python3-xlib
```

`gtk4` should already come with your desktop; on Arch you may need `sudo pacman -S --needed gtk4` (and on Debian/Ubuntu/Mint `libgtk-4-dev` if needed).

**The Super key does nothing**
Check that you are on an X11 session (`echo $XDG_SESSION_TYPE` should print `x11`). On Wayland this launcher cannot see the Super key. Also check that the MATE menu's Super hotkey is not stealing it.

**It worked, then stopped after moving the folder**
The autostart entry contains the absolute path it was installed from. Run `bash install.sh` again from the new location.

**`install.sh` says the autostart file does not point to `launcher.py`**
Usually means the folder moved or `launcher.py` was replaced. Run `bash install.sh` again from the new folder.

## Privacy

To detect the Super key, the launcher reads keyboard events through the X11 RECORD extension. It only checks whether Super was pressed on its own. It does not store or send keystrokes.

## Files

- `launcher.py` — the launcher (GTK 4 UI, file indexing, Super key detection)
- `install.sh` — dependency check, autostart setup and verification
- `uninstall.sh` — stops the running instance, removes autostart and settings
