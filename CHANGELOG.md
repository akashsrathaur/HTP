# Unreleased

- Preserved the original Git history and scaffold bundles. Recorded the prior removal of the legacy MVP and its deployment files.
- Locked the four client workspaces and Python service. Added preview validation, a native Metro probe, disposable database checks, browser tests, typed checks, dependency audits and CI.
- Documented the full roadmap, trust boundaries and outstanding native launch gate.

- Completed Phase 0 native cold launch and reload on Android 15. Fixed system bar overlap.
- Began Phase 1 with shared design tokens, a wallet icon concept, 22 synthetic screens and browser and Android consent tests.

- Completed bilingual Phase 1 prototypes, screen-reader focus verification, expiry and interaction-state checks.

- Completed Phase 2 with a 21-table migration, readiness and redaction, transaction tests, retry handling and a local outbox worker.

- Started private Phase 3 contact verification, passkey ceremonies, sessions, device revocation and suspension with synthetic tests.

- Added English and Hindi account management, origin-bound passkey ceremonies, session-bound step-up, replacement with a separate recovery key and credential, device alerts and a strong-biometric gate for native demo approval. Added migration htp0004 and browser and emulator regressions.
- Added the authenticated synthetic wallet dashboard, five credential types, lifecycle transitions, a separate issuer fixture, ownership checks and passkey-confirmed revocation.
- Connected the Android development wallet to authenticated synthetic credentials. Added temporary pairing, credential-specific revocation permits and a cross-client Android and browser regression with denial, renewal and logout checks.
- Started Phase 5 with internal single-use references, verifier and consent binding, atomic grant and receipt creation, replay controls and concurrency tests.
- Added disposable QR rendering in Android and web, local camera scanning, operator-provisioned synthetic verifier access, passkey consent, live polling and scoped receipt IDs. Added API restart, Redis interruption, lost response, camera denial and SQL rollback regressions.
- Began consent history and selective disclosure. Added a scoped browser decision list, wallet receipt access and a policy that releases only synthetic credential validity to the authorized verifier after completion.
- Added linked Android consent history and withdrawal from both clients. Enforced consistent locking for competing completion and withdrawal. Updated the Expo fingerprint minimatch override to 11.0.25 after the dependency audit flagged GHSA-p9q2-3w37-w9wr.
- Added six synthetic claim categories, three organization profiles, explicit threshold evidence, bilingual consent details and enforced result and receipt cutoffs. Added migration htp0007, automatic expiry cleanup and negative disclosure tests.
- Started the verifier portal with separate scan and history permissions, employee-scoped receipts and denial checks for inactive staff, suspended organizations and foreign tenants.

## Phase 7 · Organization administration

Added the bilingual application and review workflow, staff inbox, role controls, suspensions and purpose-linked scanner choices. Added migration htp0008 and a three-account browser regression. The operator command now designates reviewers only.

## Phase 8 · Initial Android recovery

Hide credential data during status connection loss. Added an explicit refresh retry and emulator interruption regression.

## Phase 8 · Native development clients

Added local native build scripts, Android and iOS app configuration, scoped staff scanning, security and privacy controls, device and recovery information, mobile unlink, SecureStore checks and generic local and opt-in provider alerts. Added scanner, provider, permission, network and lifecycle regressions. The iOS runtime and provider delivery gates remain open.

## Phase 8 · iOS dependencies

Integrated CocoaPods locally and added a disposable simulator startup script. Native iOS verification is pending full Xcode installation.

## Android and website

Added an English and Hindi Android wallet guide covering pairing, request review, connection recovery and lost-device disconnection. Paused iOS work.

- Added thirteen public pages, portal navigation, protected summary downloads, account closure and cross-browser checks. Moved the walkthrough to /wallet.

- Began Phase 10 with a passkey-protected organization summary and separate short-lived review sessions.

- Added four operator roles, restricted dashboards, seven-day audit history, issuer and denial monitoring, category-based fraud reports, support and incident queues, and dual approval of organization decisions and account and credential holds. Migration htp0009 includes rollback.

- Began Phase 11 with a provider readiness inventory, offline synthetic verification interface and lifecycle tests. No live provider enabled.

- Added seven offline provider policies with scoped consent, test client authorization, rotation through disable and reprovision, provenance validation and a full failure matrix.

- Started Phase 12 with an isolated developer sandbox, OpenAPI snapshot, scoped status and usage calls, quota accounting, rotation and immediate revocation.

- Added organization developer enrollment, approval records, quota monitoring, signed sandbox notifications, restart-safe duplicate handling, SDK generation for JavaScript, TypeScript and Python, and a version retirement policy. Migration htp0010.

- Started Phase 13 with an optional synthetic change, replacement and loss signal. Added real browser passkey assertions against the test veto, stale review denial and session and QR invalidation checks.

- Persisted device holds in htp0011 and added risk desk review with two independent passkeys. Existing sessions remain revoked after clearance.

- Added a repeatable Phase 14 logical backup and restore drill, including rejection of a damaged archive and a restored device-hold check.
- Added backend coverage enforcement, local latency budgets, a separate-cluster incident rehearsal and a non-root QA image scan. Expanded expired data cleanup and tests for developer account closure and retention.
- Started Phase 15 with a read-only local release planner, rollback ancestry checks and environment separation requirements.
- Added deterministic API packaging, staged loopback health checks and process-loss fallback to Phase 15. Added an offline private network, data service, firewall, logging and alarm template with policy tests.
- Added local test signing for the API, three Next build outputs and the Android export. Added detached signature verification, a native Android signing harness and private HTTPS dependency checks against disposable PostgreSQL and Redis over authenticated TLS.
- Excluded generated browser runtime keys from portable packages and required archive-level secret scanning before signing.
- Integrated user-verified passkey sign-in, session revocation, wallet status, consent history and withdrawal into the private TLS service. Added private staging roles, feature gating, failure checks and concurrency tests.
- Connected the private HTTPS website and Android wallet through one-time, passkey-confirmed pairing. Added consent controls, scoped disconnect, offline handling and same-account browser and device checks.

- Renamed the Android app HTP and added a shield logo. The private website now displays an Android pairing QR beside its digits. The wallet offers timed QR generation, cancellation, camera scanning and manual entry in English and Hindi.
- Added private portal review, decline and passkey approval of pending synthetic entry checks.
- Added Android approval and decline to the linked wallet and automatic consent results to the requesting verifier. Biometric access protects the approval secret on the Android test device.
- Added an opt-in eight-hour session for interactive loopback testing on both Android emulators.
