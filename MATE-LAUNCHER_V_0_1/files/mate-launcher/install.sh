#!/usr/bin/env bash
# Install mate-launcher for the current user (no sudo needed).
# Checks dependencies, then asks launcher.py to enable the autostart entry.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAUNCHER="$DIR/launcher.py"
AUTO_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
AUTO_FILE="$AUTO_DIR/org.example.AppLauncher.desktop"

die() { printf 'error: %s\n' "$*" >&2; exit 1; }
info() { printf '%s\n' "$*"; }

[[ "$EUID" -ne 0 ]] || die "run this as your normal user, not with sudo (autostart is per-user)"

[[ -f "$LAUNCHER" ]] || die "launcher.py not found next to this script (in $DIR)"

# --- dependencies ---------------------------------------------------------
missing=()
for mod in gi Xlib; do
  python3 -c "import $mod" >/dev/null 2>&1 || missing+=("$mod")
done
if ((${#missing[@]})); then
  info "Missing Python module(s): ${missing[*]}"
  if [[ -r /etc/os-release ]]; then
    . /etc/os-release
    case "${ID:-}" in
      arch) info "Install them: sudo pacman -S --needed python-gobject python-xlib" ;;
      debian|ubuntu|linuxmint) info "Install them: sudo apt install python3-gi python3-xlib" ;;
      fedora) info "Install them: sudo dnf install python3-gobject python3-xlib" ;;
      *) info "Install the Python GObject and Xlib bindings for your distro (e.g. python-gobject, python-xlib)." ;;
    esac
  fi
  info "GTK 4 should come with your desktop; if not: sudo pacman -S --needed gtk4 (Arch) / sudo apt install libgtk-4-dev (Debian)."
  exit 1
fi

case "${XDG_SESSION_TYPE:-}" in
  x11) ;;
  wayland) info "warning: Wayland session - mate-launcher needs X11 to see the Super key; it will not work here." ;;
  *) info "warning: XDG_SESSION_TYPE='${XDG_SESSION_TYPE:-unset}' - mate-launcher needs an X11 session." ;;
esac

# --- install --------------------------------------------------------------
[[ -x "$LAUNCHER" ]] || chmod +x "$LAUNCHER"
python3 "$LAUNCHER" --install

# --- verify ---------------------------------------------------------------
[[ -f "$AUTO_FILE" ]] || die "autostart file was not created: $AUTO_FILE
Hint: if the launcher needs a different config dir, check XDG_CONFIG_HOME (\$XDG_CONFIG_HOME)."
if ! grep -qF -- "$LAUNCHER" "$AUTO_FILE"; then
  die "autostart file does not point to $LAUNCHER
Content:
$(cat "$AUTO_FILE")
Hint: launcher.py writes the path of its own file; if you moved the folder, run this script again from the new location (or re-run --install)."
fi
info "Installed. Log out and back in (or reboot), then tap Super."
info "Uninstall: ./uninstall.sh"
