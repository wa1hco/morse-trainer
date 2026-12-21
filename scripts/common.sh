# SPDX-License-Identifier: GPL-3.0-or-later
# shellcheck shell=bash
# Shared helpers for the desktop launchers. Operators never run this directly.

friendly_error() {
  _friendly zenity_error "$1"
}

friendly_info() {
  _friendly zenity_info "$1"
}

_friendly() {
  local kind="$1"
  local msg="$2"
  if command -v zenity >/dev/null 2>&1 && { [[ -n "${DISPLAY:-}" ]] || [[ -n "${WAYLAND_DISPLAY:-}" ]]; }; then
    if [[ "$kind" == zenity_error ]]; then
      zenity --error --width=460 --title="Morse Trainer" --text="$msg" || true
    else
      zenity --info --width=460 --title="Morse Trainer" --text="$msg" || true
    fi
  elif command -v osascript >/dev/null 2>&1; then
    osascript -e "display dialog \"$msg\" with title \"Morse Trainer\" buttons {\"OK\"}" >/dev/null 2>&1 || true
  else
    printf '%s\n' "$msg" >&2
  fi
}

app_version() {
  sed -n 's/^__version__ = "\(.*\)"/\1/p' "$1/morse_trainer/__init__.py"
}

_ldconfig_bin() {
  if command -v ldconfig >/dev/null 2>&1; then
    command -v ldconfig
    return 0
  fi
  if [[ -x /sbin/ldconfig ]]; then
    printf '%s\n' /sbin/ldconfig
    return 0
  fi
  if [[ -x /usr/sbin/ldconfig ]]; then
    printf '%s\n' /usr/sbin/ldconfig
    return 0
  fi
  return 1
}

portaudio_present() {
  local bin=""
  if bin="$(_ldconfig_bin)"; then
    if "$bin" -p 2>/dev/null | grep -q 'libportaudio\.so'; then
      return 0
    fi
  fi
  if command -v python3 >/dev/null 2>&1 \
    && python3 -c "import ctypes.util, sys; sys.exit(0 if ctypes.util.find_library('portaudio') else 1)" >/dev/null 2>&1; then
    return 0
  fi
  return 1
}

environment_ready() {
  local root="$1"
  local version="$2"
  local py="$root/.venv/bin/python"
  local stamp="$root/.venv/.morse-trainer-stamp"
  [[ -x "$py" ]] || return 1
  [[ "$(cat "$stamp" 2>/dev/null || true)" == "$version" ]] || return 1
  "$py" -c 'import PySide6, numpy, sounddevice' >/dev/null 2>&1
}

ensure_system_packages() {
  if ! command -v apt-get >/dev/null 2>&1; then
    return 0
  fi
  local need=()
  if ! command -v python3 >/dev/null 2>&1; then
    need+=(python3)
  fi
  if command -v python3 >/dev/null 2>&1 && ! python3 -c 'import venv, ensurepip' >/dev/null 2>&1; then
    need+=(python3-venv python3-pip)
  fi
  # zenity is optional. Dialogs already fall back to a plain message.
  if ! portaudio_present; then
    need+=(libportaudio2)
  fi
  if ((${#need[@]} == 0)); then
    return 0
  fi
  if ! command -v pkexec >/dev/null 2>&1; then
    friendly_error "Morse Trainer needs a few system pieces before it can run. Double-click Install Morse Trainer again on Ubuntu and approve the prompt. If there is no prompt, ask someone who manages this computer for help."
    exit 1
  fi
  if ! pkexec apt-get install -y "${need[@]}"; then
    friendly_error "Setup was cancelled before Morse Trainer could add what it needs. Double-click Install Morse Trainer again when you're ready."
    exit 1
  fi
}

run_setup() {
  local root="$1"
  local version="$2"
  if ! python3 -m venv "$root/.venv"; then
    friendly_error "Morse Trainer could not prepare its own folder. Double-click Install Morse Trainer again."
    exit 1
  fi
  local py="$root/.venv/bin/python"
  local log="$root/.venv/setup.log"
  "$py" -m pip install --upgrade pip >"$log" 2>&1 || true
  if [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] && command -v zenity >/dev/null 2>&1; then
    (
      "$py" -m pip install -e "$root" >>"$log" 2>&1
    ) &
    local pid=$!
    (
      while kill -0 "$pid" 2>/dev/null; do
        echo 50
        sleep 1
      done
      echo 100
    ) | zenity --progress --pulsate --auto-close --no-cancel --title="Morse Trainer" \
        --text="Setting up Morse Trainer for the first time. This can take a few minutes." || true
    if ! wait "$pid"; then
      friendly_error "Setup could not finish installing Morse Trainer. Check that this computer is online, then double-click Install Morse Trainer again."
      exit 1
    fi
  elif ! "$py" -m pip install -e "$root" >>"$log" 2>&1; then
    friendly_error "Setup could not finish installing Morse Trainer. Check that this computer is online, then double-click Install Morse Trainer again."
    exit 1
  fi
  printf '%s\n' "$version" >"$root/.venv/.morse-trainer-stamp"
}

setup_environment() {
  local root="$1"
  local version
  version="$(app_version "$root")"
  # A finished install starts immediately. Package checks and pkexec stay
  # on the first-time path and on recovery of a broken environment.
  if environment_ready "$root" "$version"; then
    return 0
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    ensure_system_packages
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    friendly_error "Python 3 is not installed. On Ubuntu, double-click Install Morse Trainer and approve the prompt so it can be added. Then open Morse Trainer again."
    exit 1
  fi
  ensure_system_packages
  local py="$root/.venv/bin/python"
  local stamp="$root/.venv/.morse-trainer-stamp"
  if [[ ! -x "$py" ]] || [[ "$(cat "$stamp" 2>/dev/null || true)" != "$version" ]]; then
    run_setup "$root" "$version"
  fi
  if ! "$py" -c 'import PySide6, numpy, sounddevice' >/dev/null 2>&1; then
    rm -rf "$root/.venv"
    run_setup "$root" "$version"
    if ! "$py" -c 'import PySide6, numpy, sounddevice' >/dev/null 2>&1; then
      friendly_error "The audio support for Morse Trainer is not available. Double-click Install Morse Trainer again so it can add the missing pieces."
      exit 1
    fi
  fi
}
