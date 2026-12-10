# Shared GitHub workflows

Reusable workflows for LittleBoxOfSunshine repositories.

## Rust

[The Rust workflow](.github/workflows/rust.yml) checks formatting, Clippy, documentation, builds, tests, doctests, and
all-features code coverage on Ubuntu with stable Rust, then uploads coverage to
Codecov. Default-feature tests run with `cargo nextest run`; all-features coverage
uses `cargo llvm-cov nextest`. Doctests still use `cargo test --doc --all-features`
because nextest does not run doctests. The caller must contain a Rust project at
the repository root; the workflow installs nextest automatically.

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
The shared workflow automatically skips Codecov uploads for fork pull requests
and runs triggered by `dependabot[bot]`, which normally cannot access Actions
secrets. Coverage generation still runs when `coverage` is enabled. Callers do
not need their own event-based `upload-coverage` expression. Uploads remain
enabled for other runs, including same-repository pull requests, so their
`CODECOV_TOKEN` must be configured. Do not use
`pull_request_target` to run untrusted pull request code with secrets.

### Options

All inputs are optional. `apt-packages` is a string; the other inputs are booleans:

| Input | Default | Behavior |
| --- | --- | --- |
| `apt-packages` | `""` | Install whitespace-separated Ubuntu package names before Rust checks. Empty skips installation. |
| `coverage` | `true` | Install cargo-llvm-cov and generate all-features coverage. |
| `upload-coverage` | `true` | Upload coverage when `coverage` is enabled, except for fork pull requests and Dependabot-triggered runs. |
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

### Additional system packages

Use `apt-packages` when a Rust dependency needs native development libraries.
For example, Climate-Shark's `serialport` dependency needs `libudev-dev` on Ubuntu:

```yaml
jobs:
  build:
    uses: LittleBoxOfSunshine/.github/.github/workflows/rust.yml@main
    with:
      apt-packages: libudev-dev
    secrets:
      CODECOV_TOKEN: ${{ secrets.CODECOV_TOKEN }}
```

Separate multiple names with spaces or YAML folded-block whitespace. Only plain
package names containing lowercase letters, digits, `+`, `.`, and `-` are
accepted, starting with a lowercase letter or digit. Options, version constraints,
and shell commands are not supported. The workflow runs `apt-get update` and
installs the packages with `--no-install-recommends` on the same runner as the
Rust checks. Invalid input or an installation failure fails the job.

## Rust Valgrind

[The Valgrind workflow](.github/workflows/rust-valgrind.yml) runs default-feature
tests with nextest under Valgrind using `cargo valgrind nextest run` on Ubuntu.
`cargo-valgrind` supplies the Cargo target runner that nextest uses to execute
each test under Valgrind. It has no inputs or secrets.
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

## Rust ruleset controller

[The fleet workflow](.github/workflows/ruleset-fleet.yml) uses
[GitHub Settings as Code](https://github.com/Vivswan/github-settings-as-code/blob/main/docs/operate/multi-repo.md)
to distribute the shared ruleset JSON files from this controller to enrolled
Rust repositories owned by the same account. The action is pinned to an
immutable v3 commit.

The shared policies on current upstream `main` are:

- `main-history`: prevent deletion and force pushes to `main`.
- `main-pull-requests`: require squash-merged pull requests, code-owner review,
  and resolved review threads, with zero required approving reviews.

These policies target `main`, not an arbitrary default branch. The controller
does not distribute CODEOWNERS files or configure required CI status checks.
Configure CODEOWNERS in each target if code-owner review is needed.

### Enrollment and credentials

1. Make sure this checkout includes the shared `.github/rulesets/*.json` files
   from current `main` before publishing the fleet workflow.
2. Create a fine-grained personal access token owned by this repository's owner.
   Grant access to the intended targets with **Contents: read** and
   **Administration: write** (Metadata read is automatic). Ruleset availability
   for private repositories depends on the account's GitHub plan.
3. Store the token as the `FLEET_TOKEN` Actions secret in this controller
   repository, not in each target. The workflow's `GITHUB_TOKEN` cannot administer
   other repositories. The workflow verifies the PAT's owner before discovery.
4. Add the `rust-rulesets` topic to each Rust repository you want to enroll.
   This is an explicit opt-in, not automatic language detection: the action has
   no primary-language filter. Archived repositories, forks, and this `.github`
   controller are excluded. The PAT must have access to every enrolled target.
5. Run **Rust ruleset fleet** manually with `mode: check` and review the Actions
   summary. Drift intentionally fails the check without changing repository
   settings. Then run with `mode: apply` to distribute the policies.

The workflow runs only on manual dispatch and defaults to `check`. After changing
the policies or enrolling another repository, dispatch it again to check and
apply. Token expiry, missing permissions, and per-repository failures fail the
run rather than being silently ignored. No cross-repository secret is used on
pull requests.

### Defaults and repository overrides

The workflow converts the shared JSON files into one temporary settings document;
there is no second checked-in copy of the policies. Only the `rulesets` section
is processed, and unrelated live rulesets are retained. Matching ruleset names
are updated, so review existing rulesets and bypass actors before applying.
Renaming or removing a shared ruleset does not delete the old live ruleset;
retire it explicitly in the affected repositories.

The document is a **fallback, not a merge**. An enrolled repository without
`.github/settings.yml` receives the shared policies. If that file exists on its
default branch, its own `rulesets` section is used instead, even if it is empty
or absent; it does not inherit the controller policies. Keep targets without a
settings file for centralized defaults, or intentionally maintain their complete
ruleset overrides there. Check mode reports which targets receive the defaults.
Private target details remain redacted in public workflow logs and summaries.

## Dependabot

[Dependabot configuration](.github/dependabot.yml) groups weekly updates into
one pull request per ecosystem: GitHub Actions and Cargo. This configuration is
not inherited by repositories calling the shared workflows; copy it into each
repository's `.github/dependabot.yml` to use the same grouping there.

## Versioning

Using `@main` automatically picks up shared workflow updates. Pin the workflow
to a full commit SHA instead if callers require an immutable version.

This repository does not run the Rust workflow itself: `workflow_call` runs it
against the calling repository's checkout, not this repository.
