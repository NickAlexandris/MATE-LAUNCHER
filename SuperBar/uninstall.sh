#!/usr/bin/env bash
# Uninstall mate-launcher for the current user (no sudo needed).
# Stops any running instance, removes the autostart entry and the settings file.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAUNCHER="$DIR/launcher.py"
AUTO_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
AUTO_FILE="$AUTO_DIR/org.example.AppLauncher.desktop"
STATE="${XDG_CONFIG_HOME:-$HOME/.config}/app-launcher.json"

die() { printf 'error: %s\n' "$*" >&2; exit 1; }
info() { printf '%s\n' "$*"; }

# --- stop a running daemon ------------------------------------------------
# Only processes whose cmdline runs THIS launcher.py, so a different
# "launcher.py" elsewhere is not touched.
pids=()
while read -r p; do
  [[ -n "$p" ]] || continue
  cmd="$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null || true)"
  [[ "$cmd" == *"$LAUNCHER --daemon"* ]] && pids+=("$p")
done < <(pgrep -f 'launcher\.py --daemon' 2>/dev/null || true)

if ((${#pids[@]})); then
  info "Stopping running instance(s): ${pids[*]}"
  kill "${pids[@]}" 2>/dev/null || true
  still=()
  for _ in $(seq 1 30); do
    still=()
    for p in "${pids[@]}"; do
      kill -0 "$p" 2>/dev/null && still+=("$p")
    done
    ((${#still[@]})) || break
    sleep 0.1
  done
  ((${#still[@]})) && die "could not stop process(es): ${still[*]} (try: kill -9 ${still[*]})"
  info "Stopped."
else
  info "No running instance found."
fi

# --- remove autostart ------------------------------------------------------
if [[ -f "$AUTO_FILE" ]]; then
  rm -f "$AUTO_FILE"
  info "Removed $AUTO_FILE"
else
  info "No autostart file at $AUTO_FILE (already removed?)"
fi

# --- remove settings -------------------------------------------------------
if [[ -f "$STATE" ]]; then
  rm -f "$STATE"
  info "Removed $STATE (pins and usage counts)"
else
  info "No settings file at $STATE"
fi

info "Done. Log out and back in for the autostart to fully disappear."
