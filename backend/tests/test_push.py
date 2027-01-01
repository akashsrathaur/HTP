from unittest import TestCase

import httpx

from backend.app.push import Destination, Providers, alert


class PushTests(TestCase):
    def test_generic_only(self):
        for platform in ("ios", "android"):
            endpoint = Destination(platform, "a" * 64)
            sent: list[dict] = []

            def capture(_: Destination, payload: dict, out: list[dict] = sent) -> None:
                out.append(payload)

            self.assertTrue(alert(capture, endpoint))
            notice = {"title": "HTP", "body": "Open the app to review an update."}
            if platform == "ios":
                self.assertEqual(sent, [{"aps": {"alert": notice}}])
            else:
                self.assertEqual(
                    sent,
                    [
                        {
                            "message": {
                                "token": endpoint.token,
                                "android": {"ttl": "0s", "notification": {"channel_id": "updates"}},
                                "notification": notice,
                            }
                        }
                    ],
                )
            self.assertNotIn(endpoint.token, repr(endpoint))

    def test_invalid_or_unavailable(self):
        for platform, token in (
            ("web", "a" * 64),
            ("ios", "x" * 64),
            ("android", ""),
            ("android", "a" * 4097),
        ):
            self.assertRaises(PermissionError, Destination, platform, token)

        def unavailable(*args):
            raise TimeoutError

        self.assertFalse(alert(unavailable, Destination("ios", "1" * 64)))

    def test_transport(self):
        paths = []

        def send(request: httpx.Request) -> httpx.Response:
            paths.append((request.url.host, request.url.path))
            self.assertEqual(request.method, "POST")
            self.assertIn("authorization", request.headers)
            return httpx.Response(200 if request.url.host == "fcm.googleapis.com" else 403)

        providers = Providers("sample-project", "sample", "sample", httpx.MockTransport(send))
        self.assertTrue(alert(providers, Destination("android", "a" * 64)))
        self.assertFalse(alert(providers, Destination("ios", "1" * 64)))
        self.assertEqual(
            paths,
            [
                ("fcm.googleapis.com", "/v1/projects/sample-project/messages:send"),
                ("api.sandbox.push.apple.com", "/3/device/" + "1" * 64),
            ],
        )
        self.assertFalse(Providers().supports("ios"))
        self.assertFalse(Providers("bad/path", "sample").supports("android"))
