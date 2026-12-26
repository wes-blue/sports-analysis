"use strict";
// Runs the workbook's Power Query texts without Excel, to test their logic: node evaluate.js FOLDER
// FOLDER/job.json lists the queries to run, the folders that stand in for the two web sites and the picked season.
// This is a small, strict stand-in for the functions the queries use, written from the M language reference.
// It is not Microsoft's engine: only Refresh All in Excel proves that the workbook loads.
const fs = require("node:fs"), path = require("node:path");
const PQP = require("@microsoft/powerquery-parser");
const folder = process.argv[2], job = JSON.parse(fs.readFileSync(path.join(folder, "job.json"), "utf8"));
const { repo, source, picked } = job;
const err = m => { throw new Error(m); };
const isT = v => v && v.k === "table", isR = v => v && v.k === "rec", isL = Array.isArray, isF = v => typeof v === "function";
const date = s => ({ k: "date", s });
const kind = v => v === null ? "null" : isL(v) ? "list" : isF(v) ? "function" : typeof v === "object" ? v.k : typeof v;
const need = (v, k, w) => kind(v) === k ? v : err(`${w}: expected ${k}, got ${kind(v)} ${JSON.stringify(v)?.slice(0, 80)}`);
const eq = (a, b) => { if (kind(a) !== kind(b)) return false; if (a && a.k === "date") return a.s === b.s; if (isL(a)) return a.length === b.length && a.every((x, i) => eq(x, b[i])); return a === b; };
const cmp = (a, b) => { const o = { null: 0, number: 1, date: 2, string: 3 }; const x = o[kind(a)], y = o[kind(b)]; if (x !== y) return x - y; if (a === null) return 0; const p = a.k ? a.s : a, q = b.k ? b.s : b; return p < q ? -1 : p > q ? 1 : 0; };
const rec = f => ({ k: "rec", f });
const get = (r, n) => { if (isR(r)) return r.f.has(n) ? force(r.f.get(n)) : err(`field '${n}' not found`); if (isT(r)) { r.cols.includes(n) || err(`column '${n}' not found`); return r.rows.map(x => x.get(n)); } return err(`cannot take field '${n}' of ${kind(r)}`); };
const force = v => v && v.thunk ? (v.done || (v.busy && err("cyclic reference"), v.busy = true, v.value = v.thunk(), v.done = true), v.value) : v;
const table = (cols, rows, types = {}) => { new Set(cols).size === cols.length || err("duplicate column names " + cols); return { k: "table", cols, rows, types }; };
const has = (t, names, w) => names.forEach(n => need(t, "table", w).cols.includes(n) || err(`${w}: column '${n}' not found`));
function csv(text) { const out = []; let row = [], cell = "", q = false; text = text.replace(/^\uFEFF/, ""); for (let i = 0; i < text.length; i++) { const c = text[i]; if (q) { if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c; } else if (c === '"') q = true; else if (c === ",") { row.push(cell); cell = ""; } else if (c === "\n") { row.push(cell.replace(/\r$/, "")); out.push(row); row = []; cell = ""; } else cell += c; } if (cell !== "" || row.length) { row.push(cell); out.push(row); } return out; }
const num = t => /^\s*[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?\s*$/i.test(t) ? Number(t) : err(`We couldn't convert '${t}' to Number`);
const convert = (v, type) => { if (v === null) return null; if (type === "Int64.Type") { const n = typeof v === "number" ? v : num(need(v, "string", "to whole")); return Math.round(n); } if (type === "number") return typeof v === "number" ? v : num(need(v, "string", "to number")); if (type === "text") return typeof v === "string" ? v : String(v); if (type === "date") return v.k === "date" ? v : /^\d{4}-\d\d-\d\d$/.test(v) ? date(v) : err(`not a date '${v}'`); return err("type " + type); };
const T = (n, f) => v => v === null ? null : f(need(v, "string", n));
const contents = [];
const lib = {
  "#duration": (d, h, m, s) => ({ k: "duration" }), "Int64.Type": "Int64.Type", "QuoteStyle.Csv": 1, "Order.Ascending": 0, "Order.Descending": 1, "Replacer.ReplaceValue": "RV", "Replacer.ReplaceText": "RT",
  "Web.Contents": (site, o) => { const p = get(o, "RelativePath"); contents.push(site + "/" + p); let f;
    if (site === "https://raw.githubusercontent.com") { const b = "wes-blue/sports-analysis/main/NBA/20-Projects/nba-pipeline/"; p.startsWith(b) || err("wrong address " + p); f = path.join(repo, p.slice(b.length)); }
    else if (site === "https://github.com") { p.startsWith("sportsdataverse/sportsdataverse-data/releases/download/") || err("wrong address " + p); f = path.join(source, path.basename(p)); } else err("site " + site);
    return { k: "binary", text: fs.readFileSync(f, "utf8") }; },
  "Csv.Document": (b, o) => { get(o, "Encoding") === 65001 && get(o, "Delimiter") === "," || err("options"); const rows = csv(need(b, "binary", "Csv.Document").text), w = Math.max(...rows.map(r => r.length)); const cols = Array.from({ length: w }, (_, i) => `Column${i + 1}`); return table(cols, rows.map(r => new Map(cols.map((c, i) => [c, r[i] ?? ""])))); },
  "Table.PromoteHeaders": t => { const names = t.cols.map(c => t.rows[0].get(c)); return table(names, t.rows.slice(1).map(r => new Map(t.cols.map((c, i) => [names[i], r.get(c)])))); },
  "Table.ColumnNames": t => [...need(t, "table", "ColumnNames").cols], "Table.Column": (t, n) => get(need(t, "table", "Table.Column"), n), "Table.RowCount": t => t.rows.length,
  "Table.SelectColumns": (t, c) => { c = isL(c) ? c : [c]; has(t, c, "SelectColumns"); return table(c, t.rows.map(r => new Map(c.map(n => [n, r.get(n)]))), t.types); },
  "Table.RenameColumns": (t, p) => { const m = new Map(p); has(t, [...m.keys()], "RenameColumns"); const cols = t.cols.map(c => m.get(c) ?? c); return table(cols, t.rows.map(r => new Map(t.cols.map((c, i) => [cols[i], r.get(c)])))); },
  "Table.ReplaceValue": (t, a, b, rep, cols) => { rep === "RV" || rep === "RT" || err("replacer"); has(t, cols, "ReplaceValue"); const s = new Set(cols); return table(t.cols, t.rows.map(r => new Map(t.cols.map(c => [c, !s.has(c) ? r.get(c) : rep === "RT" ? need(r.get(c), "string", "ReplaceText").replaceAll(a, b) : eq(r.get(c), a) ? b : r.get(c)]))), t.types); },
  "Table.TransformColumnTypes": (t, p, culture) => { culture === "en-US" || err("culture"); has(t, p.map(x => x[0]), "TransformColumnTypes"); const m = new Map(p); return table(t.cols, t.rows.map(r => new Map(t.cols.map(c => [c, m.has(c) ? convert(r.get(c), m.get(c)) : r.get(c)]))), { ...t.types, ...Object.fromEntries(p) }); },
  "Table.SelectRows": (t, f) => table(t.cols, need(t, "table", "SelectRows").rows.filter(r => { const v = f(rec(r)); return typeof v === "boolean" ? v : err("SelectRows: the condition is " + kind(v)); }), t.types),
  "Table.TransformColumns": (t, ops) => { ops = isL(ops[0]) ? ops : [ops]; has(t, ops.map(o => o[0]), "TransformColumns"); const m = new Map(ops.map(o => [o[0], o[1]])); return table(t.cols, t.rows.map(r => new Map(t.cols.map(c => [c, m.has(c) ? m.get(c)(r.get(c)) : r.get(c)]))), { ...t.types, ...Object.fromEntries(ops.map(o => [o[0], o[2]])) }); },
  "Table.AddColumn": (t, n, f, type) => { t.cols.includes(n) && err(`column '${n}' exists`); return table([...t.cols, n], t.rows.map(r => new Map([...r, [n, f(rec(r))]])), { ...t.types, [n]: type }); },
  "Table.Distinct": (t, c) => { c = c ?? t.cols; has(t, c, "Distinct"); const s = new Set(); return table(t.cols, t.rows.filter(r => { const k = JSON.stringify(c.map(n => r.get(n))); return s.has(k) ? false : (s.add(k), true); }), t.types); },
  "Table.Sort": (t, by) => { by = isL(by[0]) ? by : [by]; has(t, by.map(b => b[0]), "Sort"); return table(t.cols, [...t.rows].sort((a, b) => { for (const [n, d] of by) { const c = cmp(a.get(n), b.get(n)); if (c) return d ? -c : c; } return 0; }), t.types); },
  "Table.Buffer": t => t,
  "Table.TransformRows": (t, f) => t.rows.map(r => f(rec(r))),
  // Excel 2019 does not know the fifth argument, the type
  "Table.AddIndexColumn": (t, n, s, i, ...more) => more.length ? err("AddIndexColumn: too many arguments for Excel 2019") : table([...t.cols, n], t.rows.map((r, j) => new Map([...r, [n, s + i * j]])), t.types),
  "Table.Combine": ts => { const cols = [...new Set(ts.flatMap(t => t.cols))]; return table(cols, ts.flatMap(t => t.rows.map(r => new Map(cols.map(c => [c, r.has(c) ? r.get(c) : null]))))); },
  "List.Transform": (l, f) => need(l, "list", "List.Transform").map(x => f(x)), "List.Select": (l, f) => l.filter(x => f(x) === true), "List.Contains": (l, v) => l.some(x => eq(x, v)), "List.PositionOf": (l, v) => l.findIndex(x => eq(x, v)),
  "List.Intersect": ls => ls.reduce((a, b) => a.filter(x => b.some(y => eq(x, y)))), "List.Difference": (a, b) => a.filter(x => !b.some(y => eq(x, y))), "List.Buffer": l => need(l, "list", "Buffer"), "List.Count": l => l.length, "List.Skip": (l, n) => l.slice(n),
  "List.AnyTrue": l => l.some(x => x === true || (x === false ? false : err("AnyTrue: " + kind(x)))), "List.Sum": l => l.reduce((a, b) => a + need(b, "number", "List.Sum"), 0), "List.Zip": ls => ls[0].map((_, i) => ls.map(l => l[i] ?? null)), "List.Accumulate": (l, s, f) => l.reduce((a, x) => f(a, x), s),
  "Record.ToList": r => [...r.f.values()].map(force), "Record.SelectFields": (r, n) => rec(new Map(n.map(x => [x, get(r, x)]))), "Record.Field": (r, n) => get(need(r, "rec", "Record.Field"), n),
  "Text.From": v => v === null ? null : String(v), "Text.Lower": T("Text.Lower", t => t.toLowerCase()), "Text.Upper": T("Text.Upper", t => t.toUpperCase()), "Text.Trim": T("Text.Trim", t => t.trim()), "Text.AfterDelimiter": (t, d) => { const i = need(t, "string", "AfterDelimiter").indexOf(d); return i < 0 ? "" : t.slice(i + d.length); },
  "Number.FromText": (t, c) => t === null ? null : num(t), "Date.ToText": (d, f) => f === "yyyy-MM-dd" ? need(d, "date", "Date.ToText").s : err("format"),
  "Excel.CurrentWorkbook": () => table(["Content", "Name"], [new Map([["Content", table(["Column1"], [new Map([["Column1", picked]])])], ["Name", "GameLogSeason"]])]),
};
const logic = v => typeof v === "boolean" || v === null ? v : err("logical expected, got " + kind(v));
const typeOk = (v, t) => t === "any" || t === kind(v) || (t === "text" && typeof v === "string") || (t === "logical" && typeof v === "boolean") || (t === "record" && isR(v)) || err(`expected ${t}, got ${kind(v)}`);
const body = n => n.kind === "ArrayWrapper" ? n.elements.map(e => e.kind === "Csv" ? e.node : e) : n;
function ev(n, env) {
  switch (n.kind) {
    case "LetExpression": { const e = Object.create(env); for (const p of body(n.variableList)) { const t = p.value; e[p.key.literal] = { thunk: () => ev(t, e) }; } return ev(n.expression, e); }
    case "ParenthesizedExpression": return ev(n.content, env);
    case "IdentifierExpression": case "Identifier": { const name = n.kind === "Identifier" ? n.literal : n.identifier.literal; if (name in env) return force(env[name]); if (name in lib) return lib[name]; return err("unknown name " + name); }
    case "LiteralExpression": return n.literalKind === "Null" ? null : n.literalKind === "Logical" ? n.literal === "true" : n.literalKind === "Numeric" ? Number(n.literal) : n.literalKind === "Text" ? n.literal.slice(1, -1).replace(/""/g, '"') : err(n.literalKind);
    case "IfExpression": { const c = logic(ev(n.condition, env)); return c === null ? err("if: null condition") : ev(c ? n.trueExpression : n.falseExpression, env); }
    case "EachExpression": return x => { const e = Object.create(env); e._ = x === undefined ? null : x; return ev(n.paired, e); };
    case "FunctionExpression": { const ps = body(n.parameters.content).map(p => [p.name.literal, p.parameterType ? typeName(p.parameterType) : "any"]); return (...a) => { a.length === ps.length || err(`function takes ${ps.length} arguments, got ${a.length}`); const e = Object.create(env); ps.forEach(([k, t], i) => { typeOk(a[i], t); e[k] = a[i]; }); const v = ev(n.expression, e); if (n.functionReturnType) typeOk(v, typeName(n.functionReturnType)); return v; }; }
    case "RecursivePrimaryExpression": { let v; const steps = body(n.recursiveExpressions); v = ev(n.head, env); for (const s of steps) v = step(v, s, env); return v; }
    case "FieldSelector": return get(env._ === undefined ? err("no _") : force(env._), fieldName(n));
    case "ListExpression": return body(n.content).flatMap(x => x.kind === "RangeExpression" ? (() => { const a = ev(x.left, env), b = ev(x.right, env); return Array.from({ length: b - a + 1 }, (_, i) => a + i); })() : [ev(x, env)]);
    case "RecordExpression": return rec(new Map(body(n.content).map(p => [p.key.literal.replace(/^#"(.*)"$/, "$1"), { thunk: () => ev(p.value, env) }])));
    case "ErrorHandlingExpression": { try { return ev(n.protectedExpression, env); } catch { return ev(n.handler.paired, env); } }
    case "TypePrimaryType": return typeName(n.paired);
    case "UnaryExpression": { let v = ev(n.typeExpression, env); for (const o of [...body(n.operators)].reverse()) { const k = o.constantKind; v = k === "not" ? (logic(v) === null ? null : !v) : k === "-" ? -need(v, "number", "-") : v; } return v; }
    case "LogicalExpression": { const op = n.operatorConstant.constantKind, a = logic(ev(n.left, env)); if (op === "and") { if (a === false) return false; const b = logic(ev(n.right, env)); return b === false ? false : a === null || b === null ? null : true; } if (a === true) return true; const b = logic(ev(n.right, env)); return b === true ? true : a === null || b === null ? null : false; }
    case "EqualityExpression": { const r = eq(ev(n.left, env), ev(n.right, env)); return n.operatorConstant.constantKind === "=" ? r : !r; }
    case "RelationalExpression": { const a = ev(n.left, env), b = ev(n.right, env); if (a === null || b === null) return null; kind(a) === kind(b) || err("compare " + kind(a) + " with " + kind(b)); const c = cmp(a, b), o = n.operatorConstant.constantKind; return o === ">" ? c > 0 : o === "<" ? c < 0 : o === ">=" ? c >= 0 : c <= 0; }
    case "ArithmeticExpression": { const a = ev(n.left, env), b = ev(n.right, env), o = n.operatorConstant.constantKind; if (o === "&") { if (isL(a) && isL(b)) return [...a, ...b]; if (a === null || b === null) return null; return need(a, "string", "&") + need(b, "string", "&"); } if (a === null || b === null) return null; need(a, "number", o); need(b, "number", o); return o === "+" ? a + b : o === "-" ? a - b : o === "*" ? a * b : a / b; }
  }
  return err("not supported: " + n.kind);
}
const fieldName = s => (s.content.literal ?? s.content.identifier?.literal).replace(/^#"(.*)"$/, "$1");
const typeName = n => n.kind === "PrimitiveType" ? n.primitiveTypeKind : n.kind === "AsType" || n.kind === "TypePrimaryType" ? typeName(n.paired) : n.kind === "AsNullablePrimitiveType" ? typeName(n.paired) : err("type " + n.kind + JSON.stringify(Object.keys(n)));
function step(v, s, env) {
  if (s.kind === "InvokeExpression") return need(v, "function", "call")(...body(s.content).map(a => ev(a, env)));
  if (s.kind === "FieldSelector") return get(v, fieldName(s));
  if (s.kind === "ItemAccessExpression") { const i = ev(s.content, env); if (isT(v)) { if (isR(i)) { const m = v.rows.filter(r => [...i.f].every(([k, x]) => eq(r.get(k), force(x)))); return m.length === 1 ? rec(m[0]) : err("key matched " + m.length); } return i < v.rows.length ? rec(v.rows[i]) : err("not enough rows"); } need(v, "list", "{}"); return i < v.length ? v[i] : err("not enough elements"); }
  return err("step " + s.kind);
}
(async () => {
  const results = {};
  for (const [name, text] of Object.entries(job.queries)) {
    contents.length = 0;
    const task = await PQP.TaskUtils.tryLexParse(PQP.DefaultSettings, text);
    if (PQP.TaskUtils.isError(task)) err(`${name}: syntax error: ${task.error.message}`);
    try {
      const t = lib[name] = need(ev(task.ast, {}), "table", "result");
      results[name] = { columns: t.cols, types: t.cols.map(c => t.types[c] ?? null), addresses: [...contents], rows: t.rows.map(r => t.cols.map(c => { const v = r.get(c); return v && v.k === "date" ? v.s : v; })) };
    } catch (e) { results[name] = { error: e.message }; }
  }
  fs.writeFileSync(path.join(folder, "results.json"), JSON.stringify(results));
})().catch(e => { console.error(e.message); process.exit(1); });
