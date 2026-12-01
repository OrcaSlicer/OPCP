# Error identifiers

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter defines the error representation for OPCP messages and HTTP responses. It replaces the error representations described elsewhere in this specification. The other chapters retain descriptions and examples of existing implementations; where those describe error fields or values that conflict with this chapter, this chapter takes precedence.

## Error ID

Each error, warning or informational condition is identified by one unsigned 64-bit integer. Bit 63 is the most significant bit.

| Bits | Width | Field | Meaning |
|---|---|---|---|
| 63–62 | 2 | Severity | `0` info, `1` warning, `2` error, `3` critical |
| 61–56 | 6 | Format version | `0` for the format in this chapter |
| 55–48 | 8 | Component | Identifies the component responsible for the condition |
| 47–32 | 16 | Reserved | MUST be zero in format version `0` |
| 31–0 | 32 | Error code | Identifies the condition within the component |

`info` describes a condition that needs no corrective action, `warning` a degraded condition, `error` a failed operation or unusable feature, and `critical` a condition requiring immediate attention before safe operation can continue. These labels do not themselves decide whether an operation can be retried.

The all-zero value is reserved for no error. It MUST NOT identify a condition. An informational ID can otherwise use severity `0`. Format version `0` reserves component `0` and error code `0` within every component; neither identifies a condition.

In JSON, an ID MUST be a string consisting of `0x` followed by exactly 16 lowercase hexadecimal digits, including leading zeroes. A sender MUST NOT encode an ID as a JSON number. This preserves all 64 bits in clients whose JSON number type cannot represent every 64-bit integer.

For example, `0x8001000000000001` has severity `2`, format version `0`, component `1`, reserved bits `0` and error code `1`: an unsupported command. `0xc003000000000004` is the critical Klipper firmware shutdown condition.

Each allocated component and error-code pair has exactly one severity. Format version `0` uses severity `3` for Klipper code `0x00000004` and severity `2` for every other assigned condition. A sender MUST use that severity for the assigned pair. The severity describes the condition, not the source's choice of log level. A receiver MUST NOT interpret an unknown version or an ID with nonzero reserved bits as a known condition.

## Reporting

A command reply retains `command` and `sequence_id` and MUST carry an `errors` array. An empty array means success; a non-empty array means failure. Every ID in a failed reply MUST be nonzero and have error or critical severity. Info and warning conditions are reported in status, not as the outcome of a successful command. A reply MUST NOT contain duplicate IDs, `result` or a singular `error_id`. A missing, null or malformed `errors` field is an invalid reply, not success. A failure MUST NOT carry a message or other error-specific details. A client decides its own retry policy except where [Choosing an ID](#choosing-an-id) forbids an automatic retry.

```json
{"print":{"command":"example","sequence_id":"20013","errors":["0x8001000000000001"]}}
```

An accepted command that is still running carries `errors: []` and `running: true`; the empty array acknowledges acceptance, not completion.

A `print.push_status` report carries active conditions as `errors`, an array of nonzero error IDs. A full snapshot MUST include the array; an empty array means no active conditions. A diff that includes `errors` replaces the previous array in full. Each distinct active condition is represented by one ID. A cancellation without an active fault does not itself add an error.

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"30001","errors":["0xc003000000000004"]}}
```

For an OPCP HTTP error response, the body carries one ID directly as the string value of `error`. The HTTP status remains the HTTP outcome. The ID MUST be nonzero and have error or critical severity.

```json
{"error":"0x8001000000000001"}
```

An error ID is the only error-specific information sent on the wire. In particular, senders MUST NOT include error messages, message parameters, legacy error codes or health-item codes alongside it. HTTP status, `command` and `sequence_id` are not error-specific details. This rule replaces `result` in command replies and the error uses of `errno`, `reason`, `err_code`, `print_error`, `hms` and other legacy error fields throughout this specification.

The Cloud identifies a command reply by its namespace, `command`, `sequence_id` and `errors` array, not by `result`. It routes the reply only to the session that sent the matching command, subject to the existing 60-second matching window; an unmatched command reply is dropped rather than broadcast. A `print.push_status` report is status telemetry, not a command reply, even when it carries `errors`. A full status answering `pushing.pushall` follows the existing status-routing rules. These rules replace the `result`-based routing rules in [Receiving reports](10-cloud-client.md#receiving-reports).

Error IDs SHOULD distinguish conditions that call for different user actions. They need not distinguish every diagnostic cause. A Printer MAY retain detailed causes, including firmware-provided text, in its local logs; those details MUST NOT be included in error reports on the wire. Fixed catalogue messages cannot include incident-specific details, so a client cannot show those details from the error ID alone.

Error-dialog commands that refer to a particular condition carry its ID as `error_id`, using the same JSON encoding. The ID is opaque to the sender of the command; it MUST be the ID of the condition the client is addressing.

The status array is a set: a sender MUST NOT include the same ID twice, and array ordering has no meaning. When a condition clears, the next status update that reports `errors` MUST omit its ID. A client receiving a full snapshot or an `errors` diff replaces its stored set with the received set. A client SHOULD show a newly present condition and clear it when it is absent. A condition that clears and recurs between two received reports has the same ID and cannot be distinguished from a continuous condition; the status stream is not an occurrence history.

## Catalogue

The normative [format version 0 catalogue](error-catalogue-v0.json) assigns the components, error codes and fixed English messages. The catalogue defines the severity values, component values and the message for each error code within its component. It is not carried in an error report. How a client obtains or updates it is outside this protocol.

For example, the `protocol` component contains:

```json
{
  "format_version": 0,
  "fields": {
    "severity": {
      "shift": 62,
      "bits": 2,
      "values": {
        "0x0": "info",
        "0x1": "warning",
        "0x2": "error",
        "0x3": "critical"
      }
    },
    "component": {
      "shift": 48,
      "bits": 8,
      "values": {
        "0x01": {
          "name": "protocol",
          "errors": {
            "0x00000001": "The command is not supported."
          }
        }
      }
    },
    "error_code": {
      "shift": 0,
      "bits": 32
    }
  }
}
```

`shift` counts bits from the least significant bit. Catalogue keys give the unshifted field values as lowercase hexadecimal strings. Component keys use two digits and error-code keys use eight digits after `0x`. Error codes are scoped to a component. A client first extracts the format version, severity, component and error code, then looks up the error code under that component. The catalogue supplies a fixed message, without incident-specific parameters. A client MAY use its own translated message for an assigned ID.

| Component | Value | Responsibility |
|---|---|---|
| `protocol` | `0x01` | Envelope, request validation, command support and transport limits |
| `orcasonar` | `0x02` | Printer service, control availability, printer state and print-start coordination |
| `klipper` | `0x03` | Firmware connection, firmware operation and firmware-reported faults |
| `storage` | `0x04` | Printer files, storage and thumbnails |
| `cloud` | `0x05` | Cloud authentication, transfer and remote-start outcomes |
| `filament` | `0x06` | Filament slots and mapping |
| `camera` | `0x07` | Camera source, settings and operations |
| `database` | `0x08` | Saved-state database and persistence |

The format version and catalogue contents are separate: adding an allocated component or code does not change the bit layout or format version. Unassigned component values and codes are reserved for allocation by this specification and MUST NOT be sent as assigned conditions. Assigned component values, code values, severities and meanings MUST NOT be reused or changed. A component/code pair remains reserved if its message is withdrawn. A catalogue MAY add entries and improve wording without changing their meaning. Implementations SHOULD derive their named constants and catalogue entries from one source to prevent mismatches.

## Choosing an ID

The sender selects the most specific assigned condition it can establish without inferring a cause from arbitrary text. The following rules apply to the error families represented by the reference Printer:

| Condition | Component and code |
|---|---|
| Unsupported command; missing required value; invalid value; action refused in the current printer state | `protocol` codes `1`, `3`, `4`, `5`, respectively |
| Malformed request for which a reply can be sent; unavailable capability; command expired; oversized reply | `protocol` codes `2`, `8`, `6`, `7`, respectively |
| Service unavailable or busy | `orcasonar` codes `2` or `3`, respectively |
| Missing control interface; unknown printer state; unconfirmed local print start | `orcasonar` codes `4`, `5`, `6`, respectively |
| Firmware rejected a start and clearing its filament map failed | `orcasonar` code `7` |
| Missing required macro; configuration read failure; configuration write failure | `orcasonar` codes `8`, `9`, `10`, respectively |
| Firmware disconnected; rejected an operation; timed out; shut down; job failed; other firmware error | `klipper` codes `1`–`6`, respectively |
| File or directory missing, invalid path, read-only storage, existing destination, nonempty directory or oversized file | `storage` codes `1`–`6`, respectively |
| Empty or unprintable file; changed file; read failure; write failure; other storage failure; thumbnail failure | `storage` codes `7`–`12`, respectively |
| Cloud unavailable; authentication failure; revoked or missing pairing | `cloud` codes `1`, `2`, `3` or `4`, respectively |
| Cloud download failure, rejected upload, unreachable upload destination, transfer timeout or transfer interrupted by restart | `cloud` codes `5`–`9`, respectively |
| Remote print start, including an upload that also starts a print, may have succeeded but cannot be verified | `cloud` code `10` |
| Unconfigured filament slot, invalid slot settings, slot persistence failure, unavailable mapping, invalid mapping or unverifiable mapping | `filament` codes `1`–`6`, respectively |
| Unavailable camera source, unreachable camera source, invalid camera settings or other camera failure | `camera` codes `1`–`4`, respectively |
| State database unavailable, read failure, write failure, reset after damage or busy | `database` codes `1`–`5`, respectively |

When a more specific cause cannot be established, use the assigned general error for the responsible component: `protocol` code `9`, `orcasonar` code `1`, `klipper` code `6`, `storage` code `11`, `cloud` code `11`, `filament` code `7`, `camera` code `4`, or `database` code `6`. An unclassified Klipper operation rejection uses `klipper` code `2`; an unclassified Klipper status fault uses code `6`. A sender MUST NOT guess a specific cause merely to select a more detailed ID.

The `orcasonar` print-start outcome code `6` and `cloud` code `10` mean that a start may already have happened; a client MUST NOT automatically retry the start on those IDs. A client MUST NOT automatically start another print on `orcasonar` code `7`, because the filament map may still be active. The sender keeps the internal state needed to reconcile an ambiguous start and track the map. Other retry decisions remain with the client.

A client that does not recognise the version, component or code, sees a severity that does not match the assigned pair, or cannot obtain the catalogue, SHOULD display a generic message with the complete ID rather than invent a meaning.

## Other error surfaces

The same ID representation applies to OPCP error reporting beyond MQTT command replies:

- In a Cloud printer status checkpoint, `status.errors` is an array of active IDs with the same set and clearing rules as `print.push_status.errors`, not an array of `{code, message}` objects. A full checkpoint MUST include it, including `[]` when no conditions are active. The Cloud derives error events from changes to the set. It MUST NOT treat a reordered set as a new error. For a `FAILED` job, the Printer derives the job outcome from the job and firmware conditions: a job fault maps to job state `error`, and a user cancellation without a job or firmware fault maps to `cancelled`. Unrelated service-health conditions MAY appear in `status.errors` but MUST NOT turn a cancelled job into an error or change the printer's job-derived connection state. A connection or health field MUST NOT carry diagnostic error text in the checkpoint.
- An OPCP asynchronous file-transfer failure carries the ID in `error_id` alongside the transfer's failed outcome. It MUST NOT carry the legacy failure `reason`. A successful or cancelled transfer is not itself an error.
- A failed thumbnail item carries `error_id` alongside its path and failed outcome. A missing thumbnail that is reported as `none` is not itself an error. A successful item does not carry a nonzero error ID.
- A `camera.error` signaling frame carries `error: {"error_id": "<id>"}`, with the canonical ID string in place of `<id>`, and no error message. An unavailable WebRTC signaling response carries `error_id` in place of its error `reason`; routing identifiers and the frame type remain unchanged.
- Cloud connector HTTP errors use the HTTP error envelope defined in [Reporting](#reporting), including authentication and pairing errors. HTTP status and headers retain their HTTP meanings. A Cloud consumer uses the assigned ID, not a legacy string code, to distinguish an unknown or revoked connector.

These rules replace conflicting error-field descriptions and examples in the chapters that define those surfaces. Local logs and local health diagnostics are not OPCP messages and may retain detailed causes; a diagnostic copied to an OPCP message or Cloud checkpoint is subject to the wire rules above.

An unsuccessful command reply does not by itself add an active condition to status. A persistent fault MAY also be reported in status using its condition ID. Closing a dialog acknowledges the display; it does not prove that the underlying condition cleared.

## Compatibility

The error representation in this chapter replaces the previous OPCP 1.1 error fields in place. It is a breaking change despite the 1.x compatibility rules in [Versioning and extensions](12-versioning.md). Existing OrcaSlicer, OrcaSonar and OrcaCloud implementations use the previous fields; they cannot be assumed to understand these IDs. This specification does not define a translation or negotiation mechanism between the two representations.
