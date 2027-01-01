#!/usr/bin/env bash
# Run against a dedicated test emulator with Expo Go installed and Metro running.
set -euo pipefail
serial=${1:?Supply an emulator serial}
[[ "$serial" =~ ^emulator-[0-9]+$ ]] || exit 2
device() { adb -s "$serial" "$@"; }
[[ "$(device emu avd name | head -1 | tr -d '\r')" == HTP_API_35 ]] || exit 2
[[ "$(device shell getprop sys.boot_completed | tr -d '\r')" == 1 ]]
[[ "$(curl -fsS http://127.0.0.1:8197/status)" == packager-status:running ]]
device reverse --no-rebind tcp:8197 tcp:8197
trap 'device reverse --remove tcp:8197' EXIT
mkdir -p build/android
verify_wallet() {
  for _ in {1..20}; do
    sleep 2
    tree=$(device exec-out uiautomator dump /dev/tty)
    if [[ "$tree" == *"HTP Wallet"* && "$tree" == *"SYNTHETIC DEMO"* && "$tree" == *"Show my QR"* ]]; then
      device exec-out screencap -p >"build/android/$1.png"
      printf '%s wallet visible\n' "$1"
      return
    fi
  done
  echo "Wallet unavailable on $1" >&2
  exit 1
}
device shell am force-stop host.exp.exponent
open_wallet() {
  device shell am start -W -a android.intent.action.VIEW -d exp://127.0.0.1:8197 -p host.exp.exponent
}
launch=$(open_wallet)
echo "$launch"
[[ "$launch" == *"LaunchState: COLD"* ]]
# Expo Go sometimes opens its launcher first. Re-deliver the project URI once.
if [[ "$launch" == *".LauncherActivity"* ]]; then
  sleep 3
  open_wallet
fi
verify_wallet cold
device shell input keyevent KEYCODE_R KEYCODE_R
verify_wallet reload
