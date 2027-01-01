# Design decisions

The first usable journey will use synthetic credentials, a registered demo verifier and explicit consent. No SIM provider, KYC provider or government integration is authorized by this code.

## Boundaries

- apps/web is the account portal. apps/mobile is the wallet. apps/verifier serves organization staff. apps/admin is a separate privileged surface. Static previews currently share a development origin. Deployed apps need separate origins and credentials.
- The intended runtimes are Next.js for browser apps, Expo for mobile and FastAPI for the modular backend. The Python preview is disposable. Keep production modules independent of it.
- The backend owns authorization, credential validity, expiry, risk policy and state transitions. Clients cannot declare themselves verified.
- PostgreSQL will own durable transaction state. Redis may cache and rate limit, but loss of Redis must never reactivate a transaction. Workers process notifications through an outbox after commit.
- Providers sit behind adapters. Keep synthetic and real issuers, keys, databases and environments separate. Future SIM risk signals cannot authorize a disclosure or account recovery.

## Data flow

1. An authorized issuer supplies a verified claim with source, assurance, time and expiry. Store only claims required by the approved purpose.
2. The wallet displays a random single-use reference. No personal information, account identifier or credential appears in the QR.
3. An authenticated staff member submits the reference. Bind it to one approved organization, purpose, requested claim set and deadline. A scan alone returns no identity.
4. The wallet retrieves the server-bound request and displays the organization, purpose, exact claims and retention. Changed requests require fresh approval.
5. Recheck session, credential and organization validity at completion. Consume conditionally and persist a receipt in one database transaction. Only the same authorized recipient may retrieve a permitted result. Never issue a second grant on retry.
6. Rejection, cancellation and expiry are terminal. Audit events exclude raw claims, tokens and QR contents.

## Engineering conventions

Use strict TypeScript and typed Python service boundaries. Keep business rules in domain modules. Format Python with Ruff. Add positive, denial and failure tests with every change. Review dependency and schema diffs before merging.

Use /api/v1, JSON, UTC timestamps and opaque resource IDs. Return stable error codes and a correlation ID without internal exceptions. Require scoped authorization for every resource. Scope idempotency keys to actor, operation and request body. FastAPI exposes health and readiness. The static preview implements health only.

Use foreign keys, uniqueness constraints and explicit transactions. Keep organization ownership mandatory on tenant records. Use Alembic migrations with tested upgrade and rollback or restore instructions. No automatic production schema creation.

## Phase 1 prototype

The shared journey graph defines display text and allowed sample navigation destinations. It has no backend privileges or persistence. Never connect a simulated approval button directly to disclosure. Replace simulated transitions with authenticated, server-authorized operations in their implementation phases. Keep the synthetic screen text and preview notices separate from live claims.

## Account preview

The Next account route talks to a separate single-worker FastAPI entry point. A server-owned continuation stores the stage, expected challenge, session binding and target. Authorization rechecks database state before sensitive changes. An independent recovery verifier and a one-time offline key gate replacement. Synthetic inbox delivery and device alerts stay local. The mobile demo invokes the operating system to gate simulated approval. HTP receives no biometric template.

The Android development client can open an authenticated wallet alongside the static journey. A passkey-approved browser action grants a narrow mobile capability. Requests use a separate loopback-only route and the existing wallet domain service. The browser's session cookie never enters the Android app. Revocation depends on an additional passkey-approved permit. The regular health application exposes neither endpoint.

## Disposable QR

The browser account hosts the verifier camera and the wallet on separate authenticated profiles. Android issues QR through its existing scoped link. The core relies on PostgreSQL locks, the membership role and the consent and grant constraints. A QR value is only a random reference. Clients receive server state, bounded remaining time and audience-specific receipt IDs. In-flight passkey challenges and Android links are process-local. Durable transaction state survives a service restart while the private database exists.

## Claim policy and retention

The synthetic issuer attaches a fixture key to the credential. The claim policy resolves a single approved attribute or threshold statement. A verifier profile maps to a narrow menu of purposes. A digest binds the selected evidence to the pending request. The grant transaction snapshots only the selected value. History returns scope and decision metadata, separately from the short-lived result. The preview process runs cleanup in a background task. Database-time read cutoffs are independent of the cleanup task.

## Native mobile development clients

Expo prebuild derives separate Android and iOS native projects from the tracked app configuration. The debug UI uses a local passkey-authorized pairing code and a short-lived memory-only session. A scanner session cannot act as a wallet. The server enforces organization, employee, ownership and claim policy even after a device has opened the camera. The verifier watches an opaque transaction until the wallet confirms or declines. Only an explicit completion can return the authorized value.

The app checks SecureStore and stores an opt-in preference. Local alerts can notify during an active linked request. Optional remote delivery uses APNs development or a dedicated Firebase test project. The account service validates the session after a pending scan commits, then sends only a generic alert outside the database transaction. Providers receive the address needed for routing. Neither registration nor alert content authorizes a decision.

## Administrative preview
apps/admin directs operators to the local WebAuthn origin. The account service issues a second Secure, HttpOnly, SameSite Strict cookie after step-up, bound to the current sign-in and limited to five minutes. Only the operator provisioner can assign roles. An action challenge binds the target, account session and review grant. The journal and privileged state transition commit together. A failed command rolls back before the denial event is written separately. The database supplies expiry time for business actions. This local design has no shared session service or independent audit authority.

## Provider test boundary
backend/app/synthetic_adapters.py selects independent synthetic policies. provider_contract.py owns one-use grants, fault injection and synthetic provenance. Only tests import the adapter module. The preview environment guard runs before provisioning, verification and evidence validation. No request route, wallet path, production issuer or credential store consumes its evidence.

## Developer platform
The organization portal uses the existing account passkey origin for all management actions. The separate local developer application has no management endpoints. Its PostgreSQL authorization backend resolves the organization from a credential digest. The standalone SDK harness uses a separate in-memory directory. The v1 example routes status notifications to an explicitly bound ASGI receiver with independent signing material and a persistent SQLite inbox. No external webhook address or live credentials enter the preview.

## Optional device-risk signal
The test operator injects a change category for an already enrolled internal device. No handset API, identifier or SIM is required. PostgreSQL tracks the current hold and passkey eligibility. A risk reviewer can propose lifting a hold only for another user. A different authorized risk reviewer must confirm the same ticket while the proposal remains valid. A successful review restores only passkey eligibility. Old sessions and QR requests stay revoked. A replacement instead uses the existing offline key and separate recovery passkey. The new passkey retires all previous devices.

## Isolated staging probe

backend.app.managed is separate from the preview ASGI application. Its private staging factory accepts only two operational routes and refuses production or preview configuration. PostgreSQL uses verified TLS, a read-only session, a schema check and limited role. Redis uses verified TLS, an authenticated PING and no automatic connection retries. Credentials come from restricted mounted files, never query strings. The loopback drill imports the verified API package in a temporary directory. It has no identity mutation endpoints or production traffic path.

## Private identity service

The health-only factory remains the default. In private-staging only, HTP_IDENTITY_ORIGIN enables a separate same-origin POST interface under /api/v1/identity. The service accepts a canonical HTTPS origin from trusted configuration. Neither the Host header nor a caller-supplied account selects the relying party. The existing preview passkey service keeps its original origin. The identity service has no enrollment, recovery, operator, provider issuance or synthetic fixture creation route.

The issuer-independent authentication path uses discoverable WebAuthn assertions, required user verification, one-use Redis challenges, a stored credential key and counter, and the existing transactional PostgreSQL session model. Session handles are returned only in secure host cookies. The owner is resolved from the session and rechecked after taking the account lock. An active authenticator, trusted device, valid session and active account are required. Wallet reads return type, effective status and synthetic assurance. No document data is returned. Consent history and withdrawal use the existing ownership and expiry rules. No endpoint in this service releases claims. A fresh session-bound assertion is required for global sign-out.

The dependency probe and application have separate logins and mounted credentials. Connections verify TLS trust and endpoint identity. The application database login is checked for privileged attributes and role memberships before identity work. PostgreSQL holds durable state. Redis holds short-lived challenges and bounded request counts only. The application returns a generic 503 on dependency failure and emits a fixed alert event without request data. Keep the service private. Provider tables still enforce the synthetic-only constraint. No production or governmental identity service is enabled.

## Private wallet clients

The optional portal is served at /private by the same HTTPS process as the identity API. The rehearsal exposes just the compiled private HTML file and static assets. It does not expose Next server code or generated runtime secrets. Browser credentials stay in secure host cookies. The browser supplies a user-verified assertion for each sign-in, Android link or global logout. The two step-up purposes have separate Redis keys.

Android receives a single-use 12-digit code from the signed-in owner. Its digest maps to the parent session digest for at most 60 seconds. Redemption atomically removes the mapping and returns a random 256-bit capability for at most five minutes. Redis stores only its digest and the parent session digest. The app keeps the capability in memory. The service resolves the owner's current session and device on every read or withdrawal, so signing out, account suspension and device holds remain effective. The capability cannot create a session, issue another code or perform global logout. Disconnect deletes its mapping. Backgrounding clears the local capability. The Android link does not establish a new trusted device.

The dedicated Android test variant uses a release resource overlay to trust only the rehearsal certificate for localhost. It never installs a system CA. ADB maps device localhost port 8443 to the same loopback-only service as the browser. The certificate and private key are temporary. The private test variant cannot authenticate a future rehearsal with a new certificate. No publicly hosted site, third-party issuer or production service is contacted.
