#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
errors=0

echo "Validating shell scripts..."
for sh_file in "$REPO_ROOT"/scripts/*.sh; do
  bash -n "$sh_file"
done

echo "Validating skills..."
skill_count=0
for skill_dir in "$REPO_ROOT"/skills/*; do
  [[ -d "$skill_dir" ]] || continue
  skill_count=$((skill_count + 1))
  dir_name="$(basename "$skill_dir")"
  skill_md="$skill_dir/SKILL.md"

  if [[ ! -f "$skill_md" ]]; then
    echo "ERROR: Missing $skill_md" >&2
    errors=$((errors + 1))
    continue
  fi

  # Check YAML frontmatter boundaries
  first_line="$(head -n 1 "$skill_md")"
  if [[ "$first_line" != "---" ]]; then
    echo "ERROR: $skill_md must start with YAML frontmatter (---)" >&2
    errors=$((errors + 1))
  fi

  fm_name="$(awk '/^---$/{c++; next} c==1 && /^name:/{sub(/^name:[[:space:]]*/, ""); print; exit}' "$skill_md")"
  fm_desc="$(awk '/^---$/{c++; next} c==1 && /^description:/{print; exit}' "$skill_md")"

  if [[ "$fm_name" != "$dir_name" ]]; then
    echo "ERROR: $skill_md frontmatter name ('$fm_name') must match folder name ('$dir_name')" >&2
    errors=$((errors + 1))
  fi

  if [[ -z "$fm_desc" ]]; then
    echo "ERROR: $skill_md missing description in frontmatter" >&2
    errors=$((errors + 1))
  fi

  # Verify every references/*.md link in SKILL.md resolves on disk
  while IFS= read -r ref_path; do
    if [[ ! -f "$skill_dir/$ref_path" ]]; then
      echo "ERROR: $skill_md references missing file: $ref_path" >&2
      errors=$((errors + 1))
    fi
  done < <(grep -oE 'references/[a-zA-Z0-9._-]+\.md' "$skill_md" | sort -u || true)

  echo "  OK: $dir_name"
done

if [[ "$skill_count" -eq 0 ]]; then
  echo "ERROR: No skills found under skills/" >&2
  errors=$((errors + 1))
fi

if [[ "$errors" -gt 0 ]]; then
  echo "Validation failed with $errors error(s)." >&2
  exit 1
fi

echo "All $skill_count skill(s) validated cleanly."
