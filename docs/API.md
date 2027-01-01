# Preview API v1

FastAPI exposes only public, read-only service probes. Use loopback with access logging disabled. The independent static preview implements only the original health contract.

| GET endpoint | Response |
|---|---|
| /api/v1/health | 200 with `{"status":"ok","mode":"preview"}` regardless of service state |
| /api/v1/ready | 200 with `{"status":"ready"}` when PostgreSQL reports htp0008 and Redis responds, otherwise 503 |

Each response gets a fresh X-Correlation-ID, Cache-Control no-store and nosniff. Requests must not send bodies or query parameters. GET input violations return 400. Unsupported paths return 404 and wrong methods return 405. Error JSON contains only error and correlation_id. Logging uses the route template, status and server-generated correlation ID. Never persist raw paths, headers, query strings, identifiers or exception arguments. No CORS grants, OpenAPI route or interactive docs. No authorization-bearing API yet.

The internal Page schema rejects coercion and extra keys. Limit is 1–100 with default 20. Offset is 0–10000 with default 0. Request IDs are ordered by creation time and ID and limited to the requesting member and organization. Internal commands have no public route. See DATABASE.md for retry and worker semantics.

## Isolated authentication preview

Only the disposable account harness serves POST /api/v1/account at localhost port 8124. The sole browser origin is http://localhost:8123. JSON actions include status, register, email, mobile, enroll, login, signin, logout, add, revoke, backup, logout_all, confirm, save_device, save_backup, recover, confirm_backup, replace and cancel. The server chooses the account and next step. Use the returned WebAuthn options at the exact origin with user verification. Only revoke needs a target device ID. Never log bodies, cookies, challenges, responses or recovery material. The regular probe application has no account route.

The account status response includes wallet summaries. Send issue with an allowed kind as target, then submit and check with the returned credential ID. Renewal uses submit on an expired record. Permanent removal uses retire plus a new passkey assertion. The server derives ownership from the session. The claim eligibility check is internal and releases no identity data.

## Android development wallet

The isolated preview accepts POST /api/v1/mobile only on loopback with host 127.0.0.1:8124 and no Origin header. The browser account actions link and permit require fresh passkey assertions and issue 60-second codes. Exchange link once via pair. The returned in-memory key permits only status, issue, submit, check, retire and disconnect for up to ten minutes, bounded by the parent session. Retire requires an unused permit for that exact credential from the same session. No user ID is accepted. Never copy these codes to logs or use this loopback transport outside a disposable emulator.

## Disposable QR preview

Only the isolated account app serves POST /api/v1/qr. The browser supplies the session cookie and the checked origin. Actions include access, issue, refresh, status, cancel, revoke, reject, scan, watch and consume. Reference input is a QR-only random value sent in the scan body. It is never a URL. A transaction ID is a lookup key and confers no rights. The account approve_qr action binds a fresh passkey confirmation to the request. Consume requires the matching verifier and retry UUID. Responses contain state and remaining milliseconds. The wallet and verifier receive distinct receipt IDs. No identity attributes are supplied by the scan.

A linked Android wallet may issue, monitor, refresh, reject, revoke or cancel its owner's QR through the scoped mobile session. It cannot approve disclosure. Review linked request uses resume on the browser QR endpoint to locate exactly one active, scanned owner request. Multiple possible matches fail closed. Approval always uses a new browser passkey assertion.

## Consent history preview

The history action returns the 20 most recent decisions owned by the current session, including the decision time, organization, outcome, current transaction state and wallet receipt ID if completed. Receipt IDs are audience-specific. Only an authenticated matching verifier viewing a consumed transaction with a recorded grant receives one approved synthetic result for up to five minutes after completion. No date of birth or raw document number is accepted or returned.

The linked mobile endpoint also accepts history and withdraw. The browser uses the same actions on the QR endpoint. A history entry exposes a withdrawal target only while the owner has a live unconsumed approval. The server rejects foreign, expired, consumed or repeated withdrawals and returns the updated owner history after a successful withdrawal.

The access action returns allowed claim keys for the active verifier. Scan takes one claim key, defaulting to synthetic_credential_valid. The server selects the matching purpose. Before consent both sides see the fictional organization, category, claim label, intended use, QR deadline and record cutoff. Only the matching verifier can read the result from a consumed transaction. The history action omits released values. An unsupported claim, multiple claims, absent issuer evidence or a mismatched profile fails closed.

## Personal verifier history

The access action reports canRead separately from scanner. The staff_history action returns up to 20 retained, completed checks for the signed-in verifier and organization. It includes request labels, completion timestamp, receipt deadline and verifier receipt ID. The endpoint never accepts a tenant or staff selector. It omits the released result, wallet receipt and identity identifiers.

## Organization portal

The preview account action `organization` reads the signed-in account's permitted portal. Changes use a fresh passkey challenge bound to the action and target. The server checks membership, ownership, reviewer separation, recipient, expiry and transition state at execution. A staff code is a one-use address valid for ten minutes. The recipient accepts or declines an inbox invitation within an hour. Scanning and reading personal receipts are independent. The QR access response maps each available claim to its fixed purpose. Clients cannot define purposes.

## Mobile security and scanner

A passkey-confirmed scanner_link issues a one-time pairing code for active staff with scan permission. Pairing a scanner returns the permitted purpose mapping and a ten-minute in-memory handle. A wallet handle cannot scan. A scanner handle cannot read the wallet or its security details. The scanner can submit scan, watch and consume. Each call validates the browser session and the current staff scope. The wallet reads passkey registration dates and recovery status via security. The browser unlink action requires fresh confirmation and invalidates all of that account's mobile links, pending codes and permits.

Push registration is optional. The security request supplies the mobile platform. The service advertises provider support only when configured. A linked wallet can request push_on with a native device address or push_off to remove it. Registration lives only in process memory and expires with the link. The server checks the pending request, account and session before queuing a generic prompt. No result or decision is delivered in a notification.

The account step-up intents export_data and delete_account require fresh assertions without targets. The download stage carries wallet summaries, recent decisions, device dates and alert codes. The deleted stage clears the session. Closed identifiers, revoked credentials referenced by QR records and historical evidence can remain.

For operator-designated reviewers only, admin_open starts a passkey challenge. Confirmation returns a review stage with organization counts and sets a separate five-minute cookie. admin_view rechecks the original session and role. admin_end clears the grant. No entity identifiers or individual records are returned.

## Operations desk
An active account can submit report_support, report_fraud or report_credential (own verified card target). The dashboard shows recent states. The local provisioner assigns one of reviewer, risk, support and audit. No self-assignment endpoint exists. Open the desk with admin_open, then use admin_view to refresh and admin_end to close it.
Each operator mutation uses its own passkey ceremony. The risk desk uses incident, start_case, resolve_case, freeze and restore. Support can start or resolve only support tickets. Reviewers can verify a registry entry. Organization decisions and freeze or restore create a pending change. A different operator in the same role submits accept_change or deny_change with the proposal reference. Only acceptance applies the effect. Audit is read-only.

See [developer integration guide](DEVELOPER_SANDBOX.md) for the versioned status, usage and organization operations, generated clients, signed events and retirement policy.
