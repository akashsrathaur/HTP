"""Local ASGI example. Never send the ephemeral capability over a network."""

import asyncio

from httpx import ASGITransport, AsyncClient

from backend.app.developer_sandbox import Directory, application


async def main() -> None:
    directory = Directory()
    token = directory.register(frozenset({"status:read", "usage:read"}))
    async with AsyncClient(
        transport=ASGITransport(app=application(directory)), base_url="https://sandbox.invalid"
    ) as client:
        try:
            for route in ("status", "usage"):
                result = await client.get("/v1/" + route, headers={"Authorization": "Bearer " + token})
                result.raise_for_status()
                print(result.json())
        finally:
            directory.revoke(token)


if __name__ == "__main__":
    asyncio.run(main())
