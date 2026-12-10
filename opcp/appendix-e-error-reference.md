# Error protocol reference

Part of the [Orca Printing Communication Protocol](README.md) specification.
The normative rules and provisional catalogue are in
[Error identifiers](14-error-identifiers.md).

| Surface | Error representation |
|---|---|
| Command reply | `result`, unsigned 32-bit `errno`; optional `reason` and dialog `err_code` |
| Printer status | One `print_error`, `0` when clear; optional external `message` |
| Health status | `hms` array of unsigned 32-bit `attr` and `code` pairs, optionally with external `message` |
| HTTP failure | HTTP status plus an `error` object with numeric `code` and optional `message` |
| Cloud checkpoint | `status.errors` array of objects with `code` and optional `message` |
| File-export failure | Fixed 256-byte status object with `errno` and optional `reason` |
| Camera | Existing signaling frames with a numeric OPCP `code` |

Dialog and reply codes place module in bits 31–24, reserved bits in 23–16,
severity in bits 15–12 and condition in bits 11–0. For example,
`0x80004002` is the unsupported-command code, transmitted as the JSON number
`2147500034`. Zero means success or no error.

HMS uses two separate integers. Its `attr` contains module, reserved byte,
part and another reserved byte; its `code` contains a 16-bit level and 16-bit
message number. Senders set reserved bits to zero.
HMS arrays replace the previous list in full. Full state snapshots contain
the complete list, including `[]`.

Module `88` represents external software. Its error-level dialog code is
`0x88004000`, or `2281717760` in JSON; `0x88004001`, or `2281717761`, says
that the firmware has shut down or failed to start. Status or HMS may carry
external text in `message`. Filesystem path details must be removed; broadcast camera
errors must also omit source URLs and credentials.

Status and HMS describe current conditions, not a history of occurrences.
An individual failed command describes only that request. A repeated fault
may not generate a new dialog if a client misses an intervening clear.

Unknown codes use a generic message and the full code. Catalogue distribution,
translations and action files are client choices.

Error strings accompanying a code, including fixed-value `reason` tokens, are
optional. Receivers must handle their absence.
