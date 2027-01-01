const ts = require(process.env.HTP_TYPESCRIPT || "typescript");
const config = ts.readConfigFile("tsconfig.json", ts.sys.readFile);
if (config.error) throw new Error(config.error.messageText);
const parsed = ts.parseJsonConfigFileContent(config.config, ts.sys, process.cwd());
const program = ts.createProgram(parsed.fileNames, parsed.options);
const errors = [...parsed.errors, ...ts.getPreEmitDiagnostics(program)];
if (errors.length) {
  console.error(
    ts.formatDiagnostics(errors, {
      getCurrentDirectory: process.cwd,
      getCanonicalFileName: (file) => file,
      getNewLine: () => "\n",
    }),
  );
  process.exitCode = 1;
} else console.log("TypeScript", ts.version, "passed");
