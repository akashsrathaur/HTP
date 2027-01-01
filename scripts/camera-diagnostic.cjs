// Non-credential test chart. Repetition accommodates the emulator's landscape crop.
const fs = require("node:fs");
const qr = require("../apps/mobile/node_modules/qrcode-generator")(0, "M");
qr.addData("Camera diagnostic only");
qr.make();
const rows = [];
for (let y = 0; y < qr.getModuleCount(); y++) {
  for (let x = 0; x < qr.getModuleCount(); x++) {
    if (qr.isDark(y, x)) rows.push(`<rect x="${x * 8}" y="${y * 8}" width="8" height="8"/>`);
  }
}
const marks = [140, 440, 740].map((y) => `<g transform="translate(860 ${y})">${rows.join("")}</g>`);
fs.mkdirSync("build/android", { recursive: true });
fs.writeFileSync(
  "build/android/diagnostic.svg",
  `<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080"><rect width="100%" height="100%" fill="white"/>${marks.join("")}</svg>`,
);
const sharp = require(
  require.resolve("sharp", { paths: [require.resolve("../apps/web/node_modules/next")] }),
);
sharp("build/android/diagnostic.svg").png().toFile("build/android/diagnostic.png");
