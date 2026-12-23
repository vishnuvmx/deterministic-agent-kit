const ALLOWED_COMMENT_RE =
  /(?:SPDX-License-Identifier:\s*\S+|https?:\/\/[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?::\d+)?(?:\/\S*)?|\bissue\s+#\d+|\bGH-\d+|\bupstream:\s*\S+|\bdepends-on:\s*\S+)/i;

const SUPPRESSION_RE =
  /(?:\beslint-disable(?:-next-line|-line)?\b|@ts-(?:ignore|expect-error|nocheck)\b|\bbiome-ignore\b|\bprettier-ignore\b)/i;

const deterministicPlugin = {
  rules: {
    "no-explanatory-comments": {
      meta: {
        type: "problem",
        schema: [],
        messages: {
          comment:
            "Explanatory comments are disallowed. Encode intent in types/names or link an external issue or upstream dependency.",
          suppression:
            "Suppression directives require fixing the root cause or linking an external issue/upstream dependency.",
        },
      },
      create(context) {
        return {
          Program() {
            const comments = context.sourceCode.getAllComments();
            for (const comment of comments) {
              const value = comment.value.trim();
              if (comment.loc.start.line === 1 && comment.type === "Shebang") {
                continue;
              }
              if (ALLOWED_COMMENT_RE.test(value)) {
                continue;
              }
              const messageId = SUPPRESSION_RE.test(value) ? "suppression" : "comment";
              context.report({ loc: comment.loc, messageId });
            }
          },
        };
      },
    },
  },
};

export default [
  {
    plugins: {
      deterministic: deterministicPlugin,
    },
    rules: {
      "deterministic/no-explanatory-comments": "error",
    },
  },
  {
    files: ["src/client/**/*.{ts,tsx,js,jsx}", "**/*.client.{ts,tsx,js,jsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["**/server/**", "**/*.server.*", "node:*", "fs", "fs/*"],
              message: "Client paths must not import server or Node I/O modules.",
            },
          ],
        },
      ],
    },
  },
  {
    files: ["src/hot-path/**/*.{ts,tsx,js,jsx}", "**/*.hot.{ts,tsx,js,jsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["**/db/**", "**/server/**", "node:fs", "fs", "fs/*", "axios"],
              message: "Hot-path code must stay pure and free of I/O or database imports.",
            },
          ],
        },
      ],
    },
  },
];
