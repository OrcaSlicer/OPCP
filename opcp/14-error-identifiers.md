# Error identifiers

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter defines OPCP error representation and takes precedence over
conflicting error fields or values in other chapters. Catalogue allocations
and English messages below are provisional.

This chapter defines the error layout and catalogue.
It keeps the existing `print_error`, command-reply `err_code`, and `hms`
channels and uses a shared OPCP catalogue. Command replies also use catalogue
codes in `errno`, with an optional `reason` field. Status can
carry supplemental text beside any error code. Clients look up
catalogued codes and display their corresponding text. The tables are a
human-readable reference, not a drop-in
`hms_en_opcp.json` or action file. The repository also provides an English
JSON catalogue derived from these tables; its root README links to it.

## Error code

Dialog codes are unsigned 32-bit integers on the wire, in the range
`0`–`4294967295`. Zero means no error. Display and catalogue keys below use
eight uppercase hexadecimal digits. Error reports carry codes as JSON integers.
The existing `err` command fields are exceptions: `system.uiop` carries eight
uppercase hexadecimal digits as a string, while `print.resume`, `print.stop`,
`print.ignore` and `print.idle_ignore` carry a decimal string
([Value conventions](03-message-envelope.md#value-conventions)).
Clients must accept the full wire range and preserve all 32 bits for lookup and
display. Internal signed storage is acceptable if the conversion preserves
those bits. Check for no error with `== 0` and for an error with `!= 0`, not
signed comparisons such as `> 0` or `>= 0`.
Parsing, catalogue lookup, display and any subsequent serialization MUST
preserve the original 32-bit pattern. When a signed internal value is sent
back on the wire, convert it to its unsigned 32-bit value before encoding it
in the format required by that field.
Older clients are not required to support these codes.

| Bits | Field | OPCP use |
|---|---|---|
| 31–24 | Module | Function or vendor |
| 23–16 | Reserved | Set to zero |
| 15–12 | Level | `4` error, `8` warning, `C` info |
| 11–0 | Condition | Condition within the module |

The level describes the condition; it does not by itself decide whether an
operation can be retried. HMS uses a different layout and set of levels,
described below.

### Module field

| Module | Allocation |
|---|---|
| `00`–`7F` | Reserved for Bambu-compatible and legacy codes; not allocated to new OPCP functions |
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

Place the module, level and condition in their fields; set the reserved bits
to zero:

```text
bits 31–24  module     80    service and protocol
bits 23–16  reserved   00
bits 15–12  level       4    error
bits 11–0   condition 002    unsupported command

dialog code: 0x80004002
```

Equivalently:

```text
code = (module << 24) | (level << 12) | condition
```

This example is `2147500034` as a JSON integer, displayed as `8000-4002`,
and looked up as the exact key `80004002`.

**Reserved bits:** Senders MUST set bits 23–16 to `00` in both dialog codes
and HMS `attr`. Values `01`–`FF` are reserved and MUST NOT be sent until
defined. Clients MUST preserve these bits and MUST NOT assume that a code
with nonzero reserved bits has the same catalogue entry as the corresponding
code with those bits set to zero.

## What travels on the wire

For a catalogued OPCP condition, the code identifies the condition. A status
report MAY include a sibling `message` for `print_error`, and an HMS item MAY
include its own `message`. These fields MAY provide supplemental detail for
any code, including vendor codes. For module `88` they can carry external
software's error text. A message supplements and never replaces its numeric
code. Do not parse external text to assign a specific OPCP condition.

Error-related string fields accompanying a code, including `message`, `reason`
and fixed-value reason tokens, are OPTIONAL on every error surface. A receiver
MUST accept their absence and use the numeric code and other required fields
to determine the outcome. When a reason token is present, it retains the
meaning and allowed values defined for that surface. When it is absent,
receivers MUST NOT infer a more specific cause or retry safety than the code
and other available fields establish. This does not make unrelated non-error
fields optional.

Module `88` is for errors originating in software outside the OPCP service's
control, whether firmware or a separate service. An OPCP service's own
identified failure uses its appropriate catalogued code, even if external
software was involved. Command names, sequence IDs and operation outcomes
remain operation metadata. The status `message` replaces `klipper_message`;
it is a general extension for external software, not a Klipper-specific
field. Command replies retain `result` and `errno`; `reason` is optional.
The examples use decimal JSON integers.

A status or HMS `message` MUST be valid UTF-8 and at most 1,024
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
{"print":{"command":"push_status","msg":1,"gcode_state":"FAILED","print_error":2281717761,"message":"Heater extruder not heating at expected rate"}}
```

Here `print_error` is `0x88004001`: the firmware has shut down. In this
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
`88` items with different messages. The list contains the items active when
sent; neither their text nor their position is a stable identity. Clients
MUST NOT discard an item merely because another has the same numeric fields.
This proposal does not add an item identifier.

**Failed command reply:**

```json
{"print":{"command":"not_a_command","sequence_id":"20041","result":"fail","errno":2147500034}}
```

Here `errno` is `0x80004002`, an unsupported command. A failed
command does not by itself establish an active printer fault.

Every command reply MUST carry a valid `errno`:
`0` means success, and a nonzero value means failure. A missing or invalid
value makes the reply malformed, not successful or failed. `result` MUST be
`"success"` when `errno` is zero and `"fail"` when it is nonzero; a
contradiction is malformed. `running: true` with `errno: 0` means accepted but
not finished. `reason`, when present, retains its existing role. `err_code` remains optional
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
interpreting it; an absent or empty reason falls back to a generic external-software
error. This does not imply that the firmware shut down or the print failed.

An acknowledgement may carry `"running": true` when an accepted command has
not finished. The flag describes progress, not an error. Some running
acknowledgements require a progress `reason` under
[Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts).

An optional nonzero `err_code` identifies an additional device error to report
to the user, whether the command succeeded or failed. Zero means no additional
device error. When a failed reply carries both codes, the client must retain
and report the `errno` outcome as well as the `err_code`; it SHOULD avoid
presenting the same reply as duplicate, separate errors. A graphical client
can show both in one dialog; other clients can choose an appropriate
presentation. Neither code in a reply establishes persistent `print_error`
state.

**Non-interrupting health warning:**

```json
{"print":{"command":"push_status","msg":1,"print_error":0,"hms":[{"attr":2248146944,"code":196609}]}}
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
any code, the client can display supplemental text as diagnostic detail.
For `88004000`, use a generic fallback when external text is absent or empty;
`88004001` has its own catalogued message.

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
{"error":{"code":2264940558,"message":""}}
```

Here `code` is `0x8700400E`, a Cloud rate limit. HTTP status is not used to
derive the OPCP code or severity. The numeric OPCP code replaces the Cloud's
current string `error.code`; migration of existing consumers is required.
The HTTP `message` field is optional.

For the same operation, Cloud conditions that require different client actions
MUST be distinguishable using the HTTP status, numeric code and required
response fields, without parsing an optional message. An unrecognized code is
not success; a receiver falls back to the HTTP status and any available detail.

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
exactly 256 bytes, matching the signed upload length. Include the numeric
`errno`; `reason` is optional. Optional
details must fit within the limit; omit them if needed. Never truncate the
serialized JSON. If the status upload fails, the existing `upload-urls`
fallback report carries the same primary `errno` and, if included, the same
`reason`, so the Cloud can record it. Cloud and printer changes are still needed to send
and consume the new code.

Camera signalling retains the existing frame types. Add a numeric OPCP `code`
to `webrtc.unavailable`; its existing `reason` values are optional.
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
module; it is not the all-zero no-error value. Senders should select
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
| `8000400F` | The command arrived after its deadline and was not run. |
| `80004010` | The printer service could not determine the printer's current state. |
| `80004011` | The request conflicts with the current state. |

Validation, state refusals and timeouts here are the service's own
determinations. A rejection or timeout reported by firmware uses module `88`
instead. An accepted command that is still running is not a timeout error.
`80004011` refuses a request that the resource's current state does not
allow, often because it changed since the client last read it; the client
reads it again before retrying. A refusal because of the printer's state uses
`80004005`.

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
| `84004013` | The pre-flight audit needs review and the print was not started. Review it before acknowledging a start. |
| `84004014` | The file export was cancelled. |
| `84004015` | The sliced file is not ready to print. Slice it again. |
| `84004016` | The sliced file was not made for this printer or its nozzle. Slice it again. |

Do not automatically retry a print start for `84004005` or start another
print for `84004006` until the printer's actual state has been checked.
These codes describe service-side file access and print coordination, not
errors forwarded from firmware. In particular, a failed job reported by
firmware uses module `88` with the available firmware message. The Cloud
also uses this module for its own checks of a print or a file transfer:
`84004014` when a person cancelled a file export, and `84004015` or `84004016`
when it refuses to print a file it sliced, because the slicing did not
finish, failed or is about to expire, or was made for another printer or
nozzle.

### Filament - module `85`

| Code | Message |
|---|---|
| `85004000` | The printer service's filament operation failed. |
| `85004002` | The requested filament slot is not configured. |
| `85004003` | The filament slot settings are invalid. |
| `85004004` | The printer service's filament mapping is unavailable or invalid. |
| `85004005` | The printer service could not verify the filament mapping. Check the printer before starting a print. |
| `85004006` | The filament record could not be saved. |
| `85004007` | The chosen slot does not hold the material this file was sliced for. Pick another slot or slice again. |
| `85004008` | The filament mapping does not cover every filament this print uses. |

These entries describe the service's own filament records, validation and
mapping checks. `85004007` and `85004008` are the Cloud's checks of a
filament mapping that a client asks it to send with a print; a printer that
cannot apply a mapping at all is still `85004004`. Runout detection comes
from external printer software, not the printer service's slot database; an
error reported by that software uses module `88`. A runout state or pause is
not necessarily an error report.

### Camera - module `86`

| Code | Message |
|---|---|
| `86004000` | The printer service's camera operation failed. |
| `86004001` | The printer service has no camera source available. |
| `86004002` | The printer service could not reach the configured camera source. |
| `86004003` | The printer service's camera settings are invalid. |
| `86004004` | The camera source returned an invalid or unusable frame. |
| `86004005` | The user or printer has reached its viewer limit. Close another view and try again. |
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
| `87004003` | The Cloud no longer knows this printer connector. Pair the printer again. |
| `87004004` | The printer connector was revoked. Pair the printer again. |
| `87004005` | The file download failed. |
| `87004006` | The file upload failed. |
| `87004007` | The file transfer timed out. |
| `87004008` | The remote print start outcome is unknown. Check the printer before trying again. |
| `87004009` | The file upload destination could not be reached. |
| `8700400A` | The file transfer was interrupted by a printer service restart. |
| `8700400B` | The printer is not connected to the cloud. |
| `8700400C` | The printer did not respond through the cloud in time. Check its state before trying again. |
| `8700400D` | The cloud could not relay the request to the printer. |
| `8700400E` | The cloud is limiting requests. Try again later. |
| `8700400F` | The cloud could not relay the camera operation. |
| `87004010` | The live-view token or relay ticket is invalid or expired. Reopen the view or relay session. |
| `87004011` | The file transfer did not start in time. |
| `87004012` | The file transfer link or authorization has expired or is invalid. |
| `87004013` | The remote storage service rejected the file upload. |
| `87004014` | The pairing code is unknown, expired or already used. Get a new pairing code. |
| `87004015` | The account has reached its limit for this resource. Remove one before adding another. |
| `87004016` | A second authentication factor is required. Complete the step-up and retry. |
| `87004017` | The account has too many active pairing codes. Replace one or wait for one to expire. |
| `87004018` | Pre-signed print job uploads are unavailable. Use a single-request upload instead. |
| `87004019` | The account may not pair printers. |
| `8700401A` | The timelapse viewer is still connecting to the printer. Retry the timelapse. |
| `8700401B` | No account has that username. |
| `8700401C` | Beta access for this account has ended. It cannot apply again. |
| `8700401D` | The account already owns this printer. |
| `8700401E` | This team already holds the most printers allowed. |
| `8700401F` | This team has too many members to share a printer with. |
| `87004020` | The account has reached its daily limit for cloud prints. Try again after the limit resets. |
| `87004021` | The cloud did not accept the command. It was not sent to the printer. |
| `87004022` | The account has this printer through a team. Leave the team to give it up. |
| `87004023` | This printer is already shared with the most teams allowed. |

Do not automatically retry a print start for `87004008` until the printer's
actual state has been checked.
These entries describe OPCP service, Cloud and transfer conditions, not
errors forwarded from external printer software. Specific Cloud error
envelopes and mappings use the rules above.

`8700401A` is transient: the printer is online but the connection that a
timelapse needs is still being opened, so the client retries after a moment.
`87004021` is sent only by the Cloud, in a relay reply for a command that
failed one of its checks before it was sent; a Printer refusing a command it
received uses the code of the check that failed, such as `80004002`,
`80004003` or `80004004`. `87004019`, `8700401B` to `87004020`, `87004022` and
`87004023` are account, sharing, team and quota conditions of the Cloud's own routes. A
Printer never sends them.

#### Provisional mappings for file exports and Cloud errors

These mappings describe the source condition, not a rule to parse arbitrary
message text.

| Existing condition | Proposed code |
|---|---|
| File export `not_found`, `read_error` or invalid file path | `84004001`, `84004002` or `84004007`, respectively |
| File export `invalid_root` | `80004004` |
| File export `busy`, `printing`, `changed` or `too_large` | `8400400F`, `84004010`, `8400400B` or `8400400A`, respectively |
| File export `timeout`, `restart`, `upload_rejected` or `upload_unreachable` | `87004007`, `8700400A`, `87004013` or `87004009`, respectively |
| Cloud `CONNECTOR_OFFLINE`, `CONNECTOR_TIMEOUT`, `RELAY_ERROR` or `RATE_LIMITED` | `8700400B`, `8700400C`, `8700400D` or `8700400E`, respectively |
| Cloud `CONNECTOR_UNKNOWN` | `87004003` |
| Cloud `CONNECTOR_REVOKED` | `87004004` |
| Cloud `PRINTERS_BETA_REQUIRED` or `PRINTERS_BETA_REVOKED` | `87004019` or `8700401C`, respectively |
| Cloud `PAIRING_CODE_INVALID`, resource limit or `MFA_REQUIRED` | `87004014`, `87004015` or `87004016`, respectively |
| Cloud `PAIRING_CODE_LIMIT_REACHED` or `PRINT_JOB_UPLOAD_NOT_CONFIGURED` | `87004017` or `87004018`, respectively |
| Cloud `AUDIT_WARNINGS` | `84004013` |
| Cloud `FILE_DOWNLOAD_BUSY` | `8400400F` |
| Cloud `FILE_CHANGED` | `8400400B` |
| Cloud `FILE_DOWNLOAD_PRINTING` | `84004010` |
| Cloud `FILE_DOWNLOAD_UNSUPPORTED` | `84004011` |
| Cloud `FILE_NOT_FOUND` | `84004001` |
| Cloud `FILE_TOO_LARGE` | `8400400A` |
| Cloud `FILE_DOWNLOAD_DISABLED`, `FILE_DOWNLOAD_NOT_CONFIGURED`, `FILE_EXPORT_DISABLED` or `FILE_EXPORT_NOT_CONFIGURED` | `80004009` |
| Cloud `FILE_DOWNLOAD_TOKEN_INVALID`, `FILE_DOWNLOAD_EXPIRED`, `FILE_EXPORT_TICKET_INVALID` or a print-job download `401` | `87004012` |
| Cloud `FILE_EXPORT_CANCELLED`, or file export status `failed` with reason `cancelled` | `84004014` |
| Cloud `FILES_OP_FAILED` on file-download initiation | `87004005` |
| Cloud `UNAUTHORIZED` for an account bearer on a gateway OPCP route | `87004002` |
| Cloud live-view token, relay ticket or timelapse viewer token invalid or expired | `87004010` |
| Cloud `USER_NOT_FOUND` while sharing a printer | `8700401B` |
| A share of a printer with its own owner | `8700401D` |
| Camera viewer limit, disabled streaming or failed stream start detected by the service | `86004005`, `86004006` or `86004007`, respectively |
| Cloud camera relay unavailable, or live-view token, relay ticket or timelapse viewer token invalid | `8700400F` or `87004010`, respectively |
| Cloud timelapse viewer connecting while the command session is live but no timelapse socket is attached | `8700401A` |
| Cloud timelapse viewer without a timelapse socket or a live command session | `8700400B` |
| The Cloud's own `webrtc.unavailable`: Printer without a session with the Cloud, or Printer connected without a signaling path or offer not delivered | `8700400B` or `8700400F`, respectively |
| Cloud `TEAM_SHARED_LIMIT_REACHED` when a printer is shared into a team, `TEAM_TOO_LARGE`, `TEAM_GRANTED` or `PRINTER_TEAM_LIMIT_REACHED` | `8700401E`, `8700401F`, `87004022` or `87004023`, respectively |
| Cloud `CONFLICT` for a resource that changed since the client read it, or `INVALID_TRANSITION` | `80004011` |
| Cloud relay reply `VALIDATION_ERROR` | `87004021` |
| Cloud `MACROS_UNSUPPORTED` or `FILE_THUMBNAILS_UNSUPPORTED`, or a refusal of a printer-administration request the Printer does not support | `80004002` |
| Print of a sliced file: `NOT_READY`, `PRINTER_MISMATCH`, `PRINT_IN_PROGRESS` or `QUOTA_EXCEEDED` | `84004015`, `84004016`, `87004008` or `87004020`, respectively |
| Print of a sliced file: `MAPPING_MISMATCH` for a slot, or for a malformed mapping | `85004007` or `80004004`, respectively |
| Print of a sliced file: `MULTI_FILAMENT` for a mapping that is missing or incomplete, for a printer that cannot apply one, or for a slice that the Cloud cannot send with a per-filament mapping | `85004008`, `85004004` or `80004009`, respectively |
| Print of a sliced file: `CONNECTOR_OFFLINE` after a connected printer did not answer the capability check in time | `8700400C` |
| Firmware shut down, or failed to start, as reported in the firmware's state | `88004001` |

`PRINT_IN_PROGRESS` answers a repeated request whose earlier attempt is still
being sent, so its outcome is unknown; it is not `80004005`, which means the
printer is busy with another print. `NOT_READY` maps to `84004015` only when
the Cloud refuses to print a sliced file; the same label for a sliced file's
output that is not available is not mapped here.

The legacy file-export reason `invalid_path` may also accompany a malformed
identifier or another invalid request field. In that case select `errno` for
the actual validation failure rather than treating the reason as a file path.

These mappings are operation-specific. Select a code from the operation's own
condition, not from its HTTP status alone, and never from message text. A `404`
for a printer the caller cannot see is `8000400D` (`NOT_FOUND`); a `404` for an
unknown username while sharing is `8700401B` (`USER_NOT_FOUND`). A `409`
`TEAM_GRANTED` while removing a member is `87004022`, and the member leaves
the team instead; the same status from a file download names one
of the file conditions above and its own action. A revoked connector stays
`87004004` (`CONNECTOR_REVOKED`); an invalid or expired export ticket or
transfer credential is `87004012` and does not revoke the pairing.
`FILE_EXPORT_CANCELLED` uses the dedicated `84004014`, because cancellation is
neither a credential failure nor a file conflict. `FILES_OP_FAILED` maps to
`87004005` only when it reports a file-download start, not to other file-browser
routes.

Map a definitive connector rejection only when the HTTP status and OPCP code
pair as `401` with `87004003` (`CONNECTOR_UNKNOWN`) or `403` with `87004004`
(`CONNECTOR_REVOKED`). A bare `401` or `403`, a mismatched status and code (for
example `403` with `87004003` or `401` with `87004004`), a string `error.code`,
a missing envelope, a `410`, a 5xx or any other code is not evidence that
pairing is invalid. On connector authentication and verification endpoints,
only those exact pairs identify a definitive rejection; retain the existing
verification, timing and self-deauthentication safeguards. The file-export
`upload-urls` route is always route-scoped: its `401`, `403` and `404` answers
end only that export and MUST NOT be treated as pairing failures, even when a
status and code otherwise match a definitive pair, and they never count toward
self-deauthentication. An invalid or expired export ticket selects `87004012`,
distinct from `87004004` (`CONNECTOR_REVOKED`). Unknown or malformed errors are
not evidence that pairing is invalid. HTTP status remains an outcome, not an error-code or severity
allocation. Keep retry timing such as `Retry-After` as separate operation
metadata.

### External printer firmware and software - module `88`

One condition number is allocated for module `88`: `001`, the firmware has
shut down or failed to start. For any other external error, send reserved
bits `00` and condition `000`, with the appropriate dialog level. For an
error-level report this gives `88004000` (decimal `2281717760`). The level
describes severity, not the external software or the particular error. Status
may carry available external error text in `message`; no catalogue of its
messages is required. Source identification and more detailed allocations are
future work. For example, a firmware command rejection uses reply `errno`, while a
firmware-reported failed job requiring attention can use `print_error`
`88004000`. Do not infer a shutdown or failed job from a rejected command.
External health warnings may use HMS where appropriate.

Send `88004001` (decimal `2281717761`) in `print_error` while the firmware's
own state, read from a structured field such as Klipper's `webhooks.state`,
says that it has shut down or failed to start, and `88004000` for a failed
job while the firmware keeps running. Never derive `88004001` from the text
of a message. The two codes let a client tell a stopped firmware from a
failed print without parsing text.

| Code | Message |
|---|---|
| `88004000` | The printer firmware or software reported an error. |
| `88004001` | The printer firmware has shut down or failed to start. Check the printer, then restart the firmware. |

Clients may use the `88004000` message for an `88004000` report when
external text is unavailable.

## HMS codes

An HMS item uses a **different representation** from a dialog code: two
unsigned 32-bit integers, `attr` and `code`. Bit positions in each table
start at zero for the least significant bit of that integer.

### HMS `attr`

| Bits | Field | OPCP use |
|---|---|---|
| 31–24 | Module | Function or vendor, using the module allocation above |
| 23–16 | Reserved | Set to zero; see the reserved bits above |
| 15–8 | Part | Part within the module |
| 7–0 | Reserved | Set to zero |

Senders MUST set both reserved bytes to zero. The low reserved byte is not
included as such in the catalogue key. A receiver encountering a nonzero
reserved byte MUST treat the item as unknown rather than silently matching it
to a current catalogue entry. Part allocations are provisional.

### HMS `code`

| Bits | Field | OPCP use |
|---|---|---|
| 31–16 | Level | `1` fatal, `2` serious, `3` common, `4` info |
| 15–0 | Message | Condition number within the module, part and level |

HMS levels are separate from the dialog-code levels `4`, `8` and `C`. There
is no automatic conversion between the two schemes.

### Constructing an HMS key

For the camera warning in the status example:

```text
attr: 0x86000000
  module    86    camera
  reserved  00
  part      00
  reserved  00

code: 0x00030001
  level   0003    common
  message 0001    camera operation warning

catalogue key: 8600000000030001
```

The exact 16-digit catalogue key is the module, reserved and part bytes, followed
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

These are proposed HMS allocations. The common-level entries are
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

When several components contribute to the same reported condition, the sender
must account for all of them rather than clearing it just because one recovered.

The entries and their level assignments are provisional. An active HMS item
disappears when it is omitted from the next replacement list.

For a module `88` HMS item, set the reserved bytes, part and message number
to zero and set the HMS level to the applicable severity. Its optional
`message` carries that item's external text, independently of the status-level
`message` associated with `print_error`.
With zeroed identifiers, multiple external conditions at the same HMS level
have identical `attr` and `code`. Clients retain the separate list items but
must not assume the code identifies a unique external incident.

## Choosing and acting on codes

- Choose a specific catalogued code only when the condition can be established.
  Report external software errors with module `88` rather than guessing a
  specific condition from their text.
- Do not automatically retry a print start after `84004005` or `87004008`
  until the printer's actual state has been checked. Do not start another
  print after `84004006` until the possible filament-map state is checked.
- An optional status `message` may carry supplemental detail for any
  `print_error`, including external software text or vendor-specific details.
- Allocations and meanings in this draft are provisional. Before release,
  review and freeze them so that a code is not reused for a different meaning.

## Compatibility

This error model retains the main legacy channels but changes the values sent
and permits supplemental diagnostic text for any code. Clients must accept the
full wire range, preserve the code bits, use zero/nonzero error checks and
select the OPCP catalogue. Existing consumers that require error strings or
fixed-value reason tokens need changes to accept their absence. A client translating another printer protocol
must translate its error values at that protocol's boundary rather than
interpreting OPCP codes as vendor codes. The catalogue's distribution and
storage are the client's choice. Older clients are not required to handle
these codes. No action buttons, pictures, firmware-pattern rules or
translations are allocated here.

## Follow-up

- Expand and review the catalogue as implementations need conditions.
  The sender decides which of its detected conditions to
  report on the applicable channels; the protocol defines the meaning of
  each channel, not the sender's detection or clearing policy.
- Define future vendor allocations and action-file registration when needed.
  Clients choose how to obtain catalogue data.
