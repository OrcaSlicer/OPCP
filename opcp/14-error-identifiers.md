# Error identifiers

Part of the [Orca Printing Communication Protocol](README.md) specification.

Error identifiers are the 32-bit codes by which a Printer names a device condition or an HMS item. They use the layouts and the module numbers of Bambu's printers, with the differences this chapter gives: the notice level `0xD`, and the way a code names a unit and a slot.

This chapter defines the layouts of the codes in status `print_error` and `hms`, in a reply's `err_code` and in an HTTP error's `error.code`, and the catalogue of the codes OPCP defines. It applies from level 2 ([What a printer has to implement](README.md#what-a-printer-has-to-implement)). How a code relates to a reply's `result` is defined in [Reply fields](03-message-envelope.md#reply-fields), how `print_error` and `hms` are sent and cleared in [Errors](04-status-reporting.md#errors), and when a failed transfer carries a code in [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers).

## Codes and explanatory text

A Printer SHOULD send the code that applies when one is defined, in the [OPCP catalogue](#the-opcp-catalogue) or among Bambu's codes ([Modules](#modules)), rather than relying only on `reason` or `message`. Those strings are optional text for people, not identifiers, and their wording can change. For a condition that no defined code describes, a Printer MAY send a code of its own.

A Printer MUST NOT invent a [device condition](#device-conditions) only to have a code: a failure of the request alone is reported by its `result` or its HTTP status, without a code.

## Code layout

In this chapter a **code** is one 32-bit value: the one that names a device condition, or either of the fields `attr` and `code` of an HMS item. A Printer MUST send every code as a JSON integer from `0` to `2147483647`, in the layouts below, whose values leave the top bit clear.

Hexadecimal in this chapter, with or without `0x`, shows the bit pattern: on the wire, the [cancel code](04-status-reporting.md#print-state-machine) `0x0300400C` is the integer `50348044`.

A command parameter that carries a code has the encoding its command defines, which is not always a JSON integer ([Error dialog](05-commands.md#error-dialog)).

### Device conditions

A device condition is a state of the printer or of its job, or an effect of a command, that one code names. Status `print_error`, a reply's `err_code` and an HTTP error's `error.code` carry the code of a device condition:

| Bits | Field | Meaning |
|---|---|---|
| 31–24 | Module | The part of the printer the condition concerns ([Modules](#modules)) |
| 23–16 | Unit | The `ams_id` of the unit or external slot the condition concerns, otherwise `0x00` ([Boxes and slots](#boxes-and-slots)) |
| 15–12 | Level | How serious it is: `0x4` error, `0x8` warning, `0xC` info, `0xD` notice |
| 11–0 | Condition | What happened, numbered within its module |

`print_error` `0` means no condition ([Errors](04-status-reporting.md#errors)). A notice concerns a command's effect or a setting and asks for no action, as the [temperature notices](#temperature-notifications) do. The cancel code reports a job that a user cancelled, not a fault ([Print state machine](04-status-reporting.md#print-state-machine)).

### HMS health items

An HMS (health management) item is an entry of status `hms` ([Errors](04-status-reporting.md#errors)). It carries the two codes `attr` and `code`, and a Printer MAY add `message`, its own text for the item:

| Field | Bits | Part | Meaning |
|---|---|---|---|
| `attr` | 31–24 | Module | As in the code of a device condition |
| `attr` | 23–16 | Unit | The `ams_id` of the unit or external slot the item concerns, otherwise `0x00` |
| `attr` | 15–8 | Part | Which part of the module the item concerns |
| `attr` | 7–0 | Slot | The `slot_id` of the slot the item concerns, otherwise `0x00` |
| `code` | 31–16 | Level | `1` fatal, `2` serious, `3` common, `4` info; `0` unknown |
| `code` | 15–0 | Condition | What happened, numbered within its module |

## Boxes and slots

A device condition or an HMS item can concern a multi-material unit (a box), a tool's external slot or one slot of a unit, each addressed as in [Slot identity](06-filament.md#slot-identity). A Printer MUST put the `ams_id` of the unit or external slot that a condition or an item concerns in the unit byte, and the `slot_id` of the slot that an item concerns in the slot byte, the last byte of `attr`.

The code of a device condition can name a unit but no slot in it; to name a slot, a Printer reports an HMS item.

The part byte of an item about one slot names the kind of part, with one value for every slot. `0x20` is the slot itself. Where Bambu's codes give such a part four values, one for each slot of a four-slot unit, a Printer uses the first of the four for every slot. This status diff reports that slot 5 of unit 1 has run out of filament:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31009","hms":[{"attr":117514245,"code":131073}]}}
```

`attr` is `0x07012005`: module `07`, unit `0x01`, part `0x20`, the slot itself, and `slot_id` `0x05`. `code` is `0x00020001`: level `2`, serious, and condition `0001`, run out.

In the codes of a condition or an item that concerns no unit or slot, those bytes are `0x00`. Because `0x00` is also unit 0 and slot 0, whether a byte names a unit or a slot is part of the definition of the condition or item. An entry of the OPCP catalogue shows it by its placeholders ([The OPCP catalogue](#the-opcp-catalogue)).

## Modules

The module byte is one of the values below. They are those of Bambu's catalogues: OPCP adds no module and changes no module's meaning. A Printer MUST report a condition or an HMS item under the module of the part it concerns. Where one of Bambu's codes has the same meaning as the condition or the item, a Printer SHOULD use that code.

| Module | What it covers |
|---|---|
| `03` | Motion controller: homing, heaters, nozzle, chamber, door, fans and cutter, and the firmware |
| `05` | Mainboard and system: firmware updates, storage, network and the start of a job |
| `07` | Filament units: slots, feeding, run-out and mapping |
| `0C` | Camera and vision |
| `10` | Checks of a print file's settings at the start of a job |
| `12` | Filament units of some Bambu models (AMS, AMS lite) |
| `18` | Filament units of some Bambu models (AMS-HT) |
| `1A` | Hotend rack |
| `29` | Air filtration |

## The OPCP catalogue

The OPCP catalogue, published with this specification as `catalogs/hms_en_opcp.json`, lists the device conditions and the HMS items that OPCP defines, each with an English text. Their codes, their meaning and the placeholders in their texts are part of this specification; the rest of the wording is not. The cancel code is not in the catalogue; [Print state machine](04-status-reporting.md#print-state-machine) defines it.

In the file, `data.device_error.en` lists device conditions and `data.device_hms.en` HMS items, each entry an `ecode` and its text, `intro`. A device condition's `ecode` is eight uppercase hexadecimal digits, and an HMS item's sixteen, `attr` followed by `code`.

One entry serves every unit and slot. Its `ecode` carries `00` in the bytes that name them, the unit byte and an HMS item's slot byte. Its text names them with placeholders: `{box}` stands for the unit or external slot that the code names, and `{slot}` for the slot. An entry whose text has no `{box}` names no unit or external slot, and one whose text has no `{slot}` names no slot. The entry `0700D001` serves every unit that is too warm for the selected filament: “{box} is above the selected filament's softening temperature.”

### Temperature notifications

The catalogue's notices, its codes of level `0xD`, concern commands whose effect depends on temperature. A Printer MAY send one in the `err_code` of the command's reply, whatever the reply's `result`:

| Code | Sent with | Meaning |
|---|---|---|
| `0300D001` | `print.ams_change_filament` | The chamber is too hot for the selected filament |
| `0300D002` | `print.set_ctt` | Low-temperature filament is loaded, so the chamber temperature cannot be set |
| `0300D003` | `print.set_ctt` | The target was too low for chamber control, which is now off with its target at `0` |
| `0700D001` | `print.ams_change_filament` | The unit that the unit byte names is above the selected filament's softening temperature |

In a reply that carries `0300D001` or `0700D001`, a Printer MAY send the filament's softening temperature as `soft_temp` ([`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload)).
