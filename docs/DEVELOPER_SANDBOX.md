# Developer sandbox v1

Use the locked Python environment from the project README. From the repository root run the following.

```sh
python -m scripts.developer_example
```

The example constructs a disposable directory and a separate FastAPI application in memory. HTTPX uses ASGI transport with the reserved host sandbox.invalid. No network listener, DNS, real organization or provider is involved. The script prints the sandbox version and usage of 2 out of 20. The operator revokes the credential on exit, including after a failure.

| Route | Required scope | Result |
|---|---|---|
| GET /v1/status | status:read | Sandbox marker and version |
| GET /v1/usage | usage:read | Same marker, used count including this call and request limit |
| GET /v1/organization | organization:read | Approved synthetic organization profile for this key |

Send one Authorization header using Bearer authentication. Do not log the value. The operator registers an immutable scope set and a per-registration limit of 1 through 100 successful requests. A credential expires after 15 minutes. Rotation invalidates its predecessor and carries the original usage and deadline forward. Revocation immediately denies further requests. Process exit discards standalone example registrations. Errors use a correlation ID and coarse error category. Invalid authorization receives 403. Exhausted credentials receive 429. Requests with query parameters are rejected.


## Developer onboarding

Start the disposable account preview described in the README. Register a synthetic account with a passkey and apply through Organization portal. A designated reviewer checks the registry. Two independent reviewers authorize the organization. The active owner can then expand Developer access and choose Register developer. Each operation requires a fresh passkey.

Create sandbox key shows a masked value once. Copy and hide puts it on the local clipboard. Keep test credentials private and clear the clipboard after use. A lost response requires rotation. Usage is visible on refresh. The account stores only a digest. The organization key has the three read scopes above, a 100-call limit and a 15-minute window. Rotation or revocation followed by reissue preserves the current window. Create a new key after expiry. Suspension invalidates the key permanently. Restoration requires fresh issuance.

Inside the same disposable service harness use application(OrganizationDirectory(sessions(engine()))) with OrganizationDirectory from backend.app.developers, application from backend.app.developer_sandbox and sessions and engine from backend.app.database. Use this ASGI application with the same transport as scripts/developer_example.py. The fixed test directory used by the standalone example deliberately lacks organization access. No production or remote listener is provided.

Request production review opens a separate decision for an approved organization. A reviewer recommends approval or rejection. A second reviewer must countersign within ten minutes. Rejecting the proposal cancels the recommendation. Only an accepted recommendation changes the review status. Suspension supersedes an outstanding recommendation. A positive decision records administrative approval only. No live key, new privileges, network access or production transfer follows.

## Generated clients and local example

Use Python 3.12, Node 24, the locked virtual environment and the frozen pnpm dependencies. Run from the repository root.

```sh
python -m scripts.generate_sdks --check
python -m scripts.sdk_example
```

The second command copies only the generated clients and the JavaScript runner to a fresh directory. Python runs without site packages there. Node runs both the JavaScript and TypeScript clients. A private pipe bridges the example clients to the real in-process API. The bridge checks the authorization header in the child and adds the same authorization in the parent. It never prints the credential to a terminal. The example checks successful status, usage and denied organization access, and delivers a test event for each client.

The JavaScript and TypeScript modules in packages/api-client export sandbox(key, send). Python htp.py exports Client(key, send). Both expect a trusted asynchronous send(path, headers) returning a pair of HTTP status and decoded JSON. Use only a fixed local sandbox transport. The available asynchronous methods are status(), usage() and organization(). Authentication failure or an unexpected environment must abort the caller's operation. See scripts/sdk_example.mjs and scripts/sdk_example.py for runnable consumers.

[OpenAPI snapshot](developer-sandbox.openapi.json) describes the HTTP surface. Run python -m scripts.generate_sdks after API changes. Review the emitted schema and all three clients. The check mode fails on drift.

## Signed webhook contract

An operator creates a random SigningKey and a receiver using a private SQLite path. Pass a map from the credential digest to Channel(key, destination) as the hooks argument of application. Bind a fresh subscription after API key rotation. The example uses an isolated receiver for the test run. No subscriber-supplied URL is accepted.

A successful subscribed status read emits status.checked, including only the sandbox marker and v1. POST /v1/events requires JSON, htp-event (canonical UUID), htp-time (Unix seconds) and htp-signature (lowercase hexadecimal HMAC-SHA256). The authenticated message is the ASCII prefix v1.{audience}.{event}.{timestamp}. followed directly by the exact UTF-8 body. Use independent 32-byte random signing keys. Rotate sender and receiver together with the same audience to retain duplicate protection.

The receiver accepts a maximum clock difference of 300 seconds and validates the signature and fixed payload before inserting an inbox record. It acknowledges original and duplicate events with 204. A single SQLite transaction and unique audience and event pair provide idempotency across concurrent attempts and restarts. Duplicate records are retained for 24 hours and pruned during delivery. Each delivery uses one event ID for at most three attempts with one-second timeouts and 10 ms then 20 ms backoff on transport errors, 429 or server errors. The caller can inspect delivered and failed counters. A delivery failure does not roll back the original read. The sender is process-local with no persistent retry queue.

## Version lifecycle

Additive changes stay under /v1. Breaking changes require a new major path, updated SDKs and parallel contract tests. Before retiring a supported major version publish a migration guide, announce the replacement and sunset date at least 90 days ahead and verify usage has migrated. Document emergency security exceptions and remediation. No v1 retirement is scheduled.
