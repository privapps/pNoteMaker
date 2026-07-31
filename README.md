# pNoteMaker

Offline encryption and PrivateBin paste utilities.

Two implementations of the same format:
- **Python** (`cli.py`) — full feature set: `encrypt`, `decrypt`, `publish`
- **Rust** (`rust/`) — single self-contained binary: `encrypt`, `decrypt` (no `publish`)

Both are wire-compatible: files encrypted by one decrypt in the other, and both interoperate with PrivateBin v2 servers.

## Setup

```bash
uv sync
```

## Usage

### Encrypt (offline, no server)

Combine multiple files into a PrivateBin v2 encrypted JSON file:

```bash
uv run cli.py encrypt file1.txt file2.txt
uv run cli.py encrypt file1.txt file2.txt -p mypassword
uv run cli.py encrypt file1.txt file2.txt -t "My Title" -d "Description"
uv run cli.py encrypt file1.txt file2.txt -n "Secret" -n "Config"
uv run cli.py encrypt file1.txt file2.txt -k <base58-key>
```

Or encrypt all files in a folder:

```bash
uv run cli.py encrypt -f /path/to/folder
uv run cli.py encrypt -f /path/to/folder -p mypassword
uv run cli.py encrypt -f /path/to/folder -t "My Title" -d "Description"
```

- `-p` — optional password
- `-t` — title metadata (defaults to folder name when using `-f`)
- `-d` — description metadata
- `-n` — record name per file (repeatable; defaults to filename without extension)
- `-k` — symmetric key for encryption (base58-encoded; auto-generated if omitted)
- `-f` — folder to encrypt (mutually exclusive with file arguments)

When using `-f`, files are sorted alphabetically by filename. Non-markdown files are automatically wrapped in code blocks with language hints based on file extension.

File names are transformed: underscores become spaces and whitespace is trimmed.

Outputs `<key>.json` and prints the symmetric key to stdout.

### Decrypt (offline, no server)

Decrypt an encrypted JSON file:

```bash
uv run cli.py decrypt <key>.json
uv run cli.py decrypt <key>.json -k <key>
uv run cli.py decrypt <key>.json -p mypassword
```

Outputs decrypted content as pretty JSON.

#### Reconstruct original files

```bash
uv run cli.py decrypt <key>.json -o ./out
```

Reverts `encrypt --folder` by writing individual files back to disk.

- `-o` — output directory; if a title exists in the metadata, files go into a `<title>` subfolder within it.
- Output filenames are prefixed with their one-based record order using at least two zero-padded digits (for example, `01_script.py`, `02_config.yaml`, …). The numeric width expands as needed for more than 99 records, so lexicographic filename order matches the original record order.
- `/` and `\` in titles and record names are replaced with `_`, so decryption does not create nested directories.
- Non-markdown files that were wrapped in ```` ```lang ```` blocks are unwrapped and restored to their original extension.
- Markdown files stay as `.md`.
- Dates from the encrypted data are printed to stdout (one line per file: `name`, `date`, `path`) but never written into the files themselves.
- Duplicate record names remain uniquely indexed after the order prefix (for example, `01_script.py`, `02_script-1.py`, `03_script-2.py`).

### Publish to PrivateBin server

Publish an encrypted file to a PrivateBin server, returns a Notebook-lite URL:

```bash
uv run cli.py publish -f <key>.json
uv run cli.py publish -f <key>.json --server https://my-server.com/
uv run cli.py publish -f <key>.json --expiry 1week --burn-after-read
```

## Rust binary

A single self-contained binary (`pNoteMaker`) implementing `encrypt` and `decrypt`. No Python runtime or installs required — the decrypted output, filename conventions, and wire format are identical to the Python version.

### Build

```bash
cd rust
make build
# binary at target/release/pNoteMaker
```

### Usage

All `encrypt`/`decrypt` flags match the Python CLI (`-p`, `-t`, `-d`, `-n`, `-k`, `-f`, `-o`). The `publish` command is not implemented in the Rust binary.

```bash
./target/release/pNoteMaker encrypt file1.txt file2.txt -t "My Title"
./target/release/pNoteMaker encrypt -f /path/to/folder -p mypassword
./target/release/pNoteMaker decrypt <key>.json
./target/release/pNoteMaker decrypt <key>.json -p mypassword -o ./out
```

## Tests

Python:

```bash
uv run pytest test_util.py -v
```

Rust:

```bash
cd rust
make test
make check   # clippy + fmt
```
