// The repository had an `npm run lint` script and no configuration file at all,
// so every invocation exited 2 with "ESLint couldn't find a configuration file"
// and CI never called it. Nothing had ever linted the 37 TypeScript files, and
// the one eslint-disable comment in the tree had never suppressed anything.
//
// Flat config, which is the only format ESLint 9+ reads.
import js from "@eslint/js";
import globals from "globals";
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";

export default tseslint.config(
  { ignores: ["dist", "node_modules", "*.config.js"] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ["**/*.{ts,tsx}"],
    languageOptions: {
      ecmaVersion: 2020,
      globals: globals.browser,
    },
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
      // The codebase has zero `any` today and the audit confirmed it; keeping
      // this an error is what stops the first one arriving unnoticed.
      "@typescript-eslint/no-explicit-any": "error",
      // Unused variables are already caught by tsc's noUnusedLocals, but that
      // does not cover a deliberately ignored argument, so allow the underscore
      // convention rather than duplicating the rule.
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
    },
  },
  {
    // Test files may reach for node globals and looser shapes.
    files: ["**/*.test.{ts,tsx}"],
    languageOptions: {
      globals: { ...globals.browser, ...globals.node },
    },
  },
);
