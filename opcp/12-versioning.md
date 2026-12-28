# Versioning and extensions

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter says which version identifiers exist on the wire, how the protocol can change within major version 1 without breaking deployed Clients and Printers, and how a Printer carries data, capabilities and commands that OPCP does not define, as named extensions, without colliding with later additions to the protocol. It applies from level 2; extensions belong to no level ([What a printer has to implement](README.md#what-a-printer-has-to-implement)).

## Version identifiers

Only the capability manifest says which version of the protocol a Printer implements. The protocol carries version information in these places:

| Identifier | Where | Value | Meaning |
|---|---|---|---|
| `protocol_version` | Capability manifest (top level of the `info.get_capabilities` reply) | `"1.1.0"` | The version of the protocol. Informational ([Compatibility within 1.x](#compatibility-within-1x)) |
| `schema_version` | Capability manifest | `"1.1.0"` | Informational |
| `version` | `pushing.pushall` request | `1` | Optional. It has no effect ([`pushing.pushall`](04-status-reporting.md#pushingpushall)) |
| Firmware version | `info.get_version`, `module[]` entry named `ota`, field `sw_ver` | Non-empty string, free-form | The Printer's firmware version ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)) |

The manifest's optional `agent_id` names the implementation, for example `"example-firmware"`. It is informational.

## Compatibility within 1.x

From the first public release of the protocol, the protocol only grows within major version 1: a revision of this specification MAY add commands, fields, namespaces and manifest keys, and MUST NOT change or remove existing command names, field names, field types, routes and meanings.

What a revision adds comes under the same `protocol_version`: the value names the protocol's major and minor version, not a revision. It does not say which additions a Printer has: the capability flags say which optional features it has ([Feature negotiation](#feature-negotiation)), and it answers `-19` to a command it does not implement. A Client MUST NOT require an exact match on `protocol_version`.

Rules of other chapters make that growth safe:

- A receiver ignores the fields it does not know ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)) and the top-level keys it does not know ([Envelope](03-message-envelope.md#envelope)).
- A Printer answers `-19` to a command it does not implement in a namespace it knows ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)). A request in a namespace it does not know is malformed and gets no reply, which a Client cannot tell from a lost message ([Malformed requests](03-message-envelope.md#malformed-requests)).
- `null` or an absent key means that a capability flag is unknown; `false` never does ([Capability flags](04-status-reporting.md#capability-flags)).

A breaking change requires protocol major version 2. Version 1 has no in-band way to negotiate a major version, so a Printer cannot offer two major versions on the same topics.

## Feature negotiation

A Printer says which optional features it has with the flags of its capability manifest, the reply to `info.get_capabilities` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)). The Gate column of the [command summary](05-commands.md#summary) gives the commands each flag opens ([Command gating](04-status-reporting.md#command-gating)). The manifest holds until the Printer publishes another, which it does whenever anything in it changes ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)).

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: info.get_capabilities (sequence_id 20004)
    Printer-->>Client: manifest (protocol_version, flags, topology)
    Note over Client,Printer: this manifest holds until the Printer publishes another
    alt support_fms true
        Client->>Printer: print.ams_change_filament
        Printer-->>Client: reply with result 0
    else support_fms not true
        Note over Client,Printer: the Printer does not accept print.ams_change_filament
    end
    Client->>Printer: command the Printer does not implement
    Printer-->>Client: result -19, unsupported command
```

## Extensions

An **extension** adds something to a Printer that OPCP does not define: data, capabilities or commands. A Printer can have several. Each has a name of its own: its state and its capabilities stand under that name in one object, `extensions`, and a command reaches it by that name, so nothing an extension adds can collide with a later version of the protocol.

### The `extensions` object

`extensions` holds one entry per extension: the key is the extension's name, and the value is an object. OPCP defines no key inside an entry: its keys, their types and their meaning are the extension's own.

| Where `extensions` stands | What an entry holds |
|---|---|
| In the `print` object of [`print.push_status`](04-status-reporting.md#printpush_status) | The extension's live state |
| In the capability manifest, beside `capabilities` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)) | The extension's capabilities, and what else describes it |

The manifest of a Printer with two extensions, as the reply to `info.get_capabilities`:

```json
{
  "info": {
    "command": "get_capabilities",
    "sequence_id": "20004",
    "result": 0,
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
}
```

Its status:

```json
{"print":{"command":"push_status","sequence_id":"31002","msg":1,"print_percent":42,"extensions":{"acme":{"filter_hours":118},"spool_scale":{"weight_g":812}}}}
```

- An extension's name is made of the lower-case letters `a`–`z`, digits, `_`, `-` and `.`, and begins with a letter or a digit. An extension keeps its name.
- The manifest lists every extension the Printer has, with `{}` for one that has nothing to say there. Adding or removing an extension changes the manifest, so the Printer publishes the new one ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)). The state of an extension that the newest manifest does not list is void.
- In status, `extensions` merges like any other object: a diff can carry only the extension, and only the keys in it, that changed. [Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs) defines how a diff merges and how it clears a value.
- `extensions` counts towards the size limit of the message it is in ([Size limits](03-message-envelope.md#size-limits)). Every Client can read it, so it holds no secret ([Secrets on the wire](11-security.md#secrets-on-the-wire)).

### Extension commands

A command for an extension is a [`system.ext_cmd`](05-commands.md#systemext_cmd) request. Its `extension` object carries `name`, the extension the command is for, and `action`, what the extension is to do. These are the only two keys OPCP defines in it, and every other field is the extension's own. The reply repeats `name` and `action`.

### Reserved

Namespaces, command names, event names, capability flags and all other fields belong to the protocol. A Printer MUST NOT define one of its own, except the name of an extension as a key of `extensions`, the fields inside that extension's entry, and the extension's own fields in the `extension` object of a `system.ext_cmd` request and its reply. For an extension this means:

- A capability of an extension goes in its entry, never in `capabilities.flags` or among the `support_*` fields of status ([Capability flags](04-status-reporting.md#capability-flags)).
- An extension's variant of a value that OPCP defines goes in its entry; the OPCP field keeps its type and its meaning.
- A command of an extension is a `system.ext_cmd`, never a command name of its own such as `print.purge_nozzle`.
