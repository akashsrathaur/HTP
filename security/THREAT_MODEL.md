# Initial threat model

Protect identity claims, consent decisions, device keys, account access, organization boundaries and receipts. Treat phones, browsers, QR readers, networks and partner input as untrusted. Operators and support staff are potential insiders. The controls below are requirements for future code.

| Threat | Required control | Evidence before release |
|---|---|---|
| Copied QR or simultaneous scans | Short expiry, atomic binding and consumption, explicit approval | Concurrent submissions yield at most one grant |
| Malicious verifier | Verified business, scoped staff, purpose and field allowlists | Cross-tenant and excess-field requests denied |
| Consent substitution | Bind exact request version and recipient to approval | Modified fields invalidate approval |
| Stolen phone or SIM change | Device authentication, session revocation, independent recovery | Lost-device drill and denied SIM-only recovery |
| False age or stale credential | Trusted issuer, claim-specific assurance, expiry and revocation | Missing or expired evidence never yields a positive claim |
| Sensitive logs and backups | Redaction, least privilege, managed encryption and deletion schedule | Synthetic canary scan and restore drill |
| Abusive admin | Separate roles, strong authentication, dual approval for critical changes | Audit access review and denied privilege escalation |
| Provider outage or timeout | Fail closed, bounded retries, idempotent completion | Interrupted transactions never disclose twice |
| Dependency compromise | Locked dependency graphs, CI scanning, least privilege | Reviewed lockfiles and release inventory |

## Data handling

No real identity data during development. Never use plain hashes of government numbers as anonymous identifiers. Exclude identity fields from telemetry, screenshots in CI, notifications and support tickets. Before enabling real data, document each field's purpose, lawful basis, access roles, retention, deletion and backup expiry. Require independent privacy and security review.

## Incident response

Disable affected issuance or redemption, revoke compromised sessions and keys, preserve restricted redacted evidence, assess disclosure scope and escalate to the responsible security and privacy owners. Verify recovery and regression tests before reopening. Treat missing evidence as unresolved risk.

## Phase 0 trust boundaries

An untrusted local page could attempt to read the static server. Check Host, allowlisted routes, no CORS grants and refusal of file paths. The API exposes only liveness. Test concurrent requests for cross-request data leakage. Run disposable databases on owner-only sockets. Local processes under the same OS account remain trusted. Browser startup checks use isolated profiles. Never expose development origins to an untrusted network.

## Phase 2 boundaries

Cross-tenant relationships and mismatched device ownership must fail at write time. Composite keys supplement application checks. Test duplicate keys, denial after suspension, changed request bodies, concurrent workers and aborts. Do not expose internal command helpers as authenticated endpoints. No real claim values may enter sample fields. A grant constraint alone cannot enforce the future transaction state machine. Recheck expiry, policy and revocation at consumption in Phase 5. Never use the test cluster owner account for deployment.

## Operator abuse and recovery
A stolen sign-in cookie cannot open the desk without a fresh passkey. A copied review cookie fails on a different parent session. Each mutation rechecks both grants, current role and a single-use passkey challenge. Cross-role case references, self approval, duplicate confirmation and approval after the first operator loses authority must fail. An expired grant stops new reads but cannot recall already rendered information. Close shared browsers after testing.
Two colluding operators or a compromised provisioning host remain outside the disposable trust model. An account pair only proves independent accounts, not independent employees. Before production require operator identity checks, separate administration infrastructure, alerting, individual access reviews, independent evidence storage and break-glass procedures. No operator may use the demo as fraud evidence about a real person.

## Offline provider contracts
Treat a fixture supplied for another issuer, an expired authorization and a late positive result as invalid. Separate the privileged fixture harness from the verifying client. Bind a one-use consent grant to a single adapter instance and its purpose. Reject untyped values and changed provenance. Never retry denial or a revoked operation. A test process is a trusted boundary and its in-memory references must never become public API tokens. No synthetic success may issue a real credential.

## Developer sandbox
Do not let an HTTP caller grant itself scopes, choose an organization or rotate credentials. A stolen, expired or revoked credential must fail without returning metadata. Pin the test host, retain only a digest, serialize quota accounting and preserve quota consumption across rotation. Keep the developer test API separate from the public and account applications.

## Organization integration
Reject tenant choice in developer data requests. Resolve the owner and organization from a credential digest and recheck status on every call. Business suspension must invalidate keys even after restoration. Separate production review from issuance. Never provide live credentials. Bind webhook signatures to the intended subscription, fresh timestamp, stable event reference and exact body. Authenticate before deduplication. Prevent URL injection by allowing only an injected local transport. Keep signing material out of generated clients and logs.

## SIM-change signals
An attacker may control the phone number. A risk signal can restrict access but never authenticate or recover the account. Bind alerts to internal enrolled device references, revoke existing sessions, invalidate pending sharing and reject stale clearances. Keep the demo source internal. No client-supplied phone number, slot, SIM identifier, SMS or carrier response is trusted.
