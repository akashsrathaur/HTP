"""Generated sandbox v1 SDK. Supply a trusted asynchronous transport."""


class Client:
    def __init__(self, key, transport):
        if not isinstance(key, str) or not key.startswith("htp_test_"):
            raise ValueError("Sandbox credential required")
        self._key = key
        self._transport = transport

    async def _read(self, path):
        code, body = await self._transport(path, {"Authorization": "Bearer " + self._key})
        if code != 200:
            raise PermissionError(code)
        if not isinstance(body, dict) or body.get("environment") != "sandbox" or body.get("version") != "v1":
            raise ValueError("Invalid sandbox response")
        return body

    async def organization(self):
        return await self._read("/v1/organization")

    async def status(self):
        return await self._read("/v1/status")

    async def usage(self):
        return await self._read("/v1/usage")
