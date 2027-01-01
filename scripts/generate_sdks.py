"""Emit the private sandbox clients from the actual OpenAPI operations."""

import json
import subprocess
import sys
from pathlib import Path

from backend.app.developer_sandbox import Directory, application


def generate(check: bool):
    spec = application(Directory()).openapi()
    schema = Path("docs/developer-sandbox.openapi.json")
    root = Path("packages/api-client")
    outputs = {schema: json.dumps(spec, indent=2, sort_keys=True) + "\n"}
    operations = {}
    for path, methods in sorted(spec["paths"].items()):
        operation = methods["get"]
        if operation["security"] != [{"HTTPBearer": []}]:
            raise ValueError("Unexpected auth")
        name = path.split("/")[-1]
        response = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].split("/")[
            -1
        ]
        operations[name] = (path, response)
    py = '''"""Generated sandbox v1 SDK. Supply a trusted asynchronous transport."""
class Client:
    def __init__(self,key,transport):
        if not isinstance(key,str) or not key.startswith("htp_test_"):
            raise ValueError("Sandbox credential required")
        self._key=key
        self._transport=transport

    async def _read(self,path):
        code,body=await self._transport(path,{"Authorization":"Bearer "+self._key})
        if code!=200:
            raise PermissionError(code)
        if not isinstance(body,dict) or body.get("environment")!="sandbox" or body.get("version")!="v1":
            raise ValueError("Invalid sandbox response")
        return body
'''
    for name, (path, _) in operations.items():
        py += f'\n    async def {name}(self):\n        return await self._read("{path}")\n'
    outputs[root / "htp.py"] = subprocess.run(
        ["ruff", "format", "--stdin-filename", "htp.py", "-"],
        input=py,
        text=True,
        capture_output=True,
        check=True,
    ).stdout
    for typed in (True, False):
        text = "// Generated sandbox v1 SDK. Supply a trusted asynchronous transport.\n"
        if typed:
            text += """type Transport=(path:string,headers:Record<string,string>)=>Promise<[number,Record<string,unknown>]>;
            type Status={environment:"sandbox";version:"v1"};
            type Usage=Status & {used:number;limit:number;profile?:string};
            type Organization=Status & {profile:string};
            """
        text += (
            "export function sandbox("
            + ("key:string,send:Transport" if typed else "key,send")
            + """){
        if(typeof key!=="string"||!key.startsWith("htp_test_"))throw new Error("Sandbox credential required");
        async function read("""
            + ("path:string" if typed else "path")
            + """){
        const [code,body]=await send(path,{Authorization:`Bearer ${key}`});
        if(code!==200)throw new Error(`Request rejected (${code})`);
        if(body?.environment!=="sandbox"||body.version!=="v1")throw new Error("Invalid sandbox response");
        return body;
        }
        return {
        """
        )
        for name, (path, response) in operations.items():
            suffix = f" as Promise<{response}>" if typed else ""
            text += f'{name}:()=>read("{path}"){suffix},\n'
        text += "};}\n"
        file = root / ("htp.mts" if typed else "htp.mjs")
        outputs[file] = subprocess.run(
            ["node_modules/.bin/biome", "format", f"--stdin-file-path={file}"],
            input=text,
            text=True,
            capture_output=True,
            check=True,
        ).stdout
    for file, output in outputs.items():
        if not output.strip() or (check and file.read_text() != output):
            raise RuntimeError(f"Regenerate {file}")
        if not check:
            file.write_text(output)


if __name__ == "__main__":
    generate("--check" in sys.argv)
