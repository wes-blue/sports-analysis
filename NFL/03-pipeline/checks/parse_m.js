"use strict";
// node parse_m.js PARSER_FOLDER FILE...   Reads each Power Query file with Microsoft's own parser; prints one JSON object.
const fs = require("node:fs");
const { DefaultSettings, TaskUtils } = require(process.argv[2]);
(async () => {
  const errors = [];
  const files = process.argv.slice(3);
  for (const path of files) {
    const result = await TaskUtils.tryLexParse(DefaultSettings, fs.readFileSync(path, "utf8"));
    if (result.resultKind === "Ok") continue;
    const message = (result.error && result.error.message) || "cannot be read";
    const line = /line (\d+)/i.exec(message);
    errors.push({ path, line: line ? Number(line[1]) : 1, message });
  }
  console.log(JSON.stringify({ files: files.length, errors }));
})();
