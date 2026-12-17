# Agent Skills

A curated, open-source collection of reusable, project-agnostic skills following the [Agent Skills](https://agentskills.io/) specification (`SKILL.md` + progressive-disclosure `references/`).

Works across **Claude Code**, **OpenAI Codex**, **GitHub Copilot**, **OpenCode**, **Antigravity**, **Cursor**, **Windsurf**, **Cline**, **Roo Code**, **Kiro**, and any other tool that reads `~/.agents/skills/`.

## Skills

| Skill | Purpose |
|---|---|
| [`product-launch-kit`](skills/product-launch-kit/SKILL.md) | End-to-end engineering workflow to turn any software repository (and optional website/docs) into a localized promotional video (`4:5` + `16:9`), cover art, `.srt`/`.vtt` captions, short video-first LinkedIn launch posts, and an optional responsive website `<video>` embed. |
| [`repo-matrix`](skills/repo-matrix/SKILL.md) | Select local Git repositories and compare their hosting settings, rules, CI, security and community files in one English matrix with factual differences. |

## Install

### Option 1 — Via `npx skills` (universal)

```sh
npx skills add crisbraatz/agent-skills
```

### Option 2 — Clone & symlink locally

```sh
git clone https://github.com/crisbraatz/agent-skills.git
cd agent-skills
./scripts/install.sh
```

`install.sh` symlinks every skill in `skills/*` into `~/.agents/skills/` (never overwriting non-symlink directories you manage yourself). Pass `--uninstall` to remove symlinks created by this repository.

## Validate

```sh
./scripts/validate.sh
```

Checks YAML frontmatter (`name` matches directory, non-empty `description`), progressive-disclosure reference links, and shell script syntax.

## License

[MIT](LICENSE)
