# Error identifiers

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter defines OPCP error representation and takes precedence over
conflicting error fields or values in other chapters. Descriptions of existing
implementations document their current behavior, not the new error model.
Catalogue allocations and English messages below are provisional.

This chapter defines the error layout and catalogue.
It keeps the existing `print_error`, command-reply `err_code`, and `hms`
channels and uses a shared OPCP catalogue. Command replies also use catalogue
codes in `errno`, while retaining their existing `reason` field. Status can
carry external software text beside a module `88` error. Clients look up
catalogued codes and display their corresponding text. The tables are a
human-readable reference, not a drop-in
`hms_en_opcp.json` or action file.

## Error code

Dialog codes are unsigned 32-bit integers on the wire, in the range
`0`–`4294967295`. Zero means no error. Display and catalogue keys below use
eight uppercase hexadecimal digits; the wire value is a JSON integer, not a
hexadecimal string. Clients must accept the full wire range and preserve all
32 bits for lookup and display. Internal signed storage is acceptable if the
conversion preserves those bits. Check for no error with `== 0` and for an
error with `!= 0`, not signed comparisons such as `> 0` or `>= 0`.
Parsing, catalogue lookup, display and any subsequent serialization MUST
preserve the original 32-bit pattern. When a signed internal value is sent
back on the wire, convert it to its unsigned 32-bit value before encoding JSON.
Existing OrcaSlicer versions are not required to support these codes.

| Bits | Field | OPCP use |
|---|---|---|
| 31–24 | Module | Function or vendor |
| 23–16 | Unit | Component instance; reserved for future allocation |
| 15–12 | Level | `4` error, `8` warning, `C` info |
| 11–0 | Condition | Condition within the module |

The level describes the condition; it does not by itself decide whether an
operation can be retried. HMS uses a different layout and set of levels,
described below.

### Module field

| Module | Allocation |
|---|---|
| `00`–`7F` | Not allocated |
| `80` | Service and protocol |
| `81`–`83` | Unallocated |
| `84` | Print job and files |
| `85` | Filament |
| `86` | Camera |
| `87` | Cloud and network |
| `88` | External printer firmware and software |
| `89`–`BF` | Reserved for future OPCP functions |
| `C0`–`FE` | Proposed vendor allocations, not assigned here |
| `FF` | Reserved |

### Constructing a dialog code

Place the module, unit, level and condition in their fields:

```text
bits 31–24  module     80    service and protocol
bits 23–16  unit       00    unspecified instance
bits 15–12  level       4    error
bits 11–0   condition 002    unsupported command

dialog code: 0x80004002
```

Equivalently:

```text
code = (module << 24) | (unit << 16) | (level << 12) | condition
```

This example is `2147500034` as a JSON integer, displayed as `8000-4002`,
and looked up as the exact key `80004002`.

**Unit allocation:** Bits 23–16 are reserved for identifying an instance
within a module. Senders MUST set the unit to `00` in both
dialog codes and HMS `attr`. `00` means the instance is unspecified; it does
not identify the first device. Values `01`–`FF` are reserved for future
allocation and MUST NOT be sent until defined.

Future allocations may identify individual components, such as cameras or
filament systems. Clients MUST preserve the unit field and MUST NOT assume
that a code with a nonzero unit has the same catalogue entry as the
corresponding `00` code.

## What travels on the wire

For a catalogued OPCP condition, the code identifies the condition. A status
report MAY include a sibling `message` for `print_error`, and an HMS item MAY
include its own `message`. For module `88` these can carry the external
software's error text; for catalogued OPCP conditions they are empty or
omitted. Do not parse external text to assign a specific OPCP condition.
Neither `message` replaces its numeric code.

This exception applies to errors originating in software outside OrcaSonar's
control, including Klipper, Marlin, RepRapFirmware, Crowsnest and FFmpeg,
whether firmware or a separate service. An OPCP service's own identified
failure uses its appropriate catalogued code, even if external software was
involved. Command names, sequence IDs and operation outcomes remain operation
metadata. The status `message` replaces `klipper_message`; it is a general
extension for external software, not a Klipper-specific field. Command replies
retain `result`, `errno` and `reason`. The examples use decimal JSON integers.

An external status or HMS `message` MUST be valid UTF-8 and at most 1,024
UTF-8 bytes. Truncate only at a UTF-8 character boundary. If the text is
unavailable or unusable, omit the field or send `""`; the client can display
a generic external-error message. Before sending external text in status,
HMS, command-reply `reason` or another error surface, remove filesystem path
details, for example by retaining only the file's base name. This is the only
general content sanitization required by this proposal. Broadcast camera
errors additionally MUST NOT contain source URLs or credentials; omit text
that cannot be made safe. External text may still contain sensitive information
and must be rendered as text.

**Active printer fault:**

```json
{"print":{"command":"push_status","gcode_state":"FAILED","print_error":2281717760,"message":"Heater extruder not heating at expected rate"}}
```

Here `print_error` is `0x88004000`, an external software error. In this
example the sibling `message` describes that `print_error`. When `print_error`
changes, an omitted `message` means no text for the new error; clients MUST
discard any previous message. A status update that changes only the message
also carries its `print_error`, so clients do not associate text with an
unrelated error.
`print_error` selects the condition requiring immediate attention; `0` clears
it. The proposed `hms` list holds active health conditions. Every full state
snapshot MUST contain the complete `hms` list, including `[]` when empty.
Minimal idle keep-alives are not full state snapshots. In a partial
status, an omitted `hms` leaves the client's list unchanged; a present `hms`
replaces it completely. When a condition clears, send the complete updated
list; when the last clears, send `[]`. On reconnect, the client marks its
cached list stale, requests a full status and replaces the list from it.
The sender decides whether to report a condition in either channel or both,
according to the meaning of each channel.
Multiple active items MAY have identical `attr` and `code`, including module
`88` items with different messages. The list contains the items currently
reported; neither their text nor their position is a stable identity. Clients
MUST NOT discard an item merely because another has the same numeric fields.
This proposal does not add an item identifier.

**Failed command reply:**

```json
{"print":{"command":"not_a_command","sequence_id":"20041","result":"fail","errno":2147500034,"reason":""}}
```

Here `errno` is `0x80004002`, an unsupported command. A failed
command does not by itself establish an active printer fault.

Every command reply MUST carry a valid `errno`:
`0` means success, and a nonzero value means failure. A missing or invalid
value makes the reply malformed, not successful or failed. `result` MUST be
`"success"` when `errno` is zero and `"fail"` when it is nonzero; a
contradiction is malformed. `running: true` with `errno: 0` means accepted but
not finished. `reason` retains its existing role. `err_code` remains optional
and is used for a device error dialog, not required on every failure; it does
not override the request outcome.

A failed command reply reports one primary error in `errno`; it does not
need to report a cascade of causes. The reply describes that request, not a
history or a set of active health conditions.

**External software rejected a command:**

```json
{"print":{"command":"gcode_line","sequence_id":"20042","result":"fail","errno":2281717760,"reason":"Move out of range: 250.000 0.000 0.000"}}
```

The code is `0x88004000`. The client can display the supplied text without
interpreting it; an empty reason falls back to a generic external-software
error. This does not imply that the firmware shut down or the print failed.

An acknowledgement may carry `"running": true` when an accepted command has
not finished. The flag describes progress, not an error, and does not need a
textual `reason`.

**Non-interrupting health warning:**

```json
{"print":{"command":"push_status","print_error":0,"hms":[{"attr":2248146944,"code":196609}]}}
```

This example uses HMS key `8600000000030001` for a service-detected camera
health warning.
HMS items use two numbers, `attr` and `code`, not the 32-bit dialog-code
layout. A logical condition reported on both channels therefore has distinct
encodings; the two numbers are not interchangeable.

For catalogued errors the client looks up the exact key and displays its fixed
message or a translation. If the code is unknown or the catalogue is
unavailable, it MUST display a generic message and the complete code rather
than treating the nonzero code as success or silently discarding the item. For
module `88`, the client can display external text as diagnostic detail,
with a generic fallback when it is absent or empty.

Status reports describe current state, not occurrence history. A repeated full
snapshot carrying the same error does not necessarily report a new failure.
Senders SHOULD avoid repeating unchanged error fields in partial updates,
while still sending complete snapshots and meaningful changes. MQTT may
deliver a message more than once. Command replies are associated with requests
by `sequence_id`; clients must not infer a new status incident merely from a
repeated code.
If a clear is missed, recurrence of the same code may not reopen a dialog.
Do not alternate codes to represent occurrences. A separate event mechanism
would be needed if guaranteed repeat notifications are required.

The same code catalogue is intended for Cloud checkpoints, HTTP errors and
other protocol error surfaces. An HTTP failure retains its HTTP status and
uses an error object, for example:

```json
{"error":{"code":2264940557,"message":""}}
```

Here `code` is `0x8700400D`, a Cloud rate limit. HTTP status is not used to
derive the OPCP code or severity. The numeric OPCP code replaces the Cloud's
current string `error.code`; migration of existing consumers is required.
Retain the existing HTTP `message` field.

Cloud checkpoints retain their existing `status.errors` array of objects
with `code` and optional `message`. A present array describes the complete
current set of reported errors and replaces the preceding set; `[]` reports
none, and an omitted array leaves the preceding set unchanged. It is not an
occurrence history. For change-derived error events, compare the multiset of
codes: reordering or a message-only change does not constitute a new error
set, while a change in the number of reported items does. `code` is an unsigned dialog code;
an HMS `attr` and `code` pair is not implicitly convertible to one. An
explicit catalogue mapping is needed when reporting an HMS condition in this
array. A repeated unchanged set does not itself report a new occurrence.

An asynchronous transfer keeps its existing state and reports its primary
error when it fails, for example:

```json
{"v":1,"state":"failed","bytes":0,"size":12345678,"throttled":false,"errno":2214608907,"reason":"changed"}
```

Here `errno` is `0x8400400B`, a file that changed during transfer. Retain the
current Cloud file-export status body: valid UTF-8 JSON padded with spaces to
exactly 256 bytes, matching the signed upload length. Keep the existing
`reason` value for compatibility and add the numeric `errno`. Optional
details must fit within the limit; omit them if needed. Never truncate the
serialized JSON. If the status upload fails, the existing `upload-urls`
fallback report carries the same primary `errno` alongside its `reason`, so
the Cloud can record it. Cloud and printer changes are still needed to send
and consume the new code.

Camera signalling retains the existing frame types and fields. Add a numeric
OPCP `code` to `webrtc.unavailable`, retaining the existing `reason` values.
Printer-originated frames retain `viewer_id`; Cloud-originated frames sent
directly to a viewer need not carry it. Add numeric `code` inside the existing `camera.error.error`
object, retaining optional `message` for external text. A
`webrtc.unavailable` reports one viewer's failed session attempt;
`camera.error` reports a source failure. Neither automatically establishes
an active HMS condition. For example:

```json
{"type":"camera.error","error":{"code":2281717760,"message":"External camera software error"}}
```

Additional causes on other error surfaces are not defined by this protocol.

## Catalogue

These are exact eight-digit catalogue keys, not code patterns. Each is an
**error**-level entry. A code ending in `000` is a catch-all within its
module and unit; it is not the all-zero no-error value. Senders should select
a specific entry only when they can establish that condition.

Channel selection is provisional: `print_error` is for a condition requiring
immediate attention, while a failed command uses reply `errno`. The
same code may be appropriate on either channel when it describes the same
condition. A command failure alone does not establish a persistent fault.
Use a catalogued code only for a condition the OPCP service itself detects or
reports, such as local validation, connectivity or orchestration failure.
When forwarding an error reported by external printer software, use module
`88` instead of guessing a catalogued cause from its text. A local condition
and an external failure may be related without being the same error.

### Service and protocol - module `80`

| Code | Message |
|---|---|
| `80004000` | The printer service or protocol operation failed. |
| `80004001` | The printer service cannot reach the printer control interface. Check the connection and firmware. |
| `80004002` | The printer service does not support the command. |
| `80004003` | The request is missing a required value. |
| `80004004` | A request value is invalid. |
| `80004005` | The command is not allowed in the printer's current state. |
| `80004006` | The printer service is unavailable. |
| `80004007` | The printer service is busy. Try again later. |
| `80004008` | The printer service timed out waiting for the command. Check the printer before trying again. |
| `80004009` | The service feature needed for this operation is unavailable. |
| `8000400A` | The reply is too large to send. |
| `8000400B` | Authentication is required or failed. |
| `8000400C` | This operation is not permitted. |
| `8000400D` | The requested resource was not found. |
| `8000400E` | The request is too large. |

Validation, state refusals and timeouts here are the service's own
determinations. A rejection or timeout reported by firmware uses module `88`
instead. An accepted command that is still running is not a timeout error.

### Print job and files - module `84`

| Code | Message |
|---|---|
| `84004000` | The printer service could not complete a print job operation. |
| `84004001` | The requested file or folder was not found. |
| `84004002` | The print file could not be read. |
| `84004003` | The print file is empty or does not contain printable G-code. |
| `84004004` | The file could not be saved. |
| `84004005` | The print start outcome is unknown. Check the printer before trying again. |
| `84004006` | The print did not start, and the filament map may still be active. Check the printer before starting another print. |
| `84004007` | The file path is invalid or not allowed. |
| `84004008` | The file operation is not allowed for this location. |
| `84004009` | A file or folder with that name already exists. |
| `8400400A` | The file is too large for this operation. |
| `8400400B` | The file changed before the transfer could finish. |
| `8400400C` | The printer service could not complete a file storage operation. |
| `8400400D` | The printer service's print staging area is unavailable. |
| `8400400E` | The operation conflicts with the current file or folder. |
| `8400400F` | Another file transfer from this printer is already in progress. |
| `84004010` | The file transfer is not allowed while a print is running. |
| `84004011` | The printer service does not support this file transfer. |
| `84004012` | The received file did not match its expected size. |

Do not automatically retry a print start for `84004005` or start another
print for `84004006` until the printer's actual state has been checked.
These codes describe service-side file access and print coordination, not
errors forwarded from firmware. In particular, a failed job reported by
firmware uses module `88` with the available firmware message.

### Filament - module `85`

| Code | Message |
|---|---|
| `85004000` | The printer service's filament operation failed. |
| `85004002` | The requested filament slot is not configured. |
| `85004003` | The filament slot settings are invalid. |
| `85004004` | The printer service's filament mapping is unavailable or invalid. |
| `85004005` | The printer service could not verify the filament mapping. Check the printer before starting a print. |
| `85004006` | The filament record could not be saved. |

These entries describe the service's own filament records, validation and
mapping checks. Runout detection comes from external printer software, not
OrcaSonar's slot database; an error reported by that software uses module
`88`. A runout state or pause is not necessarily an error report.

### Camera - module `86`

| Code | Message |
|---|---|
| `86004000` | The printer service's camera operation failed. |
| `86004001` | The printer service has no camera source available. |
| `86004002` | The printer service could not reach the configured camera source. |
| `86004003` | The printer service's camera settings are invalid. |
| `86004004` | The camera source returned an invalid or unusable frame. |
| `86004005` | The camera has reached its viewer limit. Close another view and try again. |
| `86004006` | Camera streaming is disabled. |
| `86004007` | The camera stream could not be started. |

These describe the service's own checks and operations. Errors reported by
external camera software such as Crowsnest or FFmpeg use module `88`.

### Cloud and network - module `87`

| Code | Message |
|---|---|
| `87004000` | A cloud or network operation failed. |
| `87004001` | The cloud service is unavailable. |
| `87004002` | Cloud authentication failed. |
| `87004003` | The printer's cloud pairing is no longer valid. Pair the printer again. |
| `87004004` | The file download failed. |
| `87004005` | The file upload failed. |
| `87004006` | The file transfer timed out. |
| `87004007` | The remote print start outcome is unknown. Check the printer before trying again. |
| `87004008` | The file upload destination could not be reached. |
| `87004009` | The file transfer was interrupted by a printer service restart. |
| `8700400A` | The printer is not connected to the cloud. |
| `8700400B` | The printer did not respond through the cloud in time. Check its state before trying again. |
| `8700400C` | The cloud could not relay the request to the printer. |
| `8700400D` | The cloud is limiting requests. Try again later. |
| `8700400E` | The cloud could not relay the camera operation. |
| `8700400F` | The camera view token is invalid or expired. Reopen the camera. |
| `87004010` | The file transfer did not start in time. |
| `87004011` | The file transfer link or authorization has expired or is invalid. |
| `87004012` | The remote storage service rejected the file upload. |

Do not automatically retry a print start for `87004007` until the printer's
actual state has been checked.
These entries describe OPCP service, Cloud and transfer conditions, not
errors forwarded from external printer software. Specific Cloud error
envelopes and mappings use the rules above.

#### Provisional mappings from existing implementations

These mappings describe the source condition, not a rule to parse arbitrary
message text. They are migration guidance for OrcaSonar and OrcaCloud; the
existing implementations do not yet emit these codes.

| Existing condition | Proposed code |
|---|---|
| File export `not_found`, `read_error`, `invalid_path` or `invalid_root` | `84004001`, `84004002` or `84004007`, respectively |
| File export `busy`, `printing`, `changed` or `too_large` | `8400400F`, `84004010`, `8400400B` or `8400400A`, respectively |
| File export `timeout`, `restart`, `upload_rejected` or `upload_unreachable` | `87004006`, `87004009`, `87004012` or `87004008`, respectively |
| Cloud `CONNECTOR_OFFLINE`, `CONNECTOR_TIMEOUT`, `RELAY_ERROR` or `RATE_LIMITED` | `8700400A`, `8700400B`, `8700400C` or `8700400D`, respectively |
| Cloud `CONNECTOR_UNKNOWN` or `CONNECTOR_REVOKED` | `87004003` |
| Camera viewer limit, disabled streaming or failed stream start detected by the service | `86004005`, `86004006` or `86004007`, respectively |
| Cloud camera relay unavailable or camera view token invalid | `8700400E` or `8700400F`, respectively |

Map a definitive connector rejection to `87004003` only when the Cloud
identifies it as such. A bare HTTP `401` or `403` is not enough to conclude
that pairing is invalid. On connector authentication and verification
endpoints, `401` or `403` with `87004003` identifies a definitive rejection;
retain the existing verification, timing and self-deauthentication safeguards.
File-export upload URL authorization failures remain scoped to the export and
MUST NOT be treated as pairing failures. Unknown or malformed errors are not
evidence that pairing is invalid. HTTP status remains an outcome, not an error-code
or severity allocation. Keep retry timing such as `Retry-After` as separate
operation metadata.

### External printer firmware and software - module `88`

No condition numbers or component units are allocated for module `88` yet.
Send unit `00` and condition `000`, with the appropriate dialog level. For an
error-level report this gives `88004000` (decimal `2281717760`). The level
describes severity, not the external software or the particular error. Status
may carry available external error text in `message`; no catalogue of its
messages is required. Source identification and more detailed allocations are
future work. For example, a firmware command rejection uses reply `errno`, while a
firmware-reported failed job or shutdown requiring attention can use
`print_error`. Do not infer a shutdown or failed job from a rejected command.
External health warnings may use HMS where appropriate.

## HMS codes

An HMS item uses a **different representation** from a dialog code: two
unsigned 32-bit integers, `attr` and `code`. Bit positions in each table
start at zero for the least significant bit of that integer.

### HMS `attr`

| Bits | Field | OPCP use |
|---|---|---|
| 31–24 | Module | Function or vendor, using the module allocation above |
| 23–16 | Unit | Component instance; see the unit allocation above |
| 15–8 | Part | Part within the unit |
| 7–0 | Reserved | Set to zero |

The reserved byte is not included as such in the catalogue key. Senders set
it to zero. A receiver encountering a nonzero reserved byte MUST treat the
item as unknown rather than silently matching it to a current catalogue entry.
Part allocations are provisional.

### HMS `code`

| Bits | Field | OPCP use |
|---|---|---|
| 31–16 | Level | `1` fatal, `2` serious, `3` common, `4` info |
| 15–0 | Message | Condition number within the module, unit, part and level |

HMS levels are separate from the dialog-code levels `4`, `8` and `C`. There
is no automatic conversion between the two schemes.

### Constructing an HMS key

For the camera warning in the status example:

```text
attr: 0x86000000
  module    86    camera
  unit      00    unspecified instance
  part      00
  reserved  00

code: 0x00030001
  level   0003    common
  message 0001    camera operation warning

catalogue key: 8600000000030001
```

The exact 16-digit catalogue key is the module, unit and part bytes, followed
by `00`, the four-digit level and the four-digit message number. The key is
for catalogue lookup; the wire carries the two integer fields, not this key.

These initial entries are separate allocations, not an automatic conversion
from the dialog table. Each row shows both wire fields as hexadecimal for
clarity; transmit them as unsigned JSON integers.

| `attr` | `code` | Exact catalogue key | Level | English catalogue message |
|---|---|---|---|---|
| `0x80000000` | `0x00030001` | `8000000000030001` | 3 - common | The printer service's state database is unavailable. State may not persist. |
| `0x80000000` | `0x00030003` | `8000000000030003` | 3 - common | A printer service update operation failed. |
| `0x80000000` | `0x00030004` | `8000000000030004` | 3 - common | The printer service cannot connect to the printer control interface. |
| `0x80000000` | `0x00030005` | `8000000000030005` | 3 - common | The Moonraker compatibility listener is unavailable. |
| `0x80000000` | `0x00040001` | `8000000000040001` | 4 - info | A printer service update was rolled back to the previous version. |
| `0x85000000` | `0x00030001` | `8500000000030001` | 3 - common | Per-print filament mapping is unavailable because required macros are missing. |
| `0x86000000` | `0x00030001` | `8600000000030001` | 3 - common | The printer service could not reach the configured camera source. |
| `0x87000000` | `0x00030001` | `8700000000030001` | 3 - common | Cloud authentication failed. |

These are proposed HMS allocations for conditions OrcaSonar already detects,
not a claim that it currently sends HMS. The common-level entries are
non-interrupting warning candidates; rollback is an informational candidate.
They describe the service's own health, not error text forwarded from
external software. The existing error-level dialog entries remain separate:
for example, a failed camera command can have an error reply while the ongoing
camera health condition is listed in HMS.

HMS represents the sender's current assessment. The sender decides how to
detect and clear its conditions; the protocol does not prescribe probes,
thresholds or recovery criteria. A reported item means the sender considers
that condition active. An absent item is not proof that the condition was
checked or that the component is healthy. A database reset records a past
loss and is not an HMS condition in this proposal. Update rollback is likewise
a retained notice, not an ongoing rollback operation; whether it belongs in
HMS remains open.

#### OrcaSonar health mapping

The following is a proposed mapping of OrcaSonar's existing health records,
not a requirement to use its detection or clearing rules. OrcaSonar does not
currently publish these as HMS items.

| OrcaSonar health component and code | Proposed HMS key |
|---|---|
| `klipper`: `socket_missing`, `permission_denied`, `connection_refused`, `connect_failed` | `8000000000030004` |
| `moonraker_compat`: `listen_failed` | `8000000000030005` |
| `state_db`: `unavailable` | `8000000000030001` |
| `filament_mapping`: `macros_missing` | `8500000000030001` |
| `camera`: `source_unreachable` | `8600000000030001` |
| `cloud`, `cloud_command`, `cloud_camera`: `auth_invalid` | `8700000000030001` |
| `update`: `update_failed` | `8000000000030003` |
| `update`: `update_rolled_back` | `8000000000040001`, subject to the notice decision above |
| `state_db_reset`: `reset` | Not an active HMS condition |

Several Cloud components map to the same key. If OrcaSonar reports the
combined condition, it must account for all of them rather than clearing it
just because one recovered. This is an implementation mapping, not a
requirement on how a printer detects its own conditions.

The entries and their level assignments are provisional. An active HMS item
disappears when it is omitted from the next replacement list.

For a module `88` HMS item, set unit, part and message number to zero and set
the HMS level to the applicable severity. Its optional `message` carries that
item's external text, independently of the status-level `message` associated
with `print_error`.
With zeroed identifiers, multiple external conditions at the same HMS level
have identical `attr` and `code`. Clients retain the separate list items but
must not assume the code identifies a unique external incident.

## Choosing and acting on codes

- Choose a specific catalogued code only when the condition can be established.
  Report external software errors with module `88` rather than guessing a
  specific condition from their text.
- Do not automatically retry a print start after `84004005` or `87004007`
  until the printer's actual state has been checked. Do not start another
  print after `84004006` until the possible filament-map state is checked.
- An optional status `message` may carry external software error text for
  `print_error`; omit it or leave it empty for catalogued OPCP errors.
- Allocations and meanings in this draft are provisional. Before release,
  review and freeze them so that a code is not reused for a different meaning.

## Compatibility

This error model retains the main legacy channels but changes the values sent
and permits diagnostic text only for module `88`. Updated OrcaSlicer code must
accept the full wire range, preserve the code bits, use zero/nonzero error
checks and select the OPCP catalogue.
OrcaSlicer's printer agents translate printer-specific messages to and from
OPCP; Bambu-specific interpretation belongs in the Bambu agent rather than
being inferred from OPCP code values. The Bambu agent translates legacy
negative error values into OPCP codes before they reach OrcaSlicer's common
logic. OrcaSlicer should represent OPCP error codes as unsigned 32-bit
values throughout parsing, storage, lookup and serialization; other signed
fields are unaffected. Other clients and OrcaCloud error handling also need
changes. The catalogue's distribution and
storage are the client's choice. Existing OrcaSlicer versions are not required
to handle these codes. Existing implementations and conformance tooling do not
yet implement this error model. No action buttons,
pictures, firmware-pattern rules or translations are allocated here.

## Follow-up

- Reconcile the protocol chapters, schemas and examples with this proposal.
- Expand and review the catalogue as OrcaSonar and other implementations
  need conditions. The sender decides which of its detected conditions to
  report on the applicable channels; the protocol defines the meaning of
  each channel, not the sender's detection or clearing policy.
- Define future vendor allocations and action-file registration when needed.
  Clients choose how to obtain catalogue data.
- Define Bambu-to-OPCP translations in OrcaSlicer or the implementation PR,
  not in the protocol.
- Discuss Slicer and Cloud implementation limitations in the PR, including
  the 256-byte transfer status and missed repeated `print_error` notification
  when a client does not observe an intervening clear.
