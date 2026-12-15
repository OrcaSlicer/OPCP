# Error identifiers

Part of the [Orca Printing Communication Protocol](README.md) specification.

A command reply reports its outcome in `result` and may carry a related device-condition `err_code`. Status `print_error` is the current device condition; HMS is a separate list of health items. None of these surfaces automatically sets, clears, or converts into another. A nonzero condition does not by itself mean a fault. HTTP status is the outcome of an HTTP request, not a command `result`.

## Codes and explanatory text

Senders SHOULD communicate an applicable defined code when one exists, rather than relying only on `reason` or `message`. Those strings are optional human-readable context, not machine-readable identifiers, and their wording may change. A sender MUST NOT invent a device condition merely to supply a code: a request-only failure can be represented by its command `result` or HTTP status without a device-condition code.

Receivers SHOULD use the applicable outcome or condition code, rather than parsing explanatory text, for machine decisions. They may display text from the explicitly selected catalogue when the code is known, with any supplied text as additional context. If the code or its catalogue is unknown, receivers may use supplied text as a fallback while preserving the original code. A related device condition does not determine command success or failure, and a reply's `err_code` does not establish or clear status or HMS.

## Representation and catalogue selection

Each device-condition code, HMS `attr`, and HMS `code` is a complete 32-bit pattern. On JSON numeric fields, send an integer in the signed two's-complement range -2147483648 through -1 or the unsigned range 0 through 4294967295. Receivers MUST preserve all 32 bits and compare the patterns, not the sign: `-2147467263` and `2147500033` both represent `80004001`. JSON has no hexadecimal number literal; hexadecimal notation in this chapter denotes a bit pattern, not JSON syntax.

Peers MAY agree on another lossless encoding, such as an eight-digit hexadecimal string. Such an agreement must identify the fields and encoding explicitly; it is not part of the canonical numeric message schema. Without that agreement, send the numeric representation above.

The published English OPCP catalogue, `catalogs/opcp_errors_en.json` in the repository, is identified as `OPCP`. Its device-condition keys are eight uppercase hexadecimal digits; its HMS keys are sixteen uppercase hexadecimal digits, the complete `attr` followed by the complete `code`. Lookup is exact. All bits are significant, including device unit `00`, which is an exact unit value and not a wildcard. Unknown codes MUST be preserved, not masked or discarded.

Select the applicable catalogue explicitly from the source's known vendor or OPCP context before lookup. A matching key in different catalogues need not have the same meaning. These categories and entries do not reserve bytes against vendor or future catalogue use. A source whose catalogue is unknown must not be assumed to use the OPCP catalogue merely because a key looks familiar. Catalogue selection and distribution are deployment context; this protocol does not add a catalogue field to each message.

Command parameters retain their defined encodings: `system.uiop.err` is eight uppercase hexadecimal characters; `print.resume`, `print.stop`, `print.ignore` and `print.idle_ignore` use a decimal string preserving the complete signed or unsigned pattern. `print.clean_print_error` carries numeric `print_error`.

## Device conditions

| Bits | Field | Meaning |
|---|---|---|
| 31-24 | Module | Condition category in the selected catalogue |
| 23-16 | Unit | Exact unit value |
| 15-12 | Reaction | One category value, not flags |
| 11-0 | Condition | Identifier within the selected catalogue |

Reaction values `4`, `8`, `C` and `D` name Error, Warning, Informational and low-disruption Notification categories respectively. They do not assert a job state, impose a retry policy, or guarantee a particular physical action. Other values remain available to the selected catalogue.

The following Bambu-derived category names are broad and their boundaries are not exclusive: `03` motion/control, `05` mainboard/system, `07` material and filament handling, `08` toolhead, `0C` camera/vision, `18` extended material or rack hardware, `1A` rack/docking, `2A` newer material handling, and `2E` drying. The boundaries of `18`, `1A`, `2A` and `2E` remain provisional. Device modules `10` and `12` have no general category defined here.

OPCP-specific device categories are `80` printer-side service and persistence, `84` printer-side print-job coordination, files and storage, `85` printer-side filament management and mapping, and `88` external firmware or control system. They describe printer conditions, not request outcomes or Cloud-only failures.

### Temperature notifications

The OPCP catalogue includes `0300D001` for a chamber too hot for the selected filament, `0300D002` when low-temperature filament prevents setting chamber temperature, `0300D003` when a low target disables chamber control and resets its target, and `0700D001` when a feeder is above the selected filament's softening temperature. Implementations determine their own applicable thresholds. These notifications do not determine whether the command succeeded or failed and do not assign `-4` to the notification. `-4` remains a firmware or storage failure outcome.

## HMS health items

Each item contains `attr` and `code`, each a complete 32-bit pattern, and MAY include `message`. The `attr` module is bits 31-24, module number is bits 23-16 and is catalogue/vendor-specific, part is bits 15-8, and bits 7-0 are undefined. Preserve even undefined bits. In `code`, bits 31-16 are the 16-bit level and bits 15-0 are the 16-bit message identifier.

Levels are values, not flags: `0000` unknown or unspecified, `0001` fatal, `0002` serious, `0003` common, and `0004` informational. Unknown levels remain unknown. Level zero does not mean healthy or absent. These levels are not device-condition reactions.

HMS category names are independently defined: `03` controller and associated hardware, `05` mainboard/system, `07` material handling, `08` toolhead, `0C` camera/vision, `12` filament handling (its overlap with `07` remains unresolved), `18` extended material handling, `1A` rack/docking, `29` filtration/air quality, `2A` newer material handling, and `2E` drying. OPCP additions are `80` service health, `85` filament management health, and `88` external firmware health. No HMS `84` category is allocated here. These HMS categories do not allocate device-condition codes, and no automatic conversion between formats is defined.

The [status rules](04-status-reporting.md#errors) define full-snapshot and diff handling. Duplicate HMS identities are allowed. Error-dialog commands address status `print_error`, not an HMS item or a reply's `err_code`.
