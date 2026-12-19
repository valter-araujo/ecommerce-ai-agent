// The store's QR Code for the presentation: reads the full address (with the customer code) on stdin and
// writes <out>.png (plain, scans anywhere) and <out>.svg (brand card: icon in the middle, short address
// below). Never prints the address. Usage: make store-link-stdout | node scripts/store-qr.mjs <out-path>
import { readFileSync, writeFileSync } from "node:fs";
import QRCode from "qrcode";

const INK = "#0B1220"; // dark modules on white: the contrast a phone camera reads from ~6 m on a projector
const TEAL = "#0D9488";
const PNG_WIDTH = 1200;

const out = process.argv[2];
if (!out) throw new Error("usage: store-qr.mjs <out-path-without-extension>");
const address = readFileSync(0, "utf8").trim();
if (!address.startsWith("https://") || !address.includes("code=")) throw new Error("expected the store address with its code on stdin");

// High error correction keeps the code readable with the brand icon covering its center (SVG only).
const options = { errorCorrectionLevel: "H", margin: 4, color: { dark: INK, light: "#FFFFFF" } };
await QRCode.toFile(`${out}.png`, address, { ...options, width: PNG_WIDTH });

const { modules } = QRCode.create(address, { errorCorrectionLevel: "H" });
const size = modules.size;
const quiet = 4;
const cells = [];
for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (modules.get(x, y)) cells.push(`M${x + quiet} ${y + quiet}h1v1h-1z`);
const box = size + quiet * 2;
const icon = readFileSync(new URL("../../brand/myonlineretail-icon.svg", import.meta.url), "utf8")
  .replace(/<\?xml[^>]*>/, "")
  .replace(/<title>.*?<\/title>/s, "");
const badge = box * 0.22; // under the 30 % that level H can lose
const at = (box - badge) / 2;
const shortAddress = new URL(address).host + "/loja";
const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${box} ${box + 7}" role="img" aria-label="QR Code: ${shortAddress}">
  <rect width="${box}" height="${box + 7}" rx="2" fill="#FFFFFF"/>
  <path fill="${INK}" d="${cells.join("")}"/>
  <rect x="${at - 0.6}" y="${at - 0.6}" width="${badge + 1.2}" height="${badge + 1.2}" rx="1.6" fill="#FFFFFF"/>
  <svg x="${at}" y="${at}" width="${badge}" height="${badge}">${icon.replace("<svg ", '<svg width="100%" height="100%" ')}</svg>
  <text x="${box / 2}" y="${box + 3.2}" text-anchor="middle" font-family="Inter, Helvetica, Arial, sans-serif" font-size="2.4" font-weight="600" fill="${TEAL}">${shortAddress}</text>
</svg>
`;
writeFileSync(`${out}.svg`, svg);
console.log(`written ${out}.png and ${out}.svg (address not shown)`);
