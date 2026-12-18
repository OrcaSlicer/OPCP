#!/usr/bin/env python3
"""Assemble the Orca Protocol Explorer from src/ into two files:

  dist/orca-protocol-explorer.html      page content only (published as an Artifact)
  <out>/orca-protocol-explorer.html     standalone document (lives beside the spec)

Usage: build.py [standalone-output-dir]
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
SRC = ROOT / "src"
TITLE = "Orca Protocol Explorer"
FONTS = ("https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible+Next:wght@400;500;600;700"
         "&family=Atkinson+Hyperlegible+Mono:wght@400;500;600&display=swap")


def read(name: str) -> str:
    return (SRC / name).read_text(encoding="utf-8")


def generated() -> str:
    """Inline data/*.json and the OPCP catalogue as window.OPCP_GEN. flows.json (reviewed) wins over flows.draft.json."""
    import json
    gen = {}
    data_dir = ROOT / "data"
    for path in sorted(data_dir.glob("*.json")) if data_dir.exists() else []:
        gen[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    if "flows" not in gen and "flows.draft" in gen:
        gen["flows"] = gen["flows.draft"]
    gen.pop("flows.draft", None)
    # The OPCP catalogue is read where the specification publishes it, so the page always shows its entries.
    catalogue = ROOT.parents[1] / "catalogs" / "hms_en_opcp.json"
    if catalogue.exists():
        gen["catalogue"] = json.loads(catalogue.read_text(encoding="utf-8"))
    return "window.OPCP_GEN = " + json.dumps(gen, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";\n"


def page() -> str:
    data = generated() + read("data.js")
    app = read("app.js")
    for blob in (data, app):
        if "</script" in blob.lower():
            raise SystemExit("script source must not contain a closing script tag")
    return "\n".join([
        f"<title>{TITLE}</title>",
        '<meta name="claude:viewport-fit-sides" content="cover">',
        f'<link rel="stylesheet" href="{FONTS}">',
        "<style>\n" + read("style.css") + "</style>",
        read("body.html"),
        "<script>\n" + data + "</script>",
        "<script>\n" + app + "</script>",
        "",
    ])


def standalone(content: str) -> str:
    reset = ("<style>html{-webkit-text-size-adjust:100%}body{margin:0}img{max-width:100%}"
             "[hidden]{display:none!important}</style>")
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">\n"
            f"{reset}\n</head>\n<body>\n{content}</body>\n</html>\n")


def main() -> None:
    content = page()
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    (dist / "orca-protocol-explorer.html").write_text(content, encoding="utf-8")
    out_dir = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else dist / "standalone"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "orca-protocol-explorer.html").write_text(standalone(content), encoding="utf-8")
    print(f"built {len(content) / 1024:.0f} KB -> {dist} and {out_dir}")


if __name__ == "__main__":
    main()
