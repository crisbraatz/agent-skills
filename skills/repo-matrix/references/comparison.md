# Comparison guide

## Evidence

- Identify the provider from a trusted host mapping or a verified provider response. Git alone cannot tell you whether a review or a passing build is mandatory. Use the provider's current API for the installed edition. Use existing credentials only for the host they belong to. Do not send private repository names to public search engines.
- Read repository metadata, effective policies, matching patterns, inheritance, exemptions and default branch files. Follow pagination and distinguish total counts from a first page. Keep open issues separate from pull requests. Check the commit or ref each workflow belongs to.
- Prefer remote default-branch files at the observed commit. If only local Git is available, use committed objects from HEAD, label the scope and leave hosted settings unknown. Count local branches and tags separately. Do not infer an upstream count from remote-tracking refs. An empty repository can have policies without any commits.
- Keep configuration separate from execution. A CI file, a badge, a successful run and a required check establish different facts. A policy in a guide is not evidence of enforcement. Compare documented intent with live rules only if both can be verified.
- Do not reveal secret values, private identities, incident details, credentials, raw logs or local absolute paths. Report aggregate counts and role names. If an endpoint fails, retain the verified cells from other sources.

## Provider mapping

Use the native terms when translating would hide a difference. Read the rows below through each provider's own interfaces.

- **GitHub** — repository settings, effective branch rules, classic protections, repository and inherited rulesets, tag rules, merge methods, Actions permissions, environments, releases and security settings. Check ruleset enforcement and bypass actors. Count pull requests separately from issues returned by the issues endpoint.
- **GitLab** — project feature access levels, protected branches and tags, allowed push and merge roles, merge request approval rules, successful-pipeline and resolved-thread requirements, group policies, CI/CD settings, protected environments and releases. Preserve the full subgroup path when resolving the project ID.
- **Bitbucket** — distinguish Cloud from Data Center. Read workspace or project settings, repository branch restrictions, branching model, merge checks, default reviewers, Pipelines or connected builds, deployments and issue tracker. Distinguish advisory checks from enforced checks.
- **Azure DevOps** — resolve organization, project and repository. Inspect scoped branch policies, build validation, required reviewers, effective ref permissions including bypass and force push, Pipelines and environment approvals. Label Boards and wiki settings at their actual project scope.
- **Other hosts** — use documented equivalents for the detected server, including Forgejo or Gitea. Keep provider-specific features on their own rows. Never infer a feature is disabled merely because another provider uses a different name.

## Matrix coverage

Use separate rows for independent settings. Include all relevant categories. Omit a row only if it is inapplicable to every selection. Split out additional protected branches or tag patterns when their policies differ.

| Category | Rows to inspect |
|---|---|
| Overview | Provider, visibility, default branch, license, archive and template status, forks, maintainers, branch and tag counts, releases, open issues and open changes |
| Features | Issues, pull or merge requests, wiki, projects or boards, discussions, static pages, CI availability |
| Branches | Active rulesets or policies, targets, classic and inherited protections, direct pushes, required changes through review, force pushes, deletion, bypass roles, signatures, linear history and merge queue |
| Reviews and merges | Approval count, code owners, last-push approval, stale review dismissal, resolved discussions, current base requirement, who may open changes, merge commit, squash, rebase, auto-merge, branch deletion, update suggestions and web sign-off |
| Required checks | Count and exact names per target, source app, conditional jobs and aggregate gates. Count an aggregate gate once. Show job coverage separately when verified |
| Tags and releases | Patterns, creation, updates, deletion, force pushes, exemptions, immutable release setting, actual immutable release count, trigger and publication destination |
| Security | Secret scanning, push protection, validity checks, pattern coverage, dependency alerts, security fixes, scheduled version updates, private reporting and code scanning |
| CI and deployment | Enabled workflows, allowed actions, immutable references required versus observed, token permissions, fork approvals, retention, triggers, environments, allowed refs, reviewers, self-approval and deployment status |
| Community | README, license, changelog, security, contribution, conduct, support, accessibility, ownership, repository guide, issue and change templates, dependency bot configuration |
| Policy details | Link each active rule when safe. Show exact targets, exceptions and meaningful differences between documented and effective settings |

A repository with no tag rules still has a measurable tag policy. Show “No matching rule” for verified absence and “N/A” for the bypass list of a nonexistent rule. Do not conflate tag protection with release immutability, or deployment approval with merge approval.
