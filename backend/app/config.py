"""Preview is the only implemented environment. Never load legacy dotenv files."""

import os


def validate_environment() -> None:
    if os.environ.get("HTP_ENV", "preview") != "preview":
        raise RuntimeError("Only HTP_ENV=preview is supported")
