#!/usr/bin/env bash
# Run from the repository root. Private certificate material stays outside the checkout.
set -euo pipefail
umask 077
export HTP_CLIENT_TLS
HTP_CLIENT_TLS=$(mktemp -d /tmp/htp-client.XXXXXXXX)
trap 'python -c "import shutil,sys;shutil.rmtree(sys.argv[1])" "$HTP_CLIENT_TLS"' EXIT
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost -addext subjectAltName=IP:127.0.0.1,DNS:localhost -keyout "$HTP_CLIENT_TLS/key.pem" -out "$HTP_CLIENT_TLS/ca.pem" 2>/dev/null
export HTP_LOCAL_OVERLAY="$HTP_CLIENT_TLS/overlay"
mkdir -p "$HTP_LOCAL_OVERLAY/res/raw" "$HTP_LOCAL_OVERLAY/res/xml"
cp "$HTP_CLIENT_TLS/ca.pem" "$HTP_LOCAL_OVERLAY/res/raw/htp_local.pem"
cat > "$HTP_LOCAL_OVERLAY/AndroidManifest.xml" <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
  <application android:networkSecurityConfig="@xml/htp_security" />
</manifest>
XML
cat > "$HTP_LOCAL_OVERLAY/res/xml/htp_security.xml" <<'XML'
<network-security-config>
  <domain-config cleartextTrafficPermitted="false">
    <domain includeSubdomains="false">localhost</domain>
    <trust-anchors><certificates src="@raw/htp_local"/></trust-anchors>
  </domain-config>
</network-security-config>
XML
source scripts/android-env.sh
export ANDROID_SERIAL=emulator-5574 HTP_NATIVE_APK=1
[[ "$(adb emu avd name | head -1 | tr -d '\r')" == HTP_API_35 ]]
bash scripts/android-sign.sh | tee "$HTP_CLIENT_TLS/build.log"
apk=$(sed -n 's/^Verified local-only Android package //p' "$HTP_CLIENT_TLS/build.log")
[[ -s "$apk" ]]
adb install "$apk"
adb reverse --no-rebind tcp:8443 tcp:8443
trap 'adb reverse --remove tcp:8443;python -c "import shutil,sys;shutil.rmtree(sys.argv[1])" "$HTP_CLIENT_TLS"' EXIT
adb shell am start -W -n dev.htp.wallet/.MainActivity
bash scripts/services.sh python -m scripts.private_stage "$@"
