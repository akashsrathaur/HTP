-- Execute only with a dedicated, noninheriting application login on an isolated schema.
GRANT USAGE ON SCHEMA public TO htp_identity;
GRANT SELECT ON public.alembic_version, public.users, public.devices, public.authenticators,
    public.passkeys, public.sessions, public.session_handles, public.identity_credentials,
    public.verification_requests, public.qr_transactions, public.consent_records,
    public.verification_receipts TO htp_identity;
GRANT INSERT ON public.sessions, public.session_handles, public.audit_events TO htp_identity;
GRANT SELECT (id) ON public.audit_events TO htp_identity;
GRANT UPDATE (counter) ON public.passkeys TO htp_identity;
GRANT UPDATE (state) ON public.qr_transactions TO htp_identity;
GRANT UPDATE (revoked_at) ON public.sessions TO htp_identity;
-- PostgreSQL row locks require UPDATE privilege on at least one column.
GRANT UPDATE (created_at) ON public.users, public.devices, public.authenticators TO htp_identity;
-- Synthetic QR issuance and staff requests. Only the passkey decision endpoint records approval. No claim release.
GRANT SELECT ON public.provider_integrations, public.issuer_fixtures, public.organizations,
    public.organization_members, public.roles, public.permissions, public.role_permissions TO htp_identity;
GRANT UPDATE (created_at) ON public.identity_credentials, public.issuer_fixtures, public.organizations,
    public.organization_members, public.roles, public.permissions, public.role_permissions TO htp_identity;
GRANT INSERT ON public.qr_transactions, public.verification_requests TO htp_identity;
GRANT UPDATE (request_id, binding) ON public.qr_transactions TO htp_identity;
GRANT UPDATE (created_at) ON public.verification_requests TO htp_identity;
GRANT INSERT ON public.consent_records TO htp_identity;
