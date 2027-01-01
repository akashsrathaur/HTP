# Phase 0 checks

Follow README setup, then run these commands from the repository root.

```sh
bash scripts/verify.sh
uv pip check
pip-audit --strict
pnpm audit
actionlint
shellcheck scripts/*.sh
git diff --cached --check
```

The suite runs Ruff, mypy, Biome, tsc, Python unit tests, Node tests, ASGI integration tests, loopback checks, disposable databases, Next builds, Expo compatibility and exports, then Playwright against running servers. Inspect build/*.png at 375 and 1280 pixels. The wallet browser run loads the Expo web export.

Before committing, export the index with git checkout-index --all --prefix pointing at a fresh private directory ending in a slash. Run gitleaks dir --redact against that directory. Do not include dotenv files or caches. CI scans the checked-out revision. A clean result cannot prove the absence of secrets.

## Native startup gate

Use a supported local simulator with a matching Expo Go client. Start Metro with the README command. Use i for iOS or a for Android. Verify cold launch shows HTP Wallet and the development warning without a crash or overlay. Reload and repeat. Record OS, runtime, client version and results. Never connect a personal account or real identity. A successful export, Metro response or browser render alone does not exercise the native runtime.

### Local Android test on Apple Silicon

Source `scripts/android-env.sh` in each shell. This session installed Homebrew OpenJDK 21, Android command-line tools and a copy of those tools inside ~/Library/Android/sdk to allow avdmanager to locate the SDK. Google license acceptance was authorized for the required packages. The SDK contains platform-tools, emulator and system-images;android-35;default;arm64-v8a. A native APK build would require additional build tooling.

```sh
source scripts/android-env.sh
emulator -avd HTP_API_35 -port 5574 -no-snapshot -gpu software -no-audio -no-metrics
# Second shell from the root
source scripts/android-env.sh
pnpm --dir apps/mobile start --port 8197
# Third shell after boot
source scripts/android-env.sh
bash scripts/android-smoke.sh emulator-5574
```

The AVD already has Expo Go 58.0.7. On fresh installs dismiss its first-run tutorial. Confirm two Android bundle requests in Metro and inspect build/android/cold.png and reload.png for overlays. The command rejects non-emulator serials, checks the AVD name and removes its own reverse port. Expo Go can route to LauncherActivity first, so the script repeats the URI in that case. Use adb -s emulator-5574 emu kill to stop this AVD. Never use production data.

After the smoke script, with the wallet open, run `python scripts/android_journey.py emulator-5574` to tap through both fictional consent branches. This script uses UIAutomator only against HTP_API_35. Run serially to avoid accessibility-service contention. The current smoke assertion checks the synthetic label and QR action. The two browser journeys are exercised by scripts/startup.py as part of the full suite.

## Phase 1 accessibility and state regression

The browser suite walks all 22 destinations in English and Hindi at 375 and 1280 pixels in Next and the Expo export. It checks the current heading receives focus, exercises denial and approval, runs axe against WCAG A/AA tags, checks horizontal overflow, and tries each state and its recovery, an invalid example code and timed expiry. Always inspect consent copy, equal action prominence and large text manually too.

For an actual screen-reader pass on a dedicated emulator, start Expo Go without CI and use adb reverse on port 8197. Keep external networking off and use only synthetic data. With a screen reader and speech engine installed, navigate by Tab and Enter, check the focus outline and speech events for Review a request, both decisions and the result heading. Repeat in Hindi with a Hindi voice and 150% font scaling. Leave a request open for a minute and verify that expiry takes focus and removes approval. Do not run UIAutomator concurrently with the reader. Restore previous accessibility, language, network and font settings after the test. Never enable an external accessibility service on a personal device for this test.

## Database and readiness

The full suite runs `bash scripts/services.sh bash scripts/database.sh`. Tests use a private fresh cluster and synthetic IDs. They include metadata drift, upgrade/downgrade, rollback protection, malformed pagination, ownership checks, retries and workers. The live Uvicorn test restarts the application while temporarily moving the private Redis socket, then restores it and checks recovery. This exercises connection availability with fresh pools. It does not simulate every mid-transaction outage.

## Authentication service tests

The database suite includes synthetic inbox and Chromium virtual-authenticator tests. The browser receives a local test document using Playwright routing at localhost:8123. Browser WebAuthn APIs perform the ceremonies and the Python service verifies responses. This is not an end-to-end deployed login or verification of biometric hardware. Install the browser as in README before the database suite. Do not enter any personal contact data.

## Account and biometric checks

Build the web app and run `bash scripts/services.sh bash scripts/account.sh python -m scripts.account_test` or omit the Python command to open http://localhost:8123/account manually. Only use disposable credentials. The automatic test uses a Chromium virtual authenticator, checks protected cookies and recovery, then inspects disposable database rows. The preview is lost on shutdown.

For android_journey.py, first enroll fingerprint 1 on a disposable read-only HTP_API_35 instance with a temporary screen lock. Leave fingerprint 2 unenrolled. The test sends a mismatch, cancels, checks the no-approval message and retries with fingerprint 1. Discard the instance after the test. Expo Go does not establish standalone Face ID support.

## Wallet checks

The PostgreSQL suite tests five kinds, parallel enrollment, invalid transitions, issuer denial, timeouts, malformed responses, ownership, suspension, expiry, renewal and revocation. The account journey opens Passport, verifies a fictional record, inspects the details in both languages, then confirms revocation with a passkey. The claim gate is internal. There is no external verification or sharing.

## Android wallet integration

Use the dedicated disposable HTP_API_35 AVD, Expo Go and Metro described above. Build the Next web app, activate the Python environment and run the following from the project root. Use the browser configured for the ordinary account test. Never run this harness against persistent data. The test changes synthetic issuer and expiry fixtures in the private cluster.

```sh
source scripts/android-env.sh
bash scripts/android-smoke.sh emulator-5574
adb -s emulator-5574 reverse --no-rebind tcp:8124 tcp:8124
HTP_ANDROID_TEST=1 bash scripts/services.sh bash scripts/account.sh python -m scripts.account_test emulator-5574
adb -s emulator-5574 reverse --remove tcp:8124
```

Keep the emulator in English for UIAutomator. The browser registers, verifies, revokes, recovers and signs in. The Android client then links with a one-time code. Verify the previous revocation, PAN denial, retry, expiry, renewal, scoped mobile revocation and browser logout. Inspect build/android/detail.png and dashboard.png. No code entry screens are captured. The separate biometric consent regression needs fingerprint enrollment as described above.

## Disposable QR

Run `bash scripts/services.sh bash scripts/qr.sh` after the web build. The full suite includes this test. It registers two independent browser contexts with virtual passkeys, grants verifier membership to the second locally, tests replacement and cancellation, denies camera access, then streams the actual QR canvas pixels into a synthetic MediaStream. The application decodes video frames with jsQR. No reference, raw QR image or authentication material should be recorded. The test checks camera shutdown, decline and approval, stops and starts the API, temporarily moves the disposable Redis socket, aborts a successful consume response and checks reconciliation with a single database grant. The socket is restored in finally. This does not test physical optics or camera drivers.

PostgreSQL tests separately exercise duplicate retries, racing consumers, request mutation, expiry, suspension, withdrawal and a real constraint error during receipt insertion. Screen captures are limited to views without a live QR.

For the Android QR variant, follow the Android wallet setup above. After smoke and the 8124 reverse, run `HTP_ANDROID_TEST=1 bash scripts/services.sh bash scripts/qr.sh emulator-5574`. The harness transfers a single Android display frame in memory to the verifier video stream, checks that a scan reaches pending on both surfaces and that a browser decision propagates to Android. Do not record the display or persist the QR frame. The second transaction exercises the web canvas and server interruption. Remove the reverse when finished.

The consent regression also withdraws an approval from decision history and verifies the verifier observes revocation. The normal suite exercises the browser, while the Android variant performs the withdrawal on the linked phone and saves build/android/history.png after the QR is gone. Database tests race withdrawal against grant creation and check that exactly one terminal state wins with a consistent receipt.

## Claim sources and retention

The database suite checks all six fictional projections, missing evidence, a negative age threshold, source and profile changes after approval, unauthorized bundles, disclosure cutoffs and deletion. The QR browser suite declines an age request in a bilingual review, withdraws one validity approval, completes another through a dropped response, then checks that the name result contains exactly the name field. The linked Android variant verifies the same withdrawal path from the phone. The result clock and history purge tests use disposable rows with backdated deadlines.

## Organization controls

After the web build, run `bash scripts/services.sh bash scripts/account.sh python -m scripts.organization_test` or use the full suite. Three independent browser profiles exercise registry review, approval, targeted staff invitation, all three employee permission combinations, suspension and restoration. Inspect build/org-review.png and build/org-owner.png. The separate QR regression seeds a verifier directly inside its disposable database. Database tests cover foreign owners, wrong recipients, expiration, duplicate registration, rejection and simultaneous acceptance.

The Android wallet regression now removes only the dedicated emulator's 8124 reverse after pairing. It waits for idle HTTP connections to expire, refreshes, checks the offline view for hidden credentials and restores the bridge in a finally block. Inspect build/android/offline.png. Explicit retry must retrieve the revoked passport. Browser logout must still lock the wallet on refresh.

## Phase 8 native builds and device checks

Use the Node, Python and Android setup above. The Android debug test used JDK 21, Gradle 9.4.1, platform android-37.0, build tools 37.0.0, NDK 27.1.12297006, CMake 3.22.1 and a disposable arm64 API 35 emulator. Run the build scripts from the root with frozen dependencies installed. They generate native directories ignored by Git. Use a clean checkout if the generated projects contain unrelated edits.

```sh
source scripts/android-env.sh
bash scripts/mobile-build.sh android
# On a Mac with full Xcode, simulator runtime and CocoaPods
bash scripts/mobile-build.sh ios
```

The Android output is apps/mobile/android/app/build/outputs/apk/debug/app-debug.apk. Use Metro on 8081 for this debug package. The native iOS command builds an unsigned simulator target. Run it on an installed simulator and exercise the same workflows separately. Mobile traffic uses loopback only.

Start the dedicated emulator as above with -read-only and -no-snapshot. Confirm the AVD name and keep the account service ports free. In a separate terminal run `pnpm --dir apps/mobile start --port 8081`. After the web build, run these commands serially.

```sh
export ANDROID_SERIAL=emulator-5574 HTP_NATIVE_APK=1
adb emu avd name
adb reverse --no-rebind tcp:8081 tcp:8081
adb reverse --no-rebind tcp:8124 tcp:8124
adb install -r apps/mobile/android/app/build/outputs/apk/debug/app-debug.apk
adb shell am start -W -n dev.htp.wallet/.MainActivity
HTP_CAMERA_DENY=1 bash scripts/services.sh bash scripts/account.sh python -m scripts.android_security emulator-5574
bash scripts/services.sh bash scripts/account.sh python -m scripts.android_security emulator-5574
HTP_ANDROID_TEST=1 bash scripts/services.sh bash scripts/account.sh python -m scripts.account_test emulator-5574
HTP_ANDROID_TEST=1 bash scripts/services.sh bash scripts/qr.sh emulator-5574
adb reverse --remove tcp:8124
adb reverse --remove tcp:8081
adb emu kill
```

Start each run at home. Test denial before granting camera access on a fresh image. The storage test checks a write, read, delete and absent read through SecureStore. The local notification test checks the package in the OS notification list. The scanner test checks camera readiness. For a decoder test generate a non-credential chart with `node scripts/camera-diagnostic.cjs`. Start the emulator with `-camera-back imagefile:$PWD/build/android/diagnostic.png` and use HTP_CAMERA_CHART=1 for the security test. Never substitute a wallet reference or save camera frames.

The full verification script also runs scripts.mobile_test. It uses virtual browser passkeys and HTTP mobile clients to test independent link scopes, unauthorized scans, concurrent consumption of a scan reference, approval, result projection, retry and lost-device disconnection. Test push requests with mock transports only in the regular suite. Live provider tests require separate authorized test accounts and devices.

The security, account and QR automation expects a fresh AVD without biometrics. For the additional biometric pairing check, enroll only emulator fingerprint 1 as described above. With HTP_NATIVE_APK=1 and HTP_BIOMETRIC=1, run `bash scripts/services.sh bash scripts/account.sh python -m scripts.android_lifecycle emulator-5574`. A mismatch and cancellation must prevent the request, a fresh pairing must succeed through a temporary three-second delay, and returning from Home must require a new code. The loopback delay bridge restores the 8124 reverse in a finally block. Use the default 1080 × 2400 AVD for the task switcher tap. Discard the read-only emulator after testing.

After installing full Xcode, finish the first launch and install the iOS runtime under Xcode Settings. Verify xcodebuild -version and xcrun simctl list runtimes. Run bash scripts/mobile-build.sh ios. Start Metro on port 8081 and run bash scripts/ios-smoke.sh. It creates and removes its own simulator and saves cold and relaunch screenshots under build/ios. Inspect both before recording startup success. Set HTP_IOS_DEVICE to a supported simulator device type identifier if the default iPhone 16 is unavailable. This does not exercise Keychain, biometrics or live push.

The web startup suite opens Android wallet guide from the home screen at 375 and 1280 pixels. It switches between English and Hindi, opens all three help items using Enter, checks for horizontal overflow and accessibility violations, and captures build/android-guide-{language}-{width}.png.

Install Playwright Firefox and WebKit alongside Chromium before verify.sh. scripts/website_test.py checks 15 routes at two widths on each engine, a 150,000-byte HTML ceiling, skip navigation and Chromium axe rules. Virtual passkeys in Chromium exercise isolated downloads and closure.

The disposable organization journey uses two separately provisioned reviewers and confirms each approval, suspension and restoration. scripts.admin_test runs virtual passkeys for a reporter, support, two risk operators and an auditor. Inspect build/desk-*.png. The database suite covers competing approvals, stale roles, expiry, QR invalidation, recovery, monitoring and retention. For manual testing in the same disposable harness, use python -m scripts.verifier INDEX ROLE with the one-based active registration order and reviewer, risk, support or audit. Reload /account after provisioning.

Phase 11 offline checks run in unittest discovery. To isolate them, run python -m unittest backend.tests.test_provider_contract. They exercise fixture grants, rejection, concurrent use, exact expiry, provenance, bounded failure, retry and revocation. The 50 ms timeout and 60 second grant are local test parameters only. Do not pass real data or provider secrets to the harness.

Run python -m unittest backend.tests.test_provider_contract backend.tests.test_synthetic_adapters to isolate the synthetic matrix. All seven policies run with positive, negative, temporary outage, persistent outage, timeout and malformed responses. Test-only capabilities cannot cross instances. Compare the example in docs/PROVIDER_READINESS.md against the same interface. No UI or external service is required.

The isolated developer example runs with python -m scripts.developer_example. Run python -m unittest backend.integration.test_developer to exercise scope and lifetime boundaries, rotation and concurrent quota enforcement. Verify the JSON snapshot against application(Directory()).openapi() from backend.app.developer_sandbox.

Phase 12 verification regenerates the schema and clients in memory for drift comparison, type-checks the generated TypeScript and runs scripts.sdk_example from a clean temporary consumer directory. The database tests cover owner scope, suspension priority, stale approvals, rotation and contention for the last call. Webhook tests cover signature, clock bounds, audience, tampering, delivery isolation, outage, duplicate races and restart. scripts.developer_portal_test uses browser passkeys for owner enrollment, key changes and independent review. Inspect build/developer-{375,1280}.png after revocation.

Phase 13 initial tests run under bash scripts/services.sh bash scripts/database.sh. test_passkeys exercises the account callback using a Chromium virtual authenticator. test_disposable checks QR and session invalidation with a separate trusted device. Synthetic change events use internal references, never a SIM identifier or phone number. Do not treat a test injection as a carrier result.

The browser recovery journey injects a fictional eSIM transfer before replacement. The operator test injects a secondary SIM change and verifies denial, review by two operators, a new sign-in and automated accessibility at narrow width. Inspect build/desk-device.png. Neither injection exercises a handset or telecom provider.

## Phase 14 recovery drill

Run bash scripts/services.sh python -m scripts.restore_drill. This command is included in verify.sh. It requires PostgreSQL 17 utilities including pg_dump and pg_restore. The private harness checks for a newly initialized cluster before creating any test records. It migrates the source, creates an empty restore database, seeds synthetic status and device-hold records, and writes a private custom-format archive. A 32-byte truncated archive must fail without creating any tables. The valid restore runs in a single transaction. Compare migration revision and counts for every application table, then check the device hold and session rejection. The service trap removes the entire disposable cluster and both archive files.

The reported total excludes cluster creation and migration. Dump and restore times include their subprocess overhead. Do not extrapolate from this small local smoke test to a production recovery objective. No live backup is read or created.

## Phase 14 integrated gates

Run bash scripts/coverage.sh from the activated locked environment. It includes verify.sh, starts coverage in Python children and requires 90% statement coverage across backend/app. Inspect build/coverage.json. Run bandit -r backend/app for triage and bandit -r backend/app -lll for the high severity gate. Keep the dependency, actionlint, shellcheck and index checks above.

For the separate recovery rehearsal run python -m scripts.disaster_drill. It starts and stops two disposable service stacks in sequence. Never pass in an archive. For timing run bash scripts/services.sh python -m scripts.performance with a fresh stack. Eight warmups per route precede eight concurrent clients making 25 sequential requests each over loopback. Fail on response errors or nearest-rank p95 over 500 ms on either route.

For container checks use a dedicated local arm64 Docker daemon with BuildKit and set DOCKER_HOST to its Unix socket. Run bash scripts/container_scan.sh with uv and Trivy on PATH. Check Trivy database freshness and inspect the package inventory in the new private build/qa-image.* directory. Run trivy config --skip-check-update on its context directory with the installed check bundle. Review findings before accepting a build. Never upload scan outputs or reuse the QA image for deployment. The base digest and Python lock are pinned, Alpine security updates may change on rebuild.

Phase 15 release planning runs in normal unit discovery. Use python -m unittest backend.tests.test_release_plan for the isolated Git fixtures. On a clean checkout run the rehearsal in infrastructure/README.md twice and compare JSON. Verify that a production target exits unsuccessfully and emits no plan. This only verifies release inputs.

For Phase 15 run python -m unittest backend.tests.test_rollout and the clean trusted two-revision rehearsal in infrastructure/README.md. Validate with cfn-lint 1.64.0 using cfn-lint -r ap-south-1 -t infrastructure/private.yaml and trivy config --skip-check-update infrastructure. Review the results including missing deployment parameters. The template has no real account inputs. Confirm that there is no public route, request sampling or enabled rollout flag. Cloud evidence requires a separate authorized exercise.

The Phase 15 TLS drill requires OpenSSL with req -addext, TLS-enabled PostgreSQL and Redis, and the existing disposable service prerequisites. bash scripts/services.sh python -m scripts.private_stage is in verify.sh. It creates fresh local credentials, requires valid TLS on three connections, tests credential failures and restoration, an overprivileged role, stale schema and lost cache. Test signatures with python -m unittest backend.tests.test_sign_release backend.tests.test_managed. Follow infrastructure/README.md for signed staging and native APK validation. No iOS runtime needed.

The Phase 15 private drill now also runs scripts.identity_stage. Under the dedicated staging origin, verify that concurrent submissions of one assertion produce exactly one success, replay is rejected, only the owner can view or withdraw consent, and two withdrawal attempts produce a single revocation without a disclosure grant. Exercise invalid origin, size limit, role and password failures, device holds, revoked authenticators, session invalidation, a separate step-up proof and the 90/91 request boundary. The dependency probe and identity request must both fail closed during dependency outages. Check the default-off factory with python -m unittest backend.tests.test_private_identity. Repeat the TLS run with --signed from a clean committed checkout after builds.

For the connected clients, run the quality suite and then bash scripts/private-android.sh --signed as described in infrastructure/README.md. The dedicated read-only emulator must be fresh for each temporary signer. The browser test checks the compiled Next page, Hindi and English, accessibility, passkey authentication, consent cancellation and confirmation, interrupted refresh and retry, pairing replay, shortened test expiry, scoped disconnect, parent and global logout. The native extension transfers the code in memory, checks the linked wallet, interrupts port forwarding and retries, withdraws from Android, refreshes the website and verifies that logout denies the phone. Never save pairing screens. Inspect build/private-375.png, build/private-1280.png and build/private-android.png. Private browser and API outputs are verified together for signed runs.

### Android consent and verifier results
Use two isolated synthetic accounts. Enroll fingerprint 1 only on the owner emulator before pairing and grant camera permission only to the verifier. Check both QR capture and manual entry. For each, ask for consent, verify the owner sees the correct organization and purpose, and verify the staff device shows a pending state. Decline without a biometric. On a fresh request approve by touching fingerprint 1 in the emulator controls. Check that the staff screen updates without navigation or refresh. Verify wrong staff, missing proof, reused codes and expired sessions are denied. Keep live codes out of artifacts.
