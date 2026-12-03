# Filament system

Part of the [Orca Printing Communication Protocol](README.md) specification.

The filament system tells the Slicer what material sits in every place the Printer can feed from: one external spool per tool, and the slots of any multi-material boxes (AMS, MMU, AFC and similar feeders). It also lets the Slicer edit those records, load and unload filament, and bind the filaments of a sliced job to physical slots when a print starts. A Printer needs this part of the protocol as soon as it wants the Slicer's device page to show its spools, the "sync filaments from printer" button to work, or multi-material prints to be mapped onto its slots. This is level 5 of [What a printer has to implement](README.md#what-a-printer-has-to-implement): a Printer that implements it, including one with no multi-material hardware at all, reports one external slot per tool. A Printer below level 5 reports no filament at all; the Slicer then shows no external spool and *Sync filaments* has nothing to read.

Filament state travels in the `ams` and `vir_slot` objects of `print.push_status`. This chapter defines those objects, the slot addressing rules, the capability gating of the filament commands, the per-print `filament_mapping` field and the vendor-neutral `filament_state` view.

## What a Printer must do

1. MUST, once you implement this level, report an `ams` object and one `vir_slot` entry per tool in every full snapshot, also without a multi-material unit ([A Printer without a multi-material unit](#a-printer-without-a-multi-material-unit), [Delivery rules](#delivery-rules)).
2. MUST address every slot as `(ams_id, slot_id)`: tool *n*'s external slot is `ams_id` 255 − *n*, and every box has a stable `ams_id` that keeps each flat index at 30 or below ([Slot identity](#slot-identity), [Box ids and the flat index](#box-ids-and-the-flat-index)).
3. MUST send every filament field with exactly the JSON type its table gives, including the ids, temperatures and bitmasks that are strings ([Delivery rules](#delivery-rules)).
4. MUST send the complete `ams.ams` and `vir_slot` arrays in every diff that changes them ([Delivery rules](#delivery-rules)).
5. SHOULD report empty, unknown and unconfigured slots in the defined forms, and keep a configured slot's `tray_exist_bits` bit set while it is empty or its contents are unknown ([Empty, unknown and unconfigured slots](#empty-unknown-and-unconfigured-slots)).
6. MUST store `tray_info_idx` verbatim and report it back unchanged ([Filament identity](#filament-identity)).
7. SHOULD report the Orca `filament_id`, or an empty id with the correct `tray_type`, for material you learn by yourself ([Filament identity](#filament-identity)).
8. MUST advertise `filament_slots`, `fms` and `filament_mapping` truthfully, and MUST NOT list in `supported_commands` a command you do not accept ([Capability advertisement](#capability-advertisement)).
9. SHOULD advertise `filament_slots` also without a box, so that the spool holder can be recorded ([A Printer without a multi-material unit](#a-printer-without-a-multi-material-unit)).
10. MUST, when you advertise `filament_slots`, accept slot edits through `print.ams_filament_setting`: address by `ams_id`/`slot_id`, ignore `tray_id`, persist the record, reply (SHOULD) with the complete slot as stored, then publish the new status ([Slot editing](#slot-editing)).
11. MUST, if you advertise `filament_mapping`, apply the map atomically with the start and for that job only, on `print.gcode_file` and `print.project_file` alike ([Per-print filament mapping](#per-print-filament-mapping)).
12. MUST, if you load filament, accept `print.ams_change_filament` as the Slicer sends it and keep the active-slot fields current ([Loading, unloading and box control](#loading-unloading-and-box-control), [Active slot](#active-slot)).
13. MUST refuse an address that names no configured slot, a filament command you do not support, and a non-empty `filament_mapping` you do not advertise, selecting `errno` by condition from the [error catalogue](14-error-identifiers.md#catalogue) ([Slot identity](#slot-identity), [Box control](#box-control-and-maintenance-commands), [Mapping rules](#mapping-rules)).
14. MUST set `project_file_mapping` to `true` when you honour `filament_mapping` on `print.project_file`, and leave it out or `false` otherwise ([Capability advertisement](#capability-advertisement)).

## Slot identity

Every slot has a two-part address `(ams_id, slot_id)`. The same address is used in status reports, in `print.ams_filament_setting`, and in per-print mapping entries.

| Term | Definition |
|---|---|
| Tool | An independent hotend. Tools are numbered from 0 in the same order as the G-code tool numbers. |
| External slot | The spool holder of a tool (no box). Tool *n*'s external slot is `ams_id = 255 − n`, `slot_id = 0`; a receiver ignores `slot_id` for `ams_id` 240..255. Tool 0 → 255, tool 1 → 254, tool 2 → 253, … down to 240 for tool 15. |
| Virtual tray id | The external slot's id in status: the string `"255"`, `"254"`, … (the same number as its `ams_id`). |
| Box | A multi-material unit: a multi-slot material source (AMS, MMU, AFC unit). A box has a numeric `ams_id` that is unique on the Printer and stable over time; ids may be sparse. A box feeds exactly one tool. |
| Box slot | `(ams_id, slot_id)` with `slot_id` = 0 .. slots − 1 inside the box. |
| Flat index | `4 × ams_id + slot_id` for a box slot. Used for the bit positions in `tray_exist_bits` and, internally, by the Slicer to key slots. |

An address that names no configured slot (an unknown `ams_id`, a `slot_id` beyond the box's slot count, or a tool the Printer does not have) is invalid everywhere and is refused with `errno` 2231386114.

## Status model

Filament state is not a message of its own. It travels inside `print.push_status` on the report topic as two top-level keys of the `print` object: `ams` (boxes and their slots) and `vir_slot` (external slots). This section starts with a Printer that has no box, then adds boxes and a second tool.

### A Printer without a multi-material unit

The simplest Printer has one tool and a spool holder. It still takes part:

- It reports `ams` with `"ams": []`, `"ams_exist_bits": "0"`, `"tray_exist_bits": "0"`, and one `vir_slot` entry per tool ([Example: single tool, no box](#example-single-tool-no-box)). Sending the empty `ams` object lets the Slicer clear any boxes it remembered.
- It SHOULD advertise `filament_slots` and accept `print.ams_filament_setting` for `ams_id` 255 (and 254 … for further tools), so users can record what is on the spool holder and sync it ([Slot editing](#slot-editing)).
- It advertises `fms: false` and `filament_mapping: false` unless it implements them; the Slicer never sends `filament_mapping` to a Printer that reports no box.

### Delivery rules

- A Printer that reports any filament slot, its spool holder included, implements level 5, and every full snapshot it sends (`msg` 0, for example the reply to `pushing.pushall`) MUST carry both `ams` and `vir_slot`. A Printer below level 5 sends neither; the Slicer then shows no external spool and offers nothing to sync.
- A differential frame (`msg` 1) carries `ams` and/or `vir_slot` only when something inside them changed, and then MUST carry the arrays `ams.ams` and `vir_slot` complete: every unit with every tray, every external slot. The Slicer merges a diff into the last full state key by key and replaces arrays whole, so other keys of `ams` (such as `ams_exist_bits`) MAY be left out of a diff when unchanged. The Slicer deletes units and trays that are missing from a received `ams.ams[]`; it never deletes an external slot it has seen (it keeps it until reconnect).
- After a slot record changes (by any means) the Printer SHOULD publish the new `ams`/`vir_slot` promptly; the Slicer relies on the status frame, not on the command ack, to redraw the slot.
- The Slicer reads these fields with strict JSON types and reports no error for a field of the wrong type (a number where a string is expected, or the reverse): it silently stops parsing. Inside `ams` that abandons the rest of the frame: `vir_slot`, the multi-tool `device` block and everything parsed after them are not applied. Inside a `vir_slot` entry it abandons that entry and the ones after it. Because the Slicer rebuilds every diff into a full state and parses that, the damage repeats on every frame until the field is fixed. The types in the tables below are therefore REQUIRED, including the numbers-as-strings quirks.

### Status flow

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: pushing.pushall
    Slicer->>Printer: info.get_capabilities
    Printer-->>Slicer: print.push_status msg=0 (ams + vir_slot, complete)
    Printer-->>Slicer: reply with features filament_slots / fms / filament_mapping
    Note over Printer: a slot record changes
    Printer-->>Slicer: print.push_status msg=1 (complete ams and/or vir_slot)
    Note over Slicer: units/trays missing from ams.ams[] are deleted,<br/>external slots are kept until reconnect
```

### External slots (`vir_slot`)

`vir_slot` is an array with one tray object per tool, `id` = `255 − tool`, whether or not the tool also has boxes. Order does not matter; the Slicer places each entry by its id. Each entry carries the [tray fields](#trays-amsamstray-and-vir_slot).

- A Printer that reports `vir_slot` MUST report one entry per tool.
- The Slicer stores an entry with any id from `"0"` to `"255"`. For an Orca-agent Printer's preset, it treats the ids from 255 down to 256 − *n* as external slots, *n* being the extruder count of the selected preset, and it keeps one external slot for each extruder the Printer reports. Several of its screens are still built for two tools and handle only `"255"` and `"254"` (tools 0 and 1), so the external slot of a third or later tool is not reliably shown, edited, synced or mapped. Version 1.1 has no multi-tool status form ([L-SLICER-16](appendix-c-known-limitations.md#l-slicer-16)).
- The single-object `vt_tray` key, another form of tool 0's external slot, is read only when `vir_slot` is absent. A Printer uses `vir_slot`.

### Trays (`ams.ams[].tray[]` and `vir_slot[]`)

Box trays and external slots carry the same fields. The only difference is `id`.

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string (decimal) | yes | Box tray: the `slot_id`, `"0"`.. External slot: the virtual tray id `"255"`, `"254"`, …. |
| `tray_type` | string | yes | Material type as the Slicer's filament presets name it (`"PLA"`, `"PETG"`, `"ABS"`, …). `""` when nothing is loaded. |
| `tray_info_idx` | string | yes | Filament id of the loaded material (see [Filament identity](#filament-identity)). `""` when nothing is loaded or the id is unknown. |
| `tray_color` | string | yes | `RRGGBBAA`, 8 hex digits, uppercase recommended. Use alpha `FF` for opaque filament. `"00000000"` when no colour is recorded. Never send `""`: the Slicer ignores an empty string, and a box tray keeps its previous colour. |
| `nozzle_temp_min` | string (decimal °C) | yes | `"0"` when unset. A JSON number stops the parse (see [Delivery rules](#delivery-rules)). |
| `nozzle_temp_max` | string (decimal °C) | yes | `"0"` when unset. |
| `tag_uid` | string (16 hex digits) | yes | RFID tag UID; `"0000000000000000"` when the spool has no tag. Any non-zero digit makes the Slicer treat the spool as a vendor RFID spool and open it read-only in the edit dialog. |
| `setting_id` | string | no | Filament preset `setting_id` when known. Informational: the Slicer stores it but does not match on it. |
| `remain` | integer | no | Percent of filament remaining, `-1` for unknown. |
| `cols` | array of strings | no | Multi-colour filament: one `RRGGBBAA` per colour. |
| `ctype` | integer | no | Colour type of a multi-colour spool. |
| `tray_sub_brands`, `tray_weight`, `tray_diameter`, `tray_temp`, `tray_time`, `bed_temp`, `bed_temp_type`, `tray_uuid`, `xcam_info` | string | no | Spool metadata, shown for RFID spools. |
| `k`, `n` | number | no | Pressure-advance values of the slot. |
| `cali_idx` | integer | no | Selected calibration record, `-1` for none. |
| `tray_slot_placeholder` | any | no | Its presence marks a synthetic placeholder slot. A Printer MUST NOT send it for a real slot. |

### Example: single tool, no box

A Printer with one hotend and a spool of PETG on its holder. Other `push_status` fields are trimmed.

```json
{
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "30001",
    "gcode_state": "IDLE",
    "ams": {
      "ams": [],
      "ams_exist_bits": "0",
      "tray_exist_bits": "0"
    },
    "vir_slot": [
      {
        "id": "255",
        "tray_type": "PETG",
        "tray_info_idx": "OFYPdQJh",
        "tray_color": "161616FF",
        "nozzle_temp_min": "230",
        "nozzle_temp_max": "260",
        "tag_uid": "0000000000000000",
        "setting_id": ""
      }
    ]
  }
}
```

### Empty, unknown and unconfigured slots

| Slot state | How the Printer reports it | What the Slicer shows |
|---|---|---|
| Configured, filament recorded | bit set in `tray_exist_bits`; tray with non-empty `tray_type`, `tray_info_idx` and `tray_color` | the material, colour and temperatures; usable for sync and mapping |
| Configured, nothing loaded | bit set; tray with `tray_type` `""`, `tray_info_idx` `""`, `tray_color` `"00000000"`, `tag_uid` all zeros | "Empty" (Orca printer agent only; other agents show "?") |
| State not known | bit set; tray object with only `id` | an unknown slot ("?") |
| Not configured | bit clear (and, for boxes, no tray entry) | not selectable |

A tray that lacks either `tray_type` or `tray_info_idx` is treated as "no material information". Send both, empty when nothing is loaded. The Slicer shows "Empty" only when `tray_color` and `tag_uid` are all zeros as well; any other colour (for example the `"FFFFFF00"` a clearing request carries) turns the slot into "?".

### Box ids and the flat index

A Printer with boxes reports each one in `ams.ams[]`. The flat index sets these rules for box ids:

- A box with more than 4 slots occupies its own `ams_id` and as many following ids as it needs (`ceil(slots / 4)` ids in total). No other box may use those ids. A 6-slot box with `ams_id` 1 owns ids 1 and 2; its slot 5 has flat index 9.
- Every flat index MUST be 30 or below. The Slicer parses `tray_exist_bits` into a signed 32-bit integer on some platforms and shifts `1 << flat_index`; a larger value makes the whole status frame fail to parse.
- Box `ams_id` values SHOULD stay in 0..6, which keeps every slot of a 4-slot box within the flat-index limit. Ids 128 and above select unit types that the Slicer treats specially.

### The `ams` object

| Field | Type | Required | Description |
|---|---|---|---|
| `ams` | array of unit objects | yes | One entry per box, in any order. `[]` when the Printer has no box. The presence of `ams.ams` is what makes the Slicer parse the rest of this object. |
| `ams_exist_bits` | string (hex, no prefix, either letter case) | yes | Bit `ams_id` is set for every unit in `ams[]`, e.g. `"1"` for box 0, `"3"` for boxes 0 and 1, `"0"` with no box. A unit whose bit is clear is drawn as absent. A box wider than 4 slots sets only the bit of its own `ams_id`; the Slicer reads no bit for the further ids it reserves. |
| `tray_exist_bits` | string (hex, no prefix, either letter case) | yes | Bit `4 × ams_id + slot_id` is set for every slot that exists and can hold filament, whether it is loaded, empty or of unknown content. A clear bit marks a slot the Slicer will not select or map. |
| `tray_now` | string (decimal) | no | Single-tool printers only: the slot loaded into the tool. See [Active slot](#active-slot). |
| `tray_tar` | string (decimal) | no | Single-tool printers only: the slot being loaded. |
| `insert_flag`, `power_on_flag`, `calibrate_remain_flag` | boolean | no | Box behaviour settings (see `print.ams_user_setting`). |
| `tray_read_done_bits`, `tray_reading_bits`, `tray_is_bbl_bits` | string (hex) | no | RFID state per flat index. |
| `version`, `cali_stat` | integer | no | Box firmware state. |
| `cfs` | array | no | Filament-change step list. A Printer without the corresponding hardware omits this and the four rows above. |

A configured slot keeps its `tray_exist_bits` bit while it is empty, not only while a spool is physically present; emptiness is expressed by the tray's own fields (see [Empty, unknown and unconfigured slots](#empty-unknown-and-unconfigured-slots)).

> **Reference implementation.** OrcaSonar copies the fields of its firmware's `ams` object into `ams` as they are and adds the string keys `tray_tar` and `tray_now` (after a load or unload), `action`, `ams_id`, `rfid_tray_id` and `drying`, which it never resets.

### Units (`ams.ams[]`)

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string (decimal) | yes | The box's `ams_id`, e.g. `"0"`. |
| `info` | string (hex) | yes for multi-tool | Packed unit descriptor, below. Without it the Slicer assumes a standard AMS on tool 0. |
| `tray` | array of tray objects | yes | One entry per slot of the box, `slot_id` 0 .. slots − 1, ids unique and contiguous. A box wider than 4 slots is still one unit. |
| `temp` | string (decimal °C) | no | Box temperature. |
| `humidity` | string | no | Humidity level, `"1"` (wettest) to `"5"` (driest), shown for a unit of type 1. A Printer that measures relative humidity maps it as the Slicer does for unit types that report percent: 5 below 20 %, 4 below 40 %, 3 below 60 %, 2 below 80 %, else 1. |
| `humidity_raw` | string | no | Relative humidity, percent. |
| `dry_time` | integer | no | Remaining drying time, minutes. |

`info` bit layout (the Slicer decodes it as an unsigned hex number):

| Bits | Meaning | Value to send |
|---|---|---|
| 0–3 | Unit type: 1 AMS; 2, 3 (N3F), 4 (N3S) and 5 are other unit types. | `1`. Other values switch on the drawing and slot-index rules of those unit types. |
| 8–11 | The tool this box feeds. | The tool number. `0xE` is reserved for a filament track switch, an accessory that routes one box to either of two tools; without that hardware the Slicer drops the unit. |
| 4–7, 18–23, 24–27 | Drying state and switch inlet. | 0. |

So a box on tool 0 is `"0001"` and a box on tool 1 is `"0101"`.

### Example: one 4-slot box

One tool fed by box 0. Slots 0 and 1 hold filament, slot 2 is empty, slot 3 has not been reported yet; the external slot is empty.

```json
{
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "30002",
    "gcode_state": "IDLE",
    "ams": {
      "ams": [
        {
          "id": "0",
          "info": "0001",
          "tray": [
            {
              "id": "0",
              "tray_type": "PLA",
              "tray_info_idx": "OFDSrzZ8",
              "tray_color": "F72323FF",
              "nozzle_temp_min": "190",
              "nozzle_temp_max": "230",
              "tag_uid": "0000000000000000",
              "setting_id": ""
            },
            {
              "id": "1",
              "tray_type": "PLA",
              "tray_info_idx": "OFDSrzZ8",
              "tray_color": "FFFFFFFF",
              "nozzle_temp_min": "190",
              "nozzle_temp_max": "230",
              "tag_uid": "0000000000000000",
              "setting_id": ""
            },
            {
              "id": "2",
              "tray_type": "",
              "tray_info_idx": "",
              "tray_color": "00000000",
              "nozzle_temp_min": "0",
              "nozzle_temp_max": "0",
              "tag_uid": "0000000000000000",
              "setting_id": ""
            },
            { "id": "3" }
          ]
        }
      ],
      "ams_exist_bits": "1",
      "tray_exist_bits": "f"
    },
    "vir_slot": [
      {
        "id": "255",
        "tray_type": "",
        "tray_info_idx": "",
        "tray_color": "00000000",
        "nozzle_temp_min": "0",
        "nozzle_temp_max": "0",
        "tag_uid": "0000000000000000",
        "setting_id": ""
      }
    ]
  }
}
```

### Active slot

Which slot feeds a tool at a given moment is optional state.

- Single-tool printers MAY report it in `ams.tray_now` (loaded) and `ams.tray_tar` (being loaded), decimal strings in the single-tool encoding: `"255"` = nothing loaded (`tray_now`) or unloading (`tray_tar`), `"254"` = the external spool, any other value = flat index of a box slot. In this field `254` means "the external spool of the only tool", not tool 1's external slot. The Slicer decodes a box value as `ams_id = value >> 2`, `slot_id = value & 3`, so the fifth and later slots of a wide box cannot be reported here. A Printer that reports `tray_tar` MUST also report `tray_now` and keep both current, because the Slicer shows the tool as busy loading while `tray_tar` names a slot that differs from `tray_now`.
- Multi-tool printers report it per tool in `device.extruder.info[]`, which the Slicer reads only in the bit-field status form ([Multi-tool Printers](04-status-reporting.md#temperatures)): `snow` (current), `star` (target) and `spre` (previous) are integers packed as `(ams_id << 8) | slot_id`, and bit 1 of `info` means "filament present in the tool". The external spool of tool *n* is `ams_id` `255 − n` with slot `0`, so tool 0's external spool loaded is `65280`. Nothing loaded is `((255 − tool) << 8) | 0xFF` (65535 for tool 0, 65279 for tool 1).

> **Reference implementation.** OrcaSonar sets `tray_now` and `tray_tar` together, once the macro of a load or unload has finished, so the Slicer never shows the load in progress. It learns of no other load ([L-SONAR-09](appendix-c-known-limitations.md#l-sonar-09)), and it reports a load of the external spool as `tray_tar` `"255"` ([L-SONAR-31](appendix-c-known-limitations.md#l-sonar-31)) with `tray_now` `"254"`. For 2–15 hotends it sends `device.extruder` with `snow`, `star` and `spre` set to 0, which decodes as box 0, slot 0, and with `info` bit 1 (filament present) clear.

### Example: two tools, a box on each

Tool 0 is fed by a 4-slot box with `ams_id` 0; tool 1 by a 2-slot box with `ams_id` 1 (flat indices 4 and 5). Each tool also has an external slot. The `device.extruder` block and the empty `cfg`/`fun`/`aux`/`stat` markers are the bit-field status form, which announces the second tool to the Slicer but also switches it to commands outside the protocol ([L-SLICER-16](appendix-c-known-limitations.md#l-slicer-16)); without them the Slicer treats the Printer as single-tool. OPCP 1.1 defines no multi-tool status of its own. Until it does, a multi-tool Printer SHOULD report as a single tool ([Multi-tool Printers](04-status-reporting.md#temperatures)): the example shows the bit-field form only to explain the slot addressing a Slicer sees in it.

```json
{
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "30003",
    "gcode_state": "IDLE",
    "cfg": "",
    "fun": "",
    "aux": "",
    "stat": "",
    "device": {
      "extruder": {
        "state": 2,
        "info": [
          { "id": 0, "info": 8, "temp": 25, "filam_bak": [], "spre": 65535, "snow": 65535, "star": 65535, "stat": 0, "hnow": 0 },
          { "id": 1, "info": 8, "temp": 25, "filam_bak": [], "spre": 65279, "snow": 65279, "star": 65279, "stat": 0, "hnow": 0 }
        ]
      }
    },
    "ams": {
      "ams": [
        {
          "id": "0",
          "info": "0001",
          "tray": [
            { "id": "0", "tray_type": "PLA", "tray_info_idx": "OFDSrzZ8", "tray_color": "000000FF", "nozzle_temp_min": "190", "nozzle_temp_max": "230", "tag_uid": "0000000000000000", "setting_id": "" },
            { "id": "1", "tray_type": "PLA", "tray_info_idx": "OFDSrzZ8", "tray_color": "FFFFFFFF", "nozzle_temp_min": "190", "nozzle_temp_max": "230", "tag_uid": "0000000000000000", "setting_id": "" },
            { "id": "2", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000", "setting_id": "" },
            { "id": "3", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000", "setting_id": "" }
          ]
        },
        {
          "id": "1",
          "info": "0101",
          "tray": [
            { "id": "0", "tray_type": "PETG", "tray_info_idx": "OFYPdQJh", "tray_color": "2850E0FF", "nozzle_temp_min": "230", "nozzle_temp_max": "260", "tag_uid": "0000000000000000", "setting_id": "" },
            { "id": "1", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000", "setting_id": "" }
          ]
        }
      ],
      "ams_exist_bits": "3",
      "tray_exist_bits": "3f"
    },
    "vir_slot": [
      { "id": "255", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000", "setting_id": "" },
      { "id": "254", "tray_type": "ABS", "tray_info_idx": "OFY9muEs", "tray_color": "E0E0E0FF", "nozzle_temp_min": "240", "nozzle_temp_max": "270", "tag_uid": "0000000000000000", "setting_id": "" }
    ]
  }
}
```

## Filament identity

`tray_info_idx` is the join key between a physical spool and the Slicer's filament presets.

- The value is the `filament_id` of an OrcaSlicer filament preset — one id per filament product, shared by all its per-printer variants (for example `OFDSrzZ8` for Generic PLA, `OFYPdQJh` for Generic PETG, `OFY9muEs` for Generic ABS in the Orca filament library). [Generic filaments](#generic-filaments) lists the generic presets with their ids and `tray_type` strings; the ids of the brand presets are the `filament_id` values of the system presets in `resources/profiles/OrcaFilamentLibrary/filament/` of the OrcaSlicer source. User-created filaments carry their own ids.
- With the Orca printer agent the Slicer passes ids through unchanged in both directions. Catalogue ids of the form `GF…` are translated only by another printer agent; on an Orca-agent Printer they match no preset.
- When the Slicer edits a slot it writes the id of the preset the user chose. A Printer MUST store `tray_info_idx` verbatim and report it back unchanged.
- A Printer that learns the material by itself (local UI, RFID, an MMU driver) SHOULD report the Orca `filament_id` when it knows it, and otherwise an empty `tray_info_idx` with a correct `tray_type`, which lets the Slicer fall back to the generic preset of that type.
- When `tray_info_idx` matches a system preset, the Slicer takes the material type from that preset and ignores a conflicting `tray_type`.
- `setting_id` identifies one preset variant. The Slicer does not use it to match and does not send it to Orca-agent Printers.

How the Slicer turns slots into presets is described in [Sync from printer](#sync-from-printer).

### Generic filaments

The Orca filament library's generic presets, with the `filament_id` to report in `tray_info_idx` and the material type to report in `tray_type`. The type is the preset's `filament_type`; several presets share one type.

<details>
<summary>The 29 generic presets</summary>

| Preset | `tray_info_idx` | `tray_type` |
|---|---|---|
| Generic ABS | `OFY9muEs` | `ABS` |
| Generic ASA | `OFLPAxz3` | `ASA` |
| Generic BVOH | `OFo2UF2C` | `BVOH` |
| Generic CoPE | `OFjt9en1` | `CoPE` |
| Generic EVA | `OFCD8qiU` | `EVA` |
| Generic HIPS | `OFsFon5l` | `HIPS` |
| Generic PA | `OFg8ndtj` | `PA` |
| Generic PA-CF | `OFQLcbps` | `PA-CF` |
| Generic PC | `OFLakOUI` | `PC` |
| Generic PCTG | `OFu1evlr` | `PCTG` |
| Generic PE | `OFPklMI1` | `PE` |
| Generic PE-CF | `OFd0Fv0k` | `PE-CF` |
| Generic PETG | `OFYPdQJh` | `PETG` |
| Generic PETG HF | `OF7lOgYF` | `PETG` |
| Generic PETG-CF | `OFoYSJKi` | `PETG-CF` |
| Generic PHA | `OF74KeQR` | `PHA` |
| Generic PLA | `OFDSrzZ8` | `PLA` |
| Generic PLA High Speed | `OFmpMwxS` | `PLA` |
| Generic PLA Matte | `OFmY0l6t` | `PLA` |
| Generic PLA Silk | `OFesA6rF` | `PLA` |
| Generic PLA-CF | `OFWbdGsC` | `PLA-CF` |
| Generic PP | `OF1UNk9P` | `PP` |
| Generic PP-CF | `OFXkm8q1` | `PP-CF` |
| Generic PP-GF | `OFsijjtH` | `PP-GF` |
| Generic PPA-CF | `OF8tPByX` | `PPA-CF` |
| Generic PPA-GF | `OF8Tlg47` | `PPA-GF` |
| Generic PVA | `OFDvXujf` | `PVA` |
| Generic SBS | `OFhQfUQY` | `SBS` |
| Generic TPU | `OFgbpcy9` | `TPU` |

</details>

For a material that matches no preset id the Printer knows, it reports `tray_info_idx` `""` and a `tray_type` from the table when one fits, in exactly that spelling. The Slicer then picks the generic preset of that type ([Sync from printer](#sync-from-printer)): the first compatible system preset whose name starts with `Generic <tray_type>`, so `PLA` selects one of the PLA presets above. A `tray_type` that is not in the table, such as `ASA Sparkle`, still resolves when a table type appears in it as a whole word, the longest one winning (`PA-CF` before `PA`); one that contains no table type keeps the preset already in that position of the project. The table lists the generic presets of OrcaSlicer at the time of writing; a type added to the library later becomes valid in the same way.

## Capability advertisement

Three connector-scope booleans in the `info.get_capabilities` reply gate the filament features. The Slicer reads them from both `supported_features` and `capabilities.protocol.features` (the latter wins when both are present), and builds its command allow-list from the union of `supported_commands` and `capabilities.protocol.supported_commands`.

| Feature | Type | Meaning |
|---|---|---|
| `filament_slots` | boolean | The Printer stores slot records and accepts `print.ams_filament_setting`. |
| `fms` | boolean | The Printer bridges physical filament commands (load/unload, box control, RFID refresh, drying stop). |
| `filament_mapping` | boolean | The Printer accepts the `filament_mapping` field on `print.gcode_file`. |

The Slicer sends a slot edit only with `filament_slots`, the physical filament commands only with `fms` and the command listed in `supported_commands`, and a mapped print only with `filament_mapping`, as [How the Slicer uses the manifest](04-status-reporting.md#how-the-slicer-uses-the-manifest) states in full. The three are independent: a Printer with only external spools typically advertises `filament_slots: true`, `fms: false`, `filament_mapping: false`. The Slicer reads only JSON booleans here, and treats all three as `false` until the capabilities reply arrives.

A fourth key, `project_file_mapping`, covers Cloud print jobs. A Printer sets it to `true` when it honours `filament_mapping` on `print.project_file` as well ([`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer)); a Printer that advertises `filament_mapping` and accepts `print.project_file` does. Whoever starts a Cloud print job MUST NOT send a mapping for a Printer that does not advertise the key, because a Printer built before the key existed may ignore the field there and start the print unmapped, as earlier OrcaSonar builds do. The Slicer does not read this key.

```json
{
  "info": {
    "command": "get_capabilities",
    "sequence_id": "20004",
    "result": "success",
    "errno": 0,
    "protocol_version": "1.1.0",
    "schema_version": "1.1.0",
    "profile": "vendor_backend",
    "conformance_level": "Extended",
    "supported_commands": [
      "pushing.pushall",
      "print.gcode_file",
      "print.ams_filament_setting",
      "print.ams_change_filament"
    ],
    "required_status_fields": ["command", "msg", "gcode_state", "mc_percent", "print_error", "nozzle_temper", "bed_temper"],
    "supported_features": {
      "lan": true,
      "cloud": false,
      "diff_updates": true,
      "filament_slots": true,
      "fms": true,
      "filament_mapping": true
    },
    "capabilities": {
      "protocol": {
        "supported_commands": [
          "pushing.pushall",
          "print.gcode_file",
          "print.ams_filament_setting",
          "print.ams_change_filament"
        ],
        "features": {
          "filament_slots": true,
          "fms": true,
          "filament_mapping": true
        }
      }
    }
  }
}
```

The example lists only the commands this chapter is about; a real manifest lists every command the Printer accepts. The rest of the reply (protocol version, profile, flags, `topology`) is described in [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities). The Slicer requests the manifest once per connection, forgets it when the connection drops and acts on the last reply it received ([How the Slicer uses the manifest](04-status-reporting.md#how-the-slicer-uses-the-manifest)), so a Printer whose filament features change while connected cannot rely on the Slicer noticing before the next connection.

> **Reference implementation.** OrcaSonar advertises `filament_slots` whenever it has a filament layout, and `fms`, each `fms` command and `filament_mapping` only while its firmware provides the matching support.

## Slot editing

All commands in this chapter use the `print` namespace and the envelope, `sequence_id` echo and ack/error shapes of [Message envelope](03-message-envelope.md). Errors use `result: "fail"`, an unsigned numeric `errno` selected by condition from the [error catalogue](14-error-identifiers.md#catalogue), and a `reason` string. Retry depends on the condition, not the code level.

### `print.ams_filament_setting` — write a slot record

Records what is loaded in one slot. It changes stored metadata only; it never moves filament. Advertised by `filament_slots`, independent of `fms`.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_filament_setting"` |
| `sequence_id` | string | yes | Echoed in the reply. |
| `ams_id` | integer | yes | Box id, or `255 − tool` for an external slot. |
| `slot_id` | integer | yes | Slot within the box; `0` for an external slot (ignored there). |
| `tray_id` | integer | no | Field with no meaning in this protocol. The Slicer sends `254` for `ams_id` 255 and 254, and the `slot_id` for every other slot. The Printer MUST address the slot by `ams_id`/`slot_id` and MUST ignore `tray_id`. |
| `tray_info_idx` | string | yes | Filament id; `""` together with an empty `tray_type` clears the slot. |
| `tray_type` | string | yes | Material type. |
| `tray_color` | string | yes | `RRGGBBAA`, 8 hex digits. The Slicer sends uppercase with the colour picker's alpha (normally `FF`); on a clear it sends `"FFFFFF00"`. |
| `nozzle_temp_min` | integer | yes | °C (a JSON number here, unlike in status). `0` on a clear. |
| `nozzle_temp_max` | integer | yes | °C. `0` on a clear. |
| `setting_id` | string | no | Filament preset `setting_id`. The Slicer removes this field before sending to Printers that use the Orca printer agent; a Printer MAY accept it from other clients. |

Semantics:

- An empty `tray_type` and an empty `tray_info_idx` clear the slot, whatever the other fields carry: afterwards the slot reports as "configured, nothing loaded", with `tray_color` `"00000000"` and temperatures `"0"`. The colour and temperatures of a clearing request are not stored.
- Any other write replaces the slot's material, colour, id and temperatures with the request's values.
- The record MUST persist across Printer restarts and SHOULD be accepted while the motion firmware is busy or disconnected — it is metadata.
- A Printer MUST accept a `tray_type`, `tray_info_idx` or `setting_id` of up to 32 characters made of ASCII letters, digits, space, `-`, `_`, `.` and `+`, and MAY refuse a longer one. It MUST refuse a string holding a control character rather than store it.
- On success the Printer SHOULD reply with the complete slot as it is now stored, in the shape of an echo of the request: `ams_id` and `slot_id` of the stored address; `tray_id` as the Slicer sends it, `254` for `ams_id` 255 and 254 and the `slot_id` otherwise; and `tray_type`, `tray_info_idx`, `setting_id`, `tray_color`, `nozzle_temp_min` and `nozzle_temp_max` with the values the slot now holds, so a cleared slot replies with empty strings, `"00000000"` and `0`. The temperatures are JSON numbers, as in the request. The Printer then publishes the updated `ams` (box slot) or `vir_slot` (external slot) when the record changed.
- A reply MUST NOT carry `ams_id` unless it carries the complete slot, and a failure reply MUST NOT carry `ams_id`. The Slicer copies any `ams_filament_setting` reply that carries `ams_id` into its view of a box slot, whatever its `result`, and a reply naming a box slot that lacks `tray_id`, `tray_type`, `tray_info_idx`, `tray_color` or a temperature aborts its parse.
- The Slicer ignores a box slot in the next 3 status frames after the user confirms an edit of it in the slot dialog, and again after it applies a reply for that slot, including the reply to a clear. It shows the edit from the reply. With a plain ack it shows only the colour, which the dialog sets locally, and the new material, filament id and temperatures only after those frames have passed, which on a Printer that publishes only on change can take minutes. A change that another client makes to the same slot within those frames also shows only after them, so publishing at least every 10 s ([Cadence and liveness](04-status-reporting.md#cadence-and-liveness)) bounds that delay. The Slicer does not apply the reply to an external slot; it takes that slot from the next status frame, which it does not ignore.

| Condition | Result |
|---|---|
| `filament_slots` not available on this Printer | `errno` 2147500034, `reason` `"unsupported command"` |
| `ams_id` or `slot_id` missing or not an integer | Select `errno` by condition from the [error catalogue](14-error-identifiers.md#catalogue) |
| Address resolves to no configured slot | `errno` 2231386114 |
| `tray_color` not 8 hex digits; a temperature not an integer; a string field not a string | `errno` 2231386115 |
| A string field longer than the Printer accepts, or containing a control character (U+0000–U+001F, U+007F) | `errno` 2231386115 |
| The record could not be stored | `errno` 2231386118; the slot keeps its previous content |

> **Reference implementation.** OrcaSonar also accepts `ams_id`, `slot_id` and the temperatures as decimal strings, treats a missing `tray_type` or `tray_info_idx` as empty (so a request carrying only the address clears the slot), stores colours in uppercase, and fills a zero temperature bound from the other one. An integer is a number without a fraction or a decimal string, within the 32-bit range: `2.9` and `1e300` are refused. It also refuses a `tray_type`, `tray_info_idx` or `setting_id` over 64 bytes as JSON-encoded (an ASCII character is 1 byte, `"` and `\` 2, `<`, `>` and `&` 6), or holding a control character (U+0000–U+001F, U+007F). With the limits on its other record fields, the slots of a full 31-slot layout take at most about 43 KB of a status report. Its `reason` strings are `"ams_id and slot_id are required"`, `"address does not resolve to a configured slot"`, `"tray_color must be 8 hex chars"`, `"<field> must be string"`, `"<field> must be integer"`, `"<field> too long (max 64 bytes)"` and `"<field> must not contain control characters"`.

Request from the Slicer for box 0, slot 2:

```json
{
  "print": {
    "command": "ams_filament_setting",
    "sequence_id": "20044",
    "ams_id": 0,
    "slot_id": 2,
    "tray_id": 2,
    "tray_info_idx": "OFY9muEs",
    "tray_type": "ABS",
    "tray_color": "F72323FF",
    "nozzle_temp_min": 240,
    "nozzle_temp_max": 270
  }
}
```

Request for tool 1's external slot, and a clear of tool 0's external slot:

```json
{
  "print": {
    "command": "ams_filament_setting",
    "sequence_id": "20046",
    "ams_id": 254,
    "slot_id": 0,
    "tray_id": 254,
    "tray_info_idx": "OFYPdQJh",
    "tray_type": "PETG",
    "tray_color": "161616FF",
    "nozzle_temp_min": 230,
    "nozzle_temp_max": 260
  }
}
```

```json
{
  "print": {
    "command": "ams_filament_setting",
    "sequence_id": "20047",
    "ams_id": 255,
    "slot_id": 0,
    "tray_id": 254,
    "tray_info_idx": "",
    "tray_type": "",
    "tray_color": "FFFFFF00",
    "nozzle_temp_min": 0,
    "nozzle_temp_max": 0
  }
}
```

Reply to the request for box 0, slot 2, and an error:

```json
{
  "print": {
    "command": "ams_filament_setting",
    "sequence_id": "20044",
    "result": "success",
    "errno": 0,
    "ams_id": 0,
    "slot_id": 2,
    "tray_id": 2,
    "tray_info_idx": "OFY9muEs",
    "setting_id": "",
    "tray_type": "ABS",
    "tray_color": "F72323FF",
    "nozzle_temp_min": 240,
    "nozzle_temp_max": 270
  }
}
```

```json
{ "print": { "command": "ams_filament_setting", "sequence_id": "20048", "result": "fail", "errno": 2231386114, "reason": "address does not resolve to a configured slot" } }
```

```mermaid
sequenceDiagram
    participant User
    participant Slicer
    participant Printer
    User->>Slicer: edit slot (material, colour, temperatures)
    Note over Slicer: refused locally unless filament_slots is true
    Slicer->>Printer: print.ams_filament_setting {ams_id, slot_id, ...}
    alt address valid and stored
        Printer-->>Slicer: reply result=success with the stored slot
        Printer-->>Slicer: print.push_status msg=1 with complete ams / vir_slot
    else invalid address or bad field
        Printer-->>Slicer: reply result=fail with errno selected by condition, no slot fields
    else storage failure
        Printer-->>Slicer: reply result=fail with errno selected by condition, no slot fields
    end
```

## Per-print filament mapping

When a print starts, the Slicer can tell the Printer which slot to use for each filament of the job. The map rides on `print.gcode_file` as the optional array `filament_mapping` and is valid for that job only. Through the Cloud a print arrives as `print.project_file`, which carries the same array when the print job carried one ([`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer)); the rules below apply there too. Today's OrcaSlicer does not print through the Cloud ([Cloud flows and OrcaSlicer](10-cloud-client.md#cloud-flows-and-orcaslicer)).

### Request

| Field | Type | Required | Description |
|---|---|---|---|
| `filament_mapping` | array | no | Absent or `[]` means no mapping; the request is then exactly an unmapped start. |
| `filament_mapping[].filament_index` | integer ≥ 0 | yes | 0-based index of the filament in the job's filament list — the number the G-code uses in its tool change (`T<n>`). Unique within the array. |
| `filament_mapping[].ams_id` | integer 0–255 | yes | Target slot address (same rules as `print.ams_filament_setting`). |
| `filament_mapping[].slot_id` | integer 0–255 | yes | Target slot; ignored for an external slot. |

```json
{
  "print": {
    "command": "gcode_file",
    "sequence_id": "1763012345678901234",
    "param": "plate_1.gcode",
    "filament_mapping": [
      { "filament_index": 0, "ams_id": 0, "slot_id": 1 },
      { "filament_index": 2, "ams_id": 255, "slot_id": 0 }
    ]
  }
}
```

### Mapping rules

- The Slicer leaves out only filaments the job does not use. "Unmapped" is never encoded as an address; `(255, 255)` on the wire is tool 0's external slot.
- Entries may arrive in any order (the Slicer sends them in ascending `filament_index`). When the job changes to filament *n*, the Printer feeds from the slot mapped to *n*. A box feeds exactly one tool, so mapping *n* to a slot that feeds tool *k* means filament *n* prints with tool *k*; how the Printer's tool-change handling achieves that is its own.
- The map is job-scoped: the Printer MUST NOT write it into slot records and MUST NOT report it in status. It replaces any map of a previous job and ends when the job reaches a terminal state (finished, cancelled, failed). A later unmapped start MUST NOT inherit a previous map.
- The Printer MUST apply the map atomically with the start: either the whole map is in force and the print starts, or the request fails and no print starts. A request refused before the Printer begins to install the map leaves the map state as it was. After that point a failed request leaves no usable map behind: the Printer clears the map it installed, and when it cannot clear it, or cannot tell whether it is installed, it treats the map as possibly in force until it has cleared it ([Errors](#errors)). A Printer MUST NOT start a mapped print with the map partly applied or silently dropped.
- A Printer that does not advertise `filament_mapping` MUST refuse a request that carries a non-empty `filament_mapping` rather than ignore it.

What the Slicer sends:

- It sends one entry per filament the plate uses, keyed by the filament's position in the project's filament list; filaments the plate does not use are left out and nothing is renumbered. When no used filament has a slot, the field is omitted.
- It sends nothing when the Printer reports no box at all (no `ams.ams[]` units): on such a Printer every filament is on an external spool and the tool numbers already decide where filament comes from.
- Its mapping dialog offers the boxes of tools 0 and 1 and the external slots `255` and `254` only (see [External slots](#external-slots-vir_slot)).
- It refuses to start, with a message to the user, when the mapping engages any slot but `filament_mapping` was not advertised, or when some used filaments are mapped and others are not.
- It publishes the start and does not wait for the ack; a refused start is visible to the user only because the job never begins. A Printer SHOULD therefore keep its failure `reason` strings meaningful for logs and remote views.

### Errors

| Condition | Result |
|---|---|
| `filament_mapping` not an array, an entry not an object, a field missing, of the wrong type or out of range, or a duplicate `filament_index` | `errno` selected by condition from the [error catalogue](14-error-identifiers.md#catalogue), no start |
| An address does not resolve to a configured slot | `errno` 2231386114, no start |
| Mapping requested but not available on this Printer | `errno` 2231386116 (`"filament mapping is not configured"`), no start |
| A print is already running or paused | `errno` 2147500037, no start, map unchanged |
| The Printer cannot determine whether it is idle, or cannot verify that mapping is available | `errno` selected by condition from the [error catalogue](14-error-identifiers.md#catalogue), no start, map unchanged |
| The map could not be applied | `errno` selected by condition from the [error catalogue](14-error-identifiers.md#catalogue), no start |
| An unmapped start arrives while a map of an earlier job may still be in force, and the Printer cannot clear it or cannot verify that it is cleared | `errno` selected by condition from the [error catalogue](14-error-identifiers.md#catalogue), no start |
| The start was sent to the firmware but its outcome is unknown | `errno` 2214608901; the Printer resolves the outcome itself. Until it has, it refuses with an `errno` selected by condition from the [error catalogue](14-error-identifiers.md#catalogue) every further mapped start, and every unmapped start while a map may still be in force |

```json
{ "print": { "command": "gcode_file", "sequence_id": "1763012345678901234", "result": "success", "errno": 0 } }
```

```json
{ "print": { "command": "gcode_file", "sequence_id": "1763012345678901235", "result": "fail", "errno": 2231386114, "reason": "filament_mapping address does not resolve to a configured slot" } }
```

> **Reference implementation.** OrcaSonar refuses a mapped start with `errno` −19 once it has seen the print running; a start that arrives before that is refused by its firmware macro with `errno` −4 and the macro's error as `reason`. Its numeric mapping fields also accept decimal strings.

```mermaid
sequenceDiagram
    participant User
    participant Slicer
    participant Printer
    participant Firmware
    User->>Slicer: Print (filaments matched to slots)
    Note over Slicer: leave out unused filaments,<br/>refuse if filament_mapping not advertised<br/>or a used filament has no slot
    Slicer->>Printer: print.gcode_file {param, filament_mapping[]}
    Printer->>Printer: validate every entry and address, check idle
    alt valid
        Printer->>Firmware: install map atomically (replaces previous map)
        Printer->>Firmware: start file
        Printer-->>Slicer: ack result=success
        Printer-->>Slicer: push_status gcode_state RUNNING
        Firmware->>Firmware: tool change to filament n feeds from its mapped slot
        Printer-->>Slicer: push_status FINISH / FAILED
        Printer->>Firmware: clear map
    else invalid / unavailable / busy
        Printer-->>Slicer: ack result=fail with errno selected by condition, nothing started
    end
```

## Loading, unloading and box control

`print.ams_change_filament` and the box control commands act on the filament hardware. The Slicer sends them only to a Printer that advertises `fms` and lists the command ([Capability advertisement](#capability-advertisement)).

### `print.ams_change_filament` — load or unload

Asks the Printer to physically load a slot into its tool, or to unload the tool. Gated by `fms` and the command listing. The Slicer sends:

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_change_filament"` |
| `sequence_id` | string | yes | |
| `target` | integer | yes | Load from a box: flat index `4 × ams_id + slot_id` (for an `ams_id` of 16 or more the Slicer sends the `ams_id` itself). Load from an external spool: `255`. Unload: `255`. |
| `ams_id` | integer | yes | Box id of the slot; `255` for an external spool. The Slicer sends `255` for tool 1's external spool too ([L-SLICER-15](appendix-c-known-limitations.md#l-slicer-15)). On an unload, the box or external slot selected on the device page. |
| `slot_id` | integer | yes | Slot within the box; `0` for an external spool; `255` marks an unload. |
| `curr_temp` | integer | yes | Nozzle temperature for the filament being removed (°C): the midpoint of the loaded slot's `nozzle_temp_min`/`nozzle_temp_max`, `-1` when unknown, `210` on an unload. |
| `tar_temp` | integer | yes | Nozzle temperature for the filament being loaded (°C): the midpoint of the target slot's range, `-1` when unknown, `210` on an unload. |
| `extruder_id` | integer | no | Tool to load into; sent only with a filament-track switch. |

So "unload" is `slot_id` 255 and "load the external spool" is `ams_id` 255 + `slot_id` 0; both carry `target` 255. When the user selects a box slot on the device page, the Slicer can also send this command with `target` (the flat index of that slot) as its only field.

On a Printer with more than one tool, `ams_id` 255 does not say whose external spool is meant, and `extruder_id` comes only with a filament-track switch. Version 1.1 does not define how to tell. Such a Printer SHOULD refuse an external-spool load that names no `extruder_id` with `errno` 2147500035 rather than guess, because loading the wrong spool is worse than refusing.

> **Reference implementation.** OrcaSonar leaves that refusal to the printer's `ORCA_AMS_CHANGE_FILAMENT` macro, whose refusal is answered `-4` ([L-SONAR-32](appendix-c-known-limitations.md#l-sonar-32)).

The Printer acknowledges acceptance of the request, then reports progress through status (`tray_tar`/`tray_now` on single-tool printers, `device.extruder` on multi-tool printers). Status uses its own encoding (see [Active slot](#active-slot)): loading the external spool is `tray_tar` `"254"`, not the command's `target` 255. Legacy Slicer versions interpret negative `errno` values as temperature notifications; OPCP uses the [error catalogue](14-error-identifiers.md#catalogue) instead.

```json
{
  "print": {
    "command": "ams_change_filament",
    "sequence_id": "20050",
    "target": 2,
    "ams_id": 0,
    "slot_id": 2,
    "curr_temp": 210,
    "tar_temp": 255
  }
}
```

```json
{
  "print": {
    "command": "ams_change_filament",
    "sequence_id": "20051",
    "target": 255,
    "ams_id": 0,
    "slot_id": 255,
    "curr_temp": 210,
    "tar_temp": 210
  }
}
```

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    participant Firmware
    Slicer->>Printer: print.ams_change_filament {target, ams_id, slot_id, curr_temp, tar_temp}
    Printer-->>Slicer: ack result=success (or fail with errno selected by condition)
    Printer->>Firmware: heat, unload current filament, load target slot
    Printer-->>Slicer: push_status with tray_tar = slot being loaded
    Firmware-->>Printer: load complete
    Printer-->>Slicer: push_status with tray_now = tray_tar
```

### Box control and maintenance commands

All are gated by `fms` and the command listing, and are acknowledged with the plain ack. A Printer that receives one of these commands without supporting it MUST answer `errno` 2147500034 and MUST NOT acknowledge success. It MUST NOT list a command in `supported_commands` that it would refuse as unsupported.

| Command | Fields the Slicer sends | Meaning |
|---|---|---|
| `print.ams_control` | `param`: `"resume"`, `"reset"`, `"pause"`, `"done"` or `"abort"` (string) | Continue, retry or abort a stalled filament change. |
| `print.ams_user_setting` | `ams_id`: `-1` (integer, meaning all boxes); `startup_read_option`, `tray_read_option`, `calibrate_remain_flag` (booleans) | Box behaviour settings: read RFID at power-on, read RFID on insertion, estimate remaining filament. The Printer reports the current values back as `ams.power_on_flag`, `ams.insert_flag` and `ams.calibrate_remain_flag`. |
| `print.ams_get_rfid` | `tray_id` (integer): the flat index `4 × ams_id + slot_id`. To a Printer that uses the bit-field status form the Slicer sends the slot index within the box instead and no `ams_id`, which is ambiguous with several boxes; such a Printer SHOULD refuse an ambiguous request with `errno` 2147500036 | Re-read the RFID tag of a slot. |
| `print.auto_stop_ams_dry` | none | Stop box drying. |

```json
{ "print": { "command": "ams_control", "sequence_id": "20052", "param": "resume" } }
```

```json
{ "print": { "command": "ams_user_setting", "sequence_id": "20053", "ams_id": -1, "startup_read_option": false, "tray_read_option": true, "calibrate_remain_flag": false } }
```

```json
{ "print": { "command": "ams_get_rfid", "sequence_id": "20054", "tray_id": 1 } }
```

```json
{ "print": { "command": "auto_stop_ams_dry", "sequence_id": "20055" } }
```

> **Reference implementation.** OrcaSonar accepts the `print.ams_control` value under `action` as well as `param`. It refuses the Slicer's `print.ams_user_setting` ([L-SONAR-08](appendix-c-known-limitations.md#l-sonar-08)).

### Calibration commands that address slots

Pressure-advance and flow calibration commands (`print.extrusion_cali`, `print.extrusion_cali_set`, `print.extrusion_cali_sel`, `print.extrusion_cali_get`, `print.extrusion_cali_get_result`, `print.flowrate_cali`, `print.flowrate_get_result`) address a slot by `tray_id` and/or `ams_id`/`slot_id` and carry `filament_id`. When the Slicer sends them, and their request shapes, are in [Calibration](05-commands.md#calibration); The Orca agent never sends `print.extrusion_cali_sel`. A Printer that does not implement them MUST NOT advertise them.

## Vendor-neutral views (optional)

Two further representations exist for consumers other than the Slicer's device page. The Slicer does not read them for filament purposes; a Printer MAY omit both and remain fully compatible with the Slicer.

### `filament_state` — spool inventory

`filament_state` is a sibling key of `ams` inside `print.push_status` and inside the status snapshot the Printer posts to the Cloud ([Status checkpoints](09-cloud-printer.md#status-checkpoints)). It is present only while the Printer has a filament layout; an absent key means "feature unavailable". All integers are JSON numbers.

| Field | Type | Required | Description |
|---|---|---|---|
| `filament_schema` | string | yes | `"orca.filament.v1"`. |
| `revision_hash` | string | yes | `"sha256:"` + 16 lowercase hex digits: a content hash of the block without this field. Changes whenever the layout or any record changes, and only then. |
| `layout.tools` | integer | yes | Number of tools; each owns one external slot. |
| `layout.boxes[]` | array | yes | `{ "id": ams_id, "tool": tool, "slots": count }` per box. |
| `slots[]` | array | yes | Every configured slot in lane order: box slots by ascending `ams_id`, then one external slot per tool. |
| `slots[].ams_id`, `slots[].slot_id` | integer | yes | The slot address. |
| `slots[].tool` | integer | yes | Tool the slot feeds. |
| `slots[].lane` | integer | yes | Dense index across the whole layout. |
| `slots[].external` | boolean | yes | `true` for an external slot. |
| `slots[].material`, `color` (`RRGGBBAA`), `vendor_name`, `name`, `filament_id`, `setting_id` | string | no | Omitted when empty. A cleared slot carries only the five address keys. |
| `slots[].nozzle_temp_min`, `nozzle_temp_max`, `bed_temp` | integer | no | Omitted when 0. |
| `slots[].spool_id` | any | no | Opaque spool reference. |
| `slots[].remaining_weight_g` | integer | no | Grams left, ≥ 0, multiple of 5. |
| `slots[].initial_weight_g` | number | no | Net weight of a full spool, > 0. |
| `slots[].remaining_pct` | number | no | Percent left, 0–100. |
| `slots[].remaining_source` | string | no | `afc`, `spoolman`, `manual`, `estimate` or `rfid`. |
| `slots[].remaining_at` | integer | no | Unix seconds when the remaining value was produced. |

Example for the layout of the 4-slot box above (slot 3 has no record):

```json
{
  "filament_state": {
    "filament_schema": "orca.filament.v1",
    "revision_hash": "sha256:9ba734e5ddf6543b",
    "layout": { "tools": 1, "boxes": [ { "id": 0, "tool": 0, "slots": 4 } ] },
    "slots": [
      { "ams_id": 0, "slot_id": 0, "tool": 0, "lane": 0, "external": false, "material": "PLA", "color": "F72323FF", "filament_id": "OFDSrzZ8", "nozzle_temp_min": 190, "nozzle_temp_max": 230 },
      { "ams_id": 0, "slot_id": 1, "tool": 0, "lane": 1, "external": false, "material": "PLA", "color": "FFFFFFFF", "filament_id": "OFDSrzZ8", "nozzle_temp_min": 190, "nozzle_temp_max": 230 },
      { "ams_id": 0, "slot_id": 2, "tool": 0, "lane": 2, "external": false },
      { "ams_id": 0, "slot_id": 3, "tool": 0, "lane": 3, "external": false },
      { "ams_id": 255, "slot_id": 0, "tool": 0, "lane": 4, "external": true }
    ]
  }
}
```

> **Reference implementation.** OrcaSonar computes `revision_hash` as SHA-256 over the block's compact JSON with keys sorted and `revision_hash` left out, and keeps the first 16 hex digits; the hash in the example above is computed that way. Consumers treat the value as an opaque change marker.

### Topology: structure versus state

The Printer's physical material path is described twice, split by how often it changes:

- **Structure** — `capabilities.topology` in the `info.get_capabilities` reply (`topology_schema` `"orca.topology.v1"`): `tools[]` (`id` `"T0"`, `"T1"`, … with `nozzle.diameter_mm`), `motion.kind` (`single`, `idex`, `toolchanger`, `multi_tool`), `material_units[]` (feeders with `lane_count` and, when known, `feeds`), `spools[]`, and a `structure_hash`. Absent means unknown; an empty `material_units` array means "authoritatively no feeder".
- **State** — `topology_state` in `print.push_status`: per-tool temperatures, `active_tool`, spool presence and routing, tagged with the same `structure_hash`. No client reads it in 1.1, and a Printer MAY omit it; a Printer that sends it follows the state definition of the topology schema ([Conformance artifacts](13-conformance.md#conformance-artifacts)).

The Slicer reads only `capabilities.topology.tools[].nozzle.diameter_mm` (the first positive value) to learn the nozzle diameter. Slot records, box layout and the Slicer's device page come from `ams`/`vir_slot`, never from topology.

> **Reference implementation.** OrcaSonar derives `capabilities.topology` from its firmware alone, so a box that exists only in its filament layout appears in `ams` and `filament_state` while `material_units` is `[]`.

## How OrcaSlicer behaves (informative)

This section describes how OrcaSlicer's user interface uses the filament state. Nothing here changes what a Printer must do; it helps when testing against OrcaSlicer.

### Device page

- The Slicer does not hide any device-page control when a filament feature is off: it refuses the command when the user acts and shows a "not supported" dialog, or, for a mapped print, a message in the print dialog.
- The Slicer names box slots `A1`, `A2`, … `B1` … from the `ams_id` (letters for ids below 26).

### Sync from printer

"Sync filaments" copies the Printer's slots into the project's filament list. It needs nothing from the Printer beyond the status already described.

```mermaid
sequenceDiagram
    participant User
    participant Slicer
    participant Printer
    Printer-->>Slicer: push_status (ams + vir_slot)
    Note over Slicer: one entry per slot (single tool: box slots in<br/>address order, then the external slot),<br/>filament_id = tray_info_idx, type = tray_type, colour = tray_color
    User->>Slicer: Sync filaments
    Slicer->>Slicer: match each slot to a compatible preset
    Slicer->>Slicer: project filament list := matched presets + slot colours
```

For each slot the Slicer chooses, in order:

1. a compatible root preset whose `filament_id` equals `tray_info_idx`;
2. a compatible system preset whose name starts with `Generic <tray_type>`;
3. the compatible `Generic …` preset whose type appears as a whole word in `tray_type`, longest match first (`PA-CF` before `PA`);
4. the preset already in that position of the project;
5. any compatible `Generic …` preset, then any compatible system preset.

Any fallback from step 1 shows a notice to the user, except that a slot with an empty `tray_info_idx` resolved by its `tray_type` (steps 2–3) is synced silently. A slot with an empty `tray_info_idx` and an empty `tray_type` contributes no material. The project colour is always the slot's `tray_color`.

### Matching job filaments to slots

When starting a print, automatic matching of job filaments to slots requires an exact `tray_type` match and picks the nearest colour; a slot whose colour alpha differs from the job colour ranks last but can still be picked. Box slots are candidates when they report `tray_type` and `tray_color`, and a match on a slot whose `tray_exist_bits` bit is clear is rejected. The external slots `"255"` and `"254"` are candidates for tools 0 and 1.

## Implementation checklist

- [ ] Address external slots as `ams_id = 255 − tool`, `slot_id = 0`; report one `vir_slot` entry per tool with `id` `"255"`, `"254"`, ….
- [ ] A Printer without a box: report `ams` with an empty `ams[]` and the external slots, and support slot edits on them.
- [ ] Send `ams` (with `ams[]`, `ams_exist_bits`, `tray_exist_bits`) and `vir_slot` in every full snapshot, and the complete `ams.ams` and `vir_slot` arrays in any diff that changes them.
- [ ] Use the exact JSON types: string ids, hex-string bitmasks and `info`, string temperatures in status, `RRGGBBAA` colours, 16-digit `tag_uid`.
- [ ] Report an empty configured slot with empty `tray_type`/`tray_info_idx`, `"00000000"` colour and a zero `tag_uid`; keep its `tray_exist_bits` bit set.
- [ ] Assign every box a stable `ams_id` (0..6 recommended); reserve following ids for boxes with more than 4 slots; keep every `4 × ams_id + slot_id` ≤ 30.
- [ ] Set `info` to type 1 with the fed tool in bits 8–11; never use extruder nibble `0xE`.
- [ ] Store and echo back `tray_info_idx` verbatim; report Orca `filament_id`s (or an empty id plus `tray_type`) for materials learned on the Printer.
- [ ] Advertise `filament_slots`, `fms` and `filament_mapping` truthfully in `info.get_capabilities`, and list only commands you accept.
- [ ] Implement `print.ams_filament_setting`: address by `ams_id`/`slot_id`, ignore `tray_id`, clear on empty type + id (and report the cleared slot with colour `"00000000"`, not the request's colour), persist, reply (SHOULD) with the complete slot as stored (`tray_id` `254` for `ams_id` 255 and 254, the `slot_id` otherwise), then publish status; `errno` selected by condition from the [error catalogue](14-error-identifiers.md#catalogue) for bad input or storage failure, with no slot fields in a failure reply.
- [ ] If you advertise `filament_mapping`: validate every entry, refuse while printing, apply the whole map atomically with the start, keep it job-scoped, clear it at the end of the job, and never start with the map dropped — on `print.project_file` from the Cloud as well as on `print.gcode_file`.
- [ ] If you implement loading: accept `print.ams_change_filament` as the Slicer sends it (`slot_id` 255 = unload; `ams_id` 255 + `slot_id` 0 = external spool) and keep `tray_now`/`tray_tar` current (a multi-tool Printer reports as a single tool, [Multi-tool Printers](04-status-reporting.md#temperatures)).
- [ ] Refuse an address that names no configured slot, a filament command you do not support, and a non-empty `filament_mapping` you do not advertise, selecting `errno` by condition from the [error catalogue](14-error-identifiers.md#catalogue).
