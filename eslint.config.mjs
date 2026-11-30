// Lint rules for the hand-written JavaScript: the browser scripts the generator embeds (classic scripts, no modules), and their node tests.
import js from "@eslint/js";
import globals from "globals";

export default [
  js.configs.recommended,
  { languageOptions: { ecmaVersion: 2023 } },
  {
    // classic scripts: the generator embeds them verbatim in a button-card template, so they must not use module syntax
    files: ["scripts/dashboard/js/*.js"],
    languageOptions: { sourceType: "script", globals: { ...globals.browser, module: "readonly" } },
    rules: {
      semi: ["error", "always"],
      "max-len": ["error", { code: 160, ignoreUrls: true, ignoreStrings: true, ignoreTemplateLiterals: true, ignoreRegExpLiterals: true, ignoreComments: true }],
      "no-unused-vars": ["error", { vars: "local", args: "after-used" }],
      "no-restricted-syntax": [
        "error",
        { selector: "ImportDeclaration", message: "embedded scripts cannot import" },
        { selector: "ExportNamedDeclaration", message: "embedded scripts cannot export" },
      ],
    },
  },
  {
    // test-only code the generator never embeds: a node module, so it may use module.exports
    files: ["scripts/dashboard/js/fixtures/*.js"],
    languageOptions: { sourceType: "commonjs", globals: { ...globals.node } },
    rules: { semi: ["error", "always"] },
  },
  {
    files: ["scripts/dashboard/js/**/*.mjs", "eslint.config.mjs"],
    languageOptions: { sourceType: "module", globals: { ...globals.node, ...globals.browser } },
  },
];
