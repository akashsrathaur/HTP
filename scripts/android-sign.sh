#!/usr/bin/env bash
# A local arm64 test package, never an upload key.
set -euo pipefail
umask 077
source scripts/android-env.sh
export NODE_ENV=production EXPO_NO_DOTENV=1 EXPO_NO_TELEMETRY=1
tools="$ANDROID_HOME/build-tools/36.0.0"
mkdir -p build
out=$(mktemp -d "$PWD/build/android-test.XXXXXXXX")
(
  cd apps/mobile/android
  ./gradlew --max-workers=2 --no-daemon -I ../../../scripts/android-rehearsal.gradle -PreactNativeArchitectures=arm64-v8a :app:assembleRelease
)
apk=apps/mobile/android/app/build/outputs/apk/release/app-release-unsigned.apk
[[ -s "$apk" ]]
if "$tools/apksigner" verify "$apk" >/dev/null 2>&1; then exit 1; fi
python - "$out" "$apk" "$tools/apksigner" <<'PY'
import secrets,subprocess,sys,tempfile
from pathlib import Path
out, apk, tool=sys.argv[1:]
with tempfile.TemporaryDirectory() as work:
    folder=Path(work)
    store=folder/"local.p12"
    pin=folder/"pass"
    pin.write_text(secrets.token_hex(32))
    subprocess.run(["keytool","-genkeypair","-keystore",str(store),"-storepass:file",str(pin),"-alias","local","-keyalg","RSA","-keysize","3072","-validity","2","-dname","CN=HTP Local Rehearsal Only"],check=True)
    signed=Path(out)/"htp-local-arm64.apk"
    subprocess.run([tool,"sign","--ks",str(store),"--ks-pass","file:"+str(pin),"--out",str(signed),apk],check=True)
    subprocess.run([tool,"verify","--verbose",str(signed)],check=True)
    print("Verified local-only Android package",signed)
PY
