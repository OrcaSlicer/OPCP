# Orca Printing Communication Protocol

This repository holds the Orca Printing Communication Protocol (OPCP) and the files that help to check an implementation against it. OPCP is how OrcaSlicer and printers talk to each other on the local network: over it, a client finds a printer, connects to it, watches its status, sends it jobs and controls it.

## The specification

[`opcp/`](opcp/README.md) is the protocol specification: discovery, the LAN session, the message format, status reporting, every command, files and camera. Start at [`opcp/README.md`](opcp/README.md). The folder stands alone: it links to no file outside itself, so it can be read or shared as a unit.

## Conformance artifacts

- `orca_printer_comm_v1_1.schema.json`: the message schema, the capability manifest included
- `golden/*.jsonl`: traces of valid exchanges
- `negative/*.jsonl`: traces of malformed input, refusals and recovery
- `conformance_checklist.md`: requirement, check and artifact for each requirement

[Conformance and testing](opcp/13-conformance.md) says what each artifact covers, what it cannot check, and how to test an implementation step by step. Go code reads the schema from the `opcp` package of the module `github.com/OrcaSlicer/OPCP`, which embeds it. The capability manifest and the topology are its `$defs/CapabilityManifest` and `$defs/Topology`.

## Using it from another repository

OrcaSonar, OrcaCloud and OrcaSlicer include this repository as a git submodule that follows `main`. Each of them records the exact commit it builds and tests against, so a change here reaches an implementation only when that implementation moves its submodule. To move one to the latest commit of `main`, run this in the implementation's checkout and commit the new submodule pointer:

```bash
git submodule update --remote <submodule-path>
```

Clone those repositories with `--recurse-submodules`, or run `git submodule update --init` in an existing clone.

## Changing the protocol

A protocol change lands here first, with its schema and trace changes in the same pull request; the implementations then move their submodules to it. [Versioning and extensions](opcp/12-versioning.md) says which changes 1.x allows. OPCP 1.1 defines named fields for job, nozzle and drying-fan telemetry, device-settings readbacks, camera storage fields, live-view/file-transfer availability flags, airflow and device-mode/extension-module status, device storage/power/filament-switch/link/firmware telemetry, XCAM detector states and firmware consistency/module-profile status; these fields leave `protocol_version` and `schema_version` at `1.1.0`, and their manifest-only capability flags stay in the manifest. Use canonical named fields: put extension state in `print.extensions.<name>` and extension capabilities in the manifest's `extensions.<name>`, and send extension commands only through [`system.ext_cmd`](opcp/05-commands.md#systemext_cmd) ([Extensions](opcp/12-versioning.md#extensions)). Vendor-specific camera transport, relay, auth, session or credential fields are never published in canonical `ipcam` or anywhere else in reports, and secrets never appear in reports, including in extension entries ([Secrets in logs and reports](opcp/11-security.md#secrets-in-logs-and-reports)). Canonical coverage includes drying zones, firmware consistency and module profiles, multicolour slot metadata, material capacity, backup groups, job options, nozzle racks, airflow, extension modules, device telemetry and safety controls.

The continuous integration of this repository runs the checks below. Run them before opening a pull request:

```bash
python3 -m unittest discover -s tools/spec_lint -p 'test_*.py'
python3 tools/spec_lint/lint_spec.py opcp --also README.md conformance_checklist.md
```

The [Orca Protocol Explorer](opcp/orca-protocol-explorer.html) is built from `tools/protocol_explorer/`. Its command catalogue, field reference, topology examples and glossary are copied from the specification by the sync scripts. Its message flows (`data/flows.json`), the changes its printer lab plays (`data/changes.json`) and its section on extensions (`data/extensions.json`) are written by hand, so a change to the rules they show is made there as well. After changing the command summary of [Commands](opcp/05-commands.md), a field table of the status, filament, files or camera chapters, an example or trace the printer lab draws, the [Glossary](opcp/glossary.md), or the explorer's sources, sync and rebuild it:

```bash
python3 tools/protocol_explorer/sync_commands.py opcp
python3 tools/protocol_explorer/sync_fields.py opcp
python3 tools/protocol_explorer/sync_topology.py opcp
python3 tools/protocol_explorer/sync_glossary.py opcp
python3 tools/protocol_explorer/build.py opcp
```

## License

The Markdown text of the specification is licensed under the [Creative Commons Attribution 4.0 International License](LICENSE-CC-BY-4.0). The schema, traces, code and tools are licensed under the [Apache License 2.0](LICENSE).
