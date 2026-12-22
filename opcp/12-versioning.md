# Versioning and extensions

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter explains how OPCP evolves without breaking deployed Slicers and Printers: which version identifiers exist on the wire, how each side learns what the other supports, and how extensions add data, capabilities and commands of their own without colliding with each other or with protocol additions. A Printer implementer needs it before adding anything that is not in the command and field catalogues.

## In brief

- Messages carry no version: the capability manifest's `protocol_version` `"1.1.0"` marks the protocol level, and clients do not require an exact match on it ([Version identifiers](#version-identifiers), [Compatibility within 1.x](#compatibility-within-1x)).
- From the first public release, the protocol only grows within 1.x: never rename, retype or remove a command or field, and ignore every field you do not know ([Compatibility within 1.x](#compatibility-within-1x)).
- Answer a command you do not implement, in a namespace you know, with `-19`; `reason` is optional ([Compatibility within 1.x](#compatibility-within-1x)).
- Send capability flags as a tristate, with `null` or an absent key for unknown, never `false` ([Compatibility within 1.x](#compatibility-within-1x)).
- Advertise your optional features as flags in the capability manifest ([Feature negotiation](#feature-negotiation)).
- Keep a replaced field, command or route accepted for at least two minor protocol versions ([Deprecation](#deprecation)).
- Put the state and the capabilities of an extension under its own name in the `extensions` object of status and of the capability manifest, and send it commands with `system.ext_cmd` ([Extensions](#extensions)).
- Never define a namespace, a command name, an event, a flag or a field of your own anywhere else ([Reserved](#reserved)).

## Version identifiers

Individual messages carry no version. Version information exists in the places below, and only the capability manifest describes the protocol itself.

| Identifier | Where | Value | Read by |
|---|---|---|---|
| `protocol_version` | Capability manifest (top level of the `info.get_capabilities` reply) | `"1.1.0"` | No client changes its behaviour on it |
| `schema_version` | Capability manifest | `"1.1.0"` | Not read by any client |
| `version` | `pushing.pushall` request | `1` | Sent by the Slicer; Printers do not need to read it |
| Firmware version | `info.get_version`, `module[]` entry named `ota`, field `sw_ver` | Free-form string | Read by clients |
| Client version | The client's WebSocket and HTTP `User-Agent` | — | Informational |

The manifest's optional `agent_id` names the implementation (for example `"example-firmware"`); no client reads it. Beyond that, the protocol carries a Printer's software version only in `sw_ver` and a client's only in `User-Agent`.

The message schema also defines optional top-level metadata (`protocol_version`, `schema_version`, `sent_at_utc_ms`, `source`) next to the namespace object, and a status report may carry its timestamp `t_utc` there ([Timestamps](03-message-envelope.md#timestamps)). A receiver MUST ignore top-level keys it does not recognise.

## Compatibility within 1.x

The rules below hold from the first public release of the protocol. Until that release, the specification changes in place, under the same `protocol_version`. From it on, within protocol major version 1, the protocol only grows:

- New commands, fields, namespaces and manifest keys MAY be added, and they share `protocol_version` `"1.1.0"` with the base set: the value marks the major and minor level, not a revision. Clients MUST NOT require an exact match on it.
- Existing command names, field names, field types and meanings MUST NOT change or disappear. The Slicer reads most known fields without type checks: a known field with an unexpected JSON type can stop it from processing the rest of that message.
- A receiver MUST ignore fields it does not know, in every namespace object and in the manifest.
- A Printer MUST answer a command it does not implement in a namespace it knows with an error reply, `result` `-19`, rather than staying silent. It MAY include a `reason`:

  ```json
  {"print":{"command":"buzzer_ctrl","sequence_id":"20044","result":-19,"reason":"unsupported command"}}
  ```

- A request in a namespace the Printer does not know is dropped without a reply ([Malformed requests](03-message-envelope.md#malformed-requests)), so a client cannot tell it from a lost message.
- Capability flags follow a tristate contract: `true`, `false`, an integer or an object is authoritative; `null` or an absent key means unknown. A Printer MUST NOT send `false` to mean "unknown".

A breaking change requires protocol major version 2. Version 1 has no in-band way to negotiate a major version, so a Printer cannot offer two major versions on the same topics.

## Feature negotiation

The capability manifest, returned by `info.get_capabilities`, is the feature-negotiation mechanism. Its full field list is in [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities), and [Command gating](04-status-reporting.md#command-gating) gives the commands a Slicer sends only when a flag in it is `true`. The manifest lists no commands: a client sends every other command without a gate, and a Printer answers one it does not implement with `-19`. A client requests it when it connects, and again until it has a usable reply. Whenever the manifest changes, the Printer pushes the whole new manifest unasked, before the first status that reflects the change, and the client replaces its manifest; it keeps the manifest until it receives another usable manifest, a pushed one or a reply ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)). The hardware, the manifest's topology, changes the same way ([Topology changes](06-filament.md#topology-changes)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: info.get_capabilities (sequence_id 20004)
    Printer-->>Slicer: manifest (protocol_version, flags, topology)
    Note over Slicer: client keeps the manifest until it receives another usable manifest
    alt support_fms true
        Slicer->>Printer: print.ams_change_filament
        Printer-->>Slicer: reply with result 0
    else support_fms not true
        Note over Slicer: the client sends no load or unload
    end
    Slicer->>Printer: command the Printer does not implement
    Printer-->>Slicer: result -19, unsupported command
```

## Deprecation

From the first public release, a replaced field, command or route MUST stay accepted for at least two minor protocol versions after its replacement is published, and the replacement MUST be documented together with the deprecation. During that window both forms work; clients, for example, read both manifest locations. A Printer SHOULD emit the new form as soon as it implements it, and MAY keep emitting the old form until the window ends.

## Extensions

An **extension** adds something to a Printer that OPCP does not define: data, capabilities or commands. A manufacturer can write one, and so can the author of a plugin, so a Printer may have several. Each has a name of its own: its state and its capabilities stand under that name in one object, `extensions`, and a command reaches it by that name. OPCP never defines a key inside an extension's entry, and only two in its commands, so nothing an extension adds can collide with a later version of the protocol.

### The `extensions` object

`extensions` holds one entry per extension: the key is the extension's name, and the value is an object that belongs to the extension alone.

| Where `extensions` stands | What an entry holds |
|---|---|
| In the `print` object of [`print.push_status`](04-status-reporting.md#printpush_status) | The extension's live state |
| In the capability manifest, beside `capabilities` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)) | The extension's capabilities, and what else describes it |

The manifest of a Printer with two extensions:

```json
{
  "protocol_version": "1.1.0",
  "schema_version": "1.1.0",
  "capabilities": {
    "flags": { "support_send_to_sd": true, "support_chamber": null }
  },
  "extensions": {
    "acme": { "format": "acme.v1", "custom_capabilities": { "support_purge_nozzle": true, "purge_length_max_mm": 100 } },
    "spool_scale": {}
  }
}
```

Its status:

```json
{"print":{"command":"push_status","sequence_id":"31002","msg":1,"print_percent":42,"extensions":{"acme":{"filter_hours":118},"spool_scale":{"weight_g":812}}}}
```

- A name is made of the lower-case letters `a`–`z`, digits, `_`, `-` and `.`, and begins with a letter or a digit. No two extensions of a Printer have the same name, and an extension keeps its name.
- What is inside an entry, its keys, their types and their meaning, is the extension's own. Every key inside `acme` and `spool_scale` in these examples is one their authors chose, not a name OPCP defines.
- The manifest lists every extension the Printer has, with `{}` for one that has nothing to say there. When an extension is added or removed, the manifest changes, so the Printer pushes the new one ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)), and a client drops the state of an extension that the new manifest does not list.
- A client reads the extensions it knows by name and ignores every other one.
- A capability of an extension goes in its entry, never in `capabilities.flags` or among the `support_*` fields of status, which hold only the flags OPCP defines ([Capability flags](04-status-reporting.md#capability-flags)).
- An extension never changes the type or the meaning of a field OPCP defines. It puts its variant of the value in its own entry.
- In status, `extensions` merges like any other object: a diff may carry only the extension, and only the keys in it, that changed. A key left out keeps its last value, so clear one by sending it empty or `false` ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)).
- `extensions` counts towards the size limit of the message it is in ([Size limits](03-message-envelope.md#size-limits)), and every connected client can read it, so it never holds a secret ([Secrets in logs and reports](11-security.md#secrets-in-logs-and-reports)).

### Extension commands

A command for an extension is a [`system.ext_cmd`](05-commands.md#systemext_cmd) request. Everything in it that concerns the extension is in one object, `extension`: `name` says which extension it is for, `action` says what the extension is to do, and every other field is the extension's own:

```json
{"system":{"command":"ext_cmd","sequence_id":"20031","extension":{"name":"acme","action":"purge_nozzle","length_mm":40}}}
```

```json
{"system":{"command":"ext_cmd","sequence_id":"20031","result":0,"extension":{"name":"acme","action":"purge_nozzle","purged_mm":40}}}
```

The reply repeats `name` and `action`, so every client that receives it knows what it answers. These two are the only keys OPCP defines in `extension`, so an extension gives no field of its own either name.

A command name of an extension's own, such as `print.purge_nozzle`, is not allowed, and the message schema rejects it.

### Reserved

Namespaces, command names, event names, capability flags and every other field outside an extension's entry and the `extension` object of its commands are reserved for the protocol. An extension MUST NOT define one of its own. A namespace of its own would not work anyway: Printers drop requests in a namespace they do not know without a reply ([Malformed requests](03-message-envelope.md#malformed-requests)), and the message schema knows no other namespace.
