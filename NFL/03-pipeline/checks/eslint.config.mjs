// The rules are named one by one: the recommended set of ESLint changes between versions.
const google = ["CacheService", "Charts", "HtmlService", "LockService", "Logger", "PropertiesService", "ScriptApp", "Session", "SpreadsheetApp", "UrlFetchApp", "Utilities", "console"];
export default [{
  files: ["**/*.gs"],
  languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: Object.fromEntries(google.map(name => [name, "readonly"])) },
  rules: Object.fromEntries(["constructor-super", "for-direction", "getter-return", "no-cond-assign", "no-const-assign", "no-constant-condition", "no-debugger", "no-dupe-args",
    "no-dupe-else-if", "no-dupe-keys", "no-duplicate-case", "no-empty", "no-eval", "no-ex-assign", "no-fallthrough", "no-func-assign", "no-implied-eval", "no-invalid-regexp",
    "no-new-func", "no-obj-calls", "no-redeclare", "no-self-assign", "no-self-compare", "no-sparse-arrays", "no-undef", "no-unreachable", "no-unsafe-finally", "no-unsafe-negation",
    "no-unused-labels", "use-isnan", "valid-typeof"].map(rule => [rule, "error"]).concat([["no-unused-vars", ["error", { vars: "local", args: "none", caughtErrors: "none" }]]])),
}];
