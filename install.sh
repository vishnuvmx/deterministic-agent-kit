#!/usr/bin/env bash
set -euo pipefail

KIT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_SRC="$KIT_ROOT/skills/deterministic-code-quality"
TARGET_MODE=""
DEST_PATH=""
USE_SYMLINK="0"
DRY_RUN="0"
FORCE="0"

usage() {
  cat <<'EOF'
Usage: ./install.sh --target <mode> [--dest <path>] [--symlink] [--force] [--dry-run]

Modes:
  antigravity-global   Install skill into ~/.gemini/config/skills/deterministic-code-quality
  antigravity-plugin   Assemble full Antigravity plugin into <dest>/.agents/plugins/deterministic-code-quality
  repo                 Install skill into <dest>/.agents/skills/deterministic-code-quality (+ AGENTS.md if missing)
  claude-global        Install skill into ~/.claude/skills/deterministic-code-quality
  claude-repo          Install skill into <dest>/.claude/skills/deterministic-code-quality (+ CLAUDE.md if missing)
  cursor-repo          Install rule adapter into <dest>/.cursor/rules/deterministic-quality.mdc
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      TARGET_MODE="$2"
      shift 2
      ;;
    --dest)
      DEST_PATH="$2"
      shift 2
      ;;
    --symlink)
      USE_SYMLINK="1"
      shift
      ;;
    --force)
      FORCE="1"
      shift
      ;;
    --dry-run)
      DRY_RUN="1"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -z "$TARGET_MODE" ]]; then
  usage >&2
  exit 2
fi

run_cmd() {
  if [[ "$DRY_RUN" == "1" ]]; then
    printf '[dry-run] %s\n' "$*"
  else
    "$@"
  fi
}

install_dir() {
  local src="$1"
  local dst="$2"
  run_cmd mkdir -p "$(dirname "$dst")"
  if [[ -e "$dst" || -L "$dst" ]]; then
    if [[ "$FORCE" != "1" ]]; then
      echo "Destination exists (use --force to replace): $dst" >&2
      exit 1
    fi
    run_cmd rm -rf "$dst"
  fi
  if [[ "$USE_SYMLINK" == "1" ]]; then
    run_cmd ln -s "$src" "$dst"
  else
    run_cmd cp -R "$src" "$dst"
  fi
}

install_file_if_missing() {
  local src="$1"
  local dst="$2"
  run_cmd mkdir -p "$(dirname "$dst")"
  if [[ -e "$dst" && "$FORCE" != "1" ]]; then
    echo "Keeping existing file: $dst"
    return
  fi
  run_cmd cp "$src" "$dst"
}

require_dest() {
  if [[ -z "$DEST_PATH" ]]; then
    echo "--dest <repo-path> is required for target '$TARGET_MODE'" >&2
    exit 2
  fi
  DEST_PATH="$(cd "$DEST_PATH" && pwd)"
}

case "$TARGET_MODE" in
  antigravity-global)
    install_dir "$SKILL_SRC" "$HOME/.gemini/config/skills/deterministic-code-quality"
    echo "Installed Antigravity global skill."
    ;;
  antigravity-plugin)
    require_dest
    PLUGIN_DST="$DEST_PATH/.agents/plugins/deterministic-code-quality"
    run_cmd mkdir -p "$(dirname "$PLUGIN_DST")"
    if [[ -e "$PLUGIN_DST" ]]; then
      if [[ "$FORCE" != "1" ]]; then
        echo "Destination exists (use --force to replace): $PLUGIN_DST" >&2
        exit 1
      fi
      run_cmd rm -rf "$PLUGIN_DST"
    fi
    run_cmd cp -R "$KIT_ROOT/adapters/antigravity" "$PLUGIN_DST"
    run_cmd mkdir -p "$PLUGIN_DST/skills"
    run_cmd cp -R "$SKILL_SRC" "$PLUGIN_DST/skills/deterministic-code-quality"
    echo "Installed Antigravity plugin into $PLUGIN_DST"
    ;;
  repo)
    require_dest
    install_dir "$SKILL_SRC" "$DEST_PATH/.agents/skills/deterministic-code-quality"
    install_file_if_missing "$KIT_ROOT/AGENTS.md" "$DEST_PATH/AGENTS.md"
    echo "Installed skill and AGENTS.md into $DEST_PATH"
    ;;
  claude-global)
    install_dir "$SKILL_SRC" "$HOME/.claude/skills/deterministic-code-quality"
    echo "Installed Claude global skill."
    ;;
  claude-repo)
    require_dest
    install_dir "$SKILL_SRC" "$DEST_PATH/.claude/skills/deterministic-code-quality"
    install_file_if_missing "$KIT_ROOT/adapters/claude/CLAUDE.md" "$DEST_PATH/CLAUDE.md"
    echo "Installed Claude skill and CLAUDE.md into $DEST_PATH"
    ;;
  cursor-repo)
    require_dest
    install_file_if_missing "$KIT_ROOT/adapters/cursor/deterministic-quality.mdc" "$DEST_PATH/.cursor/rules/deterministic-quality.mdc"
    echo "Installed Cursor rule into $DEST_PATH"
    ;;
  *)
    echo "Unsupported target mode: $TARGET_MODE" >&2
    usage >&2
    exit 2
    ;;
esac
