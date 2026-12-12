#!/usr/bin/env python3
"""Write data/glossary.json, the explorer's terms, from the glossary of the spec.

Usage: sync_glossary.py <spec-dir>

Each row of the glossary's table becomes one term: its name, the keys a reader may click it by (the name, and any
identifier written in code in it), and its meaning as the explorer's HTML, with links into the spec.
"""
import json
import pathlib
import re
import sys

from sync_fields import Spec, inline

GLOSSARY = "glossary.md"
ROW = re.compile(r"^\|(.+)\|(.+)\|\s*$")


def main() -> None:
    spec = Spec(pathlib.Path(sys.argv[1]))
    chapter = spec[GLOSSARY]
    terms = []
    for section in chapter.sections:
        for _, line in section["lines"]:
            m = ROW.match(line)
            if not m:
                continue
            name, meaning = m.group(1).strip(), m.group(2).strip()
            if name in ("Term", "---") or set(name) <= set("-: "):
                continue
            codes = re.findall(r"`([^`]+)`", name)
            plain = re.sub(r"\s*\(`[^`]+`\)", "", name).replace("`", "").strip()
            keys = sorted({plain.lower(), *codes}, key=len, reverse=True)
            terms.append({"term": plain, "keys": keys, "html": inline(meaning, spec, chapter)})
    if not terms:
        raise SystemExit(f"{GLOSSARY}: no terms found")
    path = pathlib.Path(__file__).resolve().parent / "data" / "glossary.json"
    path.write_text(json.dumps({"anchor": GLOSSARY, "items": terms}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"synced {len(terms)} terms")


if __name__ == "__main__":
    main()
