"use strict";
// Runs the workbook's Power Query texts without Excel, to test their logic: node evaluate.js FOLDER
// FOLDER/job.json holds the queries to run, the folders with the published files and the settings, the named cells and the time.
// This is a small, strict stand-in for the functions the queries use, written from Microsoft's M documentation. It is
// not Microsoft's engine: only Refresh All in Excel proves that the workbook loads. An unknown name, a wrong number of
// arguments, or anything the documentation leaves open is an error. A table is held as a list of values per column.
const fs = require("node:fs"), path = require("node:path");
const PQP = require("@microsoft/powerquery-parser");
const folder = process.argv[2], job = JSON.parse(fs.readFileSync(path.join(folder, "job.json"), "utf8"));
const SITE = "https://raw.githubusercontent.com", OWN = "wes-blue/sports-analysis/main/NBA/20-Projects/nba-pipeline/";
const err = m => { throw new Error(m); };
const isL = Array.isArray, isT = v => v?.k === "table", isR = v => v?.k === "record";
const kind = v => v === null ? "null" : isL(v) ? "list" : typeof v === "object" ? v.k : { string: "text", boolean: "logical" }[typeof v] ?? typeof v;
const need = (v, k, where) => kind(v) === k ? v : err(`${where}: expected ${k}, got ${kind(v)} ${JSON.stringify(v)?.slice(0, 80)}`);
const force = v => v?.thunk ? (v.done || (v.busy && err("cyclic reference"), v.busy = true, v.value = v.thunk(), v.done = true), v.value) : v;

// Values
const eq = (a, b) => kind(a) !== kind(b) ? false : a?.k === "date" ? a.s === b.s : isL(a) ? a.length === b.length && a.every((x, i) => eq(x, b[i])) : a === b;
const RANK = { null: 0, number: 1, date: 2, text: 3 };
const compare = (a, b) => {
  const [x, y] = [a, b].map(v => RANK[kind(v)] ?? err("cannot compare " + kind(v)));
  if (x !== y) return x - y;
  const [p, q] = x === 2 ? [a.s, b.s] : [a, b];
  return p < q ? -1 : p > q ? 1 : 0;
};
const number = t => /^\s*[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?\s*$/i.test(need(t, "text", "to number")) ? Number(t) : err(`We couldn't convert '${t}' to Number`);
const toEven = n => Math.abs(n % 1) === 0.5 ? 2 * Math.round(n / 2) : Math.round(n);
const CONVERT = {
  "Int64.Type": v => toEven(typeof v === "number" ? v : number(v)), number: v => typeof v === "number" ? v : number(v),
  text: v => need(v, "text", "to text"), date: v => /^\d{4}-\d\d-\d\d$/.test(v) ? { k: "date", s: v } : err(`not a date: ${JSON.stringify(v)}`),
};

// Records and tables. A row of a table is a record that points to its place in the table.
const record = fields => ({ k: "record", has: n => fields.has(n), names: () => [...fields.keys()], get: n => force(fields.get(n)) });
const row = (t, i) => ({ k: "record", has: n => t.data.has(n), names: () => t.cols, get: n => force(t.data.get(n)[i]) });
const table = (cols, lists, types = {}) => new Set(cols).size === cols.length ? { k: "table", cols, data: new Map(cols.map((c, i) => [c, lists[i]])), n: lists[0].length, types } : err("two columns with one name: " + cols);
const column = (t, n) => need(t, "table", "column").data.get(n) ?? err(`column '${n}' not found`);
const get = (v, n) => isT(v) ? column(v, n).map(force) : isR(v) ? v.has(n) ? v.get(n) : err(`field '${n}' not found`) : err(`cannot take field '${n}' of ${kind(v)}`);
const change = (t, names, f) => { names.forEach(n => column(t, n)); const s = new Set(names); return table(t.cols, t.cols.map(c => s.has(c) ? t.data.get(c).map(v => f(v, c)) : t.data.get(c)), t.types); };
const pick = (t, places) => table(t.cols, t.cols.map(c => { const l = t.data.get(c); return places.map(i => l[i]); }), t.types);
const places = t => Array.from({ length: need(t, "table", "rows").n }, (_, i) => i);
const add = (t, n, list, type) => t.data.has(n) ? err(`column '${n}' exists`) : table([...t.cols, n], [...t.cols.map(c => t.data.get(c)), list], { ...t.types, [n]: type });
const pairs = l => isL(l[0]) ? l : [l];
const yes = (v, where) => need(v, "logical", where + ", the condition");

function csv(text) {
  if (!text.includes('"')) return text.replace(/\r?\n$/, "").split(/\r?\n/).map(l => l.split(","));
  const out = [[]];
  for (const [, quoted, plain, end] of text.replace(/\r?\n$/, "").matchAll(/(?:"((?:[^"]|"")*)"|([^",\r\n]*))(,|\r?\n|$)/gy)) {
    out.at(-1).push(quoted === undefined ? plain : quoted.replaceAll('""', '"'));
    if (end === "") return out;
    if (end !== ",") out.push([]);
  }
  return err("a quote in the wrong place");
}

const read = [];
// Name: [number of arguments, or the numbers allowed, function]. Excel 2019 does not know the fifth argument of Table.AddIndexColumn, the type.
const FUNCTIONS = {
  "#duration": [4, () => ({ k: "duration" })],
  "Web.Contents": [2, (site, o) => {
    const file = get(o, "RelativePath");
    const [, part, name] = (site === SITE && file.startsWith(OWN) && /^(data|config)\/(.+)$/.exec(file.slice(OWN.length))) || err(`not the known site: ${site}/${file}`);
    need(get(o, "Timeout"), "duration", "Timeout");
    read.push(part === "data" ? name : `${part}/${name}`);
    return { k: "binary", text: fs.readFileSync(path.join(job[part], name), "utf8").replace(/^\uFEFF/, "") };
  }],
  "Csv.Document": [2, (b, o) => {
    get(o, "Encoding") === 65001 && get(o, "Delimiter") === "," && get(o, "QuoteStyle") === "csv" || err("Csv.Document: options");
    const rows = csv(need(b, "binary", "Csv.Document").text), wide = rows[0].length;
    rows.forEach(r => { r.length <= wide || err("Csv.Document: a row that is too long"); while (r.length < wide) r.push(null); });
    return table(rows[0].map((_, i) => `Column${i + 1}`), rows[0].map((_, i) => rows.map(r => r[i])));
  }],
  "Table.PromoteHeaders": [2, (t, o) => get(o, "PromoteAllScalars") === true ? table(t.cols.map(c => column(t, c)[0]), t.cols.map(c => column(t, c).slice(1))) : err("PromoteHeaders: options")],
  "Table.ColumnNames": [1, t => [...need(t, "table", "ColumnNames").cols]],
  "Table.SelectColumns": [[2, 3], (t, names, missing) => table(names, need(names, "list", "SelectColumns").map(n => missing === "use null" && !t.data.has(n) ? Array(t.n).fill(null) : column(t, n)), t.types)],
  "Table.ReplaceValue": [5, (t, old, value, replacer, names) => replacer === "replace value" ? change(t, names, v => eq(v, old) ? value : v) : err("ReplaceValue: replacer")],
  "Table.TransformColumnTypes": [3, (t, types, culture) => {
    culture === "en-US" || err("TransformColumnTypes: culture");
    const to = Object.fromEntries(pairs(types)), out = change(t, pairs(types).map(p => p[0]), (v, c) => v === null ? null : CONVERT[to[c]](v));
    return { ...out, types: { ...t.types, ...to } };
  }],
  "Table.SelectRows": [2, (t, f) => pick(t, places(t).filter(i => yes(f(row(t, i)), "SelectRows")))],
  "Table.AddColumn": [4, (t, n, f, type) => add(t, n, places(t).map(i => f(row(t, i))), type)],
  "Table.AddIndexColumn": [4, (t, n, start, step) => add(t, n, places(t).map(i => start + step * i))],
  "Table.ReverseRows": [1, t => pick(t, places(t).reverse())],
  "Table.Distinct": [1, t => { const seen = new Set(); return pick(t, places(t).filter(i => { const key = JSON.stringify(t.cols.map(c => t.data.get(c)[i])); return !seen.has(key) && seen.add(key); })); }],
  "Table.Sort": [2, (t, by) => {
    const keys = pairs(by).map(([n, order]) => [column(t, n), order]);
    return pick(t, places(t).sort((a, b) => { for (const [l, order] of keys) { const c = compare(l[a], l[b]); if (c) return order * c; } return 0; }));
  }],
  "Table.Buffer": [1, t => need(t, "table", "Table.Buffer")],
  "Table.ToRecords": [1, t => places(t).map(i => row(t, i))],
  "Table.ToRows": [1, t => places(t).map(i => t.cols.map(c => force(t.data.get(c)[i])))],
  "Table.FromRows": [2, (rows, names) => {
    need(rows, "list", "Table.FromRows").every(r => need(r, "list", "Table.FromRows").length === names.length) || err("Table.FromRows: a row that does not fit the columns");
    return table(names, names.map((_, i) => rows.map(r => r[i])));
  }],
  "Table.Combine": [1, ts => {
    const cols = [...new Set(ts.flatMap(t => need(t, "table", "Combine").cols))];
    return table(cols, cols.map(c => [].concat(...ts.map(t => t.data.get(c) ?? Array(t.n).fill(null)))));
  }],
  "List.Transform": [2, (l, f) => need(l, "list", "List.Transform").map(v => f(v))],
  "List.Select": [2, (l, f) => need(l, "list", "List.Select").filter(v => yes(f(v), "List.Select"))],
  "List.Contains": [2, (l, v) => need(l, "list", "List.Contains").some(x => eq(x, v))],
  "List.Intersect": [1, ls => ls.reduce((a, b) => a.filter(x => b.includes(x)))],
  "List.Difference": [2, (a, b) => a.filter(x => !b.includes(x))],
  "List.LastN": [2, (l, n) => { need(n, "number", "List.LastN"); return need(l, "list", "List.LastN").slice(Math.max(0, l.length - n)); }],
  "List.Count": [1, l => need(l, "list", "List.Count").length],
  "List.Buffer": [1, l => need(l, "list", "List.Buffer")],
  "List.Positions": [1, l => need(l, "list", "List.Positions").map((_, i) => i)],
  "List.PositionOf": [2, (l, v) => need(l, "list", "List.PositionOf").findIndex(x => eq(x, v))],
  "List.Skip": [2, (l, n) => need(l, "list", "List.Skip").slice(need(n, "number", "List.Skip"))],
  "List.Zip": [1, ls => Array.from({ length: Math.max(...need(ls, "list", "List.Zip").map(l => l.length)) }, (_, i) => ls.map(l => l[i] ?? null))],
  // Leaves out blanks. Without any number the sum is blank.
  "List.Sum": [1, l => { const n = need(l, "list", "List.Sum").filter(v => v !== null); return n.length ? n.reduce((a, v) => a + need(v, "number", "List.Sum"), 0) : null; }],
  "List.Accumulate": [3, (l, seed, f) => need(l, "list", "List.Accumulate").reduce((a, v) => f(a, v), seed)],
  "Record.FromList": [2, (l, names) => {
    l.length === names.length && new Set(names).size === names.length || err("Record.FromList: the names are not unique, or not as many as the values");
    return record(new Map(names.map((n, i) => [need(n, "text", "Record.FromList"), l[i]])));
  }],
  "Record.FieldOrDefault": [2, (r, n) => need(r, "record", "FieldOrDefault").has(need(n, "text", "FieldOrDefault")) ? r.get(n) : null],
  "Number.FromText": [2, (t, culture) => culture === "en-US" ? t === null ? null : number(t) : err("Number.FromText: culture")],
  "Number.From": [1, v => v === null || typeof v === "number" ? v : typeof v === "boolean" ? Number(v) : number(v)],
  // Of two numbers as near, the even one. 15 digits, so that 2.675 is as near to 2.67 as to 2.68
  "Number.Round": [2, (v, digits) => v === null ? null : toEven(Number((need(v, "number", "Number.Round") * 10 ** need(digits, "number", "Number.Round")).toPrecision(15))) / 10 ** digits],
  "Text.Trim": [1, t => t === null ? null : need(t, "text", "Text.Trim").trim()],
  "Text.Lower": [1, t => t === null ? null : need(t, "text", "Text.Lower").toLowerCase()],
  "Text.StartsWith": [2, (t, start) => t === null ? null : need(t, "text", "StartsWith").startsWith(need(start, "text", "StartsWith"))],
  "DateTimeZone.UtcNow": [0, () => ({ k: "datetimezone", ms: Date.parse(job.now), hours: 0 })],
  "DateTimeZone.SwitchZone": [2, (z, hours) => ({ k: "datetimezone", ms: need(z, "datetimezone", "SwitchZone").ms, hours: need(hours, "number", "SwitchZone") })],
  "DateTime.Date": [1, z => ({ k: "date", s: new Date(need(z, "datetimezone", "DateTime.Date").ms + 36e5 * z.hours).toISOString().slice(0, 10) })],
  "Date.ToText": [2, (d, format) => d === null ? null : format === "yyyy-MM-dd" ? need(d, "date", "Date.ToText").s : err("Date.ToText: format")],
  // A cell written as {"error": "#N/A"} holds an error, and a list stands for cells below each other
  "Excel.CurrentWorkbook": [0, () => {
    const cell = v => v?.error ? { thunk: () => err(v.error) } : v;
    return table(["Content", "Name"], [Object.values(job.cells).map(v => table(["Column1"], [(isL(v) ? v : [v]).map(cell)])), Object.keys(job.cells)]);
  }],
};
const exactly = (n, f, name) => (...a) => [n].flat().includes(a.length) ? f(...a) : err(`${name}: ${a.length} arguments instead of ${n}`);
const library = { "Int64.Type": "Int64.Type", "QuoteStyle.Csv": "csv", "Order.Ascending": 1, "Order.Descending": -1, "Replacer.ReplaceValue": "replace value", "MissingField.UseNull": "use null" };
for (const [name, [n, f]] of Object.entries(FUNCTIONS)) library[name] = exactly(n, f, name);

// The language
const items = n => n.kind === "ArrayWrapper" ? n.elements.map(e => e.kind === "Csv" ? e.node : e) : n;
const fieldName = s => (s.content.literal ?? s.content.identifier?.literal).replace(/^#"(.*)"$/, "$1");
const typeName = n => n.kind === "PrimitiveType" ? n.primitiveTypeKind : ["AsType", "AsNullablePrimitiveType", "TypePrimaryType"].includes(n.kind) ? typeName(n.paired) : err("type " + n.kind);
const typed = (v, type) => type === "any" ? v : need(v, type, "type");
const ARITHMETIC = { "+": (a, b) => a + b, "-": (a, b) => a - b, "*": (a, b) => a * b, "/": (a, b) => a / b };
const RELATION = { ">": c => c > 0, "<": c => c < 0, ">=": c => c >= 0, "<=": c => c <= 0 };
const logical = v => v === null ? null : need(v, "logical", "and, or, not, if");

function ev(n, env) {
  switch (n.kind) {
    case "LetExpression": { const e = Object.create(env); for (const p of items(n.variableList)) e[p.key.literal] = { thunk: () => ev(p.value, e) }; return ev(n.expression, e); }
    case "ParenthesizedExpression": return ev(n.content, env);
    case "IdentifierExpression": case "Identifier": { const name = n.literal ?? n.identifier.literal; return name in env ? force(env[name]) : name in library ? library[name] : err("unknown name " + name); }
    case "LiteralExpression": return { Null: () => null, Logical: s => s === "true", Numeric: Number, Text: s => s.slice(1, -1).replaceAll('""', '"') }[n.literalKind](n.literal);
    case "IfExpression": return ev(need(ev(n.condition, env), "logical", "if") ? n.trueExpression : n.falseExpression, env);
    case "EachExpression": return exactly(1, v => { const e = Object.create(env); e._ = v; return ev(n.paired, e); }, "each");
    case "FunctionExpression": {
      const parameters = items(n.parameters.content).map(p => [p.name.literal, p.parameterType ? typeName(p.parameterType) : "any"]), result = n.functionReturnType ? typeName(n.functionReturnType) : "any";
      return exactly(parameters.length, (...a) => { const e = Object.create(env); parameters.forEach(([name, type], i) => { e[name] = typed(a[i], type); }); return typed(ev(n.expression, e), result); }, "function");
    }
    case "RecursivePrimaryExpression": return items(n.recursiveExpressions).reduce((v, s) => step(v, s, env), ev(n.head, env));
    case "FieldSelector": return get("_" in env ? force(env._) : err("no _ here"), fieldName(n));
    case "ListExpression": return items(n.content).map(x => ev(x, env));
    case "RecordExpression": return record(new Map(items(n.content).map(p => [p.key.literal.replace(/^#"(.*)"$/, "$1"), { thunk: () => ev(p.value, env) }])));
    case "ErrorHandlingExpression": try { return ev(n.protectedExpression, env); } catch { return ev(n.handler.paired, env); }
    case "UnaryExpression": {
      const signs = items(n.operators).map(o => o.constantKind).join(" "), v = ev(n.typeExpression, env);
      return signs === "-" ? -need(v, "number", "-") : signs === "not" ? (v === null ? null : !logical(v)) : err("not supported: this sign");
    }
    case "TypePrimaryType": return typeName(n.paired);
    case "LogicalExpression": {
      const stop = { and: false, or: true }[n.operatorConstant.constantKind], a = logical(ev(n.left, env));
      if (a === stop) return stop;
      const b = logical(ev(n.right, env));
      return b === stop ? stop : a === null || b === null ? null : !stop;
    }
    case "EqualityExpression": return eq(ev(n.left, env), ev(n.right, env)) === (n.operatorConstant.constantKind === "=");
    case "IsExpression": return kind(ev(n.left, env)) === typeName(n.right);
    case "RelationalExpression": {
      const a = ev(n.left, env), b = ev(n.right, env);
      if (a === null || b === null) return null;
      return RELATION[n.operatorConstant.constantKind](compare(a, kind(a) === kind(b) ? b : err(`compare ${kind(a)} with ${kind(b)}`)));
    }
    case "ArithmeticExpression": {
      const a = ev(n.left, env), b = ev(n.right, env), sign = n.operatorConstant.constantKind;
      if (a === null || b === null) return null;
      if (sign === "&") return isL(a) ? [...a, ...need(b, "list", "&")] : need(a, "text", "&") + need(b, "text", "&");
      return ARITHMETIC[sign](need(a, "number", sign), need(b, "number", sign));
    }
  }
  return err("not supported: " + n.kind);
}

function step(v, s, env) {
  if (s.kind === "InvokeExpression") return need(v, "function", "call")(...items(s.content).map(a => ev(a, env)));
  if (s.kind === "FieldSelector") return get(v, fieldName(s));
  if (s.kind !== "ItemAccessExpression" || s.optionalConstant) return err("not supported: " + s.kind);
  const at = ev(s.content, env);
  if (isL(v)) return at >= 0 && at < v.length ? v[at] : err("not enough elements in the list");
  const found = isR(at) ? places(v).filter(i => at.names().every(n => eq(force(column(v, n)[i]), at.get(n)))) : places(v).slice(at, at + 1);
  return found.length === 1 ? row(v, found[0]) : err(`${found.length} rows match instead of one`);
}

(async () => {
  const results = {};
  for (const [name, text] of Object.entries(job.queries)) {
    read.length = 0;
    const task = await PQP.TaskUtils.tryLexParse(PQP.DefaultSettings, text);
    if (PQP.TaskUtils.isError(task)) err(`${name}: syntax error: ${task.error.message}`);
    try {
      const t = library[name] = need(ev(task.ast, {}), "table", "result");
      results[name] = { columns: t.cols, types: t.cols.map(c => t.types[c] ?? null), files: [...read], data: t.cols.map(c => t.data.get(c).map(v => v?.k === "date" ? v.s : v)) };
    } catch (e) { results[name] = { error: e.message }; }
  }
  fs.writeFileSync(path.join(folder, "results.json"), JSON.stringify(results));
})().catch(e => { console.error(e.message); process.exit(1); });
