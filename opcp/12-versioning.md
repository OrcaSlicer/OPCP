# Versioning and extensions

Part of the [Orca Printing Communication Protocol](README.md) specification.

The revised values and meanings of [error identifiers](14-error-identifiers.md),
including command `errno` and Cloud HTTP `error.code`, are an exception to this
chapter's 1.x compatibility rules. Existing implementations need changes.

This chapter explains how OPCP evolves without breaking deployed Slicers and Printers: which version identifiers exist on the wire, how each side learns what the other supports, and how a manufacturer adds data or commands of its own without colliding with future protocol additions. A Printer implementer needs it before adding anything that is not in the command and field catalogues.

## In brief

- Messages carry no version: the capability manifest's `protocol_version` `"1.1.0"` marks the protocol level, and clients do not require an exact match on it ([Version identifiers](#version-identifiers), [Compatibility within 1.x](#compatibility-within-1x)).
- Within 1.x the protocol only grows: never rename, retype or remove a command or field, and ignore every field you do not know ([Compatibility within 1.x](#compatibility-within-1x)).
- Answer a command you do not implement, in a namespace you know, with OPCP code `2147500034` (`0x80004002`) ([Compatibility within 1.x](#compatibility-within-1x)).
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
| `protocol_version` | Capability manifest (top level of the `info.get_capabilities` reply) | `"1.1.0"` | The Cloud, which returns it in its printer information as the connector's protocol version. Not read by the Slicer |
| `schema_version` | Capability manifest | `"1.1.0"` | Not read by any client |
| `conformance_level` | Capability manifest | e.g. `"Core"` | The Cloud, which returns it in its printer information. Not read by the Slicer |
| `profile` | Capability manifest | e.g. `"bridge_adapter"` | Not read by any client |
| `flags_schema` | `capabilities.flags_schema` in the manifest | `"orca.capabilities.v1"` | Identifies the flag tristate contract |
| `topology_schema` | `capabilities.topology` in the manifest; `topology_state` in reports | `"orca.topology.v1"` | Consumers of the topology model |
| `filament_schema` | `filament_state` in `push_status` | `"orca.filament.v1"` | Consumers of the spool inventory |
| `schema` | Cloud status checkpoint body | `"orca.printer_state.v1"` | The Cloud. The reference manifest also names it in `supported_features.cloud_status_snapshot_schema`, which no client reads |
| `versions` / `version` | `camera.hello` / `camera.hello_ack` text frames on the Cloud session | `[1]` / `1` | Printer and Cloud ([Versioned session handshakes](#versioned-session-handshakes)) |
| `version` | `pushing.pushall` request | `1` | Sent by the Slicer; Printers do not need to read it |
| Firmware version | `info.get_version`, `module[]` entry named `ota`, field `sw_ver` | Free-form string | Shown by the Slicer; read by the Cloud |
| Client version | WebSocket `User-Agent: OrcaSlicer`; HTTP `User-Agent: OrcaSlicer/{version}` | — | Informational |

The `vN` suffix of the dotted schema identifiers (`orca.topology.v1` and the others) is a major version. The schemas pin each identifier to its exact value, so a block with another suffix does not validate, and a consumer SHOULD treat it as unknown rather than parse it.

The manifest's optional `agent_id` names the implementation (`"orcasonar"` for the reference); no client reads it. Beyond that, the protocol carries a Printer's software version only in `sw_ver` and the Slicer's only in `User-Agent`.

> **Reference implementation.** OrcaSonar reports the Klipper host's software version as `ota.sw_ver` and adds one module per micro-controller, without `sn`, carrying that controller's version ([L-SONAR-05](appendix-c-known-limitations.md#l-sonar-05)). Its own build version travels outside OPCP, and its SSDP `SERVER` header is the constant `OrcaSonar/1.1 UPnP/1.1`.

The message schema also defines optional top-level metadata (`protocol_version`, `schema_version`, `sent_at_utc_ms`, `source`) next to the namespace object. Neither the Slicer nor the reference Printer sends it. A receiver MUST ignore top-level keys it does not recognise; OrcaSonar does. A client MUST NOT add them to a command it sends through the Cloud, which drops any command object with more than one key ([Envelope](03-message-envelope.md#envelope)).

## Compatibility within 1.x

Within protocol major version 1, the protocol only grows:

The native LAN file endpoints are an addition to the Level 4 baseline. A Printer conforming to this revision serves them as well as the legacy endpoints. A legacy-only Printer needs an upgrade to accept uploads from a native-only client; native clients do not silently fall back after a failure. Existing clients continue to use the legacy endpoints.

- New commands, fields, namespaces, manifest keys and Cloud frames MAY be added. The `files` namespace, per-print `filament_mapping`, the `camera.hello` handshake and the [console stream](09-cloud-printer.md#console-stream) are such additions, and they share `protocol_version` `"1.1.0"` with the base set: the value marks the major and minor level, not a revision. Clients MUST NOT require an exact match on it.
- Existing command names, field names, field types and meanings MUST NOT change or disappear. The Slicer reads most known fields without type checks: a known field with an unexpected JSON type can stop it from processing the rest of that message.
- A receiver MUST ignore fields it does not know, in every namespace object and in the manifest.
- A Printer MUST answer a command it does not implement in a namespace it knows with an error reply, `errno` `2147500034` and `reason` `"unsupported command"`, rather than staying silent:

  ```json
  {"print":{"command":"buzzer_ctrl","sequence_id":"20044","result":"fail","errno":2147500034,"reason":"unsupported command"}}
  ```

- A request in a namespace the Printer does not know is dropped without a reply ([Malformed requests](03-message-envelope.md#malformed-requests)), so a client cannot tell it from a lost message.
- Capability flags follow a tristate contract: `true`, `false`, an integer or an object is authoritative; `null` or an absent key means unknown. A Printer MUST NOT send `false` to mean "unknown".

A breaking change requires protocol major version 2. Version 1 has no in-band way to negotiate a major version, so a Printer cannot offer two major versions on the same topics.

## Feature negotiation

The capability manifest, returned by `info.get_capabilities`, is the feature-negotiation mechanism. Its full field list is in [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities). The Slicer requests it only when it connects and keeps it per device until the connection ends. It uses the manifest to decide whether to send the filament commands, and sends every other command whether or not it is listed; [How the Slicer uses the manifest](04-status-reporting.md#how-the-slicer-uses-the-manifest) gives the full table and the rules for when the Slicer forgets or replaces a manifest. The protocol defines no notice of a manifest change, so a Printer cannot count on a change reaching a live session before the next connection.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: info.get_capabilities (sequence_id 20004)
    Printer-->>Slicer: manifest (protocol_version, features, supported_commands, flags)
    Note over Slicer: cache per device, gate AMS commands
    alt feature advertised
        Slicer->>Printer: print.ams_change_filament
        Printer-->>Slicer: reply with result success
    else not advertised
        Note over Slicer: refused locally, nothing sent
    end
    Slicer->>Printer: command the Printer does not implement
    Printer-->>Slicer: result fail, errno 2147500034, unsupported command
```

The manifest carries features and commands in two places: at the top level (`supported_features`, `supported_commands`) and under `capabilities.protocol` (`features`, `supported_commands`). The Slicer reads both: it takes the union of the command lists, and a boolean feature present in both places takes the `capabilities.protocol` value. A Printer SHOULD send identical values in both places.

> **Reference implementation.** OrcaSonar's top-level `supported_features` carries two keys that `capabilities.protocol.features` lacks: `cloud_status_snapshot` and `cloud_status_snapshot_schema`.

### Versioned session handshakes

One handshake on the Cloud leg negotiates a version explicitly. After the Cloud acknowledges its subscription to `device/{printer_id}/request`, a Printer with a camera MAY send `{"type":"camera.hello","versions":[1]}` on its Cloud session. A Cloud that supports one of the listed versions answers `{"type":"camera.hello_ack","version":1}`, and camera signaling then rides that session. Without an answer within 10 s the Printer falls back to the dedicated camera socket. Each new session negotiates again. A Printer MUST ignore Cloud text frames it does not understand. The frames are specified in [Printer side: signaling transports](08-camera.md#printer-side-signaling-transports) and [Frames on the socket](09-cloud-printer.md#frames-on-the-socket).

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

A replaced field, command or route MUST stay accepted for at least two minor protocol versions after its replacement is published, and the replacement MUST be documented together with the deprecation. During that window both forms work: the Slicer reads both manifest locations, and the dedicated camera socket remains available to Printers whose Cloud does not acknowledge `camera.hello`. A Printer SHOULD emit the new form as soon as it implements it, and MAY keep emitting the old form until the window ends.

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
