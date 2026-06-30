#!/usr/bin/env python3
"""
CLI entry point for pNoteMaker
"""

from __future__ import annotations

import json
import pathlib
import sys
from argparse import ArgumentParser

from util import combine_files_to_json, encrypt_offline, decrypt_offline, publish_encrypted


def main() -> None:
    parser = ArgumentParser(
        prog="pnotemaker",
        description="Offline encryption and PrivateBin paste utilities",
    )

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Encrypt subcommand (offline)
    encrypt_parser = subparsers.add_parser("encrypt", help="Combine files and encrypt offline")
    encrypt_parser.add_argument("files", nargs="+", help="Files to combine and encrypt")
    encrypt_parser.add_argument("-p", "--password", default="", help="Optional password")
    encrypt_parser.add_argument("-t", "--title", default="", help="Title for the combined content")
    encrypt_parser.add_argument("-d", "--description", default="", help="Description for the combined content")
    encrypt_parser.add_argument("-n", "--name", action="append", default=[], help="Record name (repeat per file)")

    # Decrypt subcommand (offline)
    decrypt_parser = subparsers.add_parser("decrypt", help="Decrypt file offline")
    decrypt_parser.add_argument("-f", "--file", required=True, help="Encrypted JSON file")
    decrypt_parser.add_argument("-k", "--key", default="", help="Decryption key (from filename if omitted)")
    decrypt_parser.add_argument("-p", "--password", default="", help="Password used during encryption")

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
            combined = combine_files_to_json(
                args.files,
                title=args.title,
                description=args.description,
                names=args.name or None,
            )
            json_content = json.dumps(combined, indent=2)
            enc = encrypt_offline(json_content, password=args.password)
            output_path = f"{enc['key']}.json"
            pathlib.Path(output_path).write_text(enc["json"], encoding="utf-8")
            print(enc["key"])
            sys.exit(0)

        elif args.command == "decrypt":
            plaintext = decrypt_offline(args.file, key=args.key, password=args.password)
            parsed = json.loads(plaintext)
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
