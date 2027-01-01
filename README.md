# HTP

HTP is a synthetic wallet prototype and development foundation for consent-based identity disclosure in India. No account, credential, verification, QR or KYC flow is live. Use synthetic data only.

## Local setup

Use standalone Node 24, pnpm 11.25.0, Python 3.12 and uv 0.14.0. Install PostgreSQL 17 and Redis 8 locally with initdb, pg_ctl and redis-server on PATH. No background service is required. On Homebrew add the PostgreSQL keg's bin directory to PATH.

```sh
uv sync --locked
source .venv/bin/activate
pnpm install --frozen-lockfile --ignore-scripts
playwright install chromium --only-shell
bash scripts/verify.sh
```

If Edge is installed, set HTP_BROWSER=msedge instead of downloading Chromium. The test harness uses ports 3110–3113, 8197 and 8310. See [testing](docs/TESTING.md) for additional checks.

## Development

Run commands from the root in separate shells with the virtual environment active. No dotenv file is needed. Keep legacy secrets outside application directories.

```sh
python -m uvicorn backend.app.main:app --host 127.0.0.1 --no-access-log
pnpm --dir apps/web dev -H 127.0.0.1 -p 3100
pnpm --dir apps/verifier dev -H 127.0.0.1 -p 3101
pnpm --dir apps/admin dev -H 127.0.0.1 -p 3102
EXPO_NO_DOTENV=1 pnpm --dir apps/mobile start
```

The separate static preview runs with `python -m backend.app.preview` at http://127.0.0.1:8070/web. Never deploy this server.

Read [status](PROJECT_STATUS.md), [architecture](docs/ARCHITECTURE.md) and [threats](security/THREAT_MODEL.md) before extending HTP.

### Local account preview

With the development environment active and the Next web build ready, run `bash scripts/services.sh bash scripts/account.sh`. Open http://localhost:8123/account in a disposable browser profile. Use only synthetic passkeys and keep recovery credentials separate. Stop with Ctrl+C to discard the database. The native demo uses an enrolled strong biometric for simulated approval. See docs/TESTING.md for emulator setup.

### Android wallet

Use the dedicated development emulator with Expo Go and the local account preview running. Forward device port 8124 to the same host port using adb reverse as described in docs/TESTING.md. Sign in on the computer and select **Link Android wallet**. In the Android home screen choose **Manage demo credentials** and enter the short-lived code. Use **Authorize mobile revocation** under the same credential in the browser when asked to authorize a permanent revocation. Reload the browser to see changes from Android. Disconnect before stopping the local preview. All records are synthetic.

### Disposable QR preview

Build the web client, activate the development environment and run these commands in a dedicated terminal.

```sh
bash scripts/services.sh bash
export HTP_ENV=preview HTP_SYNTHETIC_AUTH=enabled
bash scripts/account.sh &
```

Register three isolated profiles at http://localhost:8123/account in order, each with a distinct synthetic passkey. In the disposable shell designate the first account with `python -m scripts.verifier 1 reviewer`. Open Organization portal in each profile. The second account applies for a fictional business. Refresh the first profile, check the registry and approve. The third account creates a staff code and shares it with the owner, who refreshes and invites them. Accept in the third profile. The owner can manage staff permissions. Use the second profile as the wallet and the third as the verifier.

Verify a synthetic wallet credential and choose Show QR. In the other profile choose Scan with camera. Use a camera pointed at the displayed QR. No manual reference entry is required. Confirm the organization, purpose and claim in the wallet and approve with a passkey or decline. Only the verifier can complete an approved request. Use Ctrl+C on the foreground account job after returning it with `fg`, then exit the disposable shell. All records disappear when the harness stops.

On a linked Android wallet, open a verified credential and choose Show disposable QR. After a verifier scan, select Review linked request in your signed-in browser and confirm the matching organization and purpose. You can decline from the phone. Positive approval requires the browser passkey.

### Synthetic claim profiles

For the default Cedar Hall verifier use a verified demo passport and choose a claim before scanning. Choose the profile at application time.

| Profile | Organization | Available requests |
| --- | --- | --- |
| cedar | Cedar Hall | Credential validity, 18+ threshold, badge name |
| parcel | Maple Parcel | Verified recipient status, delivery address |
| review | Indigo Review Lab | Simulated clearance only |

Only demo passports have the richer issuer fixture. Other synthetic documents support validity only. No actual age, regulated status or government verification is performed. Each approval is limited to a single stated purpose. Result access ends after five minutes. Request history and receipts expire 24 hours after the QR deadline or earlier at harness shutdown.

### Native Phase 8 preview

See [native build and device checks](docs/TESTING.md#phase-8-native-builds-and-device-checks) for the Android debug APK and iOS simulator commands. Use synthetic accounts only. Choose **Manage demo credentials** in the development client and enter a fresh code from your browser. **Link mobile scanner** is available only to authorized staff. This link can scan and complete an approved check. It cannot open the wallet. To end all mobile access after losing a device, choose **Disconnect all mobile links** in the account and confirm with a passkey. Also remove the lost passkey.

Use **Security and privacy** for recovery readiness, registered passkey dates, a secure-storage check and generic local alerts. Leave remote push disabled during ordinary tests. Authorized provider testing requires a dedicated test application and test devices. Android builds can use HTP_ANDROID_GOOGLE_SERVICES pointing outside the repository. The server policy requires explicit HTP_SANDBOX_PUSH enablement, a dedicated HTP_FCM_PROJECT and short-lived HTP_FCM_ACCESS or a development HTP_APNS_BEARER scoped to the application. Inject these through private configuration only. Never commit provider files, access tokens or signing keys. No production transport or delivery assurance is implied.

## Website preview

Start at / for public information, /wallet for the bilingual walkthrough, /android for pairing instructions and /account for the working portal on the local account server. Keep downloaded synthetic summaries private. Contact and policy pages describe the preview only.
