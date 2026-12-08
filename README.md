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

Configure a `CODECOV_TOKEN` Actions secret in each calling repository that uploads
coverage. Coverage upload failures fail the job, matching the source workflow.
Fork pull requests and Dependabot pull requests normally do not receive Actions secrets, so the
token-based upload cannot be relied on for those runs. Do not use
`pull_request_target` to run untrusted pull request code with secrets.

### Options

All inputs are optional booleans:

| Input | Default | Behavior |
| --- | --- | --- |
| `coverage` | `true` | Install cargo-llvm-cov and generate all-features coverage. |
| `upload-coverage` | `true` | Upload coverage to Codecov when `coverage` is also enabled. |
| `nightly-format` | `false` | Install nightly rustfmt and run the caller's `cargo +nightly format` alias instead of `cargo fmt --check`. Requires a `format` alias in Cargo configuration. |
| `sccache` | `false` | Enable sccache using GitHub's v2 cache service, except for release and manually dispatched runs. |

Set `upload-coverage: false` to retain local coverage generation without Codecov.
Set `coverage: false` to skip both coverage generation and upload. Neither case
requires passing `CODECOV_TOKEN`. For example:

```yaml
jobs:
  build:
    uses: LittleBoxOfSunshine/.github/.github/workflows/rust.yml@main
    with:
      coverage: false
      sccache: true
```

The shared checks include tests in Clippy and the build, all-features docs, and
explicit all-features doctests. Repositories migrating from simpler build/test
workflows gain those checks even when coverage is disabled.

## Rust Valgrind

[The Valgrind workflow](.github/workflows/rust-valgrind.yml) runs default-feature
tests under Valgrind using `cargo-valgrind` on Ubuntu. It has no inputs or secrets.
Call it alongside Rust CI; use `needs` to keep memory checks after the normal
checks, as in CacheBrowns' original workflow:

```yaml
jobs:
  build:
    uses: LittleBoxOfSunshine/.github/.github/workflows/rust.yml@main
    with:
      upload-coverage: false
  valgrind:
    needs: build
    uses: LittleBoxOfSunshine/.github/.github/workflows/rust-valgrind.yml@main
```

## Versioning

Using `@main` automatically picks up shared workflow updates. Pin the workflow
to a full commit SHA instead if callers require an immutable version.

This repository does not run the Rust workflow itself: `workflow_call` runs it
against the calling repository's checkout, not this repository.
