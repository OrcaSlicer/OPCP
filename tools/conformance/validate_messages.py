#!/usr/bin/env python3
"""Validate recorded OPCP messages against the message schema.

  python3 tools/conformance/validate_messages.py RECORDS.jsonl [MANIFEST.json]

RECORDS.jsonl holds one record per line in the trace record format (testing.md). MANIFEST.json, when given, holds
one reply to info.get_capabilities. The script checks each message against orca_printer_comm_v1_1.schema.json, and
that each reply carries `result`: without it a reply looks like a request, so the schema cannot tell. It skips the
`client_internal` records, which are no messages. It prints each problem with the number of its line, and nothing
when it finds none.

Needs jsonschema 4.0 or later.
"""
import json
import pathlib
import sys

from jsonschema import Draft202012Validator

SCHEMA = pathlib.Path(__file__).resolve().parents[2] / "orca_printer_comm_v1_1.schema.json"
# The namespaces whose messages are requests and replies. An event has no command and is never answered.
NAMESPACES = ("pushing", "info", "print", "system", "camera", "xcam", "upgrade", "files")


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    schema = Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))

    if len(sys.argv) == 3:
        manifest = json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
        for err in schema.iter_errors(manifest):
            print("manifest:", err.json_path, err.message)
        if "result" not in manifest.get("info", {}):
            print("manifest: requested reply lacks result")

    with open(sys.argv[1], encoding="utf-8") as records:
        for n, line in enumerate(records, 1):
            rec = json.loads(line)
            if rec["direction"] == "client_internal":
                continue
            for err in schema.iter_errors(rec["message"]):
                print(f"line {n}:", err.json_path, err.message)
            if rec["direction"] == "printer_to_client":
                for ns in NAMESPACES:
                    body = rec["message"].get(ns)
                    if not isinstance(body, dict) or "command" not in body:
                        continue
                    status = ns == "print" and body["command"] == "push_status" and "msg" in body
                    if not status and "result" not in body:
                        print(f"line {n}: reply lacks result")


if __name__ == "__main__":
    main()
