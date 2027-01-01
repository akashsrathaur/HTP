# Deployment boundary

No cloud resources are provisioned in Phase 0. Use separate development, staging and production accounts, secrets, databases and provider credentials. Restrict database access to private networks. Require a tested restore, rollback path, monitoring and explicit release approval before deployment. Never expose the preview server externally.
