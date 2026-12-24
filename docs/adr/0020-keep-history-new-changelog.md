# 0020. Keep the git history, but start a new changelog

Status: Accepted · 2026-12-24

## Context
The repo has django-compressor's commits since 2009, and `docs/changelog.md` had its versions below 0.1.0. That
looked like a version downgrade, and described releases that dj-cinch never had.

## Decision
- Keep all commits. `git blame` explains the old code, and the authors keep their credit.
- Start the changelog at 0.1.0, as the differences from django-compressor, and link to upstream's changelog for
  the rest. Bugs that only existed in the fork before its first release aren't listed.

## Alternatives
- **Start with one new commit and a force push.** It saves 2 MB, but breaks links to commits, and existing
  branches and clones.
- **Keep the old versions in the changelog.** They are in upstream's changelog, and the rename broke the links in
  our copy.

## Consequences
- GitHub counts django-compressor's commits and contributors as ours.
