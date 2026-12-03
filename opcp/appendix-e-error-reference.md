# Error protocol reference

Part of the [Orca Printing Communication Protocol](README.md) specification.

This appendix is an informative, single-page reference for the error protocol and the format 0 catalogue. The normative rules are in [Error identifiers](14-error-identifiers.md), and the machine-readable messages are in the [format 0 catalogue](error-catalogue-v0.json).

## Error ID

Each error or active condition has one unsigned 64-bit ID:

| Bits | Field | Values |
|---|---|---|
| 63–62 | Severity | `0` info, `1` warning, `2` error, `3` critical |
| 61–56 | Format version | `0` for this format |
| 55–48 | Component | See the component tables below |
| 47–32 | Reserved | Must be zero |
| 31–0 | Error code | Code within the component |

The all-zero value means no error. Component `0` and code `0` are reserved. JSON carries the ID as `0x` followed by exactly 16 lowercase hexadecimal digits, including leading zeroes. It is a string on the wire to preserve all 64 bits.

Each allocated component and code pair has exactly one severity. Format 0 assigns severity `2` (error) to every assigned condition except the Klipper firmware shutdown, component `0x03` code `0x00000004`, which is severity `3` (critical). The sender does not choose the severity; it is part of the condition's identity. An implementation uses named constants for IDs rather than deriving IDs from message text.

### Severity and component fields

The severity is bits 63 and 62, read as a two-bit number:

| Value | Name | Meaning |
|---|---|---|
| `0` | info | A condition that needs no corrective action |
| `1` | warning | A degraded condition |
| `2` | error | A failed operation or unusable feature |
| `3` | critical | A condition requiring immediate attention before safe operation can continue |

No format 0 catalogue entry uses `info` or `warning`, and a failed command reply carries only IDs of severity `error` or `critical`. The label describes the condition; it does not by itself decide whether an operation can be retried.

The component is bits 55 to 48, an eight-bit value naming the part responsible for the condition. It is not a free-form name on the wire: a receiver reads the number and looks it up here.

| Component | Value | Responsibility |
|---|---|---|
| Protocol | `0x01` | Envelope, request validation, command support and transport limits |
| OrcaSonar | `0x02` | Printer service, control availability, printer state and print-start coordination |
| Klipper | `0x03` | Firmware connection, firmware operation and firmware-reported faults |
| Storage | `0x04` | Printer files, storage and thumbnails |
| Cloud | `0x05` | Cloud authentication, transfer and remote-start outcomes |
| Filament | `0x06` | Filament slots and mapping |
| Camera | `0x07` | Camera source, settings and operations |
| Database | `0x08` | Saved-state database and persistence |

### Constructing an ID

Reserved bits 47 to 32 must be zero, so a format 0 ID is the severity, format version, component and code placed in their fields:

```text
bits 63–62  severity       2          error
bits 61–56  format version 0          format 0
bits 55–48  component      0x01       protocol
bits 47–32  reserved       0x0000     must be zero
bits 31–0   error code     0x00000001 unsupported command

error ID:    0x8001000000000001
```

Equivalently, `id = (severity << 62) | (version << 56) | (component << 48) | code`. The critical Klipper shutdown is `0xc003000000000004`: severity `3`, format version `0`, component `0x03` and code `0x00000004`.

## What travels on the wire

Each error is represented by its ID, not an error message or message parameters. HTTP status, command names and request IDs remain as operation metadata.

**Failed command reply:**

```json
{"print":{"command":"example","sequence_id":"20013","errors":["0x8001000000000001"]}}
```

A command reply always includes `errors`. An empty array means success; one or more IDs mean failure. A missing or malformed array is not success. A command accepted but still running uses `errors: []` and `running: true`.

**Active printer fault:**

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"30001","errors":["0xc003000000000004"]}}
```

An `errors` array is a set of active conditions. A full status includes it, including `[]` when no conditions are active. A diff containing `errors` replaces the previous set. Duplicates are not allowed and ordering has no meaning. A failed command does not automatically become an active condition.

When a condition clears and reappears between received reports, the client cannot distinguish that from one continuous condition. The status set is not an occurrence history. Closing a dialog does not itself clear the underlying condition.

**HTTP error:**

```json
{"error":"0x8001000000000001"}
```

Cloud status checkpoints use `status.errors` as an array of IDs, with the same set and clearing rules as printer status. Unrelated service-health IDs can appear in a checkpoint without turning a cancelled job into a failed job or changing the printer's job-derived connection state.

A failed asynchronous transfer or thumbnail item carries `error_id` alongside its failed outcome. Camera signaling uses the same field:

```json
{"type":"camera.error","error":{"error_id":"0x8007000000000002"}}
```

Cloud connector HTTP errors use the HTTP envelope above, including authentication and pairing errors. Local logs and local health diagnostics are not OPCP messages and may keep detailed causes. See [Other error surfaces](14-error-identifiers.md#other-error-surfaces) for the normative rules.

The client decodes the ID and looks up its fixed message in the catalogue. If the client does not recognise the version, component or code, finds an invalid severity or cannot obtain the catalogue, it displays a generic message and the full ID. Fixed messages cannot include incident-specific details. The printer may keep those details, including Klipper's text, in local logs.

## Catalogue

The code in each table is the unshifted 32-bit value in bits 31 to 0. The component is given by the table heading, and the severity follows the rule above: every entry is `error` except the Klipper shutdown at `0x00000004`, which is `critical`. Build the full ID by placing severity, format version `0`, the component and the code in their fields, leaving the reserved bits zero.

### Protocol - component `0x01`

| Code | Message |
|---|---|
| `0x00000001` | The command is not supported. |
| `0x00000002` | The request is invalid. |
| `0x00000003` | The request is missing a required value. |
| `0x00000004` | A request value is invalid. |
| `0x00000005` | The command is not allowed in the printer's current state. |
| `0x00000006` | The command expired before it could be processed. |
| `0x00000007` | The response is too large to send. |
| `0x00000008` | The requested feature is unavailable. |
| `0x00000009` | An unexpected protocol error occurred. |

### OrcaSonar - component `0x02`

| Code | Message |
|---|---|
| `0x00000001` | OrcaSonar could not complete the operation. |
| `0x00000002` | The requested service is unavailable. |
| `0x00000003` | OrcaSonar is busy. Try again later. |
| `0x00000004` | The printer control interface is not available. |
| `0x00000005` | The printer's state is unknown. Check the printer before trying again. |
| `0x00000006` | The print start outcome is unknown. Check the printer before trying again. |
| `0x00000007` | The print did not start, and the filament map may still be active. Check the printer before starting another print. |
| `0x00000008` | Required printer macros are unavailable. |
| `0x00000009` | The printer configuration could not be read. |
| `0x0000000a` | The printer configuration could not be saved. |

### Klipper - component `0x03`

| Code | Severity | Message |
|---|---|---|
| `0x00000001` | error | The printer firmware is disconnected. |
| `0x00000002` | error | The printer firmware rejected the operation. |
| `0x00000003` | error | The printer firmware did not respond. Check the printer before trying again. |
| `0x00000004` | critical | The printer firmware shut down. Check the printer. |
| `0x00000005` | error | The print failed. Check the printer. |
| `0x00000006` | error | The printer firmware reported an error. Check the printer. |

### Storage - component `0x04`

| Code | Message |
|---|---|
| `0x00000001` | The file or folder was not found. |
| `0x00000002` | The file or folder name is invalid. |
| `0x00000003` | The storage location is not writable. |
| `0x00000004` | A file or folder with that name already exists. |
| `0x00000005` | The folder is not empty. |
| `0x00000006` | The file is too large. |
| `0x00000007` | The file is empty or does not contain printable G-code. |
| `0x00000008` | The file changed while it was being processed. Try again. |
| `0x00000009` | The file could not be read. |
| `0x0000000a` | The file could not be saved. |
| `0x0000000b` | The storage operation failed. |
| `0x0000000c` | The requested thumbnail is invalid or unavailable. |

### Cloud - component `0x05`

| Code | Message |
|---|---|
| `0x00000001` | The cloud service is unavailable. Try again later. |
| `0x00000002` | Cloud authentication failed. Check the printer's pairing. |
| `0x00000003` | The cloud connection was revoked. Pair the printer again. |
| `0x00000004` | The printer is no longer paired with the cloud. Pair it again. |
| `0x00000005` | The file download failed. |
| `0x00000006` | The file upload was rejected. |
| `0x00000007` | The file upload destination could not be reached. |
| `0x00000008` | The file transfer timed out. |
| `0x00000009` | The file transfer was interrupted by a restart. |
| `0x0000000a` | The remote print start outcome is unknown. Check the printer before trying again. |
| `0x0000000b` | The cloud operation failed. |

### Filament - component `0x06`

| Code | Message |
|---|---|
| `0x00000001` | The requested filament slot is not configured. |
| `0x00000002` | The filament slot settings are invalid. |
| `0x00000003` | The filament slot settings could not be saved. |
| `0x00000004` | Filament mapping is not available. |
| `0x00000005` | The filament mapping is invalid. |
| `0x00000006` | The filament mapping could not be verified. |
| `0x00000007` | The filament operation failed. |

### Camera - component `0x07`

| Code | Message |
|---|---|
| `0x00000001` | No camera source is available. |
| `0x00000002` | The camera source is unreachable. |
| `0x00000003` | The camera settings are invalid. |
| `0x00000004` | The camera operation failed. |

### Database - component `0x08`

| Code | Message |
|---|---|
| `0x00000001` | The saved state is unavailable. |
| `0x00000002` | The saved state could not be read. |
| `0x00000003` | The saved state could not be saved. |
| `0x00000004` | The saved state was damaged and has been reset. Check the printer's settings. |
| `0x00000005` | The saved state is busy. Try again later. |
| `0x00000006` | The saved-state operation failed. |

## Choosing and acting on IDs

- Choose the most specific assigned condition that is known. Do not guess from arbitrary upstream text. General fallback codes and mappings are listed in [Choosing an ID](14-error-identifiers.md#choosing-an-id).
- Do not automatically retry a start after OrcaSonar code `0x00000006` or Cloud code `0x0000000a`: the print may already have started.
- Do not automatically start another print after OrcaSonar code `0x00000007`: a filament map may still be active.
- Error IDs, component assignments, severities and meanings are stable. New entries can be added; existing values cannot be reused for a different meaning.

## Compatibility

This format replaces the legacy OPCP error fields in the 1.1 draft. Current OrcaSonar, OrcaSlicer and OrcaCloud implementations still use the legacy representation; the new IDs require implementation changes on the relevant sides. The existing schemas, traces and conformance tool validate the legacy representation, not the new format.
