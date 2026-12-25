# Orca Printing Communication Protocol

This repository holds the Orca Printing Communication Protocol (OPCP) and the files that help to check an implementation against it. OPCP is how a client on the local network, such as a slicer, finds a 3D printer, connects to it, watches its status, sends it jobs and controls it.

## The specification

[`opcp/`](opcp/README.md) is the protocol specification: discovery, the LAN session, the message format, status reporting, every command, files and camera. Start at [`opcp/README.md`](opcp/README.md). The folder stands alone: it links to no file outside itself, so it can be read or shared as a unit.

## Conformance artifacts

[Conformance](opcp/13-conformance.md) defines what it means to conform to OPCP. These files help to check it:

- `orca_printer_comm_v1_1.schema.json`: the message schema. The capability manifest and the topology are its `$defs/CapabilityManifest` and `$defs/Topology`.
- `golden/*.jsonl`: traces of exchanges that follow the specification
- `negative/*.jsonl`: traces of malformed, refused and out-of-order exchanges
- `catalogs/hms_en_opcp.json`: the codes that OPCP defines, each with an English text
- [`testing.md`](testing.md): how to test an implementation, what each trace covers, and what the schema and the traces cannot check
- `tools/conformance/`: two scripts that `testing.md` uses. One validates recorded messages against the schema, the other probes the LAN session of a Printer.
- [`conformance_checklist.md`](conformance_checklist.md): a form for the outcome of a check

A Go program can import the schema from the package `opcp` of the module `github.com/OrcaSlicer/OPCP`, which embeds it.

## Using it from another repository

An implementation can include this repository as a git submodule, or copy one commit of it, and records the commit it builds and tests against. A change here reaches an implementation only when that implementation moves to a newer commit. When and how it does so is the implementation's own rule.

## Changing the protocol

A protocol change lands here first, with its schema and trace changes in the same pull request. [Versioning and extensions](opcp/12-versioning.md) says which changes 1.x allows.

The continuous integration of this repository runs the checks below. Run them before opening a pull request. They need Python with `jsonschema` 4.0 or later, and Go:

```bash
python3 -m unittest discover -s tools/spec_lint -p 'test_*.py'
python3 tools/spec_lint/lint_spec.py opcp --also README.md conformance_checklist.md testing.md
python3 tools/spec_lint/check_messages.py
go vet ./...
```

It also syncs and rebuilds the Protocol Explorer with the commands below, and fails when the result differs from the committed files.

The [Orca Protocol Explorer](opcp/orca-protocol-explorer.html) is built from `tools/protocol_explorer/`. The sync scripts copy the level, the direction and the gate of every command, the field reference, the topology examples, the glossary, the index of the levels and the table of endpoints from the specification. The rest of `data/` and `src/` is written by hand, so a change to a rule that they show is made there as well. Sync and rebuild it after a change to its own sources or to anything the scripts read: the command summary of [Commands](opcp/05-commands.md), a field table of the status, filament, files or camera chapters, an example or trace the printer lab draws, the [Glossary](opcp/glossary.md), the level tables of [Conformance](opcp/13-conformance.md#levels), the tables of endpoints and of levels in [`opcp/README.md`](opcp/README.md), or the code catalogue `catalogs/hms_en_opcp.json`.

```bash
python3 tools/protocol_explorer/sync_commands.py opcp
python3 tools/protocol_explorer/sync_fields.py opcp
python3 tools/protocol_explorer/sync_topology.py opcp
python3 tools/protocol_explorer/sync_glossary.py opcp
python3 tools/protocol_explorer/sync_index.py opcp
python3 tools/protocol_explorer/build.py opcp
```

## License

The Markdown text of the specification is licensed under the [Creative Commons Attribution 4.0 International License](LICENSE-CC-BY-4.0). The schema, traces, code and tools are licensed under the [Apache License 2.0](LICENSE).
