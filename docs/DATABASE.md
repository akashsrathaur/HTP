# PostgreSQL preview

All application data is synthetic. Activate .venv and run `bash scripts/services.sh bash scripts/database.sh` to create a private cluster, check a new database, migrate, compare metadata, roll back, verify removal, reapply, exercise constraints and drain the demo worker. The drill refuses an existing application schema. A downgrade of htp0001 drops all 21 application tables. Only use it on disposable data. No production migration or restore is authorized.

Use `bash scripts/services.sh bash` for a shell that owns PostgreSQL and Redis until exit. Run `alembic upgrade head` in the shell before starting the API. No automatic schema creation. Both services use owner-only Unix sockets and no TCP. PostgreSQL authenticates the local OS user with peer auth. HTP_SERVICE_DIR must be the private harness directory. Database connections set statement and lock timeouts and hide SQL parameters. Use a session per transaction and explicit commit or rollback via sessions(db).begin(). The preview uses short synchronous database operations in worker threads. No persistent service or production database role is configured.

## Ownership and retention at revision htp0001

The SQLAlchemy Core metadata in backend/app/schema.py defines UUID keys, creation timestamps, relationships and indexes. The Alembic revision is an independent snapshot. Every row is removed when the harness exits. Timestamps constrain eligibility and do not themselves execute deletion.

- Users own a unique locale profile and multiple devices. Sessions and authenticators bind a device to its actual user and require a future expiry at insertion. These are lifecycle records, without authentication secrets.
- Organizations own roles and members. Role permissions reference a shared permission catalogue. A member cannot use another tenant's role. Active user, approved organization and active member are checked before internal request reads and retry submission. The application must also enforce product permissions before exposing those operations.
- Provider integrations are synthetic only. Credentials have an issuer, owner, status and expiry. There is no document image, government number or claim value column.
- Requests bind an organization member, user, credential, purpose, claim code and expiry. Composite foreign keys enforce ownership. Consent is unique per request. A disclosure grant requires the matching approved consent and cannot be duplicated. Receipt audience is unique per request. No code here issues QR references, obtains real consent or discloses data.
- Audit and risk codes are organization-scoped. Notification templates are user-scoped. Expiry is mandatory. Sample audit records carry a seven-day deadline capped by cluster lifetime.
- Command keys are unique by tenant, member, operation and retry UUID. Only a synthetic random sample ID feeds the request digest. After 24 hours, refuse reuse. The outbox allows one job per command. Its partial index covers pending jobs. A worker transaction uses SKIP LOCKED, applies a local effect and records completion together. Rollback makes the job available again. Run `python -m backend.app.worker` for up to 100 jobs. No external delivery, daemon or durable cleanup scheduler is configured.

Before any persistent deployment, specify retention and actual purge jobs per data class, test backup restoration, enforce least-privilege roles, and obtain privacy review. There is no database row-level security claim.

## Phase 3 preview additions

Revision htp0002 adds registration contacts and contact challenges. Destinations are independent random UUID aliases, never real addresses or numbers. One unconsumed code per contact is enforced by a partial unique index. The verifier is an HMAC with a process-local key. No plaintext codes in the database. A restart invalidates codes. The in-memory delivery adapter is only for tests and does not persist.

Revision htp0003 adds WebAuthn ceremonies, public-key credentials and session-handle digests. Readiness now expects htp0011. The six added tables share the disposable cluster lifetime. A one-minute challenge is consumed once, even on a failed proof. Session handles expire in 15 minutes. A credential record has a one-year synthetic lifetime. No human biometric data or private passkey is retained. Before persistent deployment define purging, recovery, revocation and device replacement policy.

Revision htp0004 stores a hashed one-time recovery key and a distinct verifier public key per account. Replacement consumes the record and retires previous devices, trust, authenticators and sessions in the same transaction. Downgrading discards recovery enrollment.

Revision htp0005 adds issuer_fixtures keyed by credential and linked to its owner. Each enrollment seeds one fictional positive issuer response. Tests also exercise negative responses. The database role is shared in this disposable preview. Downgrading removes those responses. Recreate the disposable cluster to reseed examples.

Revision htp0006 adds qr_transactions. Only the digest of the opaque reference is stored. A transaction can bind to one verification request. A snapshot digest protects the request scope against accidental edits. Consent, grant and per-audience receipt constraints are reused. The caller must roll back the entire unit of work on any exception. Downgrade destroys transaction bindings. Use only a disposable cluster.

Revision htp0007 adds synthetic organization and evidence keys, the request profile and evidence digest, plus a one-value release table. Existing rows without provenance are not upgraded to trusted evidence. Recreate the disposable cluster to reseed fixtures. Downgrade removes these fields and any retained results.

Read checks use database time. The account preview sweeps expired release values, QR records, decisions, grants, requests, receipts and expired audit events in batches of 200 every 30 seconds. Locked rows may be retried later. Shutting down the disposable service harness removes the entire cluster.

Revision htp0008 adds reviewer assignments, business applications, expiring staff addresses and targeted invitations. Application creation serializes by fictional profile to prevent overlapping applications for one business. A declined application closes that organization. Suspension invalidates outstanding requests and open invitations. Use the disposable migration harness to exercise downgrade and reapplication.

Revision htp0009 adds a constrained operator duty, category-only admin_cases, one pending admin_proposals row per target and admin_journal. Decisions lock proposals, revalidate the initiator and approver, apply the transition and consume the unexpired request in the same transaction. The API has no journal edit operation. The disposable database owner is still trusted.

Revision htp0010 binds a developer account to one organization and owner. A unique optional digest, expiry, bounded usage counter and constrained review state live in the disposable cluster. The API rechecks ownership and organization status and locks the developer row for each charge. Closing the owner account removes that registration.

Revision htp0011 adds a unique nullable risk_ticket UUID to devices. The synthetic source validates the device against its active account, locks the account and device, revokes sessions and open QR presentations and writes a new hold reference in one transaction. The hold survives a server restart within that database. A newer report supersedes the reference. A held credential cannot be used for authentication or step-up. Revocation, verified replacement and approved clearance retire the hold. Rolling the schema back removes the hold column. Use the disposable rollback harness only.

The initial recovery drill uses two databases within a newly created private PostgreSQL cluster. The service directory is owner-only and its contents are disposable. A recovered session for a held device must still fail. A corrupt dump must create no tables. The test covers PostgreSQL logical reconstruction only. It does not recover Redis, provider state, signing material or an entire host.
