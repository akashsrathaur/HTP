#!/usr/bin/env bash
# Build only local development targets. Generated projects stay outside Git.
set -euo pipefail
export EXPO_NO_TELEMETRY=1 EXPO_NO_DOTENV=1 CI=1
cd "$(dirname "$0")/../apps/mobile"
case "${1:-}" in
  android)
    pnpm exec expo prebuild --platform android --no-install
    cd android
    ./gradlew :app:assembleDebug -PreactNativeArchitectures="${HTP_ANDROID_ABI:-arm64-v8a}" --max-workers=4
    ;;
  ios)
    pnpm exec expo prebuild --platform ios --no-install
    xcodebuild -version
    xcrun --sdk iphonesimulator --show-sdk-version
    cd ios
    pod install
    xcodebuild -workspace HTPDevelopment.xcworkspace -scheme HTPDevelopment \
      -sdk iphonesimulator -configuration Debug -destination 'generic/platform=iOS Simulator' \
      -derivedDataPath ../../../build/ios CODE_SIGNING_ALLOWED=NO build
    ;;
  *) echo "Usage: bash scripts/mobile-build.sh android|ios" >&2; exit 2 ;;
esac
