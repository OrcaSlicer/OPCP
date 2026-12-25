# Orca Printing Communication Protocol

**Protocol version:** 1.1 &nbsp;·&nbsp; **Status:** draft

Until the first public release of the protocol, the specification changes in place, under the same `protocol_version`. From that release on, the protocol only grows within major version 1 ([Compatibility within 1.x](12-versioning.md#compatibility-within-1x)).

The Orca Printing Communication Protocol (OPCP) is how a Client on the local network finds a 3D printer, connects to it, watches its status, sends it jobs and controls it. Any printer can implement it, whatever its firmware, and any program can be a Client.

This specification is the contract between the two roles, Client and Printer ([The system at a glance](#the-system-at-a-glance)): what each sends, accepts and answers on the wire, in discovery, the LAN session, the message format, status reporting, the commands, file transfer and the camera. It is written for anyone who builds a Printer or a Client. Some values come from registries outside it: the printer model ([Device identity](01-discovery.md#device-identity)), the filament id ([Filament identity](06-filament.md#filament-identity)), the material type ([Generic filaments](06-filament.md#generic-filaments)), and the error codes that OPCP takes from a catalogue other than its own ([Codes and explanatory text](14-error-identifiers.md#codes-and-explanatory-text)). The JSON Schema and the reference traces that help to check an implementation are published with it ([Conformance artifacts](13-conformance.md#conformance-artifacts)).

The [Orca Protocol Explorer](orca-protocol-explorer.html) is an interactive companion that animates the message flows of this specification. It is informative.

## The system at a glance

```mermaid
flowchart LR
    subgraph LAN["Local network"]
        C["Client"]
        P["Printer"]
    end
    C -- "1 · SSDP search, HTTP identity" --> P
    C <-- "2 · MQTT over WebSocket<br/>commands and reports" --> P
    C -- "3 · HTTP downloads and uploads" --> P
```

| Role | What it is | In the protocol |
|---|---|---|
| **Client** | Any program that speaks the client side of the protocol: a slicer, a web page, a relay, a test tool. | Sends commands, receives replies and reports. |
| **Printer** | The printer-side implementation, built into the printer or running as a service beside its firmware. | Answers discovery, hosts the LAN session, executes commands, reports status. |

The **firmware** is the motion controller behind the Printer. It is outside the protocol.

[Transport stack](02-lan-connection.md#transport-stack) gives the layers of the LAN session, and the table below every network endpoint.

## Ports and endpoints at a glance

The network endpoints of a Printer, and the announcements it can send. The table is an index: the section in its last column defines each entry.

| Endpoint | Transport and port | Needed for | Defined in |
|---|---|---|---|
| SSDP search: `M-SEARCH` to `239.255.255.250:1900`, answered with a unicast `200 OK` that carries the identity | UDP 1900 | Level 1 | [SSDP search](01-discovery.md#ssdp-search) |
| SSDP `ssdp:alive` announcements, sent by the Printer | UDP, multicast to `239.255.255.250:1900` | Optional | [Announcements](01-discovery.md#announcements-optional) |
| Identity page `GET /` | HTTP, TCP 8280 or the port given with the Printer's address | Level 1 | [Manual add by IP address](01-discovery.md#manual-add-by-ip-address) |
| LAN session `GET /mqtt`: WebSocket, MQTT 3.1.1 | `ws://`, TCP 8280 | Level 2 | [Addressing](02-lan-connection.md#addressing) |
| Download `GET /files/download`; upload `POST /files/uploads`, `PUT /files/uploads/{upload_id}`, `POST /files/uploads/{upload_id}/commit` | HTTP, on the session's host and port | Level 4 | [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) |
| A file of the current job's project: `GET /files/project_file` | HTTP, on the session's host and port | `support_skip_objects` | [Files of the current project](07-files-and-print-jobs.md#files-of-the-current-project) |
| Camera streams, at the URLs in `ipcam.streams` | MJPEG or snapshots over HTTP or HTTPS, or RTSP or RTSPS, on any port, without credentials | Level 6 | [LAN playback](08-camera.md#lan-playback) |
| The job's picture, at the URL in `thumbnail_url` | HTTP or HTTPS, on any port, without credentials | Optional | [Job and progress](04-status-reporting.md#job-and-progress) |

## A LAN session in ten steps

This is the conversation that connects a Client to a Printer, in outline. The chapters named below the diagram specify each step.

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: 1. M-SEARCH (UDP multicast 239.255.255.250:1900)
    Printer-->>Client: 2. 200 OK (device id, name, model)
    Note over Client: the Client has the Printer's access code
    Client->>Printer: 3. GET /mqtt (WebSocket upgrade, subprotocol mqtt), then MQTT CONNECT (user name, access code)
    Printer-->>Client: 4. CONNACK
    Client->>Printer: 5. SUBSCRIBE device/{device_id}/report
    Printer-->>Client: 6. SUBACK
    Client->>Printer: 7. pushing.pushall, info.get_version, info.get_capabilities
    Printer-->>Client: 8. print.push_status (full snapshot), version, capabilities
    Printer-->>Client: 9. print.push_status (diffs, whenever something changes)
    Client->>Printer: 10. commands (print.pause, print.gcode_line, ...), each answered on the report topic
```

Steps 1 and 2 are [Discovery](01-discovery.md). Steps 3 to 7 are the [LAN connection and handshake](02-lan-connection.md). Steps 8 and 9 are [Status reporting](04-status-reporting.md). Step 10 uses the [Message envelope](03-message-envelope.md) and the [Command reference](05-commands.md).

The Client publishes a request to `device/{device_id}/request`:

```json
{"print": {"command": "pause", "sequence_id": "20017"}}
```

The Printer publishes the reply to `device/{device_id}/report`, with the `command` and the `sequence_id` of the request:

```json
{"print": {"command": "pause", "sequence_id": "20017", "result": 0}}
```

Status travels on the same report topic. A full snapshot carries `"msg": 0` and every field the Printer reports; a diff carries `"msg": 1` and only what changed:

```json
{"print": {"command": "push_status", "msg": 1, "sequence_id": "31004", "gcode_state": "PAUSE"}}
```

## What a printer has to implement

The protocol has six levels, each of which includes the levels before it.

| Level | Name | What it adds | Chapters |
|---|---|---|---|
| 1 | Visible | The SSDP search response and the identity page | [1](01-discovery.md) |
| 2 | Connected | The LAN session and its handshake, the message envelope, status reports, version and capability reporting | [2](02-lan-connection.md), [3](03-message-envelope.md), [4](04-status-reporting.md) |
| 3 | Controllable | Job control, motion, temperature, lights and speed, G-code passthrough, the error-dialog commands, and the gated controls the Printer reports, such as its fans | [5](05-commands.md), [7](07-files-and-print-jobs.md) |
| 4 | Printable | The file commands, the byte transfers, the print starts and the print history | [5](05-commands.md), [7](07-files-and-print-jobs.md) |
| 5 | Multi-material | The slot group in status, the topology, and the gated filament features the Printer reports: slot editing, per-print filament mapping, loading and unloading, unit control and drying | [6](06-filament.md) |
| 6 | Camera | The stream URLs in status, and the camera and AI-detection commands | [8](08-camera.md) |

Some commands belong to no level ([Commands outside the levels](05-commands.md#commands-outside-the-levels)). [Conformance](13-conformance.md) defines what conformance means for a Printer and for a Client, and [Levels](13-conformance.md#levels) lists, per level, what belongs to it.

## Chapters

| | Chapter | Covers |
|---|---|---|
| 1 | [Discovery](01-discovery.md) | SSDP search, device identity, adding a printer by address |
| 2 | [LAN connection and handshake](02-lan-connection.md) | WebSocket and MQTT session, authentication, topics, the handshake, keep-alive, reconnection, the LAN HTTP surface |
| 3 | [Message envelope and conventions](03-message-envelope.md) | Namespaces, `sequence_id`, replies, errors, firmware commands, retries, value conventions, limits |
| 4 | [Status reporting and data model](04-status-reporting.md) | Full snapshots and diffs, the print state machine, the status field registry, version and capability reporting |
| 5 | [Command reference](05-commands.md) | Every command with its level and its gate, and its request, reply and errors or a link to the section that defines them |
| 6 | [Filament system](06-filament.md) | Filament slots and units, the topology, slot editing, per-print filament mapping, loading, drying |
| 7 | [Files and print jobs](07-files-and-print-jobs.md) | File commands, byte transfers, print start, job control, timelapse videos |
| 8 | [Camera](08-camera.md) | Stream URLs on the LAN, camera and AI-detection commands |
| 11 | [Security](11-security.md) | Trust model, credentials, permissions, transport security, secrets, rate limiting, input validation |
| 12 | [Versioning and extensions](12-versioning.md) | Version identifiers, compatibility rules, feature negotiation, extensions |
| 13 | [Conformance](13-conformance.md) | The two conformance targets, the levels and what belongs to each, the published artifacts |
| 14 | [Error identifiers](14-error-identifiers.md) | Device conditions and HMS items: the code layouts, how a code names a unit or a slot, and the OPCP catalogue |
| | [Glossary](glossary.md) | The terms of the specification, each with a link to the section that defines it |

Chapter numbers 9 and 10 are not assigned.

## Conventions

**Roles.** Each requirement is stated on the role that has to meet it, Client or Printer. "Sender" and "receiver" name whichever side writes or reads a message, for a rule that binds both. How a program implements a role is outside this specification. Where a program and this specification disagree, this specification governs.

**Requirement keywords.** MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in RFC 2119 and RFC 8174, and only in capitals.

**Normative text.** The bodies of the numbered chapters are normative, read with these conventions. Each rule, and each interval, timeout and size limit, is defined in the section of its subject, and other places refer to that section. Examples, diagrams and overview tables (tables that only name what other sections define) are informative, except where a rule of a chapter refers to one for its content, as the rules on the levels do to the [command summary](05-commands.md#summary). The [Glossary](glossary.md) and the Protocol Explorer are informative. Where an informative part differs from the text of a chapter, the chapter governs. A message that a chapter requires to be sent as shown is part of the rule and not an example.

**Field tables.** The Required column of a field table binds the sender of the message: "Yes" means that it MUST send the field, "No" that it MAY leave the field out, and a condition that it MUST send the field when the condition holds. The table of a command's reply describes a reply with `result` `0`: a failure reply needs only the common [reply fields](03-message-envelope.md#reply-fields) and those that the command's section gives for a failure. A requirement keyword in the column applies as it stands. A field's description can narrow what the column says. Where a section gives the column another value or meaning, that section governs, as the [Field registry](04-status-reporting.md#field-registry) does for the fields of a status report.

**Schema.** The JSON Schema published with this specification is a machine-readable aid: where it and this text differ, the text wins. [Conformance artifacts](13-conformance.md#conformance-artifacts) gives the rule for validating a Printer's messages against it.

**Example values.** Examples use the device id `printer-0a1b2c3d4e`, the Printer's address `192.0.2.10` and the placeholder `<access-code>`. They number requests from 20001 and status reports from 30001.

**JSON.** Messages are UTF-8 JSON objects. Several numeric fields are sent as strings; each field table gives the exact type. A receiver MUST ignore fields it does not know, except where the section that defines a field says otherwise ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)).
