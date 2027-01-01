#!/usr/bin/env bash
# Use only a new disposable simulator. Keep the user's simulators untouched.
set -euo pipefail
cd "$(dirname "$0")/.."
app=build/ios/Build/Products/Debug-iphonesimulator/HTPDevelopment.app
xcodebuild -version
xcrun --sdk iphonesimulator --show-sdk-version
test -d "$app" || { echo "Run bash scripts/mobile-build.sh ios first" >&2; exit 1; }
[[ "$(curl -fsS http://127.0.0.1:8081/status)" == packager-status:running ]]
runtime=$(xcrun simctl list runtimes available -j | python3 -c '
import json,sys
items=[r for r in json.load(sys.stdin)["runtimes"] if r["isAvailable"] and r["identifier"].startswith("com.apple.CoreSimulator.SimRuntime.iOS-")]
if not items:
    sys.exit("Install the iOS Simulator runtime in Xcode")
print(max(items,key=lambda r: tuple(map(int,r["version"].split("."))))["identifier"])
')
device=$(xcrun simctl create HTP-Phase8 "${HTP_IOS_DEVICE:-com.apple.CoreSimulator.SimDeviceType.iPhone-16}" "$runtime")
[[ "$device" =~ ^[A-Fa-f0-9-]{36}$ ]] || exit 1
cleanup() {
  xcrun simctl shutdown "$device" >/dev/null 2>&1 || true
  xcrun simctl delete "$device"
}
trap cleanup EXIT
xcrun simctl boot "$device"
xcrun simctl bootstatus "$device" -b
xcrun simctl install "$device" "$app"
mkdir -p build/ios
for run in cold relaunch; do
  xcrun simctl launch --terminate-running-process "$device" dev.htp.wallet
  sleep 12
  xcrun simctl io "$device" screenshot "build/ios/$run.png"
done
echo "Inspect both screenshots for the synthetic wallet and any startup errors."
