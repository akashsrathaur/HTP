# Engineering decisions

- Use a modular FastAPI monolith with one uv lock and a pnpm workspace with isolated app dependencies. Shared TypeScript contracts remain source modules until a publishing boundary is needed.
- Follow the [Next.js installation guide](https://nextjs.org/docs/app/getting-started/installation) and [Expo monorepo guidance](https://docs.expo.dev/guides/monorepos/). Match Expo SDK 58 to its shipped dependency matrix and run expo install --check. Use an explicit index.ts for Metro resolution.
- Pin minimatch 11.0.25 under @expo/fingerprint for GHSA-p9q2-3w37-w9wr, GHSA-g3hv-75wg-m249, GHSA-c859-jr93-m5j4 and GHSA-3924-r96c-gp9w. Review this major override on SDK upgrades and remove when upstream resolves safely.
- Use Biome for JS/TS formatting and lint, Ruff for Python and mypy for Python types. No Docker runtime was available. Use disposable private sockets for local services and CI.

## Phase 2

Use SQLAlchemy Core with the [PostgreSQL psycopg dialect](https://docs.sqlalchemy.org/en/21/dialects/postgresql.html) and transaction-scoped sessions. Keep explicit, reviewed [Alembic migrations](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) and check drift. The local worker uses [PostgreSQL row locking](https://www.postgresql.org/docs/17/sql-select.html) for a bounded synthetic outbox drain. This avoids a separate broker and makes rollback testable. Only the database transaction controls the sample effect. Separate liveness from dependency readiness and expose no database details.

Use the maintained WebAuthn library for [registration](https://duo-labs.github.io/py_webauthn/registration.html) and [authentication](https://duo-labs.github.io/py_webauthn/authentication.html). Separate contact verification from authentication and recovery. Use [NIST authentication guidance](https://pages.nist.gov/800-63-4/sp800-63b.html) for the review baseline. No compliance or assurance level is claimed.

## Authentication boundaries

Use an opt-in loopback process for synthetic delivery and separate cookies for short continuations and login. Require a fresh verified passkey challenge tied to the session and requested operation. A replacement requires both an offline key and a separate recovery credential. A future SIM risk callback can veto sign-in only. Local biometric success controls a fictional wallet interaction and carries no server authority.

## Synthetic issuer

The wallet stores only a kind, owner, issuer, state and timestamps alongside opaque keys. The issuer fixture is separate from the wallet status. Require an affirmative issuer result and enforce expiration against database time. Recheck issuer support for each internal eligibility check. Serialize transitions with the account and credential locks. Do not hold these locks across future external network calls.

## Android wallet authorization

Keep passkey verification in the existing browser relying party. Use a scoped ephemeral token with a hashed server lookup and recheck the parent session on every operation. A separate passkey-approved one-time permit authorizes one permanent revocation. Closing the app discards the local token. Explicit disconnect invalidates it at the server. The disposable emulator uses adb reverse. This design assumes trusted local software and provides no remote transport or device attestation.

## Disposable transaction core

PostgreSQL is authoritative. The initial synthetic policy uses a 60-second lifetime and one fixed purpose and claim. The reference is 32 random bytes encoded for transport. Lookup uses SHA-256. Scan binds an approved verifier and immediately moves generated to pending without a disclosure. Only the owner decision can move pending to approved or rejected. A matching verifier can consume approved once. Active transactions can be cancelled or revoked. Expiry is evaluated against database time on reads and transitions. Refresh replaces a generated reference with an independent transaction. A retry of a committed consumption returns the same verifier receipt only for the same scope and retry ID. Terminal states have no outgoing transitions.

The QR preview uses separate browser profiles on the existing passkey origin. A local operator provisions the verifier outside HTTP. Both clients poll PostgreSQL-backed status every 1.2 seconds while active. No event broker is necessary for recovery. On process restart, durable approved transactions survive within the disposable cluster. Pending in-memory passkey ceremonies require fresh confirmation. HTP_QR_SECONDS accepts a server policy of 15–120 seconds with a 60-second default.

## Initial selective disclosure policy

Allow one synthetic credential-validity claim for demo admission. Check the request binding, active membership and matching grant before returning the result. Reads after a dropped response return the same historical outcome. A later credential change cannot rewrite the original receipt. Only a one-time decision is offered. Withdrawal before consumption prevents a grant. Past disclosures are not erased. Other claim types require an approved source and their own disclosure rules.

Owner decisions use the same server-side history projection on web and linked Android. Only an approval that can still be consumed offers withdrawal. The server checks ownership and state under a lock and checks the database deadline again at transition. Withdrawal and completion take the owner lock before the transaction lock, so one terminal result wins. Keep the original approval and show its later withdrawal separately.

## Phase 6 synthetic disclosure rules

The approved profile controls the allowed claims. Each claim maps to one fixed use. A synthetic issuer explicitly attests the threshold outcome for a fixture. Missing threshold evidence is never interpreted as a positive or negative result. A fictional clearance flag exercises the regulated-information boundary without contacting a regulated provider. Request binding includes the approved profile, credential, purpose, recipient, deadline and selected evidence fingerprint. Consumption checks the source again and stores only the authorized value, so retries do not read a changed identity.

Use five minutes for verifier result access and 24 hours after QR expiration for decisions and receipts. These are disposable preview defaults, not compliance determinations. Minimal organization audit events expire after seven days. The local cluster is discarded earlier at shutdown. Future deployments need approved schedules and separate production authorization.

## Phase 7 verifier scope

Assign distinct verification.scan and verification.history.self permissions through the existing role tables. Active membership, approved organization status, verifier role and the requested permission are all required. The history query restricts each request to both tenant and member, omits the released value and exposes only the verifier receipt. Legacy roles without permissions fail closed. Provision fresh fixtures in a disposable database.

## Phase 7

Keep passkeys on the account origin. A trusted local operator selects a separate reviewer by registration order in an isolated synthetic environment. The reviewer checks the fictional registry and decides the application. Owners administer staff without implicit scan privileges. Role presets grant scanning, personal history or both. One-time staff addresses avoid directory search and external delivery. These controls demonstrate authorization and confer no real business assurance.

## Phase 8 · Linked wallet recovery

Allow an explicit status refresh after a transport failure. Clear visible wallet data and retain the existing short-lived key in foreground memory only. Never retry a state change automatically. Any rejected response or invalid response body locks the wallet. Closing or backgrounding the linked view discards the local key.

## Phase 8 · Native services and permissions

Keep wallet and scanner links separate. Each pairing starts with fresh browser passkey confirmation. Lost-device disconnection invalidates every link and pending permit for that user. The device holds no persistent wallet or scanner key. SecureStore holds a generic local notification preference. A synthetic readback probe verifies the platform storage API and deletion, without claiming a hardware-backed attestation.

Android permission dialogs pause the React activity. Allow a bounded 30-second interval only during an explicit permission request. Require a return to the active app before continuing. Normal background transitions clear the linked view. Camera frames stay in the OS scanner. Discard malformed payloads before making an API request and stop capture after the first frame containing a QR code.

Use a single generic notification message. Remote notifications are opt-in per session, disabled by default, and separate from device-local notification tests. Send only after a pending request exists. Recheck ownership and session validity and deduplicate destinations. Delivery failure cannot grant access. Keep transport outside the account lock and database transaction.

When the phone has a strong biometric enrolled, require local confirmation before transmitting a pairing code. Reject device PIN fallback in that prompt. Pairing also requires the browser-authorized code and a live server session. The client closes its linked view at ten minutes and the server independently rejects expired handles. Local biometric success cannot approve a disclosure.

## Android and website priority

Defer iOS at the user's request. Keep the native project configuration and simulator checks for later. Publish no changes externally. The Android guide uses static content and native HTML disclosure controls. It needs no session and accepts no codes. Pairing remains on the designated local account origin.

Phase 9 separates public static routes from the interactive account. Generate limited JSON summaries on demand after user verification. Preserve revocation evidence during closure and invalidate mobile access.

Phase 10 starts with a read-only reviewer view. Bind the additional cookie to the exact sign-in session and recheck current reviewer authority for each read. Keep grants in one preview process so restarts discard them. This role alone must never confer general administration rights.

Phase 10 keeps authority assignment in the trusted disposable operator harness. Case references constrain user management to reported accounts and cards. A passkey per action and a second currently authorized principal protect business decisions and holds. Releasing a hold requires a new pair of approvals. Old sessions and QR references stay invalid. The preview uses the existing local passkey origin with separate review grants. Deployment requires an isolated administrative origin and independent audit storage.

Phase 11 uses a standalone synthetic protocol harness with no production switch. A synthetic match cannot enter the wallet or authorize disclosure. Provider-specific contracts require verified approval and are separate from HTP fixture semantics. No official API behavior is inferred from the fixture.

Phase 11 separates the consent fixture runner from a restricted Provider client. Each route has one purpose, one typed boolean fixture and an independent decision policy. Shared machinery enforces the same timeout, explicit single retry, provenance, expiry and revocation rules. Temporary faults preserve negative outcomes. These policies have no authority outside their test process.

Phase 12 uses an independent in-process application for versioned status and usage. The trusted local test runner creates registrations. Credentials are ephemeral, scoped and retained as digests. Rotation shares the old usage budget and deadline. No HTTP route issues credentials.

Phase 12 stores only test credential digests. Ownership and suspension checks run on every organization call. Independent approvals cannot mint live credentials. A suspension cancels an outstanding recommendation. The sandbox receiver validates the exact signed body before inserting a unique event. Only trusted, in-process transports are supported.

Phase 13 treats a synthetic SIM alert as a denial signal only. Browser sign-in verifies the passkey first. The trusted harness may flag a registered internal device and simulate an independent review. Clearing the alert cannot grant a session. The preview remains usable without SIM binding.

The durable design supersedes the initial memory-only prototype. Enforce device holds in shared passkey and session queries. Two independent risk operators can remove a current hold on another account. An old SIM or restored number cannot issue a new credential or session.

Use a fresh private cluster for the restore gate. Verify that negative authorization survives recovery alongside schema and row counts. Keep the damaged-archive trial isolated from all prior user databases.

Measure Phase 14 on the synthetic preview. Include subprocesses in statement coverage and require separate native Android journeys. Enforce session containment offline after recovery because restoring an older snapshot can undo revocations. Keep the QA container local with a narrow build context and no runtime package installer requirement. Production assessment and independent fault-domain recovery remain launch prerequisites.

Phase 15 starts with a read-only local release plan. Use the full Git revision alongside the project version and lockfile digests. Require an earlier ancestor for rollback planning. Keep the existing preview-only runtime restriction. No remote environment is enabled by this planner.

Use local, trusted, two-revision probe routing to verify the deployment mechanics without a public target. Refuse rollback across unreviewed lock or migration changes. Model remote infrastructure in CloudFormation for ap-south-1 as a proposal, pending provider approval. Keep the private listener empty and rollout disabled. Collect rejection counts without address fields. Defer SQL performance capture pending privacy review.

Keep staging dependency verification separate from the synthetic identity API. Reject production and preview variables in the probe. Use local ephemeral Ed25519 manifest signatures and independent fingerprint checks for rehearsals only. Native Android test packages use a separate short-lived signer. Never register either as a release identity. Require a protected organizational signer and reviewed builds before promotion.

Use an opt-in private identity interface with a pinned WebAuthn origin and distinct least-privilege connections. The readiness-only default, synthetic provider restriction and ban on production startup remain intact. Reuse the passkey verifier and database transactions. No synthetic enrollment route is available to the client. PostgreSQL resolves ownership for each request, and the cache atomically consumes short-lived proofs. Global logout requires a separate assertion scoped to the current session and action.

Private browser access uses the compiled Next page on the same origin as the managed service. Android links to an existing passkey session with a one-use code and a restricted in-memory capability. This preserves the host-only session cookie and avoids provisioning or storing a passkey on the emulator. Each rehearsal gets a fresh Android network security overlay restricted to localhost. There is no trust-store modification.

### Private Android QR codes
Use distinct HTP link and verification prefixes. A short numeric verification code resolves to a disposable transaction digest through a separate expiring cache namespace. Both entry methods require confirmation and the same server authorization. Scanning can only request consent for the synthetic entry check. The browser uses a request-bound passkey challenge. Android uses a separate five-minute decision secret issued at passkey pairing, protected by biometric SecureStore and checked alongside the account, ticket and request. This is local biometric gating, not server attestation. The originating staff member polls every two seconds and receives only the state. No claim release is granted. Keep codes out of logs, analytics and saved screenshots.
The interactive local launcher can set HTP_EXTENDED_LOCAL_TEST=1 for an unsigned local rehearsal with HTP_INTERACTIVE=1 and HTP_CLIENT_TLS. The service checks the localhost origin and loopback database and cache. Standard sessions remain unchanged. Sign-out, expiry of QR codes and background wallet closure still apply.
