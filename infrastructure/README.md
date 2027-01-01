# Deployment boundary

No cloud resources are provisioned in Phase 0. Use separate development, staging and production accounts, secrets, databases and provider credentials. Restrict database access to private networks. Require a tested restore, rollback path, monitoring and explicit release approval before deployment. Never expose the preview server externally.

## Release rehearsal

From a clean repository root run the following with the locked Python environment. Use a reviewed ancestor for the rollback reference. HEAD^ below is only a local mechanics check.

```sh
python -m scripts.release_plan --environment local --rollback "$(git rev-parse HEAD^)"
```

The planner reads committed project versions and fingerprints both lockfiles for the current and earlier commits. Identify a candidate by its full commit even when the package version has not changed. It emits sorted JSON to stdout, never invokes a builder and always sets deploy to false. It does not establish commit trust, sign artifacts, validate a database downgrade or grant release approval. Do not pass this output to a deployment engine.

## Required evidence for later rollout

| Boundary | Current state | Evidence required before progression |
| --- | --- | --- |
| Local | Preview only, private disposable services | Clean versioned inputs, synthetic regression, image checks and recovery rehearsal |
| Development | Disabled | Dedicated account and private network, synthetic data, scoped build identity and audited artifact registry |
| Staging | Disabled | Distinct keys, isolated managed PostgreSQL and Redis, TLS and DNS ownership, firewall rules and a production-like rehearsal using synthetic data |
| Production | Disabled | Independent approval and assessment, verified provider eligibility, separate service identities, tested monitoring and on-call escalation, recovery and rollback evidence |

Keep preview credentials, demo signals and test identities out of every production artifact and data store. Review provider location, cost, data handling and access boundaries before selecting a region. Do not share database snapshots, access keys or signing identities across environments.

### Abort and recovery procedure for rehearsal

1. Record the candidate and earlier reviewed commit, migration head, feature settings and immutable artifact digests. Refuse promotion if evidence is missing or the prior artifact cannot read the candidate schema.
2. In an authorized isolated environment, check readiness, session denial, consent, duplicate redemption and audit behavior. Keep external delivery disabled. Inspect only aggregate errors, latency and redacted event identifiers.
3. On an isolation failure, duplicate consumption, secret exposure or unavailable dependency, halt rollout and isolate writes. Notify the incident lead. Preserve restricted evidence and retain the last known good release.
4. If schema-compatible, restore the previously reviewed application artifact and settings. Otherwise keep traffic stopped and rehearse migration repair on an isolated copy before any write. Never restore a stale snapshot directly into traffic.
5. Reconcile revocations, consumed transactions, deletion requests and holds. Repeat denial and readiness checks, verify monitoring, record timings and require independent review before reopening.

This procedure is a design for future rehearsals. Only the local release input check and Phase 14 disposable database exercises have run.

## Phase 15 local deployment rehearsal

Run only against reviewed, trusted Git history. The harness executes Python from both commits with the local user's permissions. No external target or artifact input is accepted. Use a clean checkout with the locked project environment and PostgreSQL and Redis utilities on PATH.

```sh
bash scripts/services.sh python -m scripts.rollout "$(git rev-parse HEAD^)"
```

This builds deterministic ZIPs from top-level backend/app Python modules twice per revision and checks equality. The process reports commit and SHA-256 for each package. Dependencies come from the current locked environment. Any change in lockfiles or migration sources halts the rehearsal pending an isolated compatibility exercise. Review schema and application semantics independently even when the comparison passes.

A temporary local database is migrated once. Each package starts in its own temporary directory with a loopback listener, minimal environment, no access log and no proxy trust. Each stage checks the fallback first, then sends ten pairs of health and readiness probes split between revisions. The candidate receives 0, 1, 5 and 10 pairs in successive stages. The harness terminates the candidate and requires fallback to the original process. If the baseline is down, stop immediately. This switch controls test requests only. No service stays online afterward.

The Foundation workflow runs the stack linter and limits the two-revision rehearsal to main pushes after the quality suite. Its token has read-only contents permission. No publishing, cloud identity or provisioning step exists.

## Private infrastructure reference

private.yaml is an offline AWS CloudFormation design for review in Mumbai. This provider and region are proposals. No account is selected. Keep dedicated accounts per stage. The stage mapping separates private networks and DNS names. Neither subnet assigns public IPs. No internet gateway, public zone, client membership or application target is created. The private HTTPS listener requires an approved certificate and an explicitly assigned client security group. The database owner secret stays managed by RDS. Create restricted runtime identities separately. Redis is transient and requires a preconfigured authenticated user group. No cache snapshot is a source of truth.

Before any provisioning, confirm region and service availability, address allocation, certificate ownership, private domain, account isolation, costs, alert topic subscriptions, Redis ACLs and retention approval. Review the change set and IAM capabilities. Approval is required before spending or deployment. This template would create chargeable, deletion-protected resources.

Do not attach the preview runtime. A separate hardened service must implement TLS on 8443, authenticated managed service connections, least-privilege runtime roles, private service endpoints, approved artifact provenance and an allowlisted event exporter. ReleaseFlags accepts disabled only. No cloud flag can enable this preview. Before rollout test flag enforcement, certificate renewal, WAF false positives, alarm delivery, failure isolation and recovery in an authorized private environment.

## Local signing and TLS verification

Run the full quality suite from a trusted clean checkout before signing. The API comes from committed Python modules. Browser packages contain the fresh Next server, static outputs, routing and build manifests for web, admin and verifier. Android contains the Expo Android export. These are test build outputs with runtime dependencies supplied separately. The script trusts the local build environment. A compromised builder can change ignored build directories before signing.

```sh
bash scripts/services.sh python -m scripts.private_stage --signed
python -m scripts.sign_release "$PACKAGE_DIRECTORY" --revision "$FULL_COMMIT" --fingerprint "$PINNED_SHA256"
```

The first command generates an in-memory Ed25519 test key, signs a canonical local-only manifest covering the five ZIP hashes and full revision, discards the private key and verifies the bytes against the original public key. Only checked API bytes start in the test environment. Keep the reported public key fingerprint and commit separately from the output directory. The second command requires those independent inputs. Replacing a bundled public key cannot authorize a changed build. Never trust a fingerprint taken from an untrusted package. This is a test signature with no organizational provenance, timestamp or external release authority.

For a separate arm64 native test APK on the configured Mac, run bash scripts/android-sign.sh after the Android prebuild described in docs/TESTING.md. A Gradle initialization script removes the generated debug signing configuration for the release variant. The harness signs the unsigned variant with an ephemeral two-day local certificate and verifies the APK with apksigner. No Android upload key, upgrade continuity or Play release is implied.

## Managed dependency interface

The staging-only factory backend.app.managed:factory exposes only health and readiness. Keep private ingress and TLS termination on the service. The probe process needs HTP_ENV set to private-staging, HTP_DB_HOST, HTP_DB_PORT, HTP_DB_NAME, HTP_CACHE_HOST, HTP_CACHE_PORT and HTP_MOUNTS. Mount ca.pem and owner-only files named postgres and redis from an authorized secret manager. Never set the preview socket variables or synthetic auth. The factory refuses production. It does not enable identity routes or accept user data.

Use dedicated htp_probe roles. PostgreSQL needs CONNECT, schema USAGE and SELECT on public.alembic_version only. Verify membership and effective permissions separately. Redis requires PING only. The HTTPS readiness endpoint checks authenticated PostgreSQL TLS, migration version, direct privileged role attributes and a TLS Redis ping. Failure returns a generic 503. Health remains independent. The local drill creates an isolated PostgreSQL cluster, a TLS Redis process and temporary certificate and credentials, tests denial and recovery, then removes them. Never pass a persistent cluster or real credentials to this harness.

Before any remote use require reviewed build provenance with a protected signer, trusted registry, environment-bound approval and key revocation policy. Require a separate hardened application integration, secret delivery, restricted workload identity, monitored private endpoints and provider recovery exercises. Keep rollout disabled.

A mandatory redacted Gitleaks scan expands the five ZIPs before any signature is issued. Next.js preview properties, prerender manifest and server-reference manifests carry generated keys and are excluded from portable packages. Browser packages therefore require fresh environment-specific runtime configuration and cannot independently start a Next server. Never distribute the original .next directory or bypass the scan.

## Optional private identity rehearsal

Use only a disposable staging environment with synthetic records. Leave HTP_IDENTITY_ORIGIN absent for the original two-route probe. Setting it to the exact HTTPS origin without a trailing slash enables the identity routes in private-staging. Production, preview socket variables and synthetic authentication switches remain rejected. No public DNS, ports or cloud resources are required by the drill.

For an isolated preconfigured service, create distinct restricted htp_identity PostgreSQL and Redis users through the authorized credential manager. Keep the probe credentials separate. Mount owner-only identity-db and identity-cache files alongside ca.pem and the probe credentials. The harness generates all of these under a temporary private directory. Never reuse them. The existing migration head is required. See identity-grants.sql for table and column grants. The login must have no role memberships, elevated attributes, schema ownership or additional inherited privileges. Three created_at column grants permit row locking. Review direct and PUBLIC privileges independently before any hosted use. Redis requires TLS with an ACL limited to htp:flow:* and htp:limit:* and PING, SET, GET, GETDEL, MULTI, EXEC and INCRBY. Use an isolated Redis instance with no untrusted writers.

Send same-origin HTTPS JSON POST requests to /api/v1/identity/ followed by the action below. Send an empty object unless another input is listed. No query strings, caller-selected users or cross-origin requests. Maximum body size is 16 KiB.

| Action | Result |
| --- | --- |
| begin | Return public WebAuthn request options and set a 90-second flow cookie |
| finish | Accept credential containing the browser assertion and set a 15-minute session cookie |
| wallet | Return only the session owner's synthetic credential status |
| history | List at most 20 of the owner's consent decisions |
| withdraw | Accept transaction containing the approval identifier and revoke an eligible approval once |
| logout | Revoke this session and clear its cookie |
| step-up | Return a fresh 90-second challenge for global sign-out |
| logout-all | Accept credential for that challenge and revoke all sessions of the authenticated owner |

A 403 means the request or proof was denied. A 413 means the body exceeded the limit. A 429 means the direct peer exceeded 90 requests in a 60-second window. Forwarded headers are not trusted. Design and test proxy-aware quotas before any shared load balancer. An unavailable dependency yields a 503. Stop promotion if readiness fails or identity_unavailable appears. Check credential rotation, role membership, the approved migration, CA trust and dependency availability without collecting cookies or proofs. Restore the last reviewed revision only with compatible schema and locks. Keep traffic isolated while investigating.

The loopback drill provisions test accounts outside the service. Playwright supplies a virtual authenticator on a local test origin. An HTTPS client transports the assertions and session cookies to the actual staged process. This exercises the service independently of the preview clients. It does not establish native device attestation, live issuer approval, a public browser deployment or end-user production readiness.

## Connected website and Android rehearsal

Run from the repository root with the locked environment and fresh web, admin, verifier and Android exports. The unsigned quality suite builds the website before launching private staging. The signed path checks the clean Git revision and independently verifies both the API and web ZIPs before serving the compiled portal.

For a local web session use the following command. It opens a disposable browser with a virtual authenticator, runs the checks and then waits for Enter. Sign in on the private page with the test passkey. The trusted browser session is scoped to the local test certificate. An ordinary browser does not trust that certificate. Never bypass a certificate warning or add this test certificate to a system trust store.

```sh
HTP_INTERACTIVE=1 bash scripts/services.sh python -m scripts.private_stage --signed
```

For both clients use a fresh dedicated HTP_API_35 emulator with no dev.htp.wallet installation or reverse on 8443. Run the emulator in a separate terminal. Do not use a personal device. The Android project must already be generated with the repository's Expo setup.

```sh
source scripts/android-env.sh
emulator -avd HTP_API_35 -port 5574 -no-snapshot -read-only -gpu software -no-audio -no-metrics
```

After Android finishes booting, run the following in the project terminal. Omit HTP_INTERACTIVE for unattended verification.

```sh
HTP_INTERACTIVE=1 bash scripts/private-android.sh --signed
```

The script creates a temporary keypair, builds and signs an isolated arm64 APK, installs it on emulator-5574 and reverses device port 8443 to the loopback service. The script checks the browser and Android journeys and then, for interactive runs only, opens a new test approval and waits. Choose Sign in with passkey, then Link Android. Open Private wallet on the phone and enter the single-use code. If needed, close the expired link screen and reopen it. Keep the code private. Refresh the wallet or the website to check changes from the other client. Press Enter to finish and close the read-only emulator. The certificate, credentials, accounts and services are disposable. APKs from previous runs will not work with a new test certificate.

The link-begin and link actions require the secure parent cookie and a fresh passkey proof. The code expires after 60 seconds. The pair action consumes it once. Mobile authorization is valid for up to five minutes and restricted to wallet, history, withdraw and disconnect. An authenticated mobile client cannot mint more links or sign out other devices. The Redis staging ACL additionally allows GET only within the existing restricted key patterns. Disconnect revokes mobile access. Backgrounding drops the in-memory token. The server checks parent revocation at every request. Offline refresh hides previously loaded details. There is no automatic push refresh or issuer onboarding in these screens.
