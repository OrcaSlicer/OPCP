# Orca Printing Communication Protocol

**Protocol version:** 1.1 &nbsp;·&nbsp; **Status:** draft

The Orca Printing Communication Protocol (OPCP) is how a slicer finds a 3D printer on its local network, connects to it, watches its status, sends it jobs and controls it. Any printer can implement it, whatever its firmware.

This specification is written for printer manufacturers and community developers who want a printer to work with the programs that speak OPCP, such as OrcaSlicer's built-in **Orca** printer agent. Everything a printer has to do on the wire is described here: discovery, the connection handshake, the message format, status reporting, every command, file transfer and camera. Nothing but this document is needed to implement the protocol; the JSON Schema and reference traces that help to check an implementation are published with it ([Conformance artifacts](13-conformance.md#conformance-artifacts)). [Implementations](#implementations) names the programs that implement the roles; nothing in the protocol depends on any of them.

The [Orca Protocol Explorer](orca-protocol-explorer.html) is an interactive companion to this document. It animates every message flow, shows a message byte by byte, lets you experiment with status synchronisation, plays changes to a printer's filament units and nozzles message by message, and shows what a client reads of a printer's extensions. Open it in a browser alongside the text.

## The system at a glance

```mermaid
flowchart LR
    subgraph LAN["Local network"]
        S["Slicer"]
        P["Printer<br/>firmware or a companion service"]
    end
    S -- "1 · SSDP search, HTTP identity" --> P
    S <-- "2 · MQTT over WebSocket<br/>commands, file commands and reports" --> P
    S -- "3 · HTTP downloads and uploads" --> P
```

| Role | What it is | In this document |
|---|---|---|
| **Slicer** | The client on the local network: a slicer, or any other program that speaks the protocol. | Sends commands, receives reports. |
| **Printer** | The printer-side implementation: firmware, or a companion service running beside the firmware. | Answers discovery, hosts the LAN session, executes commands, reports status. |
| **Firmware** | The motion controller behind the Printer (for example Klipper). | Outside the protocol. |

A Slicer reaches a Printer on the local network like this:

| | LAN |
|---|---|
| How the Slicer finds the Printer | SSDP search, or an address typed by the user |
| Who connects to whom | Slicer connects to the Printer |
| Transport | MQTT 3.1.1 over WebSocket, `ws://{printer}:8280/mqtt` |
| Authentication | User name and the printer's access code in MQTT CONNECT |
| Topics | `device/{device_id}/request`, `device/{device_id}/report` |
| Messages | JSON, one command or report per MQTT PUBLISH |
| Files | File commands on the MQTT session; downloads and uploads over HTTP at the Printer's address |
| Camera | Stream URLs the Slicer opens itself |

## Ports and endpoints at a glance

Everything a Printer listens on, answers or sends. The downloads and uploads use the LAN session port, normally TCP 8280. The identity page follows the port the Printer advertises or the user types, and the camera streams the URLs the Printer advertises.

| Endpoint | Transport and port | Direction | Needed for | Defined in |
|---|---|---|---|---|
| SSDP search: `M-SEARCH` to `239.255.255.250:1900`, unicast `200 OK` with the identity back | UDP 1900 | Printer listens | Level 1, automatic discovery | [SSDP search](01-discovery.md#ssdp-search) |
| SSDP announcements, mDNS / DNS-SD | UDP multicast 1900; UDP `224.0.0.251:5353` | Printer sends | Optional; a Slicer takes an `ssdp:alive` announcement as a discovery answer and uses no mDNS | [Discovery](01-discovery.md#mechanisms-at-a-glance) |
| Identity page `GET /` | HTTP, TCP 8280 or the port the user types | Printer listens | Level 1, add by IP | [Manual add by IP address](01-discovery.md#manual-add-by-ip-address) |
| LAN session `GET /mqtt`: WebSocket, MQTT 3.1.1 | Plain `ws://`, TCP 8280 (MUST) | Printer listens | Level 2 | [Addressing](02-lan-connection.md#addressing) |
| File commands: `files.space`, `files.list`, `files.metadata`, `files.delete` and the optional `files.move`, `files.mkdir`, `files.rmdir`; `files.metadata` and `files.delete` also for several files with `support_files_batch` | MQTT on the LAN session | Printer answers | Level 4, the free-space check and the file browser | [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) |
| Byte transfers: `GET /files/download`, for a file or its picture, and the upload `POST /files/uploads`, `PUT /files/uploads/{upload_id}`, `POST /files/uploads/{upload_id}/commit` | HTTP(S), LAN session port | Printer listens | Level 4, prints, uploads and downloads | [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) |
| Camera streams advertised in `ipcam.streams` | HTTP MJPEG or snapshots, or RTSP, on any port, without credentials | Printer listens | Level 6 | [LAN playback](08-camera.md#lan-playback) |

## A LAN session in ten steps

This is the whole conversation that connects a Slicer to a Printer. Each step is specified in the chapter named beside it.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: 1. M-SEARCH (UDP multicast 239.255.255.250:1900)
    Printer-->>Slicer: 2. 200 OK (device id, name, model)
    Note over Slicer: the user picks the printer and enters its access code
    Slicer->>Printer: 3. GET /mqtt (WebSocket upgrade, subprotocol mqtt)
    Slicer->>Printer: 4. MQTT CONNECT (user name, access code)
    Printer-->>Slicer: 5. CONNACK
    Slicer->>Printer: 6. SUBSCRIBE device/{device_id}/report
    Slicer->>Printer: 7. pushing.pushall, info.get_version, info.get_capabilities
    Printer-->>Slicer: 8. print.push_status (full snapshot), version, capabilities
    Printer-->>Slicer: 9. print.push_status (diffs, whenever something changes)
    Slicer->>Printer: 10. commands (print.pause, print.gcode_line, ...) and their replies
```

Steps 1 and 2 are [Discovery](01-discovery.md). Steps 3 to 7 are the [LAN connection and handshake](02-lan-connection.md). Steps 8 and 9 are [Status reporting](04-status-reporting.md). Step 10 uses the [Message envelope](03-message-envelope.md) and the [Command reference](05-commands.md).

A request and its reply look like this. The Slicer publishes to `device/{device_id}/request`:

```json
{"print": {"command": "pause", "sequence_id": "20017"}}
```

The Printer publishes the reply to `device/{device_id}/report`, echoing the command and the `sequence_id`:

```json
{"print": {"command": "pause", "sequence_id": "20017", "result": 0}}
```

Status travels on the same report topic. A full snapshot carries `"msg": 0` and every field; a diff carries `"msg": 1` and only the fields that changed:

```json
{"print": {"command": "push_status", "msg": 1, "sequence_id": "31004", "gcode_state": "PAUSE"}}
```

## What a printer has to implement

The protocol is layered. Each level builds on the ones above it and lets a client do more.

| Level | A Printer implements | What a client can then do | Chapters |
|---|---|---|---|
| 1. Visible | SSDP search response, identity page | Find the printer, or add it by address | [1](01-discovery.md) |
| 2. Connected | The `/mqtt` WebSocket endpoint, MQTT 3.1.1 session, access-code check, `pushing.pushall`, `info.get_version`, `info.get_capabilities`, `print.push_status` | Show live state, temperatures and progress | [2](02-lan-connection.md), [3](03-message-envelope.md), [4](04-status-reporting.md) |
| 3. Controllable | Print control, temperature, motion, speed, light and error-dialog commands, G-code passthrough, and the optional controls that the Printer's flags and status enable | Pause, resume and stop a job, and use the manual controls | [5](05-commands.md) |
| 4. Printable | The file commands for free space, listing, metadata and delete; the download and upload transfers; `print.project_file` and `print.gcode_file` | Print and send files, and browse and download the printer's files | [7](07-files-and-print-jobs.md) |
| 5. Multi-material | Filament slots in status, slot editing, per-print filament mapping | Sync filament and map a print's filaments to slots | [6](06-filament.md) |
| 6. Camera | Stream URLs in status, the `camera` and `xcam` commands | Show the camera on the LAN, and change camera and AI-detection settings | [8](08-camera.md) |

Levels 1 and 2 together are the smallest useful implementation. Levels 1 to 4 make a complete single-tool printer, whose connect-time answers the [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) gives in full.

Start building from the [Implementation guide](implementation-guide.md). It lists, level by level, everything a Printer listens on, answers, reports and declares, each line with its requirement keyword and a link to the section that specifies it. These six levels are the only level vocabulary of the specification: the Level column of the [command summary](05-commands.md#summary) agrees with the guide. Each chapter ends with an implementation checklist, and [Conformance and testing](13-conformance.md) explains how to check an implementation against the schema, the reference traces, the test tool and the simulator.

## Chapters

A printer engineer keeps the [Implementation guide](implementation-guide.md) open as the build sheet, reads chapters 1 to 5 in order, then the chapters for the levels the printer supports. Each chapter opens with the list of what a Printer must do.

| | Chapter | Covers |
|---|---|---|
| | [Implementation guide](implementation-guide.md) | The build sheet: per level, every endpoint, message, status field, manifest entry and optional control, with its keyword and the section that specifies it |
| 1 | [Discovery](01-discovery.md) | SSDP search, device identity, adding a printer by address |
| 2 | [LAN connection and handshake](02-lan-connection.md) | WebSocket and MQTT session, authentication, topics, the connect sequence, keep-alive, reconnection, the LAN HTTP surface |
| 3 | [Message envelope and conventions](03-message-envelope.md) | Namespaces, `sequence_id`, replies, errors, value conventions, limits |
| 4 | [Status reporting and data model](04-status-reporting.md) | Full snapshots and diffs, the print state machine, the status field registry, version and capability reporting |
| 5 | [Command reference](05-commands.md) | Every command with its request, reply and errors |
| 6 | [Filament system](06-filament.md) | Filament slots, multi-material units, slot editing, per-print filament mapping |
| 7 | [Files and print jobs](07-files-and-print-jobs.md) | Upload, print start, job control, the file browser |
| 8 | [Camera](08-camera.md) | Stream URLs on the LAN, camera commands |
| 11 | [Security](11-security.md) | Trust model, credentials, transport security, what an implementation must protect |
| 12 | [Versioning and extensions](12-versioning.md) | Version numbers, compatibility rules, extensions |
| 13 | [Conformance and testing](13-conformance.md) | Conformance levels, schemas, reference traces, how to validate an implementation |
| 14 | [Error identifiers](14-error-identifiers.md) | Device conditions and HMS health items: Bambu's code layouts, boxes and slots in a code, and the OPCP catalogue |
| | [Glossary](glossary.md) | Every term the specification uses, with a link to the section that defines it |

## Conventions

**Requirement keywords.** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in RFC 2119 and RFC 8174, and only in capitals. A MUST is something a Slicer depends on; an implementation that ignores it will not interoperate. Every item of a chapter's "What a Printer must do" list begins with its keyword.

**Schema.** This text is normative. The JSON Schema published with this specification ([Conformance artifacts](13-conformance.md#conformance-artifacts)) is a machine-readable aid: a Printer's messages SHOULD validate against it, and where the schema and this text differ, the text wins.

**Client behaviour.** Where a Printer rule exists because of what a client does, the chapter states that behaviour on the role (Slicer, client) as the rule's reason, without naming a program. How a program implements a role, and where it departs from this specification, is documented in that program's own repository.

**Example values.** Examples use the device id `printer-0a1b2c3d4e`, the printer address `192.0.2.10`, the slicer address `192.0.2.20`, host names under `example.com`, and the placeholder `<access-code>`. Slicer `sequence_id`s in examples start at 20001 and Printer status `sequence_id`s at 30001.

**JSON.** Messages are UTF-8 JSON objects. Several numeric fields are sent as strings; each field table gives the exact type. Unknown fields MUST be ignored by both sides. OPCP 1.1 defines named fields for status telemetry, nozzle and drying-fan telemetry, device-settings readbacks, camera storage fields, live-view/file-transfer availability flags, airflow and device-mode/extension-module status, device storage/power/filament-switch/link/firmware telemetry, XCAM detector states and firmware consistency/module-profile status; these fields leave `protocol_version` and `schema_version` at `1.1.0`, change no existing field type or required set, and add no command gate except a command their manifest flag names. Use canonical named fields: put extension state in `print.extensions.<name>` and extension capabilities in the manifest's `extensions.<name>`, and send extension commands only through [`system.ext_cmd`](05-commands.md#systemext_cmd) ([Extensions](12-versioning.md#extensions)). A receiver MUST ignore unknown fields and unknown keys inside open objects, but a sender MUST NOT define a new protocol flag, field or command of its own; vendor-specific camera transport, relay, auth, session or credential fields are never published in canonical `ipcam` or anywhere else in reports, and secrets never appear in reports, including in extension entries ([Secrets in logs and reports](11-security.md#secrets-in-logs-and-reports)). Canonical coverage includes topology `zones[]` and `print.ams_zone_drying`, firmware consistency and module profiles, paired `cols`/`ctype` multicolour metadata, `capabilities.limits`, `ams.backup_groups`, job options, nozzle racks, `device.airflow`, extension modules, device telemetry and safety controls. Manifest-only capability flags, including the detector flags, are reported only in the manifest and are not repeated as status fields; the flags are those the protocol documents ([Capability flags](04-status-reporting.md#capability-flags)).

## Implementations

Two programs implement the roles: [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer) implements the Slicer role through its Orca printer agent, and [OrcaSonar](https://github.com/OrcaSlicer/OrcaSonar) implements the Printer role beside Klipper. OrcaSonar also ships the protocol test tool and a simulator of a complete printer ([Conformance and testing](13-conformance.md)). How each program behaves, and where it departs from this specification, is documented in its own repository. When this document and an implementation disagree, this document is the specification and the difference is a defect in one of them.

## Glossary

The terms a first-time reader needs are below. The [Glossary](glossary.md) defines every term the specification uses.

| Term | Meaning |
|---|---|
| Access code | The printer's LAN secret. It is the MQTT password of the LAN session. |
| Capability manifest | The reply to `info.get_capabilities`: the features a Printer has, as flags, and its hardware. The Slicer uses it to enable or refuse optional commands ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)). |
| Device id | The Printer's stable identifier on the LAN. It appears in discovery and in the topic names. |
| Diff | A `print.push_status` report with `msg` 1 that carries only changed fields. |
| Full snapshot | A `print.push_status` report with `msg` 0 that carries every field the Printer reports. |
| Namespace | The one namespace key at the top level of a message (`print`, `pushing`, `info`, `system`, `camera`, …), which groups related commands; only optional metadata, such as a status report's `t_utc`, rides beside it. |
| Report topic | `device/{id}/report`. The Printer publishes replies, status reports and events here. |
| Request topic | `device/{id}/request`. Clients publish commands here. |
| `sequence_id` | A string of digits chosen by the sender of a request and echoed in the reply. |
| Slot | One filament position: a lane of a multi-material unit, or an external spool. |
