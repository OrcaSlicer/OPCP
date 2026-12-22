#!/usr/bin/env python3
"""Check that every JSON document, JSONL line and fenced JSON example in the repository parses
and has no duplicate object keys.

Python's json.loads silently keeps the last of duplicate keys, which can hide a schema or fixture
error. This uses an object_pairs_hook so duplicate keys are rejected everywhere.

Usage: check_json.py [ROOT]
"""
import json
import pathlib
import re
import sys

SKIP_DIRS = {".git", "__pycache__", "out", "node_modules"}
FENCE = re.compile(r"^```json[ \t]*$")


class DuplicateKeyError(ValueError):
    pass


def unique_object(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise DuplicateKeyError(f"duplicate object key {key!r}")
        seen[key] = value
    return seen


def load_json(text, where):
    try:
        return json.loads(text, object_pairs_hook=unique_object)
    except ValueError as e:
        raise ValueError(f"{where}: {e}") from e


def check_markdown(path, text):
    """Check fenced ```json examples in a Markdown file."""
    errors = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if FENCE.match(lines[i]):
            start = i + 1
            body = []
            i += 1
            while i < len(lines) and lines[i].strip() != "```":
                body.append(lines[i])
                i += 1
            if i >= len(lines):
                errors.append(f"{path}:{start}: unterminated json fence")
                break
            try:
                load_json("\n".join(body), f"{path}:{start}")
            except ValueError as e:
                errors.append(str(e))
        i += 1
    return errors


def check_tree(root):
    root = pathlib.Path(root)
    errors = []
    files = sorted(root.rglob("*"))
    for path in files:
        if not path.is_file() or any(part in SKIP_DIRS for part in path.parts):
            continue
        rel = path.relative_to(root)
        if path.suffix in (".json", ".jsonl"):
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as e:
                errors.append(f"{rel}: {e}")
                continue
            if path.suffix == ".jsonl":
                for n, line in enumerate(text.splitlines(), 1):
                    if not line.strip():
                        continue
                    try:
                        load_json(line, f"{rel}:{n}")
                    except ValueError as e:
                        errors.append(str(e))
            else:
                try:
                    load_json(text, str(rel))
                except ValueError as e:
                    errors.append(str(e))
        elif path.suffix == ".md":
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            errors.extend(check_markdown(rel, text))
    return errors


def main():
    root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(pathlib.Path(__file__).resolve().parents[2])
    errors = check_tree(root)
    for error in errors:
        print(error)
    if errors:
        print(f"-- {len(errors)} JSON problems")
        return 1
    print("-- JSON parses with no duplicate keys")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
