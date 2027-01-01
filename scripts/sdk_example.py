"""Execute all three clients outside the source tree using a private local bridge."""

import asyncio
import json
import shutil
import sys
import tempfile
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from backend.app.developer_sandbox import SCOPES, Directory, application
from backend.app.webhooks import Channel, SigningKey, receiver


async def example():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for sdk in ("htp.mts", "htp.mjs", "htp.py"):
            shutil.copy(Path("packages/api-client") / sdk, root)
        shutil.copy("scripts/sdk_example.mjs", root)
        directory = Directory()
        signing = SigningKey()
        channel = Channel(signing, receiver(signing, root / "inbox.db"))
        for name in ("htp.mts", "htp.mjs", "htp.py"):
            key = directory.register(SCOPES)
            app = application(directory, hooks={directory._digest(key): channel})
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="https://sandbox.invalid"
            ) as client:
                if name == "htp.py":
                    cmd = [sys.executable, "-S", "-c", PYTHON]
                else:
                    cmd = ["node", "sdk_example.mjs", "./" + name]
                child = await asyncio.create_subprocess_exec(
                    *cmd, cwd=root, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE
                )
                try:
                    if not child.stdin or not child.stdout:
                        raise RuntimeError("Missing pipes")
                    child.stdin.write((key + "\n").encode())
                    for route in ("status", "usage", "organization"):
                        line = await asyncio.wait_for(child.stdout.readline(), timeout=10)
                        if line.decode().strip() != "/v1/" + route:
                            raise RuntimeError("Unexpected SDK route")
                        response = await client.get(
                            "/v1/" + route, headers={"Authorization": "Bearer " + key}
                        )
                        child.stdin.write(
                            (json.dumps([response.status_code, response.json()]) + "\n").encode()
                        )
                    child.stdin.close()
                    if await asyncio.wait_for(child.wait(), timeout=10):
                        raise RuntimeError("SDK example failed")
                finally:
                    if child.returncode is None:
                        child.kill()
                        await child.wait()
                directory.revoke(key)
        if channel.delivered != 3 or channel.failed:
            raise RuntimeError("Delivery failed")
        print("Clean Python, TypeScript and JavaScript sandbox examples passed")


PYTHON = """
import asyncio,json
from htp import Client
key=input()
async def send(path,headers):
    if headers.get('Authorization')!='Bearer '+key:
        raise ValueError('Missing authorization')
    print(path,flush=True)
    return json.loads(input())
async def example():
    client=Client(key,send)
    assert (await client.status())['environment']=='sandbox'
    assert (await client.usage())['used']==2
    try:
        await client.organization()
    except PermissionError as exc:
        assert exc.args==(403,)
    else:
        raise AssertionError('Invalid scope allowed')
asyncio.run(example())
"""
if __name__ == "__main__":
    asyncio.run(example())
