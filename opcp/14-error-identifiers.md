# Error identifiers

Part of the [Orca Printing Communication Protocol](README.md) specification.

A command reply reports its outcome in `result`, and may carry a related device condition in `err_code`. Status `print_error` is the Printer's current device condition, and status `hms` its list of health items. These are separate: the outcome of a reply or of a [`command.result`](03-message-envelope.md#outcome-after-the-reply) never sets or clears `print_error` or `hms`, a condition in a reply's `err_code` does not decide its `result`, and an HTTP transfer's status is the outcome of that request alone ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)). A nonzero `print_error` is not by itself a fault: the cancel code reports a user's cancel ([Print state machine](04-status-reporting.md#print-state-machine)).

Every code has the layout of Bambu's printers, which OPCP takes unchanged with one addition: the level `D`, for notices.

## What a Printer must do

1. MUST send every code as a JSON integer from `0` to `2147483647`, in the layouts of this chapter ([Code layout](#code-layout)).
2. MUST put the `ams_id` of the box or spool holder a code concerns in its unit or number byte, and in an HMS item the `slot_id` of the slot it concerns in the last byte ([Boxes and slots](#boxes-and-slots)).
3. MUST use Bambu's module bytes with the meanings Bambu gives them, and SHOULD use Bambu's own code where its meaning is the same ([Modules](#modules)).
4. SHOULD send the code that applies when one is defined, and MUST NOT invent a device condition only to have a code ([Codes and explanatory text](#codes-and-explanatory-text)).

## Codes and explanatory text

A sender SHOULD send the code that applies when one is defined, rather than relying only on `reason` or `message`. Those strings are optional text for people, not identifiers, and their wording may change. A sender MUST NOT invent a device condition only to have a code: a failure of the request alone is reported by its `result` or its HTTP status, without one.

A receiver decides by codes, never by parsing text. Text sent with a code adds to the catalogue's words for the code, or stands in for them when the receiver has no words for it.

## Code layout

A code is a 32-bit number sent as a JSON integer. Bambu's module bytes are all below `0x80`, so the top bit of every code is clear, and every code is a value from `0` to `2147483647`. Hexadecimal in this chapter shows the bit pattern: on the wire, `0x0300400C` is the integer `50348044`.

Command parameters that carry a code keep their own encodings: `system.uiop` sends `err` as eight uppercase hexadecimal digits (`"0300400C"`), `print.resume`, `print.stop`, `print.ignore` and `print.idle_ignore` send it as a decimal string (`"50348044"`), and `print.clean_print_error` sends `print_error` as a number ([Error dialog](05-commands.md#error-dialog)).

### Device conditions

Status `print_error`, a reply's `err_code` and an HTTP error's `code` carry a device condition:

| Bits | Field | Meaning |
|---|---|---|
| 31–24 | Module | The part of the printer, as Bambu numbers it ([Modules](#modules)) |
| 23–16 | Unit | The `ams_id` of the box or spool holder the condition concerns, otherwise `0x00` ([Boxes and slots](#boxes-and-slots)) |
| 15–12 | Level | How serious it is: `0x4` error, `0x8` warning, `0xC` info, `0xD` notice |
| 11–0 | Condition | What happened, numbered within its module |

`print_error` `0` means no condition. The levels `0x4`, `0x8` and `0xC` are Bambu's. `0xD`, a notice, is OPCP's one addition: it tells the user about a command's effect or a setting and asks for no action, as the [temperature notifications](#temperature-notifications) do. How a client presents each level, in a dialog or as a notification, is its own choice.

The cancel code `0x0300400C` (50348044) is Bambu's. It reports a job that a user cancelled, not a fault ([Print state machine](04-status-reporting.md#print-state-machine)).

### HMS health items

Each item of status `hms` carries `attr` and `code`, and MAY carry `message`, the Printer's own text for the item ([Errors](04-status-reporting.md#errors)):

| Field | Bits | Part | Meaning |
|---|---|---|---|
| `attr` | 31–24 | Module | As in a device condition |
| `attr` | 23–16 | Number | The `ams_id` of the box or spool holder the item concerns, otherwise `0x00` |
| `attr` | 15–8 | Part | Which part of the module the item concerns |
| `attr` | 7–0 | Slot | The `slot_id` of the slot the item concerns, otherwise `0x00` |
| `code` | 31–16 | Level | `1` fatal, `2` serious, `3` common, `4` info; `0` unknown |
| `code` | 15–0 | Message | What happened, numbered within its module |

The levels are Bambu's. Bambu's printers do not send `4`, and an OPCP Printer may.

## Boxes and slots

A code about one box or spool holder names it by its `ams_id`, as [Slot identity](06-filament.md#slot-identity) defines it: `0` to `239` for a box, and `255` − *n* for tool *n*'s spool holder. A device condition names a box but no slot. A Printer that has a slot to name reports an HMS item for it.

An HMS item about one slot names the box in its number byte and the slot in its last byte. Its part byte names the kind of part, with one value for every slot. Bambu's own codes give such a part four values, one for each slot of a four-slot unit, and leave the last byte `0x00`; an OPCP Printer uses the first of the four for every slot. A status diff reports that box 1's slot 5 (`slot_id` `5`) has run out of filament:

```json
{"print":{"command":"push_status","msg":1,"hms":[{"attr":117514245,"code":131073}]}}
```

`attr` is `0x07012005`: module `07`, box `0x01`, part `0x20`, the slot itself, and `slot_id` `0x05`. `code` is `0x00020001`: level `2`, serious, and message `0001`, run out.

A code that concerns no box or slot carries `0x00` in those bytes. Its text in the catalogue names no box or slot, which tells a client that those bytes carry nothing ([The OPCP catalogue](#the-opcp-catalogue)).

## Modules

The module byte is Bambu's, with the meaning Bambu's catalogues give it. OPCP adds no module and redraws no module's boundary. A Printer reports a condition under the module of the part it concerns, and where one of Bambu's codes has the same meaning, it uses that code, as it does for the cancel. The modules Bambu's catalogues use:

| Module | What it covers |
|---|---|
| `03` | Motion controller: homing, heaters, nozzle, chamber, door, fans and cutter, and the firmware below the Printer's host |
| `05` | Mainboard and system: firmware updates, storage, network and the start of a job |
| `07` | Filament boxes: slots, feeding, run-out and mapping |
| `0C` | Camera and vision |
| `10` | Checks of a print file's settings at the start of a job |
| `12` | Bambu's AMS and AMS lite, on some of its models |
| `18` | Bambu's AMS-HT |
| `1A` | Hotend rack |
| `29` | Air filtration |

## The OPCP catalogue

The OPCP catalogue gives English text for the codes OPCP defines. It is published with this specification as `catalogs/hms_en_opcp.json`, in the format of Bambu's catalogues: `data.device_error.en` lists device conditions and `data.device_hms.en` HMS items, each entry an `ecode` and its text, `intro`. A device condition's `ecode` is eight uppercase hexadecimal digits, and an HMS item's sixteen, `attr` followed by `code`.

One entry serves every box and slot. Its `ecode` carries `00` in the bytes that name them, the unit byte of a device condition and the number and slot bytes of an HMS item, and its text names them with the placeholders `{box}` and `{slot}`, which a client fills with the names it shows its user. The entry `0700D001` serves a box that is too warm for its filament, whichever box it is: “{box} is above the selected filament's softening temperature.”

Which catalogue a client reads for a Printer, and how it looks a code up, are the client's choice.

### Temperature notifications

The catalogue's notices at level `D` answer a command whose effect depends on temperature. A Printer MAY send one in a reply's `err_code`, whatever the reply's `result`:

| Code | Sent with | Meaning |
|---|---|---|
| `0300D001` | `print.ams_change_filament` | The chamber is too hot for the selected filament |
| `0300D002` | `print.set_ctt` | Low-temperature filament is loaded, so the chamber temperature cannot be set |
| `0300D003` | `print.set_ctt` | The target was too low for chamber control, which is now off with its target at `0` |
| `0700D001` | `print.ams_change_filament` | The box in the unit byte is above the selected filament's softening temperature |

Each Printer decides its own thresholds. A reply that carries `0300D001` or `0700D001` MAY carry `soft_temp`, the filament's softening temperature in °C. `-4` keeps its meaning, a firmware or storage failure, on these commands too ([Error model](03-message-envelope.md#error-model)).

The [status rules](04-status-reporting.md#errors) say how `print_error`, `message` and `hms` are sent and cleared. The [error-dialog commands](05-commands.md#error-dialog) answer status `print_error`, never an HMS item or a reply's `err_code`.
