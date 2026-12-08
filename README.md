# Shared GitHub workflows

Reusable workflows for LittleBoxOfSunshine repositories.

## Rust

[The Rust workflow](.github/workflows/rust.yml) is based on the updated workflow
in [interruptible-polling PR #11](https://github.com/LittleBoxOfSunshine/interruptible-polling/pull/11),
at commit `6d9580f33060b4277f565287c48ddaaa9501a850`.
It checks formatting, Clippy, documentation, builds, tests, doctests, and
all-features code coverage on Ubuntu with stable Rust, then uploads coverage to
Codecov. The caller must contain a Rust project at the repository root.

Add the following workflow to a calling repository:

```yaml
name: Rust

on:
  push:
    branches: [ "main" ]
  pull_request:
    branches: [ "main" ]

permissions:
  contents: read

jobs:
  rust:
    uses: LittleBoxOfSunshine/.github/.github/workflows/rust.yml@main
    secrets:
      CODECOV_TOKEN: ${{ secrets.CODECOV_TOKEN }}
```

Configure a `CODECOV_TOKEN` Actions secret in each calling repository. Coverage
upload failures fail the job, matching the source workflow. Fork pull requests
and Dependabot pull requests normally do not receive Actions secrets, so the
token-based upload cannot be relied on for those runs. Do not use
`pull_request_target` to run untrusted pull request code with secrets.

Using `@main` automatically picks up shared workflow updates. Pin the workflow
to a full commit SHA instead if callers require an immutable version.

This repository does not run the Rust workflow itself: `workflow_call` runs it
against the calling repository's checkout, not this repository.
