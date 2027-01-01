"""Provider boundary. Network delivery is disabled by default."""

import os
import re
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from backend.app.passkeys import Denied


@dataclass(frozen=True, repr=False)
class Destination:
    platform: str
    token: str

    def __post_init__(self):
        pattern = {"ios": r"[A-Fa-f0-9]{64}", "android": r"[A-Za-z0-9:_-]{32,4096}"}.get(self.platform)
        if not pattern or not re.fullmatch(pattern, self.token):
            raise Denied


Transport = Callable[[Destination, dict], None]


def alert(send: Transport, destination: Destination) -> bool:
    notice = {"title": "HTP", "body": "Open the app to review an update."}
    payload = (
        {"aps": {"alert": notice}}
        if destination.platform == "ios"
        else {
            "message": {
                "token": destination.token,
                "notification": notice,
                "android": {"ttl": "0s", "notification": {"channel_id": "updates"}},
            }
        }
    )
    try:
        send(destination, payload)
        return True
    except (OSError, RuntimeError):
        return False


@dataclass(frozen=True, repr=False)
class Providers:
    """Short-lived credentials are supplied by the operator, never by mobile callers."""

    project: str = ""
    fcm_access: str = ""
    apns_bearer: str = ""
    http: httpx.BaseTransport | None = None

    def supports(self, platform: str) -> bool:
        if platform == "ios":
            return bool(self.apns_bearer)
        return platform == "android" and bool(
            self.fcm_access and re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", self.project)
        )

    def __call__(self, endpoint: Destination, payload: dict) -> None:
        if not self.supports(endpoint.platform):
            raise RuntimeError("Push provider unavailable")
        if endpoint.platform == "ios":
            url = "https://api.sandbox.push.apple.com/3/device/" + endpoint.token
            headers = {
                "authorization": "bearer " + self.apns_bearer,
                "apns-topic": "dev.htp.wallet",
                "apns-push-type": "alert",
                "apns-expiration": "0",
            }
        else:
            url = "https://fcm.googleapis.com/v1/projects/" + self.project + "/messages:send"
            headers = {"authorization": "Bearer " + self.fcm_access}
        try:
            # Use the transport directly to avoid HTTP client URL logging of APNs addresses.
            request = httpx.Request(
                "POST", url, headers=headers, json=payload, extensions={"timeout": httpx.Timeout(3).as_dict()}
            )
            with self.http or httpx.HTTPTransport(http2=True, trust_env=False, retries=0) as client:
                response = client.handle_request(request)
                try:
                    if not response.is_success:
                        raise RuntimeError("Push provider rejected message")
                finally:
                    response.close()
        except (httpx.HTTPError, ValueError):
            raise RuntimeError("Push transport unavailable") from None


def configured() -> Providers | None:
    if os.getenv("HTP_SANDBOX_PUSH") != "enabled":
        return None
    return Providers(
        os.getenv("HTP_FCM_PROJECT", ""), os.getenv("HTP_FCM_ACCESS", ""), os.getenv("HTP_APNS_BEARER", "")
    )
