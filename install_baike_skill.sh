#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_NAME="baike-highlight-extractor"
SRC_SKILL_DIR="${SCRIPT_DIR}/skills/${SKILL_NAME}"
CODEX_HOME_DIR="${CODEX_HOME:-$HOME/.codex}"
TARGET_ROOT="${CODEX_HOME_DIR}/skills"
TARGET_SKILL_DIR="${TARGET_ROOT}/${SKILL_NAME}"

FORCE=0
RUN_SELF_TEST=0
SELF_TEST_INPUT=""
SELF_TEST_OUTPUT=""

usage() {
  cat <<EOF
Install ${SKILL_NAME} into Codex skills directory.

Usage:
  $(basename "$0") [options]

Options:
  --force                 Overwrite existing installed skill (backup old dir first)
  --self-test             Run extractor once after install
  --self-test-input PATH  Input markdown file/dir for self-test (requires --self-test)
  --self-test-output DIR  Output dir for self-test (default: /tmp/baike-skill-test)
  -h, --help              Show this help

Environment:
  CODEX_HOME             Defaults to ~/.codex

Examples:
  $(basename "$0")
  $(basename "$0") --force
  $(basename "$0") --force --self-test --self-test-input /Users/nancy/Downloads/橘猫.md
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --force)
      FORCE=1
      shift
      ;;
    --self-test)
      RUN_SELF_TEST=1
      shift
      ;;
    --self-test-input)
      SELF_TEST_INPUT="${2:-}"
      shift 2
      ;;
    --self-test-output)
      SELF_TEST_OUTPUT="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ ! -d "$SRC_SKILL_DIR" ]]; then
  echo "Source skill directory not found: $SRC_SKILL_DIR" >&2
  exit 1
fi

mkdir -p "$TARGET_ROOT"

if [[ -e "$TARGET_SKILL_DIR" ]]; then
  if [[ "$FORCE" -eq 0 ]]; then
    echo "Skill already exists: $TARGET_SKILL_DIR"
    echo "Run with --force to overwrite (existing dir will be backed up)."
    exit 1
  fi
  TS="$(date +%Y%m%d-%H%M%S)"
  BACKUP_DIR="${TARGET_SKILL_DIR}.backup-${TS}"
  mv "$TARGET_SKILL_DIR" "$BACKUP_DIR"
  echo "Backed up existing skill to: $BACKUP_DIR"
fi

cp -R "$SRC_SKILL_DIR" "$TARGET_SKILL_DIR"
echo "Installed: $TARGET_SKILL_DIR"

if [[ "$RUN_SELF_TEST" -eq 1 ]]; then
  if [[ -z "$SELF_TEST_INPUT" ]]; then
    echo "--self-test requires --self-test-input PATH" >&2
    exit 1
  fi
  if [[ -z "$SELF_TEST_OUTPUT" ]]; then
    SELF_TEST_OUTPUT="/tmp/baike-skill-test"
  fi
  mkdir -p "$SELF_TEST_OUTPUT"
  python3 "$TARGET_SKILL_DIR/scripts/extract_baike_highlights.py" \
    --input "$SELF_TEST_INPUT" \
    --output-dir "$SELF_TEST_OUTPUT"
  echo "Self-test finished. Output dir: $SELF_TEST_OUTPUT"
fi

cat <<EOF

Done.
Next:
1) Restart Codex session (or reopen app) so skills reload.
2) Trigger skill in chat:
   - Use \$${SKILL_NAME} to process a markdown file or directory.
EOF
