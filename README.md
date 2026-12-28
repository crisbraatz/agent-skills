# Agent Skills

Personal catalog of modular, portable AI Agent Skills following the **Agent Skills open standard** (`SKILL.md` with YAML frontmatter + selectively-loaded supporting resources), compatible with **Antigravity**, **Claude Code**, **Codex**, and **GitHub Copilot**.

Each directory under `skills/` is a self-contained skill designed for progressive disclosure — keeping agent context lean while providing authoritative guidance, templates, and verified helpers across any domain.

## Catalog

| Skill | Description | Entrypoint |
| :--- | :--- | :--- |
| `brand-identity` | Creates, extends, refines, audits, maintains, and exports digital brand identities — covering discovery, naming, voice, logo design, typography, color, mascots, app icons, social graphics, optional motion, brand guides, and individual asset delivery. | [SKILL.md](skills/brand-identity/SKILL.md) |
| `skill-architect` | Domain-agnostic meta-skill that researches, curates, statically security-scans (NVIDIA SkillSpector), bundles/composes, and updates unified, selectively-loaded skills from authoritative sources. | [SKILL.md](skills/skill-architect/SKILL.md) |

## Repository Structure

```text
agent-skills/
├── .github/workflows/ci.yml   # Universal CI validating every skill in skills/*
├── .gitignore
├── README.md
└── skills/
    └── <skill-name>/
        ├── SKILL.md           # Required entrypoint with YAML frontmatter
        ├── references/        # Selectively-loaded modules and bundled AS IS skills
        ├── scripts/           # Optional deterministic helpers
        ├── assets/            # Optional static templates or assets
        ├── tests/             # Optional automated verification tests
        ├── manifest.json      # Curated source registry (for skill-architect skills)
        └── upstream/          # Offline archival snapshots (for skill-architect diffs only)
```

## Installing Skills (Symlink)

Link any skill from `skills/<skill-name>` into your agent's global skills folder so local updates take effect immediately:

```bash
SKILL_NAME="skill-architect" # replace with any skill under skills/
REPO_DIR="$(pwd)"            # run from the root of this cloned repository

# Antigravity
mkdir -p ~/.gemini/config/skills
ln -sfn "$REPO_DIR/skills/$SKILL_NAME" ~/.gemini/config/skills/"$SKILL_NAME"

# Claude Code
mkdir -p ~/.claude/skills
ln -sfn "$REPO_DIR/skills/$SKILL_NAME" ~/.claude/skills/"$SKILL_NAME"

# Codex
mkdir -p ~/.codex/skills
ln -sfn "$REPO_DIR/skills/$SKILL_NAME" ~/.codex/skills/"$SKILL_NAME"

# GitHub Copilot
mkdir -p ~/.copilot/skills
ln -sfn "$REPO_DIR/skills/$SKILL_NAME" ~/.copilot/skills/"$SKILL_NAME"
```

## Validation & Continuous Integration

A single universal GitHub Actions workflow ([.github/workflows/ci.yml](.github/workflows/ci.yml)) automatically discovers and validates every skill added under `skills/` on every push and pull request:

1. Ensures pinned **NVIDIA SkillSpector `v2.14.0`** (`--no-llm`, Apache 2.0) via `uv 0.14.0`.
2. Verifies `skill-architect` statelessness and self-integrity (`--self`).
3. Runs `unittest` for every `skills/*/tests/` directory.
4. Runs full structural, curation, checksum, separation, and static security validation (`validate_skill.py`) on every `skill-architect`-generated skill (and `security_scan.py` on any manually authored skill).

To run local verification manually:

```bash
python3 skills/skill-architect/scripts/security_scan.py --ensure-deps
python3 skills/skill-architect/scripts/validate_skill.py --self skills/skill-architect
python3 -m unittest discover -s skills/skill-architect/tests -v
```

## License

Original files in this catalog are licensed under the [MIT License](LICENSE). Third-party curated skills preserved in `references/bundled/` and `upstream/` retain their respective original licenses.
