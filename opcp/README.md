# Orca Printing Communication Protocol

**Protocol version:** 1.1 &nbsp;·&nbsp; **Status:** draft

The [error identifier format](14-error-identifiers.md) replaces the legacy error fields described in the other chapters. Existing implementations and conformance artifacts use the legacy representation.

The Orca Printing Communication Protocol (OPCP) is how OrcaSlicer finds a 3D printer, connects to it, watches its status, sends it jobs and controls it, either directly on the local network or through the OrcaCloud relay. Any printer can implement it, whatever its firmware.

This specification is written for printer manufacturers and community developers who want a printer to work with OrcaSlicer's built-in **Orca** printer agent. Everything a printer has to do on the wire is described here: discovery, the connection handshake, the message format, status reporting, every command, file transfer, camera, and the cloud relay. Nothing but this document is needed to implement the protocol; the JSON Schemas and reference traces that help to check an implementation are published with it, and the test tool and simulator with OrcaSonar ([Conformance artifacts](13-conformance.md#conformance-artifacts)). [OrcaSonar](#reference-implementation) is the open-source reference implementation of the printer side and is useful to compare against, but nothing in the protocol depends on it.

The [Orca Protocol Explorer](orca-protocol-explorer.html) is an interactive companion to this document. It animates every message flow, shows a message byte by byte, and lets you experiment with status synchronisation. Open it in a browser alongside the text.

## The system at a glance

```mermaid
flowchart LR
    subgraph LAN["Local network"]
        S["Slicer<br/>OrcaSlicer, Orca agent"]
        P["Printer<br/>your firmware or OrcaSonar"]
    end
    C["Cloud<br/>OrcaCloud relay"]
    S -- "1 · SSDP search, HTTP identity" --> P
    S <-- "2 · MQTT over WebSocket<br/>commands and reports" --> P
    S -- "3 · HTTP file upload" --> P
    S <-- "MQTT over WebSocket (TLS)" --> C
    P -- "outbound WebSocket (TLS)<br/>MQTT, keep-alive, camera signaling" --> C
```

| Role | What it is | In this document |
|---|---|---|
| **Slicer** | The client. OrcaSlicer with the Orca printer agent, or any other program that speaks the protocol. | Sends commands, receives reports. |
| **Printer** | The printer-side implementation: firmware, or a companion service running beside the firmware. | Answers discovery, hosts the LAN session, executes commands, reports status. |
| **Cloud** | The OrcaCloud relay. Optional. | Forwards the same messages between a Slicer and a Printer that are not on the same network. |
| **Firmware** | The motion controller behind the Printer (for example Klipper). | Outside the protocol. |

There are two paths between a Slicer and a Printer, and they carry the same messages:

| | LAN path | Cloud path |
|---|---|---|
| How the Slicer finds the Printer | SSDP search, or an address typed by the user | The printer list of the user's Cloud account |
| Who connects to whom | Slicer connects to the Printer | Slicer and Printer each connect out to the Cloud |
| Transport | MQTT 3.1.1 over WebSocket, `ws://{printer}:8280/mqtt` | MQTT 3.1.1 over WebSocket with TLS |
| Authentication | User name and the printer's access code in MQTT CONNECT | Bearer token on the WebSocket upgrade |
| Topics | `device/{device_id}/request`, `device/{device_id}/report` | The same two topics with the Cloud's printer id |
| Messages | JSON, one command or report per MQTT PUBLISH | Byte-identical |
| Files | HTTP upload to the Printer | Upload to the Cloud; the Printer downloads |
| Camera | Stream URLs the Slicer opens itself | WebRTC, peer to peer, signaled through the Cloud |

A Printer can implement the LAN path alone. The Cloud path is an addition on top of it.

## Ports and endpoints at a glance

Everything a Printer listens on or dials. Native file uploads use the LAN session port, normally TCP 8280. Older Slicers use the legacy upload endpoints on TCP 80. The device description and identity page follow the port the Printer advertises or the user types, and the camera streams the URLs the Printer advertises.

| Endpoint | Transport and port | Direction | Needed for | Defined in |
|---|---|---|---|---|
| SSDP search: `M-SEARCH` to `239.255.255.250:1900`, unicast `200 OK` back | UDP 1900 | Printer listens | Level 1, automatic discovery | [SSDP search](01-discovery.md#ssdp-search) |
| SSDP announcements, mDNS / DNS-SD | UDP multicast 1900; UDP `224.0.0.251:5353` | Printer sends | Optional; the Orca agent uses neither | [Discovery](01-discovery.md#mechanisms-at-a-glance) |
| Device description at the SSDP `LOCATION` | HTTP, TCP 8280 recommended (8280 when `LOCATION` has no port) | Printer listens | Level 1 | [Device description](01-discovery.md#device-description-slicer--printer-http) |
| Identity page `GET /` | HTTP, TCP 8280 or the port the user types | Printer listens | Level 1, add by IP | [Manual add by IP address](01-discovery.md#manual-add-by-ip-address) |
| LAN session `GET /mqtt`: WebSocket, MQTT 3.1.1 | Plain `ws://`, TCP 8280 (MUST) | Printer listens | Level 2 | [Addressing](02-lan-connection.md#addressing) |
| Thumbnails `GET /files/thumbnail` | HTTP, TCP 8280 | Printer listens | Level 4 | [Thumbnails over HTTP](07-files-and-print-jobs.md#thumbnails-over-http-lan) |
| Native free-space check `GET /files/space` and upload `POST /files/upload` | HTTP(S), LAN session port | Printer listens | Level 4, prints and uploads from the Slicer | [Native LAN upload](07-files-and-print-jobs.md#native-lan-upload) |
| Legacy free-space check `GET /server/files/directory` and upload `POST /server/files/upload` | HTTP, TCP 80 (443 with TLS) | Printer listens | Compatibility with older Slicers | [LAN upload over HTTP](07-files-and-print-jobs.md#lan-upload-over-http) |
| Camera streams advertised in `ipcam.stream_mode` | HTTP MJPEG or snapshots, or RTSP, on any port, without credentials | Printer listens | Level 6 | [LAN playback](08-camera.md#lan-playback) |
| Cloud REST: register, status checkpoints, capabilities, verify, unpair, print-job downloads, file exports | HTTPS to `{api_url}` (production `https://api.orcaslicer.com`), TCP 443 | Printer dials | Level 7 | [Overview](09-cloud-printer.md#overview) |
| Cloud command session `…/printer-connectors/{connector_id}/mqtt`, and the `/camera` and `/timelapse` signaling sockets | WSS to `{api_url}`, TCP 443 | Printer dials | Level 7 | [The command session](09-cloud-printer.md#the-command-session), [Printer side: signaling transports](08-camera.md#printer-side-signaling-transports) |
| WebRTC camera and timelapse data channels | Ports chosen by ICE, with the Printer's own STUN servers | Printer and viewer, peer to peer, or through the viewer's TURN relay when that fails | Level 7, optional | [Cloud camera (WebRTC)](08-camera.md#cloud-camera-webrtc) |

## A LAN session in twelve steps

This is the whole conversation that puts a printer on the OrcaSlicer device page. Each step is specified in the chapter named beside it.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: 1. M-SEARCH (UDP multicast 239.255.255.250:1900)
    Printer-->>Slicer: 2. 200 OK (USN, LOCATION)
    Slicer->>Printer: 3. GET /upnp/device.xml
    Printer-->>Slicer: 4. device id, name, model
    Note over Slicer: the user picks the printer and enters its access code
    Slicer->>Printer: 5. GET /mqtt (WebSocket upgrade, subprotocol mqtt)
    Slicer->>Printer: 6. MQTT CONNECT (user name, access code)
    Printer-->>Slicer: 7. CONNACK
    Slicer->>Printer: 8. SUBSCRIBE device/{device_id}/report
    Slicer->>Printer: 9. pushing.pushall, info.get_version, info.get_capabilities
    Printer-->>Slicer: 10. print.push_status (full snapshot), version, capabilities
    Printer-->>Slicer: 11. print.push_status (diffs, whenever something changes)
    Slicer->>Printer: 12. commands (print.pause, print.gcode_line, ...) and their replies
```

Steps 1 to 4 are [Discovery](01-discovery.md). Steps 5 to 9 are the [LAN connection and handshake](02-lan-connection.md). Steps 10 and 11 are [Status reporting](04-status-reporting.md). Step 12 uses the [Message envelope](03-message-envelope.md) and the [Command reference](05-commands.md).

A request and its reply look like this. The Slicer publishes to `device/{device_id}/request`:

```json
{"print": {"command": "pause", "sequence_id": "20017"}}
```

The Printer publishes the reply to `device/{device_id}/report`, echoing the command and the `sequence_id`:

```json
{"print": {"command": "pause", "sequence_id": "20017", "result": "success", "errno": 0}}
```

Status travels on the same report topic. A full snapshot carries `"msg": 0` and every field; a diff carries `"msg": 1` and only the fields that changed:

```json
{"print": {"command": "push_status", "msg": 1, "sequence_id": "31004", "gcode_state": "PAUSE"}}
```

## What a printer has to implement

The protocol is layered. Each level builds on the ones above it and unlocks more of OrcaSlicer.

| Level | A Printer implements | What then works in OrcaSlicer | Chapters |
|---|---|---|---|
| 1. Visible | SSDP search response, device description, identity page | The printer appears in the device list and can be added by address | [1](01-discovery.md) |
| 2. Connected | The `/mqtt` WebSocket endpoint, MQTT 3.1.1 session, access-code check, `pushing.pushall`, `info.get_version`, `info.get_capabilities`, `print.push_status` | The device page shows live state, temperatures and progress | [2](02-lan-connection.md), [3](03-message-envelope.md), [4](04-status-reporting.md) |
| 3. Controllable | Print control, temperature, motion, speed, light and error-dialog commands, G-code passthrough, and the optional controls that the Printer's flags and status enable | Pause, resume, stop, and the manual controls of the device page | [5](05-commands.md) |
| 4. Printable | HTTP upload, `print.gcode_file`, `files.list`, `files.metadata`, `files.delete` | Print and Send from the Slicer, and the printer file browser | [7](07-files-and-print-jobs.md) |
| 5. Multi-material | Filament slots in status, slot editing, per-print filament mapping | Filament sync and slot mapping in the print dialog | [6](06-filament.md) |
| 6. Camera | Stream URLs in status, the `camera` and `xcam` commands | Live view on the LAN, camera and AI-detection settings | [8](08-camera.md) |
| 7. Cloud | Pairing, the connector session, status checkpoints, `print.project_file`, the optional Cloud commands (`pushing.hibernate` and `pushing.awake`, `files.thumbnails`, `timelapse.wake`, settings, updates) and the optional WebRTC camera | Remote access through OrcaCloud ([which Cloud flows today's OrcaSlicer performs](10-cloud-client.md#cloud-flows-and-orcaslicer)) | [9](09-cloud-printer.md), [10](10-cloud-client.md), [8](08-camera.md) |

Levels 1 and 2 together are the smallest useful implementation. Levels 1 to 4 make a complete single-tool printer, whose connect-time answers the [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) gives in full.

Start building from the [Implementation guide](implementation-guide.md). It lists, level by level, everything a Printer listens on, answers, reports and declares, each line with its requirement keyword and a link to the section that specifies it. These seven levels are the only level vocabulary of the specification: the Level column of the [command summary](05-commands.md#summary) agrees with the guide, and [Profiles and levels](13-conformance.md#profiles-and-levels) maps the levels onto the capability manifest's `profile` and `conformance_level`. Each chapter ends with an implementation checklist, and [Conformance and testing](13-conformance.md) explains how to check an implementation against the schemas, the reference traces, the test tool and the simulator.

## Chapters

A printer engineer keeps the [Implementation guide](implementation-guide.md) open as the build sheet, reads chapters 1 to 5 in order, then the chapters for the levels the printer supports. Each chapter opens with the list of what a Printer must do. Chapter 10 is for authors of client software and can be skipped otherwise.

| | Chapter | Covers |
|---|---|---|
| | [Implementation guide](implementation-guide.md) | The build sheet: per level, every endpoint, message, status field, manifest entry and optional control, with its keyword and the section that specifies it |
| 1 | [Discovery](01-discovery.md) | SSDP search, device description, device identity, adding a printer by address |
| 2 | [LAN connection and handshake](02-lan-connection.md) | WebSocket and MQTT session, authentication, topics, the connect sequence, keep-alive, reconnection, the LAN HTTP surface |
| 3 | [Message envelope and conventions](03-message-envelope.md) | Namespaces, `sequence_id`, replies, errors, value conventions, limits |
| 4 | [Status reporting and data model](04-status-reporting.md) | Full snapshots and diffs, the print state machine, the status field registry, version and capability reporting |
| 5 | [Command reference](05-commands.md) | Every command with its request, reply and errors |
| 6 | [Filament system](06-filament.md) | Filament slots, multi-material units, slot editing, per-print filament mapping |
| 7 | [Files and print jobs](07-files-and-print-jobs.md) | Upload, print start, job control, the file browser, the Printer's side of a Cloud print job |
| 8 | [Camera](08-camera.md) | Stream URLs on the LAN, camera commands, the Printer's side of WebRTC through the Cloud |
| 9 | [Cloud relay: printer side](09-cloud-printer.md) | Pairing, the connector session, status checkpoints, ending a pairing |
| 10 | [Cloud relay: client side](10-cloud-client.md) | Sign-in, the printer list, the relay session as a client sees it, the client's REST calls for print jobs and camera |
| 11 | [Security](11-security.md) | Trust model, credentials, transport security, what an implementation must protect |
| 12 | [Versioning and extensions](12-versioning.md) | Version numbers, compatibility rules, vendor extensions |
| 13 | [Conformance and testing](13-conformance.md) | Conformance levels, schemas, reference traces, the test tool, the simulator |
| 14 | [Error identifiers](14-error-identifiers.md) | Error ID layout, wire representation and client catalogue |
| A | [Slicer compatibility](appendix-a-slicer-compatibility.md) | What OrcaSlicer's device layer sends and expects beyond the chapters: the Orca agent's command rewrites, status fields that switch the Slicer's behaviour, commands it refuses locally |
| B | [Capturing and inspecting traffic](appendix-b-capturing-traffic.md) | The Slicer's capture log and how to debug a conversation with it |
| C | [Known limitations of current implementations](appendix-c-known-limitations.md) | Behaviours of today's OrcaSlicer, OrcaSonar and OrcaCloud that differ from the protocol or that a Printer must tolerate |
| D | [Reference implementation notes](appendix-d-reference-implementation.md) | How OrcaSonar implements the Printer role, beyond what a tester observes on the wire |
| E | [Error protocol reference](appendix-e-error-reference.md) | Single-page overview of the error format, reporting and catalogue |
| | [Glossary](glossary.md) | Every term the specification uses, with a link to the section that defines it |

## Conventions

**Requirement keywords.** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in RFC 2119 and RFC 8174, and only in capitals. A MUST is something OrcaSlicer or the Cloud depends on; an implementation that ignores it will not interoperate. Every item of a chapter's "What a Printer must do" list begins with its keyword.

**Schemas.** This text is normative. The JSON Schemas published with the reference implementation ([Conformance artifacts](13-conformance.md#conformance-artifacts)) are a machine-readable aid: a Printer's messages SHOULD validate against them, and where a schema and this text differ, the text wins.

**What the Slicer does.** Where the protocol leaves a choice open, the text states what OrcaSlicer's Orca agent does today, because that is what a Printer will actually see on the wire. Where today's OrcaSlicer, OrcaSonar or OrcaCloud departs from the protocol, the chapter states the protocol's rule and links to an entry of [Appendix C](appendix-c-known-limitations.md).

**Reference implementation notes.** Blocks that start with **Reference implementation** describe what OrcaSonar does where the protocol allows more than one behaviour. They are informative, not requirements.

**Example values.** Examples use the device id `printer-0a1b2c3d4e`, the printer address `192.0.2.10`, the slicer address `192.0.2.20`, host names under `example.com`, and the placeholders `<access-code>`, `<access-token>` and `<connector-token>`. Cloud identifiers are shown as UUIDs such as `11111111-1111-4111-8111-111111111111` (printer id) and `22222222-2222-4222-8222-222222222222` (connector id). Slicer `sequence_id`s in examples start at 20001 and Printer status `sequence_id`s at 30001.

**JSON.** Messages are UTF-8 JSON objects. Several numeric fields are sent as strings; each field table gives the exact type. Unknown fields MUST be ignored by both sides.

## Reference implementation

OrcaSonar is the open-source reference implementation of the Printer role. It runs beside Klipper, translates the protocol into Klipper's API, and connects the printer to OrcaCloud. It ships with a Docker-based simulator of a complete printer and with the protocol test tool described in [Conformance and testing](13-conformance.md). When this document and OrcaSonar disagree, this document is the specification and the difference is a defect in one of them.

## Glossary

The terms a first-time reader needs are below. The [Glossary](glossary.md) defines every term the specification uses.

| Term | Meaning |
|---|---|
| Access code | The printer's LAN secret. It is the MQTT password of the LAN session. |
| Capability manifest | The reply to `info.get_capabilities`: the commands and features a Printer supports. The Slicer uses it to enable or refuse optional commands ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)). |
| Connector | The Printer's outbound session to the Cloud, and the credentials that identify it. |
| Device id | The Printer's stable identifier on the LAN. It appears in discovery and in the topic names. |
| Diff | A `print.push_status` report with `msg` 1 that carries only changed fields. |
| Full snapshot | A `print.push_status` report with `msg` 0 that carries the complete state. |
| Namespace | The single top-level key of a message (`print`, `pushing`, `info`, `system`, `files`, …) that groups related commands. |
| Printer id | The identifier the Cloud assigns to a paired Printer. It replaces the device id in topic names on the Cloud path. |
| Report topic | `device/{id}/report`. The Printer publishes replies, status reports and events here. |
| Request topic | `device/{id}/request`. Clients publish commands here. |
| `sequence_id` | A string of digits chosen by the sender of a request and echoed in the reply. |
| Slot | One filament position: a lane of a multi-material unit, or an external spool. |
