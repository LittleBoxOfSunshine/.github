# Shared GitHub configuration

Reusable workflows and repository rulesets for LittleBoxOfSunshine repositories.

## Repository rulesets

The JSON definitions in [`.github/rulesets/`](.github/rulesets/) require:

- Squash-only pull requests and resolved review conversations.
- Code-owner approval, with no administrator bypass.
- No force pushes or branch deletion, including by admins.

[`.github/CODEOWNERS`](.github/CODEOWNERS) assigns all files to
`@LittleBoxOfSunshine`. Authors cannot approve their own PRs; with only one code
owner, that owner's own PRs cannot satisfy required code-owner approval. Add an
eligible second owner or intentionally revise the policy before enabling it if
owner-authored PRs must merge.

The definitions target `refs/heads/main` and can be imported through GitHub's
ruleset settings. Storing them here does not apply them to this repository or
other repositories automatically. Deployment automation is deferred.

## Rust

[The Rust workflow](.github/workflows/rust.yml) checks formatting, Clippy, documentation, builds, tests, doctests, and
all-features code coverage on Ubuntu with stable Rust, then uploads coverage to
Codecov. The caller must contain a Rust project at the repository root.

### Formatting setup

Merge the alias from [`.cargo/config.toml`](.cargo/config.toml) into the calling
repository's `.cargo/config.toml` and check it in:

```toml
[alias]
format = "fmt -- --config normalize_comments=true --config imports_granularity=Crate --config group_imports=StdExternalCrate"
```

Run `cargo format` locally to apply formatting, or `cargo format --check` to run
the same check as CI. Formatting always uses this alias on stable Rust; there is
no formatting workflow input and no nightly toolchain dependency.

The CLI overrides normalize comments, merge imports at crate granularity, and
group standard-library, external-crate, and local imports. These options are
still marked unstable when read from `rustfmt.toml`; the Cargo alias supplies
them as CLI overrides instead so they take effect on stable rustfmt. A plain
`cargo fmt` does not use this alias; use `cargo format` for matching local and
CI behavior.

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
