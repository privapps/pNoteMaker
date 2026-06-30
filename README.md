# pNoteMaker

Offline encryption and PrivateBin paste utilities.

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
```

- `-p` — optional password
- `-t` — title metadata
- `-d` — description metadata
- `-n` — record name per file (repeatable; defaults to filename without extension)

Outputs `<key>.json` and prints the symmetric key to stdout.

### Decrypt (offline, no server)

Decrypt an encrypted JSON file:

```bash
uv run cli.py decrypt -f <key>.json
uv run cli.py decrypt -f <key>.json -k <key>
uv run cli.py decrypt -f <key>.json -p mypassword
```

Outputs decrypted content as pretty JSON.

### Publish to PrivateBin server

Publish an encrypted file to a PrivateBin server, returns a Notebook-lite URL:

```bash
uv run cli.py publish -f <key>.json
uv run cli.py publish -f <key>.json --server https://my-server.com/
uv run cli.py publish -f <key>.json --expiry 1week --burn-after-read
```

## Tests

```bash
uv run pytest test_util.py -v
```
