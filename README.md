# Orca Printing Communication Protocol

This repository holds the Orca Printing Communication Protocol (OPCP) and the files that help to check an implementation against it. OPCP is how OrcaSlicer, printers and the OrcaCloud gateway talk to each other. It specifies each leg: OrcaSlicer and a printer on the local network, a printer and the gateway, and a client such as OrcaSlicer or a web dashboard and the gateway. Over them, a client finds a printer, connects to it, watches its status, sends it jobs and controls it.

## The specification

[`opcp/`](opcp/README.md) is the protocol specification: discovery, the LAN session, the message format, status reporting, every command, files, camera and the cloud relay. Start at [`opcp/README.md`](opcp/README.md). The folder stands alone: it links to no file outside itself, so it can be read or shared as a unit.

The [error identifier format](opcp/14-error-identifiers.md) defines command and status error codes. The schemas and traces below help check an implementation but do not establish full conformance.

The [English error catalogue](catalogs/opcp_errors_en.json) provides the chapter's codes and messages in machine-readable form. The chapter is authoritative; update the catalogue when its tables change.

## Conformance artifacts

- `orca_printer_comm_v1_1.schema.json`: the message schema
- `orca_capability_manifest_v1_1.schema.json`: the capability manifest schema
- `orca_topology_v1.schema.json`: device topology (structure in the capability manifest, state in status reports)
- `orca_filament_v1.schema.json`: the spool inventory carried in `filament_state`
- `golden/*.jsonl`: traces of valid exchanges
- `negative/*.jsonl`: traces of malformed input, refusals and recovery
- `conformance_checklist.md`: requirement, check and artifact for each requirement

[Conformance and testing](opcp/13-conformance.md) says what each artifact covers, what it cannot check, and how to test an implementation step by step. Go code reads the schemas from the `opcp` package of the module `github.com/OrcaSlicer/OPCP`, which embeds them.

## Using it from another repository

OrcaSonar, OrcaCloud and OrcaSlicer include this repository as a git submodule that follows `main`. Each of them records the exact commit it builds and tests against, so a change here reaches an implementation only when that implementation moves its submodule. To move one to the latest commit of `main`, run this in the implementation's checkout and commit the new submodule pointer:

```bash
git submodule update --remote <submodule-path>
```

Clone those repositories with `--recurse-submodules`, or run `git submodule update --init` in an existing clone.

## Changing the protocol

A protocol change lands here first, with its schema and trace changes in the same pull request; the implementations then move their submodules to it. [Versioning and extensions](opcp/12-versioning.md) says which changes 1.x allows.

The continuous integration of this repository runs the checks below. Run them before opening a pull request:

```bash
python3 -m unittest discover -s tools/spec_lint -p 'test_*.py'
python3 tools/spec_lint/lint_spec.py opcp --also README.md conformance_checklist.md
python3 -m unittest discover -s tools/schema_tests -p 'test_*.py'
```

The reply schema checks require Python's `jsonschema` package version 4 or later.

The [Orca Protocol Explorer](opcp/orca-protocol-explorer.html) is built from `tools/protocol_explorer/`. After changing the command summary of [Commands](opcp/05-commands.md) or the explorer's sources, rebuild it:

```bash
python3 tools/protocol_explorer/sync_commands.py opcp
python3 tools/protocol_explorer/build.py opcp
```

## License

The Markdown text of the specification is licensed under the [Creative Commons Attribution 4.0 International License](LICENSE-CC-BY-4.0). The schemas, traces, code and tools are licensed under the [Apache License 2.0](LICENSE).
