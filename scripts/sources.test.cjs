const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const ts = require(process.env.HTP_TYPESCRIPT || "typescript");
const read = (path) => fs.readFileSync(path, "utf8");

for (const surface of ["web", "admin", "verifier", "mobile"]) {
  test(`${surface} manifest and TSX syntax`, () => {
    const base = `apps/${surface}/`;
    const manifest = JSON.parse(read(`${base}package.json`));
    assert.equal(manifest.private, true);
    assert.equal(manifest.name, `@htp/${surface}`);
    JSON.parse(read(`${base}tsconfig.json`));
    const mobile = surface === "mobile";
    if (mobile) JSON.parse(read(`${base}app.json`));
    assert.ok(manifest.dependencies[mobile ? "expo" : "next"]);
    for (const file of mobile ? ["App.tsx"] : ["app/layout.tsx", "app/page.tsx"]) {
      const result = ts.transpileModule(read(base + file), {
        fileName: file,
        reportDiagnostics: true,
        compilerOptions: { jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 },
      });
      assert.deepEqual(result.diagnostics, []);
    }
  });
}
