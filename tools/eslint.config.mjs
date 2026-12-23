// Fehlerregeln für das Frontend. Ohne Importe, damit `npx eslint` ohne node_modules auskommt.
const AN = "error";

const BROWSER = Object.fromEntries(
  [
    "AbortController", "Blob", "CSS", "CSSStyleSheet", "CustomEvent", "Event", "HTMLElement", "Image", "IntersectionObserver",
    "MutationObserver", "ResizeObserver", "URL", "URLSearchParams", "cancelAnimationFrame", "clearInterval", "clearTimeout",
    "console", "customElements", "document", "fetch", "getComputedStyle", "history", "localStorage",
    "location", "matchMedia", "navigator", "performance", "queueMicrotask", "requestAnimationFrame",
    "sessionStorage", "setInterval", "setTimeout", "structuredClone", "window",
  ].map((name) => [name, "readonly"]),
);

export default [
  {
    files: ["custom_components/heatnexus/frontend/**/*.js"],
    languageOptions: { ecmaVersion: 2024, sourceType: "module", globals: BROWSER },
    linterOptions: { reportUnusedDisableDirectives: AN },
    rules: {
      "constructor-super": AN,
      "for-direction": AN,
      "getter-return": AN,
      "no-async-promise-executor": AN,
      "no-class-assign": AN,
      "no-compare-neg-zero": AN,
      "no-cond-assign": AN,
      "no-const-assign": AN,
      "no-constant-binary-expression": AN,
      "no-constant-condition": AN,
      "no-debugger": AN,
      "no-dupe-args": AN,
      "no-dupe-class-members": AN,
      "no-dupe-else-if": AN,
      "no-dupe-keys": AN,
      "no-duplicate-case": AN,
      "no-fallthrough": AN,
      "no-func-assign": AN,
      "no-import-assign": AN,
      // Schmale Leerzeichen vor Einheiten sind Absicht.
      "no-irregular-whitespace": [AN, { skipStrings: true, skipTemplates: true }],
      "no-loss-of-precision": AN,
      "no-obj-calls": AN,
      "no-redeclare": AN,
      "no-self-assign": AN,
      "no-self-compare": AN,
      "no-setter-return": AN,
      "no-shadow-restricted-names": AN,
      "no-sparse-arrays": AN,
      "no-this-before-super": AN,
      "no-undef": AN,
      "no-unmodified-loop-condition": AN,
      "no-unreachable": AN,
      "no-unsafe-finally": AN,
      "no-unsafe-negation": AN,
      "no-unsafe-optional-chaining": AN,
      "no-unused-vars": [AN, { argsIgnorePattern: "^_", caughtErrors: "none", ignoreRestSiblings: true }],
      "no-useless-catch": AN,
      "use-isnan": AN,
      "valid-typeof": AN,
    },
  },
];
