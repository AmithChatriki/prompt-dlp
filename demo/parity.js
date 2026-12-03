// Reads a JSON array of strings, prints the JS engine's findings for each, with
// offsets in code points so they compare directly with Python's.
const fs = require("fs");
const { scan } = require("./engine.js");

const toCodePoints = (text, i) => [...text.slice(0, i)].length;
const texts = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const out = texts.map((t) => scan(t).map((f) => [toCodePoints(t, f.start), toCodePoints(t, f.end), f.entity]));
process.stdout.write(JSON.stringify(out));
