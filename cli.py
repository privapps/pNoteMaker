#!/usr/bin/env python3
"""
CLI entry point for pNoteMaker
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
from argparse import ArgumentParser

from util import combine_files_to_json, encrypt_offline, decrypt_offline, decrypt_to_files, publish_encrypted


def main() -> None:
    parser = ArgumentParser(
        prog="pNoteMaker",
        description="Offline encryption and PrivateBin paste utilities",
    )

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Encrypt subcommand (offline)
    encrypt_parser = subparsers.add_parser("encrypt", help="Combine files and encrypt offline")
    encrypt_parser.add_argument("files", nargs="*", help="Files to combine and encrypt (mutually exclusive with -f/--folder)")
    encrypt_parser.add_argument("-f", "--folder", help="Folder to encrypt all files from (mutually exclusive with files)")
    encrypt_parser.add_argument("-p", "--password", default="", help="Optional password")
    encrypt_parser.add_argument("-t", "--title", default="", help="Title for the combined content")
    encrypt_parser.add_argument("-d", "--description", default="", help="Description for the combined content")
    encrypt_parser.add_argument("-n", "--name", action="append", default=[], help="Record name (repeat per file)")
    encrypt_parser.add_argument("-k", "--key", default="", help="Symmetric key for encryption (base58; auto-generated if omitted)")

    # Decrypt subcommand (offline)
    decrypt_parser = subparsers.add_parser("decrypt", help="Decrypt file offline")
    decrypt_parser.add_argument("file", help="Encrypted JSON file")
    decrypt_parser.add_argument("-k", "--key", default="", help="Decryption key (from filename if omitted)")
    decrypt_parser.add_argument("-p", "--password", default="", help="Password used during encryption")
    decrypt_parser.add_argument("-o", "--output", default=None, help="Output directory; reconstruct original files from decrypted data (reverts encrypt --folder)")

    # Publish subcommand (server)
    publish_parser = subparsers.add_parser("publish", help="Publish encrypted file to PrivateBin server")
    publish_parser.add_argument("-f", "--file", required=True, help="Encrypted JSON file to publish")
    publish_parser.add_argument("--server", help="PrivateBin server URL")
    publish_parser.add_argument("--expiry", default="1day", help="Expiration duration (default: 1day)")
    publish_parser.add_argument("--burn-after-read", action="store_true", help="Delete after first read")
    publish_parser.add_argument("--discussions", action="store_true", help="Enable discussions")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    try:
        if args.command == "encrypt":
            # Validate mutual exclusivity
            if args.files and args.folder:
                print("Error: Cannot specify both files and --folder", file=sys.stderr)
                sys.exit(1)
            if not args.files and not args.folder:
                print("Error: Must specify either files or --folder", file=sys.stderr)
                sys.exit(1)
            
            # Handle folder processing
            if args.folder:
                folder_path = pathlib.Path(args.folder)
                if not folder_path.exists():
                    raise FileNotFoundError(f"Folder not found: {args.folder}")
                if not folder_path.is_dir():
                    raise IOError(f"Not a directory: {args.folder}")
                
                # Collect files, sort alphabetically by filename
                files = []
                for entry in os.scandir(folder_path):
                    if entry.is_file():
                        files.append(entry.path)
                files.sort(key=lambda x: pathlib.Path(x).stem.replace("_", " "))
                
                # Process files
                file_paths = []
                names = []
                contents = []
                for file_path in files:
                    path = pathlib.Path(file_path)
                    content = path.read_text(encoding="utf-8")
                    
                    # Wrap non-md files in code blocks
                    if path.suffix.lower() != ".md":
                        # Get language hint from extension
                        ext = path.suffix.lower().lstrip(".")
                        lang = ext if ext else "text"
                        content = f"```{lang}\n{content}\n```"
                    
                    file_paths.append(file_path)
                    names.append(path.stem.replace("_", " ").strip())
                    contents.append(content)
                
                # Use folder name as title if no title provided
                title = args.title if args.title else folder_path.name.replace("_", " ").strip()
                
                combined = combine_files_to_json(
                    file_paths,
                    title=title,
                    description=args.description,
                    names=names,
                    contents=contents,
                )
            else:
                # Handle individual files
                combined = combine_files_to_json(
                    args.files,
                    title=args.title,
                    description=args.description,
                    names=args.name or None,
                )
            
            json_content = json.dumps(combined, indent=2)
            enc = encrypt_offline(json_content, password=args.password, key=args.key)
            output_path = f"{enc['key']}.json"
            pathlib.Path(output_path).write_text(enc["json"], encoding="utf-8")
            print(enc["key"])
            sys.exit(0)

        elif args.command == "decrypt":
            plaintext = decrypt_offline(args.file, key=args.key, password=args.password)
            parsed = json.loads(plaintext)
            if args.output:
                written = decrypt_to_files(parsed, args.output)
                records = parsed[0] if parsed and isinstance(parsed[0], list) else []
                for i, path in enumerate(written):
                    rec = records[i] if i < len(records) else {}
                    name = rec.get("name", "")
                    date = rec.get("date", "")
                    print(f"{name}\t{date}\t{path}")
                sys.exit(0)
            print(json.dumps(parsed, indent=2))
            sys.exit(0)

        elif args.command == "publish":
            result = publish_encrypted(
                args.file,
                expiry=args.expiry,
                burn_after_read=args.burn_after_read,
                discussions=args.discussions,
                server=args.server,
            )
            print(json.dumps(result, indent=2))
            sys.exit(0 if result["success"] else 1)

        else:
            parser.print_help()
            sys.exit(1)

    except Exception as e:
        print(json.dumps({"success": False, "error": str(e)}, indent=2))
        sys.exit(1)


if __name__ == "__main__":
    main()
