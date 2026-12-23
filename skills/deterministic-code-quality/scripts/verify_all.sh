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
ARTIFACT_PATH=""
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
    --artifact)
      ARTIFACT_PATH="$2"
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
PROOF_CHECKS=()
PROOF_SKIPPED=()

record_check() {
  local name="$1"
  local status="$2"
  PROOF_CHECKS+=("${name}: ${status}")
}

record_skip() {
  local name="$1"
  local reason="$2"
  PROOF_SKIPPED+=("${name}: ${reason}")
}

write_artifact() {
  local exit_code="$1"
  [[ -n "$ARTIFACT_PATH" ]] || return 0
  local target_path="$ARTIFACT_PATH"
  if [[ "$target_path" != /* ]]; then
    target_path="$REPO_DIR/$target_path"
  fi
  mkdir -p "$(dirname "$target_path")"
  local ts branch sha mode diff_stat
  ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  mode="full"
  [[ "$CHANGED_ONLY" == "1" ]] && mode="changed-only"
  branch="non-git"
  sha="none"
  diff_stat="n/a"
  if git -C "$REPO_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    branch="$(git -C "$REPO_DIR" rev-parse --abbrev-ref HEAD 2>/dev/null || echo detached)"
    sha="$(git -C "$REPO_DIR" rev-parse --short HEAD 2>/dev/null || echo uncommitted)"
    diff_stat="$(git -C "$REPO_DIR" diff --shortstat HEAD 2>/dev/null | xargs || true)"
    [[ -n "$diff_stat" ]] || diff_stat="clean"
  fi
  {
    echo "# Verification Proof"
    echo
    echo "- **Timestamp (UTC)**: ${ts}"
    echo "- **Mode**: ${mode}"
    echo "- **Exit Code**: ${exit_code}"
    echo "- **Branch / Commit**: \`${branch}\` @ \`${sha}\`"
    echo "- **Diff Stat**: ${diff_stat}"
    echo
    echo "## Checks Executed"
    if [[ "${#PROOF_CHECKS[@]}" -eq 0 ]]; then
      echo "- none"
    else
      for entry in "${PROOF_CHECKS[@]}"; do
        echo "- ${entry}"
      done
    fi
    echo
    echo "## Skipped"
    if [[ "${#PROOF_SKIPPED[@]}" -eq 0 ]]; then
      echo "- none"
    else
      for entry in "${PROOF_SKIPPED[@]}"; do
        echo "- ${entry}"
      done
    fi
  } > "$target_path"
  echo "Wrote proof artifact: $target_path"
}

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
if python3 "$SCRIPT_DIR/check_comments.py" "${COMMENT_ARGS[@]}"; then
  record_check "check_comments" "PASS"
else
  record_check "check_comments" "FAIL"
  FAILURES=$((FAILURES + 1))
fi

echo "==> check_markdown_budget"
if python3 "$SCRIPT_DIR/check_markdown_budget.py" "$REPO_DIR" --format "$OUTPUT_FORMAT"; then
  record_check "check_markdown_budget" "PASS"
else
  record_check "check_markdown_budget" "FAIL"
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
  if python3 "$SCRIPT_DIR/check_boundaries.py" "$REPO_DIR" --config "$BOUNDARIES_CONFIG" --format "$OUTPUT_FORMAT"; then
    record_check "check_boundaries" "PASS"
  else
    record_check "check_boundaries" "FAIL"
    FAILURES=$((FAILURES + 1))
  fi
else
  echo "==> check_boundaries (skipped: no boundaries.config.json found)"
  record_skip "check_boundaries" "no boundaries.config.json found"
fi

if [[ "$SKIP_NATIVE" == "0" ]]; then
  if [[ "$CHANGED_ONLY" == "1" ]]; then
    if [[ "${#CHANGED_PY[@]}" -gt 0 ]]; then
      if command -v ruff >/dev/null 2>&1; then
        echo "==> ruff check (changed)"
        if (cd "$REPO_DIR" && ruff check "${CHANGED_PY[@]}"); then
          record_check "ruff check (changed)" "PASS"
        else
          record_check "ruff check (changed)" "FAIL"
          FAILURES=$((FAILURES + 1))
        fi
      else
        record_skip "ruff check (changed)" "ruff not installed"
      fi
      if command -v mypy >/dev/null 2>&1 && [[ -f "$REPO_DIR/pyproject.toml" || -f "$REPO_DIR/mypy.ini" ]]; then
        echo "==> mypy (changed)"
        if (cd "$REPO_DIR" && mypy "${CHANGED_PY[@]}"); then
          record_check "mypy (changed)" "PASS"
        else
          record_check "mypy (changed)" "FAIL"
          FAILURES=$((FAILURES + 1))
        fi
      else
        record_skip "mypy (changed)" "mypy or config missing"
      fi
    fi

    if [[ "${#CHANGED_TS[@]}" -gt 0 && -f "$REPO_DIR/tsconfig.json" ]]; then
      if [[ -x "$REPO_DIR/node_modules/.bin/tsc" ]]; then
        echo "==> tsc --noEmit"
        if (cd "$REPO_DIR" && ./node_modules/.bin/tsc --noEmit); then
          record_check "tsc --noEmit" "PASS"
        else
          record_check "tsc --noEmit" "FAIL"
          FAILURES=$((FAILURES + 1))
        fi
      else
        record_skip "tsc --noEmit" "local tsc binary missing"
      fi
    fi
  else
    HAS_PY="$(find "$REPO_DIR" -maxdepth 4 -name '*.py' -not -path '*/.git/*' -not -path '*/node_modules/*' -not -path '*/.venv/*' -print -quit)"
    if [[ -n "$HAS_PY" ]]; then
      if command -v ruff >/dev/null 2>&1; then
        echo "==> ruff check"
        if (cd "$REPO_DIR" && ruff check .); then
          record_check "ruff check" "PASS"
        else
          record_check "ruff check" "FAIL"
          FAILURES=$((FAILURES + 1))
        fi
      else
        record_skip "ruff check" "ruff not installed"
      fi
      if command -v mypy >/dev/null 2>&1 && [[ -f "$REPO_DIR/pyproject.toml" || -f "$REPO_DIR/mypy.ini" ]]; then
        echo "==> mypy"
        if (cd "$REPO_DIR" && mypy .); then
          record_check "mypy" "PASS"
        else
          record_check "mypy" "FAIL"
          FAILURES=$((FAILURES + 1))
        fi
      else
        record_skip "mypy" "mypy or config missing"
      fi
    fi

    if [[ -f "$REPO_DIR/tsconfig.json" ]]; then
      if [[ -x "$REPO_DIR/node_modules/.bin/tsc" ]]; then
        echo "==> tsc --noEmit"
        if (cd "$REPO_DIR" && ./node_modules/.bin/tsc --noEmit); then
          record_check "tsc --noEmit" "PASS"
        else
          record_check "tsc --noEmit" "FAIL"
          FAILURES=$((FAILURES + 1))
        fi
      else
        record_skip "tsc --noEmit" "local tsc binary missing"
      fi
    fi
  fi

  if [[ "$WITH_TESTS" == "1" && -f "$REPO_DIR/package.json" ]] && command -v npm >/dev/null 2>&1; then
    echo "==> npm test"
    if (cd "$REPO_DIR" && npm test --if-present); then
      record_check "npm test" "PASS"
    else
      record_check "npm test" "FAIL"
      FAILURES=$((FAILURES + 1))
    fi
  fi
else
  record_skip "native checks" "--skip-native set"
fi

if [[ "$FAILURES" -gt 0 ]]; then
  write_artifact 1
  echo "VERIFICATION FAILED: $FAILURES check group(s) failed."
  exit 1
fi

write_artifact 0
echo "VERIFICATION PASSED."
