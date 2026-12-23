#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="."
BOUNDARIES_CONFIG=""
SKIP_NATIVE="0"
WITH_TESTS="0"
STRICT_DOCSTRINGS="0"
CHANGED_ONLY="0"
OUTPUT_FORMAT="text"
EXCLUDES=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo)
      REPO_DIR="$2"
      shift 2
      ;;
    --boundaries)
      BOUNDARIES_CONFIG="$2"
      shift 2
      ;;
    --exclude)
      EXCLUDES+=("$2")
      shift 2
      ;;
    --changed-only)
      CHANGED_ONLY="1"
      shift
      ;;
    --skip-native)
      SKIP_NATIVE="1"
      shift
      ;;
    --with-tests)
      WITH_TESTS="1"
      shift
      ;;
    --strict-docstrings)
      STRICT_DOCSTRINGS="1"
      shift
      ;;
    --format)
      OUTPUT_FORMAT="$2"
      shift 2
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

REPO_DIR="$(cd "$REPO_DIR" && pwd)"
FAILURES=0

CHANGED_FILES=()
CHANGED_PY=()
CHANGED_TS=()
if [[ "$CHANGED_ONLY" == "1" ]]; then
  while IFS= read -r rel_file; do
    [[ -n "$rel_file" && -f "$REPO_DIR/$rel_file" ]] || continue
    CHANGED_FILES+=("$rel_file")
    case "$rel_file" in
      *.py|*.pyi) CHANGED_PY+=("$rel_file") ;;
      *.ts|*.tsx) CHANGED_TS+=("$rel_file") ;;
    esac
  done < <(
    {
      git -C "$REPO_DIR" diff --name-only --diff-filter=ACMR HEAD
      git -C "$REPO_DIR" ls-files --others --exclude-standard
    } | sort -u
  )
fi

COMMENT_ARGS=("$REPO_DIR" "--format" "$OUTPUT_FORMAT")
for ex in "${EXCLUDES[@]}"; do
  COMMENT_ARGS+=("--exclude" "$ex")
done
if [[ "$CHANGED_ONLY" == "1" ]]; then
  COMMENT_ARGS+=("--changed-only")
fi
if [[ "$STRICT_DOCSTRINGS" == "1" ]]; then
  COMMENT_ARGS+=("--strict-docstrings")
fi

echo "==> check_comments"
if ! python3 "$SCRIPT_DIR/check_comments.py" "${COMMENT_ARGS[@]}"; then
  FAILURES=$((FAILURES + 1))
fi

echo "==> check_markdown_budget"
if ! python3 "$SCRIPT_DIR/check_markdown_budget.py" "$REPO_DIR" --format "$OUTPUT_FORMAT"; then
  FAILURES=$((FAILURES + 1))
fi

if [[ -z "$BOUNDARIES_CONFIG" ]]; then
  if [[ -f "$REPO_DIR/boundaries.config.json" ]]; then
    BOUNDARIES_CONFIG="$REPO_DIR/boundaries.config.json"
  elif [[ -f "$REPO_DIR/.agents/boundaries.config.json" ]]; then
    BOUNDARIES_CONFIG="$REPO_DIR/.agents/boundaries.config.json"
  fi
fi

if [[ -n "$BOUNDARIES_CONFIG" ]]; then
  echo "==> check_boundaries"
  if ! python3 "$SCRIPT_DIR/check_boundaries.py" "$REPO_DIR" --config "$BOUNDARIES_CONFIG" --format "$OUTPUT_FORMAT"; then
    FAILURES=$((FAILURES + 1))
  fi
else
  echo "==> check_boundaries (skipped: no boundaries.config.json found)"
fi

if [[ "$SKIP_NATIVE" == "0" ]]; then
  if [[ "$CHANGED_ONLY" == "1" ]]; then
    if [[ "${#CHANGED_PY[@]}" -gt 0 ]]; then
      if command -v ruff >/dev/null 2>&1; then
        echo "==> ruff check (changed)"
        if ! (cd "$REPO_DIR" && ruff check "${CHANGED_PY[@]}"); then
          FAILURES=$((FAILURES + 1))
        fi
      fi
      if command -v mypy >/dev/null 2>&1 && [[ -f "$REPO_DIR/pyproject.toml" || -f "$REPO_DIR/mypy.ini" ]]; then
        echo "==> mypy (changed)"
        if ! (cd "$REPO_DIR" && mypy "${CHANGED_PY[@]}"); then
          FAILURES=$((FAILURES + 1))
        fi
      fi
    fi

    if [[ "${#CHANGED_TS[@]}" -gt 0 && -f "$REPO_DIR/tsconfig.json" && -x "$REPO_DIR/node_modules/.bin/tsc" ]]; then
      echo "==> tsc --noEmit"
      if ! (cd "$REPO_DIR" && ./node_modules/.bin/tsc --noEmit); then
        FAILURES=$((FAILURES + 1))
      fi
    fi
  else
    HAS_PY="$(find "$REPO_DIR" -maxdepth 4 -name '*.py' -not -path '*/.git/*' -not -path '*/node_modules/*' -not -path '*/.venv/*' -print -quit)"
    if [[ -n "$HAS_PY" ]]; then
      if command -v ruff >/dev/null 2>&1; then
        echo "==> ruff check"
        if ! (cd "$REPO_DIR" && ruff check .); then
          FAILURES=$((FAILURES + 1))
        fi
      fi
      if command -v mypy >/dev/null 2>&1 && [[ -f "$REPO_DIR/pyproject.toml" || -f "$REPO_DIR/mypy.ini" ]]; then
        echo "==> mypy"
        if ! (cd "$REPO_DIR" && mypy .); then
          FAILURES=$((FAILURES + 1))
        fi
      fi
    fi

    if [[ -f "$REPO_DIR/tsconfig.json" && -x "$REPO_DIR/node_modules/.bin/tsc" ]]; then
      echo "==> tsc --noEmit"
      if ! (cd "$REPO_DIR" && ./node_modules/.bin/tsc --noEmit); then
        FAILURES=$((FAILURES + 1))
      fi
    fi
  fi

  if [[ "$WITH_TESTS" == "1" && -f "$REPO_DIR/package.json" ]] && command -v npm >/dev/null 2>&1; then
    echo "==> npm test"
    if ! (cd "$REPO_DIR" && npm test --if-present); then
      FAILURES=$((FAILURES + 1))
    fi
  fi
fi

if [[ "$FAILURES" -gt 0 ]]; then
  echo "VERIFICATION FAILED: $FAILURES check group(s) failed."
  exit 1
fi

echo "VERIFICATION PASSED."
