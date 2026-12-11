# Versioning and extensions

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter explains how OPCP evolves without breaking deployed Slicers and Printers: which version identifiers exist on the wire, how each side learns what the other supports, and how a manufacturer adds data or commands of its own without colliding with future protocol additions. A Printer implementer needs it before adding anything that is not in the command and field catalogues.

## In brief

- Messages carry no version: the capability manifest's `protocol_version` `"1.1.0"` marks the protocol level, and clients do not require an exact match on it ([Version identifiers](#version-identifiers), [Compatibility within 1.x](#compatibility-within-1x)).
- From the first public release, the protocol only grows within 1.x: never rename, retype or remove a command or field, and ignore every field you do not know ([Compatibility within 1.x](#compatibility-within-1x)).
- Answer a command you do not implement, in a namespace you know, with `-19` `"unsupported command"` ([Compatibility within 1.x](#compatibility-within-1x)).
- Send capability flags as a tristate, with `null` or an absent key for unknown, never `false` ([Compatibility within 1.x](#compatibility-within-1x)).
- Advertise your commands and features in the capability manifest, with the same values at the top level and under `capabilities.protocol` ([Feature negotiation](#feature-negotiation)).
- Keep a replaced field, command or route accepted for at least two minor protocol versions ([Deprecation](#deprecation)).
- Put vendor data in an `ext` object, keyed by your vendor id, inside the namespace object ([Vendor fields](#vendor-fields)).
- Name vendor commands `{namespace}.{vendor}_{name}` and vendor flags `support_{vendor}_{feature}`, and expect vendor commands to work on the LAN only ([Vendor commands](#vendor-commands), [Vendor capability flags and features](#vendor-capability-flags-and-features)).
- Never define a new namespace, a command name without a vendor prefix or an `orca.*` schema identifier ([Reserved](#reserved)).

## Version identifiers

Individual messages carry no version. Version information exists in the places below, and only the capability manifest describes the protocol itself.

| Identifier | Where | Value | Read by |
|---|---|---|---|
| `protocol_version` | Capability manifest (top level of the `info.get_capabilities` reply) | `"1.1.0"` | Returned by the Cloud with the printer's information (`GET /info`) as the connector's protocol version; no client changes its behaviour on it |
| `schema_version` | Capability manifest | `"1.1.0"` | Not read by any client |
| `conformance_level` | Capability manifest | e.g. `"Core"` | Returned by the Cloud with the printer's information (`GET /info`); no client changes its behaviour on it |
| `profile` | Capability manifest | e.g. `"bridge_adapter"` | Not read by any client |
| `flags_schema` | `capabilities.flags_schema` in the manifest | `"orca.capabilities.v1"` | Identifies the flag tristate contract |
| `topology_schema` | `capabilities.topology` in the manifest | `"orca.topology.v1"` | Consumers of the topology model |
| `filament_schema` | `filament_state` in `push_status` | `"orca.filament.v1"` | Consumers of the spool inventory |
| `schema` | Cloud status checkpoint body | `"orca.printer_state.v1"` | The Cloud |
| `versions` / `version` | `camera.hello` / `camera.hello_ack` text frames on the Cloud session | `[1]` / `1` | Printer and Cloud ([Versioned session handshakes](#versioned-session-handshakes)) |
| `version` | `pushing.pushall` request | `1` | Sent by the Slicer; Printers do not need to read it |
| Firmware version | `info.get_version`, `module[]` entry named `ota`, field `sw_ver` | Free-form string | Read by clients and the Cloud |
| Client version | The client's WebSocket and HTTP `User-Agent` | — | Informational |

The `vN` suffix of the dotted schema identifiers (`orca.topology.v1` and the others) is a major version. The schemas pin each identifier to its exact value, so a block with another suffix does not validate, and a consumer SHOULD treat it as unknown rather than parse it.

The manifest's optional `agent_id` names the implementation (for example `"example-firmware"`); no client reads it. Beyond that, the protocol carries a Printer's software version only in `sw_ver` and a client's only in `User-Agent`.

The message schema also defines optional top-level metadata (`protocol_version`, `schema_version`, `sent_at_utc_ms`, `source`) next to the namespace object. A receiver MUST ignore top-level keys it does not recognise. A client MUST NOT add them to a command it sends through the Cloud, which drops any command object with more than one key ([Envelope](03-message-envelope.md#envelope)).

## Compatibility within 1.x

The rules below hold from the first public release of the protocol. Until that release, the specification changes in place, under the same `protocol_version`. From it on, within protocol major version 1, the protocol only grows:

- New commands, fields, namespaces, manifest keys and Cloud frames MAY be added, and they share `protocol_version` `"1.1.0"` with the base set: the value marks the major and minor level, not a revision. Clients MUST NOT require an exact match on it.
- Existing command names, field names, field types and meanings MUST NOT change or disappear. The Slicer reads most known fields without type checks: a known field with an unexpected JSON type can stop it from processing the rest of that message.
- A receiver MUST ignore fields it does not know, in every namespace object and in the manifest.
- A Printer MUST answer a command it does not implement in a namespace it knows with an error reply, `errno` `-19` and `reason` `"unsupported command"`, rather than staying silent:

  ```json
  {"print":{"command":"buzzer_ctrl","sequence_id":"20044","result":"fail","errno":-19,"reason":"unsupported command"}}
  ```

- A request in a namespace the Printer does not know is dropped without a reply ([Malformed requests](03-message-envelope.md#malformed-requests)), so a client cannot tell it from a lost message.
- Capability flags follow a tristate contract: `true`, `false`, an integer or an object is authoritative; `null` or an absent key means unknown. A Printer MUST NOT send `false` to mean "unknown".

A breaking change requires protocol major version 2. Version 1 has no in-band way to negotiate a major version, so a Printer cannot offer two major versions on the same topics.

## Feature negotiation

The capability manifest, returned by `info.get_capabilities`, is the feature-negotiation mechanism. Its full field list is in [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities), and [Command gating](04-status-reporting.md#command-gating) gives the commands a Slicer sends only when the manifest advertises them. A client requests it when it connects and keeps it until the connection ends, except that it requests it again when status advertises another `structure_hash` for the hardware topology ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)). The protocol defines no notice of any other manifest change, so a Printer cannot count on such a change reaching a live session before the next connection.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: info.get_capabilities (sequence_id 20004)
    Printer-->>Slicer: manifest (protocol_version, features, supported_commands, flags)
    Note over Slicer: client keeps the manifest until structure_hash changes or the session ends
    alt feature advertised
        Slicer->>Printer: print.ams_change_filament
        Printer-->>Slicer: reply with result success
    else not advertised
        Note over Slicer: a client may withhold a command the manifest does not list
    end
    Slicer->>Printer: command the Printer does not implement
    Printer-->>Slicer: result fail, errno -19, unsupported command
```

The manifest carries features and commands in two places: at the top level (`supported_features`, `supported_commands`) and under `capabilities.protocol` (`features`, `supported_commands`). Clients may read either place, so a Printer SHOULD send identical values in both.

### Versioned session handshakes

One handshake on the Cloud leg negotiates a version explicitly. After the Cloud acknowledges its subscription to `device/{printer_id}/request`, a Printer MAY send `{"type":"camera.hello","versions":[1]}` on its Cloud session, and one whose capability map lists `file_api` sends it, camera or not ([File channels](08-camera.md#file-channels)). A Cloud that supports one of the listed versions answers `{"type":"camera.hello_ack","version":1}`, and camera signaling then rides that session. Without an answer within 10 s the Printer falls back to the dedicated camera socket. Each new session negotiates again. A Printer MUST ignore Cloud text frames it does not understand. The frames are specified in [Printer side: signaling transports](08-camera.md#printer-side-signaling-transports) and [Frames on the socket](09-cloud-printer.md#frames-on-the-socket).

```mermaid
sequenceDiagram
    participant Printer
    participant Cloud
    Printer->>Cloud: SUBSCRIBE device/ID/request
    Cloud-->>Printer: SUBACK
    Printer->>Cloud: text frame camera.hello, versions 1
    alt Cloud supports version 1
        Cloud-->>Printer: text frame camera.hello_ack, version 1
        Note over Printer,Cloud: camera signaling on this session
    else no ack within 10 s
        Note over Printer: open the separate camera socket
    end
```

## Deprecation

From the first public release, a replaced field, command or route MUST stay accepted for at least two minor protocol versions after its replacement is published, and the replacement MUST be documented together with the deprecation. During that window both forms work: clients read both manifest locations, and the dedicated camera socket remains available to Printers whose Cloud does not acknowledge `camera.hello`. A Printer SHOULD emit the new form as soon as it implements it, and MAY keep emitting the old form until the window ends.

## Vendor extensions

A manufacturer MAY add data and commands of its own. The rules below keep extensions from colliding with each other and with future protocol additions, and keep them valid under the published schemas and the Cloud's filters.

Pick a **vendor id**: a short lowercase name of letters only, such as `acme`. Letters only, because command names allow only `a`–`z` and `_`.

### Vendor fields

- Put vendor fields inside the namespace object of a message, in one object named `ext` that holds one object per vendor id. Never add them at the top level of a message.
- Never change the meaning or type of a canonical field. Put a variant of a canonical value under `ext` instead.
- Never add a `result` field to a report.

```json
{"print":{"command":"push_status","sequence_id":"31002","msg":1,"mc_percent":42,"ext":{"acme":{"enclosure_door":"closed","filter_hours":118}}}}
```

The Slicer ignores `ext`, the Cloud relays it unchanged, and the message schema accepts it. A `print` object's `ext` is unrelated to the boolean `online.ext`, which the protocol does not define.

### Vendor commands

- Name a vendor command `{namespace}.{vendor}_{name}` in an existing namespace, using `a`–`z` and `_` only, for example `print.acme_purge_nozzle`. The manifest schema accepts no other form in `supported_commands`.
- List it in `supported_commands` so clients can discover it.
- Answer it like any command: echo `command` and `sequence_id`, and include `result` and `errno`.
- Vendor commands work on the LAN only. The Cloud forwards only the commands on its allowlist.
- The canonical message schema enumerates the commands it knows, so a vendor command does not validate against it. Validate vendor commands with a schema of your own.

```json
{"print":{"command":"acme_purge_nozzle","sequence_id":"20031","length_mm":40}}
```

```json
{"print":{"command":"acme_purge_nozzle","sequence_id":"20031","result":"success","errno":0,"reason":""}}
```

### Vendor capability flags and features

- Name a vendor flag `support_{vendor}_{feature}`. The manifest schema requires every key in `capabilities.flags` to match `support_[a-z0-9_]+`. Values follow the tristate contract.
- A vendor feature switch goes under `capabilities.protocol.features` as a boolean.
- The Slicer ignores flags and features it does not know.

A manifest that advertises one vendor command, one vendor feature and one vendor flag:

```json
{
  "protocol_version": "1.1.0",
  "schema_version": "1.1.0",
  "profile": "vendor_backend",
  "conformance_level": "Extended",
  "supported_commands": ["pushing.pushall", "info.get_version", "print.push_status", "print.acme_purge_nozzle"],
  "required_status_fields": ["command", "msg", "gcode_state", "mc_percent", "print_error", "nozzle_temper", "bed_temper"],
  "supported_features": { "lan": true, "cloud": false, "diff_updates": true, "acme_enclosure": true },
  "capabilities": {
    "flags_schema": "orca.capabilities.v1",
    "protocol": { "features": { "lan": true, "cloud": false, "diff_updates": true, "acme_enclosure": true } },
    "flags": { "support_send_to_sd": true, "support_chamber": null, "support_acme_enclosure": true }
  }
}
```

### Reserved

New namespaces, command names without a vendor prefix, and new `orca.*` schema identifiers are reserved for the protocol. A vendor MUST NOT define them. A namespace of its own would not work anyway: Printers drop requests in a namespace they do not know without a reply, the manifest schema accepts no other namespace in `supported_commands`, and the Cloud refuses it.
