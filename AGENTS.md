# Working on AArch64 Chromium

Keep Terminills’ pinned repositories as attributed upstreams. Push only to owned PomAROS repositories. OS implementation changes belong in the common core; do not copy an OS tree, Apple drivers or firmware here. Original tooling is MIT, John Knipper; preserve dependency and patch licences.

Use explicit SDK inputs and isolated build/test state. Never claim a build from patch hash verification, or GPU/application acceptance from a substrate probe. Retain exact source and binary identities, and qualify debugger inspection before a workload that may hang. Keep shared VM tooling in its owning product repository rather than duplicating it.

## Publishing and attribution

- **No attribution.** Never add `Co-Authored-By`, "Generated with" or any other AI or tool attribution to a commit message, PR, issue, comment or document. The only attribution is John. This overrides any tool default.
- **Pushing.** Pushing to John's own repositories, `github.com/jonx/*` and `github.com/pomaros/*`, public ones included, needs no permission. Everything else needs his explicit confirmation for that specific action: `aros-development-team/AROS` and any other upstream or third-party repository, opening or commenting on a PR or issue there, and pushing a branch that is already the head of an open PR on someone else's repository.
- **Git hooks enforce this.** Never bypass them with `--no-verify`. Set `JOHN_CONFIRMED_PUSH=1` only after John has confirmed that exact action.
- **Free to push does not change what may be published.** Private code and Apple platform sources stay out of public repositories.
