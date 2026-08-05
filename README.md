# pNoteMaker

Offline encryption and decryption utilities for the PrivateBin v2 wire format. The repository contains two implementations:

- `python/` — the packaged Python implementation. It provides `encrypt` and `decrypt`.
- `rust/` — the standalone Rust implementation. It provides `encrypt` and `decrypt`.

The implementations are wire-compatible: a JSON paste encrypted by one implementation can be decrypted by the other.

## Migration from the old layout

The Python project is no longer at repository root. There are no root-level Python compatibility modules or duplicate Python entry points.

| Old command/location | New command/location |
| --- | --- |
| Root `pyproject.toml`, `uv.lock`, and Python modules | `python/pyproject.toml`, `python/uv.lock`, and `python/pnotemaker/` |
| `uv sync` from repository root | `cd python && uv sync --locked` |
| `uv run cli.py ...` | `cd python && uv run pNoteMaker ...` |
| `uv run pytest test_util.py -v` | `cd python && uv run pytest` |
| Rust project under `rust/` | Unchanged: `rust/` |

Run Python commands from `python/` unless a command explicitly supplies a project path. Run Rust commands from `rust/`.

## Prerequisites and setup

Python requires 3.11 or newer. Install [uv](https://docs.astral.sh/uv/) and a stable Rust toolchain with Cargo. `make` is optional; the Rust `Makefile` provides convenience targets.

From the repository root:

```bash
cd python
uv sync --locked
uv run pNoteMaker --version
```

`uv sync --locked` installs the locked runtime and development dependencies and creates the project environment. The command is intentionally run in `python/`; do not run it from the repository root.

## Python CLI

The installed console command is `pNoteMaker`. The Python implementation has two subcommands: `encrypt` and `decrypt`. Both commands operate offline; the CLI does not upload encrypted files to a server.

### Encrypt

Encrypt one or more files offline. The command writes `<base58-key>.json` in the current directory and prints the base58 key to stdout.

```bash
cd python
uv run pNoteMaker encrypt notes.md config.yaml
uv run pNoteMaker encrypt notes.md -p 'correct horse battery staple'
uv run pNoteMaker encrypt notes.md -t 'My Notes' -d 'Private notes'
uv run pNoteMaker encrypt notes.md -n 'Secret Notes'
uv run pNoteMaker encrypt notes.md -k <base58-key>
```

To encrypt every regular file in a directory:

```bash
cd python
uv run pNoteMaker encrypt --folder /path/to/notes
uv run pNoteMaker encrypt -f /path/to/notes -p 'correct horse battery staple' -t 'My Notes'
```

Options:

- `-p, --password` — optional password.
- `-t, --title` — paste title; folder mode defaults to the folder name.
- `-d, --description` — paste description.
- `-n, --name` — record name; repeat once per input file.
- `-k, --key` — base58 symmetric key; one is generated when omitted.
- `-f, --folder` — encrypt regular files from a folder; mutually exclusive with positional files.

Folder entries are sorted by transformed filename. Non-Markdown files are wrapped in fenced code blocks with an extension language hint. Underscores in names become spaces and surrounding whitespace is trimmed.

### Decrypt

Without `-o`, decrypt and print the paste as pretty JSON. When `-k` is omitted, the key is inferred from the encrypted filename stem.

```bash
cd python
uv run pNoteMaker decrypt <base58-key>.json
uv run pNoteMaker decrypt <base58-key>.json -k <base58-key> -p 'correct horse battery staple'
```

Use `-o` to reconstruct the files produced by folder encryption:

```bash
cd python
uv run pNoteMaker decrypt <base58-key>.json -o ./out
```

Reconstruction creates a title subdirectory when the paste has a title, prefixes files with their one-based record order (`01_`, `02_`, …), widens the prefix for 100 or more records, flattens `/` and `\\` in names, preserves Markdown as `.md`, and unwraps fenced non-Markdown content back to its hinted extension. Dates are printed with each reconstructed path but are not written into files. Duplicate names receive `-1`, `-2`, and so on.

## Rust CLI

The Rust project is independent of Python and produces one self-contained `pNoteMaker` binary. It has the same offline `encrypt` and `decrypt` command surface as Python; neither CLI has a server-upload command.

### Build, test, and check

From the Rust project directory:

```bash
cd rust
cargo build --release --locked
cargo test --all-targets --all-features --locked
cargo fmt --check
cargo clippy --all-targets --all-features -- -D warnings
```

The equivalent Make targets in the current `rust/Makefile` are:

```bash
cd rust
make build
make test
make check
```

The release binary is `rust/target/release/pNoteMaker`.

### Encrypt and decrypt

The Rust `encrypt` and `decrypt` flags match the Python offline commands (`-p`, `-t`, `-d`, `-n`, `-k`, `-f`, and `-o`):

```bash
cd rust
./target/release/pNoteMaker encrypt notes.md config.yaml
./target/release/pNoteMaker encrypt --folder /path/to/notes -p 'correct horse battery staple'
./target/release/pNoteMaker decrypt <base58-key>.json
./target/release/pNoteMaker decrypt <base58-key>.json -p 'correct horse battery staple' -o ./out
```

Rust writes `<base58-key>.json` and prints the generated key in the same way as Python. Server uploads are outside the CLI contract.

## Versioning and tags

Both CLIs use the standard top-level `--version` option:

```bash
cd python
uv run pNoteMaker --version

cd ../rust
./target/release/pNoteMaker --version
```

The output format is `pNoteMaker X.Y.Z`.

### Python version rules

The Python package is configured to use `hatch-vcs` and recognizes only Git tags matching `vMAJOR.MINOR.PATCH` (for example, `v1.2.3`). The `only-version` scheme and `no-local-version` setting ensure that an untagged checkout falls back exactly to `0.0.1`; generated `python/pnotemaker/_version.py` is build metadata and must not be edited by hand.

A clean untagged build and CLI invocation report `0.0.1`. A temporary clean checkout tagged `v1.2.3` produced `pnotemaker-1.2.3` wheel and source distribution, confirming tag-derived resolution.

### Rust version rules

The Rust manifest currently declares `0.0.1`, and Clap reports that Cargo version. Therefore an untagged checkout and the initial `v0.0.1` release report `0.0.1` from both CLIs:

```text
pNoteMaker 0.0.1
```

For each later successful push to `main`, the release workflow selects the latest valid `vMAJOR.MINOR.PATCH` tag and increments only its patch component. During the release build it temporarily synchronizes the Rust manifest and lockfile to that tag version, so the Python and Rust artifacts report the same version. The temporary generated changes are never committed to the source tree.

## Automated releases

The release workflow is started only by a successful CI workflow run for a push to `main`. Pull requests and pushes to other branches run CI but do not create releases. CI is read-only; the release job is the only job with `contents: write` permission.

For the pushed commit, the workflow:

1. Reuses an existing annotated valid tag on that commit, or creates an annotated tag with the `GITHUB_TOKEN`.
2. Uses `v0.0.1` when no valid version tag exists; otherwise increments only the patch component of the latest valid `vMAJOR.MINOR.PATCH` tag.
3. Builds one Python wheel and one Python source distribution.
4. Builds Rust archives for exactly these five targets:
   - `x86_64-unknown-linux-gnu`
   - `aarch64-unknown-linux-gnu`
   - `x86_64-apple-darwin`
   - `aarch64-apple-darwin`
   - `x86_64-pc-windows-msvc`
5. Uses `.tar.gz` for the four Unix targets and `.zip` for the Windows target. Each archive contains the target's `pNoteMaker` executable (`pNoteMaker.exe` in the Windows archive) and a `python/` directory containing the two Python distributions.
6. Creates or reuses a GitHub Release with generated notes and uploads the Python distributions, all five Rust archives, and `SHA256SUMS`.

The release asset names follow these patterns:

```text
pnotemaker-<version>-py3-none-any.whl
pnotemaker-<version>.tar.gz
pNoteMaker-<target>.tar.gz       # Unix targets
pNoteMaker-<target>.zip          # Windows target
SHA256SUMS
```

`SHA256SUMS` contains one SHA-256 line for every release wheel, source distribution, and Rust archive. Verify assets after downloading:

```bash
sha256sum -c SHA256SUMS
python3 tools/verify_release_assets.py /path/to/downloaded-assets <version>
```

The standard-library verifier requires exactly the two Python distributions, all five target archives, and `SHA256SUMS`; it opens every archive, checks each expected executable is a regular non-empty file (and that Unix executables have an executable mode), and checks that every Rust archive contains both Python distributions as regular non-empty files under its `python/` path. The `<version>` argument is the release version without the leading `v` (for example, `0.0.1`).

For a hosted release, the read-only helper checks the tag ref, release state, exact asset set, checksums, and archive payloads in one command:

```bash
python3 tools/verify_hosted_release.py v<version> --repo OWNER/REPO --output release-assets
```

`--repo` and `--output` are optional; the default output directory is `release-assets`, and it must be empty if it already exists. This requires an authenticated `gh` CLI with permission to view the repository and download release assets. The helper only performs API reads, release viewing, and downloading—it never reruns workflows or creates, uploads, or pushes anything. A successful run verifies the currently hosted tag, release, and assets, but does **not** prove workflow rerun/idempotency behavior; that still requires the separate rerun check below.

Release jobs are serialized by workflow concurrency. A rerun detects and verifies an existing annotated tag and reuses an existing GitHub Release; uploads use `--clobber` rather than creating duplicate assets. The release job waits for every Python and Rust target build, so a failed target prevents creation of an incomplete release.

Cross-target toolchains and hosted runners are provisioned by GitHub Actions. A local machine may not be able to reproduce every target archive; in that case verify the workflow matrix and validate the host build locally rather than silently omitting a target.

### Hosted release verification

This is a maintainer handoff for the remaining hosted release criterion; it is not a local execution report. These steps have **not** been executed in this environment. They require permission to push to `main`, GitHub-hosted Actions runners, and GitHub credentials that can view workflow runs, download release assets, and rerun the release workflow.

1. Push the reviewed change to `main` (or merge it there). For a direct push, use the repository's normal protected-branch procedure; the release trigger must see a push event on `main`:

   ```bash
   git push origin HEAD:main
   ```

2. In the repository's **Actions** tab, open the CI run for that exact `main` push. Confirm that the CI workflow concludes successfully, including its Python and Rust verification, test, and build steps. Do not proceed to release verification if CI is failed or cancelled.

3. Open the `Release` workflow run started by the successful `workflow_run` event and wait for it to finish. Confirm that the run succeeds and that the Rust matrix has exactly these five successful `Build Rust <target>` jobs (not merely that the parent matrix is present):

   - `x86_64-unknown-linux-gnu`
   - `aarch64-unknown-linux-gnu`
   - `x86_64-apple-darwin`
   - `aarch64-apple-darwin`
   - `x86_64-pc-windows-msvc`

   Also confirm that the release job's asset-verification step succeeds before publication.

4. From the resulting GitHub Release, download every release asset into a clean directory: the wheel, source distribution, all five target archives, and `SHA256SUMS`. With `<version>` set to the release version without its leading `v`, verify the checksums and archive shape from the repository root:

   ```bash
   TAG=v<version>
   rm -rf release-assets
   mkdir release-assets
   gh release download "$TAG" --dir release-assets

   cd release-assets
   sha256sum -c SHA256SUMS
   cd ..
   python3 tools/verify_release_assets.py release-assets <version>
   ```

   The `gh` command may be replaced with the GitHub Release web UI, but the downloaded directory must contain exactly the assets for this release. Both commands must pass; the verifier checks the executable, regular-file, and Python-payload requirements in every archive.

5. Inspect the archive listings and confirm these executable and payload paths for all five target archives. The four Unix archives use the target directory prefix shown below; the Windows archive is rooted at the paths shown below.

   - `pNoteMaker-x86_64-unknown-linux-gnu.tar.gz`: executable `pNoteMaker-x86_64-unknown-linux-gnu/pNoteMaker`; payloads `pNoteMaker-x86_64-unknown-linux-gnu/python/pnotemaker-<version>-py3-none-any.whl` and `pNoteMaker-x86_64-unknown-linux-gnu/python/pnotemaker-<version>.tar.gz`.
   - `pNoteMaker-aarch64-unknown-linux-gnu.tar.gz`: executable `pNoteMaker-aarch64-unknown-linux-gnu/pNoteMaker`; payloads `pNoteMaker-aarch64-unknown-linux-gnu/python/pnotemaker-<version>-py3-none-any.whl` and `pNoteMaker-aarch64-unknown-linux-gnu/python/pnotemaker-<version>.tar.gz`.
   - `pNoteMaker-x86_64-apple-darwin.tar.gz`: executable `pNoteMaker-x86_64-apple-darwin/pNoteMaker`; payloads `pNoteMaker-x86_64-apple-darwin/python/pnotemaker-<version>-py3-none-any.whl` and `pNoteMaker-x86_64-apple-darwin/python/pnotemaker-<version>.tar.gz`.
   - `pNoteMaker-aarch64-apple-darwin.tar.gz`: executable `pNoteMaker-aarch64-apple-darwin/pNoteMaker`; payloads `pNoteMaker-aarch64-apple-darwin/python/pnotemaker-<version>-py3-none-any.whl` and `pNoteMaker-aarch64-apple-darwin/python/pnotemaker-<version>.tar.gz`.
   - `pNoteMaker-x86_64-pc-windows-msvc.zip`: executable `pNoteMaker.exe`; payloads `python/pnotemaker-<version>-py3-none-any.whl` and `python/pnotemaker-<version>.tar.gz`.

   For a direct listing review, run `tar -tzf release-assets/<archive>.tar.gz` for each Unix archive and `unzip -l release-assets/pNoteMaker-x86_64-pc-windows-msvc.zip` for Windows, then compare every listed path with the five entries above.

6. Exercise idempotency after the first release exists. Use **Re-run all jobs** for the same `Release` workflow run, or retry its failed release job without pushing a second commit. In the rerun logs, confirm that the prepare job reports `Reusing annotated tag v<version>` and that the tag still points to the original `main` commit. Confirm that the same GitHub Release is reused rather than a second release being created, and that uploads replace the same names rather than adding duplicates. The release page should still contain exactly one each of the two Python distributions, five target archives, and `SHA256SUMS`; this can be checked with `gh release view "$TAG" --json assets --jq '.assets[].name' | sort` and by verifying there is no duplicate filename. A successful idempotent rerun is the hosted evidence for the tag/release reuse criterion.

## Compatibility check

To check both directions, encrypt with one implementation and decrypt the resulting JSON with the other. The key is part of the generated filename, so keep the `<base58-key>.json` name unchanged:

```bash
# Python encrypt -> Rust decrypt
cd python
KEY="$(uv run pNoteMaker encrypt /absolute/path/to/notes.md)"
cp "${KEY}.json" /tmp/pnotemaker-python.json
cd ../rust
./target/release/pNoteMaker decrypt /tmp/pnotemaker-python.json -k "$KEY"

# Rust encrypt -> Python decrypt
cd ../rust
KEY="$(./target/release/pNoteMaker encrypt /absolute/path/to/notes.md)"
cp "${KEY}.json" /tmp/pnotemaker-rust.json
cd ../python
uv run pNoteMaker decrypt /tmp/pnotemaker-rust.json -k "$KEY"
```

For folder reconstruction, use `-o` with either implementation and compare the ordered `01_`, `02_`, … files and their contents. The removed `publish` command is rejected by both CLIs; invalid Python inputs return a non-zero exit status with an error object.

## Python and Rust verification commands

Python packaging and regression checks:

```bash
cd python
uv sync --locked
uv run pytest
uv build
```

Rust checks and release build:

```bash
cd rust
cargo fmt --check
cargo clippy --all-targets --all-features -- -D warnings
cargo test --all-targets --all-features --locked
cargo build --release --locked
```

These commands exercise the dedicated layouts without relying on removed root-level Python files.
