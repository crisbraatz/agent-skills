#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET_DIR="${AGENTS_SKILLS_DIR:-$HOME/.agents/skills}"
MODE="install"

if [[ "${1:-}" == "--uninstall" ]]; then
  MODE="uninstall"
fi

mkdir -p "$TARGET_DIR"

for skill_dir in "$REPO_ROOT"/skills/*; do
  [[ -d "$skill_dir" && -f "$skill_dir/SKILL.md" ]] || continue
  skill_name="$(basename "$skill_dir")"
  link_path="$TARGET_DIR/$skill_name"

  if [[ "$MODE" == "uninstall" ]]; then
    if [[ -L "$link_path" ]] && [[ "$(readlink "$link_path")" == "$skill_dir" ]]; then
      rm "$link_path"
      echo "Removed $link_path"
    fi
    continue
  fi

  if [[ -e "$link_path" && ! -L "$link_path" ]]; then
    echo "Skipping $link_path (exists and is not a symlink)" >&2
    continue
  fi

  ln -sfn "$skill_dir" "$link_path"
  echo "Linked $skill_name -> $link_path"
done
