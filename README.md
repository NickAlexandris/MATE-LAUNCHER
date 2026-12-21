# mate-launcher
 
A dark app launcher for MATE that opens with the Super (Windows) key.
 
- Search apps and files
- Pin apps with a right click
- Frequently used apps
- Lock, sleep, restart and shut down
 
Built with Python and GTK 4. Needs an **X11** session. Made for Arch-based systems running MATE.
 
## Install
 
```sh
sudo pacman -S --needed git gtk4 python python-gobject python-xlib
git clone https://github.com/YOUR_USERNAME/mate-launcher.git
cd mate-launcher
python3 launcher.py --install
```
 
Log out and back in, then tap the Super key.
 
Keep the folder where it is, because autostart points to it. If you move it, run `--install` again.
If the MATE menu also opens on Super, change or clear that menu's hotkey.
 
## Uninstall
 
```sh
python3 launcher.py --uninstall
pkill -f launcher.py
```
 
Pins and usage counts are stored in `~/.config/app-launcher.json`.
 
## Privacy
 
To detect the Super key, the launcher reads keyboard events through the X11 RECORD extension.
It only checks whether Super was pressed on its own. It does not store or send keystrokes.
 
