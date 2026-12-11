# Filament system

Part of the [Orca Printing Communication Protocol](README.md) specification.

The filament system tells the Slicer what material sits in every place the Printer can feed from: one external spool per tool, and the slots of any multi-material boxes (AMS, MMU, AFC and similar feeders). It also lets the Slicer edit those records, load and unload filament, and bind the filaments of a sliced job to physical slots when a print starts. A Printer needs this part of the protocol as soon as a Slicer should show its spools, copy them into a project, or map a multi-material print onto its slots. This is level 5 of [What a printer has to implement](README.md#what-a-printer-has-to-implement): a Printer that implements it, including one with no multi-material hardware at all, reports one external slot per tool. A Printer below level 5 reports no filament at all: a Slicer then shows only an empty placeholder spool holder for each tool, with no record to copy or map.

Filament state travels in the slot group of `print.push_status`: the `ams`, `vir_slot` and `structure_hash` keys, and `filament_state` from a Printer that reports spool inventory. What each unit is, and which tools it can feed, is in the manifest's topology. This chapter defines those objects, the slot addressing rules, the capability gating of the filament commands, the per-print `filament_mapping` field and the topology.

## What a Printer must do

1. MUST, once you implement this level, report the slot group in every full snapshot, with an `ams` object and one `vir_slot` entry per tool, also without a multi-material unit; a Printer with more than 15 tools reports tool 0's `vir_slot` entry alone ([A Printer without a multi-material unit](#a-printer-without-a-multi-material-unit), [Delivery rules](#delivery-rules), [Slot identity](#slot-identity)).
2. MUST address every slot as `(ams_id, slot_id)`: tool *n*'s external slot is `(255 − n, 0)`, and every unit has an `ams_id` from 0 to 239, kept for its serial, and 1 to 64 lanes, with at most 64 box slots in all ([Slot identity](#slot-identity), [Units](#units)).
3. MUST send every filament field with exactly the JSON type its table gives, including the ids and temperatures that are strings ([Delivery rules](#delivery-rules)).
4. MUST send the slot group whole in every report that carries any of its keys ([The slot group](#the-slot-group)).
5. SHOULD report empty, unknown and unconfigured slots in the defined forms, and keep a configured slot listed while it is empty or its contents are unknown ([Empty, unknown and unconfigured slots](#empty-unknown-and-unconfigured-slots)).
6. MUST store `tray_info_idx` verbatim and report it back unchanged ([Filament identity](#filament-identity)).
7. SHOULD report the Orca `filament_id`, or an empty id with the correct `tray_type`, for material you learn by yourself ([Filament identity](#filament-identity)).
8. MUST advertise `filament_slots`, `fms` and `filament_mapping` truthfully, and MUST NOT list in `supported_commands` a command you do not accept ([Capability advertisement](#capability-advertisement)).
9. SHOULD advertise `filament_slots` also without a box, so that the spool holder can be recorded ([A Printer without a multi-material unit](#a-printer-without-a-multi-material-unit)).
10. MUST, when you advertise `filament_slots`, accept slot edits through `print.ams_filament_setting`: address by `ams_id`/`slot_id`, ignore `tray_id`, persist the record, reply (SHOULD) with the complete slot as stored, then publish the new status ([Slot editing](#slot-editing)).
11. MUST, if you advertise `filament_mapping`, apply the map atomically with the start and for that job only, on `print.gcode_file`, and refuse an entry whose slot cannot reach the tool it names, or that names no tool for a slot that reaches several ([Per-print filament mapping](#per-print-filament-mapping)).
12. MUST, if you load filament, accept `print.ams_change_filament` with the tool in `extruder_id`, refuse a slot that cannot reach that tool, never rely on its `curr_temp` and `tar_temp` for safety, and keep each tool's slot fields in `device.extruder` current ([Loading, unloading and box control](#loading-unloading-and-box-control), [Active slot](#active-slot)).
13. MUST refuse with `result` −19 an address that names no configured slot, a filament command you do not support, and a non-empty `filament_mapping` you do not advertise ([Slot identity](#slot-identity), [Box control](#box-control-and-maintenance-commands), [Mapping rules](#mapping-rules)).
14. MUST, when you report spool inventory, send it as `filament_state` in every report of the slot group, also when no slot has any ([Spool inventory](#spool-inventory-filament_state)).
15. MUST describe every unit in the manifest's `capabilities.topology.material_units[]`, a unit that dries with its drying temperature range, and send the topology's `structure_hash` in status, changed whenever the topology changes ([Units](#units), [`structure_hash`](#structure_hash)).
16. MUST, if you report `ams_status`, keep its `main` at 1, and the loading bits of `device.extruder.state` set, from accepting a load or an unload until the change ends ([Filament change progress](04-status-reporting.md#filament-change-progress)).
17. MUST, when you list `print.ams_filament_drying`, accept it for every unit whose manifest entry has `dryer` `true`, refuse with `result` −19 a `temp` outside that entry's `dry_temp_min` to `dry_temp_max`, and report each such unit's drying in its `ams.ams[]` entry ([`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit)).

## Slot identity

Every slot has a two-part address `(ams_id, slot_id)`. The same address is used in every command, reply and status field that names a slot: status reports, `print.ams_filament_setting`, loads and unloads, RFID reads, calibration and per-print mapping entries.

| Term | Definition |
|---|---|
| Tool | An independent hotend. Tools are numbered 0 to *n* − 1 in the same order as the G-code tool numbers. A Printer reports at most 15 tools ([Tool status](04-status-reporting.md#tool-status)). |
| External slot | The spool holder of a tool (no box). Tool *n*'s external slot is `ams_id = 255 − n`, `slot_id = 0`; a receiver ignores `slot_id` for `ams_id` 241..255, except that in `snow`, `star` and `spre` slot `0xFF` marks the none value ([Active slot](#active-slot)). Tool 0 → 255, tool 1 → 254, tool 2 → 253, … down to 241 for tool 14. `ams_id` 240, a sixteenth tool's, stays unused. |
| Virtual tray id | The external slot's id in status: the string `"255"`, `"254"`, … (the same number as its `ams_id`). |
| Box | A multi-material unit: a multi-slot material source (AMS, MMU, AFC unit). A box has a numeric `ams_id` from 0 to 239 that is unique on the Printer and kept for the unit; ids may be sparse. It reaches the tools its manifest entry names ([Units](#units)). |
| Box slot | `(ams_id, slot_id)` with `slot_id` = 0 .. `lane_count` − 1 inside the box, at most 63. |

`device.extruder`'s `snow`, `star` and `spre` pack the same pair as `(ams_id << 8) | slot_id` ([Active slot](#active-slot)). No field numbers a slot with a single flat index, and no bit mask lists units or slots: a unit or tray listed in status is present. A Printer sends no `ams_exist_bits`, `tray_exist_bits`, `tray_read_done_bits`, `tray_reading_bits`, `tray_is_bbl_bits`, `ams.ams[].info`, `ams.tray_now` or `ams.tray_tar`, and it ignores `target` and `tray_id` wherever a client sends them, addressing the slot by `ams_id` and `slot_id`.

A unit has 1 to 64 lanes, so `slot_id` never reaches the 255 that marks an unload or the `0xFF` that means "nothing" in `snow`. A Printer reports at most 64 box slots in all. The cap is sized by an estimate, not a bound: serialized without whitespace, the full report of a 15-tool Printer with 64 box slots, its spool inventory included, comes to about 27 KiB when every tray carries only its required fields, and to about 55 KiB when every tray also carries an RFID spool's metadata. What binds a Printer is that every report fits 64 KiB ([`print.push_status`](04-status-reporting.md#printpush_status)), whatever its trays carry.

An address that names no configured slot (an unknown `ams_id`, a `slot_id` beyond the box's slot count, or a tool the Printer does not have) is invalid everywhere and is refused with `result` −19.

A Printer with more than 15 tools reports as a single-tool Printer ([Tool status](04-status-reporting.md#tool-status)): one `vir_slot` entry, `"255"`, and in `ams.ams[]` only the units with at least one lane that reaches tool 0, each with all its trays. Its manifest still lists every tool and every unit, because the manifest describes the hardware, and a client offers only the slots that reach tool 0. A unit it reports that sits behind a switch carries `tool_now` only while the switch routes it to tool 0, and leaves `tool_now` out while it feeds another tool. A client still offers the unit's lanes that reach tool 0, whatever its route: a load into tool 0 routes the switch there ([Loading, unloading and box control](#loading-unloading-and-box-control)). The Printer refuses with `result` −19 any `extruder_id` other than 0, in a load, an unload or a mapping entry, and a mapping entry whose slot cannot reach tool 0, whether or not it names a tool.

## Status model

Filament state is not a message of its own. It travels inside `print.push_status` on the report topic as the slot group, top-level keys of the `print` object: `ams` (boxes and their slots), `vir_slot` (external slots), `structure_hash` (the topology the report goes with) and, from a Printer that reports spool inventory, `filament_state` ([Spool inventory](#spool-inventory-filament_state)). Which slot each tool holds is in `device.extruder` ([Active slot](#active-slot)). This section starts with a Printer that has no box, then adds boxes and a second tool.

### A Printer without a multi-material unit

The simplest Printer has one tool and a spool holder. It still takes part:

- It reports `ams` with `"ams": []`, one `vir_slot` entry per tool and `structure_hash`, and its manifest's `material_units` is `[]` ([Example: single tool, no box](#example-single-tool-no-box)). Sending the empty `ams` object lets the Slicer clear any boxes it remembered.
- It SHOULD advertise `filament_slots` and accept `print.ams_filament_setting` for `ams_id` 255 (and 254 … for further tools), so users can record what is on the spool holder and sync it ([Slot editing](#slot-editing)).
- It advertises `fms: false` and `filament_mapping: false` unless it implements them; the Slicer never sends `filament_mapping` to a Printer that reports no box.

### Delivery rules

- A Printer that reports any filament slot, its spool holder included, implements level 5, and every full snapshot it sends (`msg` 0, for example the reply to `pushing.pushall`) MUST carry the slot group ([The slot group](#the-slot-group)). A Printer below level 5 sends no `ams`, `vir_slot` or `filament_state`.
- A differential frame (`msg` 1) carries the slot group only when something inside it changed, and then MUST carry the whole group: every unit with every tray, every external slot, `structure_hash`, and `filament_state` from a Printer that reports inventory. A receiver replaces `ams` and `vir_slot` whole ([The slot group](#the-slot-group)), so a unit, a tray or a spool holder missing from a report of the group is gone, also when a Printer moves to the one-tool report of more than 15 tools ([Slot identity](#slot-identity)).
- After a slot record changes (by any means) the Printer SHOULD publish the new slot group promptly; the Slicer relies on the status frame, not on the command ack, to update the slot.
- The types in the tables below are REQUIRED, including the numbers sent as strings. The Slicer does not convert a field of the wrong JSON type (a number where a string is expected, or the reverse). Such a field in `ams` can stop it reading the slot group there, so the units, trays and external slots after it are not updated from that report; such a field in a `vir_slot` entry makes it drop that entry.

### The slot group

`ams`, `vir_slot` and `structure_hash`, with `filament_state` from a Printer that reports spool inventory, form one group at the top level of the `print` object.

- A report that carries any key of the group carries the whole group: every full snapshot of a level-5 Printer, and every diff in which anything in the group changed.
- A Printer that reports inventory sends `filament_state` in every report of the group, with an empty `slots[]` when no slot has any. A Printer that reports none never sends it.
- The group is an exception to the key-by-key merge of [Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs): a receiver replaces each key of the group whole, and never merges inside `ams` or `filament_state`. A key the new report leaves out, such as `ams.cfs` after a feeder is removed, is gone. The receiver's copy of the group therefore always comes from one report: a missed diff leaves it stale until the next report that carries the group, never mixed. A diff for one slot's change is the size of the whole group.
- `structure_hash` equals the `structure_hash` of the manifest's `capabilities.topology` ([`structure_hash`](#structure_hash)).
- A Printer below level 5 sends none of `ams`, `vir_slot` and `filament_state`. When its manifest carries a topology, it sends `structure_hash` alone, in every full snapshot and in a diff when it changes.

### Status flow

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: pushing.pushall
    Slicer->>Printer: info.get_capabilities
    Printer-->>Slicer: print.push_status msg=0 (the whole slot group)
    Printer-->>Slicer: reply with features and topology (material_units, structure_hash)
    Note over Printer: a slot record changes
    Printer-->>Slicer: print.push_status msg=1 (the whole slot group)
    Note over Slicer: each key of the group replaced whole:<br/>units, trays and spool holders it leaves out are gone
    Note over Printer: a unit is plugged in
    Printer-->>Slicer: print.push_status msg=1 (slot group, new structure_hash)
    Note over Slicer: slot controls held until the matching manifest
    Slicer->>Printer: info.get_capabilities
    Printer-->>Slicer: reply with the topology for the new structure_hash
```

### External slots (`vir_slot`)

`vir_slot` is an array with one tray object per tool, `id` = `255 − tool`, whether or not the tool also has boxes. Order does not matter; the Slicer places each entry by its id. Each entry carries the [tray fields](#trays-amsamstray-and-vir_slot).

- A Printer that reports `vir_slot` MUST report one entry per tool. A Printer with more than 15 tools reports tool 0's alone, `"255"` ([Slot identity](#slot-identity)).
- A client does not read `vt_tray`, Bambu's single-object form of tool 0's external slot. A Printer reports every external slot in `vir_slot`.

### Trays (`ams.ams[].tray[]` and `vir_slot[]`)

Box trays and external slots carry the same fields. The only difference is `id`.

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string (decimal) | yes | Box tray: the `slot_id`, `"0"`.. External slot: the virtual tray id `"255"`, `"254"`, …. |
| `tray_type` | string | yes | Material type as the Orca filament library names it: the preset's `filament_type`, such as `"PLA"`, `"PETG"` or `"ABS"` ([Generic filaments](#generic-filaments)). `""` when nothing is loaded. |
| `tray_info_idx` | string | yes | Filament id of the loaded material (see [Filament identity](#filament-identity)). `""` when nothing is loaded or the id is unknown. |
| `tray_color` | string | yes | `RRGGBBAA`, 8 hex digits, uppercase recommended. Use alpha `FF` for opaque filament. `"00000000"` when no colour is recorded. Never send `""`: the Slicer ignores an empty string, and a box tray keeps its previous colour. |
| `nozzle_temp_min` | string (decimal °C) | yes | `"0"` when unset. Never a JSON number ([Delivery rules](#delivery-rules)). |
| `nozzle_temp_max` | string (decimal °C) | yes | `"0"` when unset. |
| `tag_uid` | string (16 hex digits) | yes | RFID tag UID; `"0000000000000000"` when the spool has no tag. Any non-zero digit marks a vendor RFID spool, whose record a Slicer treats as read-only. |
| `setting_id` | string | no | Filament preset `setting_id` when known. Informational: the Slicer stores it but does not match on it. |
| `rfid_state` | string | no | `"reading"` while the Printer reads the slot's spool tag, `"done"` once a read has ended. Absent before any read. |
| `remain` | integer | no | Percent of filament remaining, `-1` for unknown. |
| `cols` | array of strings | no | Multi-colour filament: one `RRGGBBAA` per colour. |
| `ctype` | integer | no | Colour type of a multi-colour spool. |
| `tray_sub_brands`, `tray_weight`, `tray_diameter`, `tray_temp`, `tray_time`, `bed_temp`, `bed_temp_type`, `tray_uuid`, `xcam_info` | string | no | Spool metadata, shown for RFID spools. |
| `k`, `n` | number | no | Pressure-advance values of the slot. |
| `cali_idx` | integer | no | Selected calibration record, `-1` for none. |
| `tray_slot_placeholder` | any | no | Its presence marks a synthetic placeholder slot. A Printer MUST NOT send it for a real slot. |

### Example: single tool, no box

A Printer with one hotend and a spool of PETG on its holder. Its manifest's `material_units` is `[]`. Other `push_status` fields are trimmed.

```json
{
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "30001",
    "gcode_state": "IDLE",
    "structure_hash": "sha256:9fa93c6f58764cfe",
    "ams": {
      "ams": []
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

| Slot state | How the Printer reports it | Meaning to a Slicer |
|---|---|---|
| Configured, filament recorded | tray with non-empty `tray_type`, `tray_info_idx` and `tray_color` | known material; usable for sync and mapping |
| Configured, nothing loaded | tray with `tray_type` `""`, `tray_info_idx` `""`, `tray_color` `"00000000"`, `tag_uid` all zeros | empty |
| State not known | tray object with only `id` | unknown |
| Not configured | no tray entry | not selectable or mappable |

A tray that lacks either `tray_type` or `tray_info_idx` is treated as "no material information". Send both, empty when nothing is loaded. A slot counts as empty only when `tray_color` and `tag_uid` are all zeros as well; any other colour (for example the `"FFFFFF00"` of a clearing request) makes its contents unknown.

### The `ams` object

| Field | Type | Required | Description |
|---|---|---|---|
| `ams` | array of unit objects | yes | One entry per box present now, in any order. `[]` when the Printer has no box. The presence of `ams.ams` is what makes the Slicer parse the rest of this object. |
| `insert_flag`, `power_on_flag`, `calibrate_remain_flag` | boolean | no | Box behaviour settings (see `print.ams_user_setting`). |
| `version`, `cali_stat` | integer | no | Box firmware state. |
| `cfs` | array | no | The steps of a filament change that the Printer runs, which a client lists; `ams_status` marks the one running ([Filament change progress](04-status-reporting.md#filament-change-progress)). A Printer without the corresponding hardware omits this and the two rows above. |

### Units

A unit is described in two places, linked by its `ams_id`. Status lists in `ams.ams[]` the units present now, with what is in them; the manifest's `capabilities.topology.material_units[]` ([Topology](#topology)) says what each unit is and which tools it can feed. Every unit in `ams.ams[]` has a manifest entry with the same `ams_id`. A unit the manifest lists and status does not is absent now, or, on a Printer with more than 15 tools, not reported because none of its lanes reaches tool 0 ([Slot identity](#slot-identity)).

Each unit in `ams.ams[]`:

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string (decimal) | yes | The box's `ams_id`, e.g. `"0"`, the same as its manifest entry's. |
| `tray` | array of tray objects | yes | One entry per configured slot of the box, `id` the `slot_id`, below the unit's `lane_count`, each id once. A slot that is not configured is not listed ([Empty, unknown and unconfigured slots](#empty-unknown-and-unconfigured-slots)). |
| `tool_now` | integer | no | For a unit behind a switch, the tool the switch routes it to now. On a Printer with more than 15 tools, sent only while that tool is 0 ([Slot identity](#slot-identity)). |
| `temp` | string (decimal °C) | no | Box temperature. |
| `humidity` | string | no | Humidity level, `"1"` (wettest) to `"5"` (driest). A Printer that measures relative humidity reports the level as 5 below 20 %, 4 below 40 %, 3 below 60 %, 2 below 80 %, else 1. |
| `humidity_raw` | string | no | Relative humidity, percent. |
| `dry_time` | integer | no | Remaining drying time, minutes. |
| `dry_status` | integer | no | The unit's drying: `0` off, `1` checking, `2` drying, `3` cooling down after drying, `4` stopping, `5` failed, `6` the heater runs out of control and the unit cannot stop it ([`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit)). |
| `dry_sub_status` | integer | no | While `dry_status` is `2`: `1` heating, `2` dehumidifying. Absent means `0`, neither. |
| `dry_setting` | object | no | The drying that runs: `dry_filament` (string, the filament type), `dry_temperature` (integer, °C) and `dry_duration` (integer, hours). |
| `dry_sf_reason` | array of integer | no | Why the unit cannot start drying now ([`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit)). Absent or `[]` when it can. |

A unit or tray listed here is present now. A configured slot stays listed while it is empty, not only while a spool is physically present; emptiness is expressed by the tray's own fields (see [Empty, unknown and unconfigured slots](#empty-unknown-and-unconfigured-slots)).

Each entry of `material_units[]`:

| Field | Type | Required | Description |
|---|---|---|---|
| `ams_id` | integer 0–239 | yes | The unit's address: `ams.ams[].id` in status, `ams_id` in commands and mapping entries. |
| `sn` | string | when the hardware has a serial | The unit's hardware serial. |
| `model` | string | yes | The product's name, for display, such as `"Box Turtle"`. |
| `unit_name` | string or null | no | The unit's own display name, when it has one besides its model; `null` when it has none. |
| `lane_count` | integer 1–64 | yes | The unit's slots, `slot_id` 0 to `lane_count` − 1. |
| `feeds` | array of tool ids | yes | The tools the unit can reach, as `"T0"`, `"T1"`, …: `["T0"]` for a unit on tool 0, `["T0", "T1"]` for a unit behind a switch that routes it to either. |
| `lane_feeds` | array of tool ids | no | One tool per lane, in lane order, for a unit whose lanes go to different tools. Each lane then reaches the tool its entry names, in place of `feeds`. |
| `dryer` | boolean | yes | The unit can dry filament. |
| `dry_temp_min`, `dry_temp_max` | integer | with `dryer` `true` | The lowest and the highest drying temperature the unit takes, °C ([`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit)). |
| `rfid` | boolean | yes | The unit reads spool tags. |
| `environment.humidity_sensor` | boolean | no | The unit measures humidity; absent means unknown. |

A box slot reaches the tool of its lane's `lane_feeds` entry, or, when the unit has no `lane_feeds`, every tool in `feeds`. An external slot reaches its own tool only. A unit behind a switch reports the tool it is routed to now in status, as `tool_now`, which a Printer with more than 15 tools sends only for tool 0 ([Slot identity](#slot-identity)). Loads, unloads and mapping entries name their tool, and a Printer refuses with `result` −19 a slot that cannot reach it ([Loading, unloading and box control](#loading-unloading-and-box-control), [Mapping rules](#mapping-rules)).

The Printer assigns the ids:

- A unit keeps its `ams_id` for its serial. The Printer remembers each serial's id while the unit is plugged in and after, so a unit re-plugged, moved to another tool or swapped with another keeps its id. A new serial takes the lowest id that is not reserved.
- A configured unit without a serial reserves the id its configuration gives.
- When all 240 ids are reserved, the Printer forgets the serial it saw least recently among the units not connected now, and reuses its id. It never takes the id of a connected unit.
- A Printer reports at most 64 box slots in all, counting each configured unit whether it is connected or not. A unit that would take it past 64 is not reported, in the manifest or in status, and the Printer tells the user through its own interface. Every unit has a lane, so the units present or configured hold at most 64 ids, and at least 176 of the 240 are always free or held by an absent unit with a serial: the ids cannot run out.
- Any change to the units, a unit plugged in, moved or removed or an id reused, changes `structure_hash` ([`structure_hash`](#structure_hash)). A client SHOULD compare `sn` before it keeps a record for a unit, because a reused id can name another unit.

A four-tool toolchanger: unit 0 is a 4-slot box on tool 0 that dries filament at 45 to 65 °C, unit 1 a 9-slot box on tool 2, and unit 2 a 4-slot box whose lanes 0 and 1 go to tool 1 and lanes 2 and 3 to tool 3.

```json
{
  "topology": {
    "topology_schema": "orca.topology.v1",
    "structure_hash": "sha256:8a95df057a4bb014",
    "tools": [ { "id": "T0" }, { "id": "T1" }, { "id": "T2" }, { "id": "T3" } ],
    "motion": { "kind": "toolchanger" },
    "material_units": [
      { "ams_id": 0, "sn": "SN-A0017", "model": "Dryer Box 4", "lane_count": 4, "feeds": ["T0"], "dryer": true, "dry_temp_min": 45, "dry_temp_max": 65, "rfid": true },
      { "ams_id": 1, "model": "Box 9", "lane_count": 9, "feeds": ["T2"], "dryer": false, "rfid": false },
      { "ams_id": 2, "model": "Box Turtle", "lane_count": 4, "feeds": ["T1", "T3"], "lane_feeds": ["T1", "T1", "T3", "T3"], "dryer": false, "rfid": false }
    ]
  }
}
```

Its status lists the trays of each unit present under the same ids, nine for unit 1, and `vir_slot` one external slot per tool, `"255"` to `"252"`.

### Example: one 4-slot box

One tool fed by box 0, which its manifest entry describes with `lane_count` 4 and `feeds` `["T0"]`. Slots 0 and 1 hold filament, slot 2 is empty, slot 3 has not been reported yet; the external slot is empty.

```json
{
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "30002",
    "gcode_state": "IDLE",
    "structure_hash": "sha256:22ab478ca601cb4c",
    "ams": {
      "ams": [
        {
          "id": "0",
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
      ]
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

Which slot feeds each tool is reported in `device.extruder`, from the Printer's own load and unload state ([Tool status](04-status-reporting.md#tool-status)). Every Printer with 1 to 15 tools sends it, a single-tool Printer included; a Printer with more than 15 tools sends tool 0's alone. `ams` carries no active slot.

- Per tool, `info[]`'s `snow` (loaded now), `star` (being loaded) and `spre` (loaded before) are integers packed as `(ams_id << 8) | slot_id`. The external spool of tool *n* is `ams_id` `255 − n` with slot `0`, so tool 0's external spool loaded is `65280`. Nothing loaded, or unknown, is `((255 − n) << 8) | 0xFF` (65535 for tool 0, 65279 for tool 1).
- Bit 1 of `info[].info` means "filament present in the tool", and is valid only while bit 16 is set, which says the Printer has a current reading.
- While a load or an unload runs, `state` bits 15–18 name the tool it runs on and bit 19 is set. During a load that tool's `star` names the slot being loaded, and during an unload it is the none value, `((255 − n) << 8) | 0xFF`. On a tool where no change runs, `star` equals `snow`. The step the change is on is in `ams_status` ([Filament change progress](04-status-reporting.md#filament-change-progress)).

### Example: two tools, a box on each

Tool 0 is fed by a 4-slot box with `ams_id` 0; tool 1 by a 2-slot box with `ams_id` 1. Each tool also has an external slot. Tool 0 has slot 1 of box 0 loaded and a sensor that sees it; tool 1 has its external spool loaded, which it has no sensor to see. Its manifest lists the two boxes:

```json
{
  "material_units": [
    { "ams_id": 0, "model": "Box 4", "lane_count": 4, "feeds": ["T0"], "dryer": false, "rfid": false },
    { "ams_id": 1, "model": "Box 2", "lane_count": 2, "feeds": ["T1"], "dryer": false, "rfid": false }
  ]
}
```

Status, with other `push_status` fields trimmed. `state` 2 says two tools, tool 0 current, no switch or load running.

```json
{
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "30003",
    "gcode_state": "IDLE",
    "device": {
      "extruder": {
        "state": 2,
        "info": [
          { "id": 0, "info": 65546, "temp": 25, "spre": 65535, "snow": 1, "star": 1, "hnow": 0 },
          { "id": 1, "info": 8, "temp": 25, "spre": 65279, "snow": 65024, "star": 65024, "hnow": 1 }
        ]
      },
      "nozzle": {
        "info": [
          { "id": 0, "diameter": 0.4, "type": "HS01" },
          { "id": 1, "diameter": 0.4, "type": "HS01" }
        ]
      }
    },
    "structure_hash": "sha256:e17b77025e0400bd",
    "ams": {
      "ams": [
        {
          "id": "0",
          "tray": [
            { "id": "0", "tray_type": "PLA", "tray_info_idx": "OFDSrzZ8", "tray_color": "000000FF", "nozzle_temp_min": "190", "nozzle_temp_max": "230", "tag_uid": "0000000000000000", "setting_id": "" },
            { "id": "1", "tray_type": "PLA", "tray_info_idx": "OFDSrzZ8", "tray_color": "FFFFFFFF", "nozzle_temp_min": "190", "nozzle_temp_max": "230", "tag_uid": "0000000000000000", "setting_id": "" },
            { "id": "2", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000", "setting_id": "" },
            { "id": "3", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000", "setting_id": "" }
          ]
        },
        {
          "id": "1",
          "tray": [
            { "id": "0", "tray_type": "PETG", "tray_info_idx": "OFYPdQJh", "tray_color": "2850E0FF", "nozzle_temp_min": "230", "nozzle_temp_max": "260", "tag_uid": "0000000000000000", "setting_id": "" },
            { "id": "1", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000", "setting_id": "" }
          ]
        }
      ]
    },
    "vir_slot": [
      { "id": "255", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000", "setting_id": "" },
      { "id": "254", "tray_type": "ABS", "tray_info_idx": "OFY9muEs", "tray_color": "E0E0E0FF", "nozzle_temp_min": "240", "nozzle_temp_max": "270", "tag_uid": "0000000000000000", "setting_id": "" }
    ]
  }
}
```

Tool 0's `snow` 1 is `(0 << 8) | 1`, box 0 slot 1, and its `info` 65546 sets bits 1, 3 and 16: filament present, by a current reading, and a nozzle mounted. Tool 1's `snow` 65024 is `(254 << 8) | 0`, its own external slot, and its `info` 8 leaves bit 16 clear, so whether filament is in the tool is unknown. Each `hnow` names the tool's own entry in `device.nozzle` ([Nozzle status](04-status-reporting.md#nozzle-status)).

## Filament identity

`tray_info_idx` is the join key between a physical spool and the Slicer's filament presets.

- The value is the `filament_id` of an OrcaSlicer filament preset — one id per filament product, shared by all its per-printer variants (for example `OFDSrzZ8` for Generic PLA, `OFYPdQJh` for Generic PETG, `OFY9muEs` for Generic ABS in the Orca filament library). [Generic filaments](#generic-filaments) lists the generic presets with their ids and `tray_type` strings; the ids of the brand presets are the `filament_id` values of the system presets in `resources/profiles/OrcaFilamentLibrary/filament/` of the OrcaSlicer source. User-created filaments carry their own ids.
- The Slicer passes ids through unchanged in both directions. Bambu catalogue ids (`GF…`) are not Orca filament ids and match no preset.
- When the Slicer edits a slot it writes the id of the preset the user chose. A Printer MUST store `tray_info_idx` verbatim and report it back unchanged.
- A Printer that learns the material by itself (local UI, RFID, an MMU driver) SHOULD report the Orca `filament_id` when it knows it, and otherwise an empty `tray_info_idx` with a correct `tray_type`, which lets the Slicer fall back to the generic preset of that type.
- When `tray_info_idx` matches a system preset, the Slicer takes the material type from that preset and ignores a conflicting `tray_type`.
- `setting_id` identifies one preset variant. The Slicer does not use it to match a preset. It sends the chosen preset's `setting_id` with a slot edit ([`print.ams_filament_setting`](#printams_filament_setting--write-a-slot-record)) and in the entries of the calibration commands ([Calibration](05-commands.md#calibration)).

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

For a material that matches no preset id the Printer knows, it reports `tray_info_idx` `""` and a `tray_type` from the table when one fits, in exactly that spelling. The Slicer then picks the generic preset of that type. The table lists the library's generic presets; a type added to the library later becomes valid in the same way.

## Capability advertisement

Three booleans in `supported_features` of the `info.get_capabilities` reply gate the filament features ([Command gating](04-status-reporting.md#command-gating)).

| Feature | Type | Meaning |
|---|---|---|
| `filament_slots` | boolean | The Printer stores slot records and accepts `print.ams_filament_setting`. |
| `fms` | boolean | The Printer bridges physical filament commands (load/unload, box control, RFID refresh, drying stop). |
| `filament_mapping` | boolean | The Printer accepts the `filament_mapping` field on `print.gcode_file`. |

The three are independent: a Printer with only external spools typically advertises `filament_slots: true`, `fms: false`, `filament_mapping: false`. The Slicer reads only JSON booleans here, and treats all three as `false` until the capabilities reply arrives.

```json
{
  "info": {
    "command": "get_capabilities",
    "sequence_id": "20004",
    "result": 0,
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

The example lists only the commands this chapter is about; a real manifest lists every command the Printer accepts. The rest of the reply (protocol version, profile, flags, `topology`) is described in [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities), and the topology, whose `material_units[]` describes the units, in [Topology](#topology).

## Slot editing

All commands in this chapter use the `print` namespace and the envelope, `sequence_id` echo and ack/error shapes of [Message envelope](03-message-envelope.md). Errors use a negative `result` and a `reason` string; `result` −19 is a validation or capability refusal (do not retry unchanged), −4 is a backend failure that MAY succeed on retry ([Error model](03-message-envelope.md#error-model)).

### `print.ams_filament_setting` — write a slot record

Records what is loaded in one slot. It changes stored metadata only; it never moves filament. Advertised by `filament_slots`, independent of `fms`.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_filament_setting"` |
| `sequence_id` | string | yes | Echoed in the reply. |
| `ams_id` | integer | yes | Box id, or `255 − tool` for an external slot. |
| `slot_id` | integer | yes | Slot within the box; `0` for an external slot (ignored there). |
| `tray_id` | integer | no | Field with no meaning in this protocol. The Printer MUST address the slot by `ams_id`/`slot_id` and MUST ignore a `tray_id` it receives. |
| `tray_info_idx` | string | yes | Filament id; `""` together with an empty `tray_type` clears the slot. |
| `tray_type` | string | yes | Material type. |
| `tray_color` | string | yes | `RRGGBBAA`, 8 hex digits. The Slicer sends uppercase, normally with alpha `FF`. On a clear it sends `"FFFFFF00"` when the user clears the slot, and `"FFFFFFFF"` when it clears by itself a slot whose `tray_info_idx` names a user preset it no longer has. |
| `nozzle_temp_min` | integer | yes | °C (a JSON number here, unlike in status). `0` on a clear. |
| `nozzle_temp_max` | integer | yes | °C. `0` on a clear. |
| `setting_id` | string | no | The `setting_id` of the chosen filament preset, `""` when it has none and on a clear. The Slicer always sends it. |

Semantics:

- An empty `tray_type` and an empty `tray_info_idx` clear the slot, whatever the other fields carry: afterwards the slot reports as "configured, nothing loaded", with `tray_color` `"00000000"` and temperatures `"0"`. The colour and temperatures of a clearing request are not stored.
- Any other write replaces the slot's material, colour, id and temperatures with the request's values.
- The record MUST persist across Printer restarts and SHOULD be accepted while the motion firmware is busy or disconnected — it is metadata.
- A Printer MUST accept a `tray_type`, `tray_info_idx` or `setting_id` of up to 32 characters made of ASCII letters, digits, space, `-`, `_`, `.` and `+`, and MAY refuse a longer one. It MUST refuse a string holding a control character rather than store it.
- On success the Printer SHOULD reply with the complete slot as it is now stored, in the shape of an echo of the request: `ams_id` and `slot_id` of the stored address, which name the slot alone, so the reply need not echo `tray_id`; and `tray_type`, `tray_info_idx`, `setting_id`, `tray_color`, `nozzle_temp_min` and `nozzle_temp_max` with the values the slot now holds, so a cleared slot replies with empty strings, `"00000000"` and `0`. The temperatures are JSON numbers, as in the request. The Printer then publishes the updated `ams` (box slot) or `vir_slot` (external slot) when the record changed.
- A reply MUST NOT carry `ams_id` unless it carries the complete slot, and a failure reply MUST NOT carry `ams_id`. Every subscriber receives every reply ([Reply fields](03-message-envelope.md#reply-fields)), and a client built on Bambu Studio's parser copies the slot fields of an `ams_filament_setting` reply that names a slot by `ams_id` and `tray_id` into its view of that slot, whatever the reply's `result`, up to the first field missing.
- The Slicer does not read the slot from the reply. When the user edits a slot, it shows the chosen colour at once and, for a box slot, holds it through the next few status reports; after that it shows the record as the status reports carry it ([Delivery rules](#delivery-rules)).

| Condition | Result |
|---|---|
| `filament_slots` not available on this Printer | `result` −19, `reason` `"unsupported command"` |
| `ams_id` or `slot_id` missing or not an integer | `result` −19 |
| Address resolves to no configured slot | `result` −19 |
| `tray_color` not 8 hex digits; a temperature not an integer; a string field not a string | `result` −19 |
| A string field longer than the Printer accepts, or containing a control character (U+0000–U+001F, U+007F) | `result` −19 |
| The record could not be stored | `result` −4; the slot keeps its previous content |

Request from the Slicer for box 0, slot 2:

```json
{
  "print": {
    "command": "ams_filament_setting",
    "sequence_id": "20044",
    "ams_id": 0,
    "slot_id": 2,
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
    "result": 0,
    "ams_id": 0,
    "slot_id": 2,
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
{ "print": { "command": "ams_filament_setting", "sequence_id": "20048", "result": -19, "reason": "address does not resolve to a configured slot" } }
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
        Printer-->>Slicer: reply result=0 with the stored slot
        Printer-->>Slicer: print.push_status msg=1 with complete ams / vir_slot
    else invalid address or bad field
        Printer-->>Slicer: reply result=-19, no slot fields
    else storage failure
        Printer-->>Slicer: reply result=-4, no slot fields
    end
```

## Per-print filament mapping

When a print starts, the Slicer can tell the Printer which slot to use for each filament of the job. The map rides on `print.gcode_file` as the optional array `filament_mapping` and is valid for that job only.

### Request

| Field | Type | Required | Description |
|---|---|---|---|
| `filament_mapping` | array | no | Absent or `[]` means no mapping; the request is then exactly an unmapped start. |
| `filament_mapping[].filament_index` | integer ≥ 0 | yes | 0-based index of the filament in the job's filament list — the number the G-code uses in its tool change (`T<n>`). Unique within the array. |
| `filament_mapping[].ams_id` | integer | yes | Target slot address: a unit id 0–239, or `255 − n` for tool *n*'s external slot (same rules as `print.ams_filament_setting`). |
| `filament_mapping[].slot_id` | integer 0–63 | yes | Target slot; `0` for an external slot. |
| `filament_mapping[].extruder_id` | integer 0–14 | when the slot reaches more than one tool | The tool that prints this filament. Optional for a slot that reaches one tool, which then decides. A client that knows the tool sends it on every entry. |

```json
{
  "print": {
    "command": "gcode_file",
    "sequence_id": "20056",
    "param": "plate_1.gcode",
    "filament_mapping": [
      { "filament_index": 0, "ams_id": 0, "slot_id": 1, "extruder_id": 0 },
      { "filament_index": 2, "ams_id": 255, "slot_id": 0, "extruder_id": 0 }
    ]
  }
}
```

### Mapping rules

- The Slicer leaves out only filaments the job does not use. "Unmapped" is never encoded as an address.
- Entries may arrive in any order (the Slicer sends them in ascending `filament_index`). When the job changes to filament *n*, the Printer feeds from the slot mapped to *n*, and filament *n* prints with the entry's `extruder_id`, or, without one, with the one tool its slot reaches ([Units](#units)); how the Printer's tool-change handling achieves that is its own.
- Whenever an entry names a tool, the Printer refuses it with `result` −19 if its slot cannot reach that tool, so a start chosen before a unit moved to another tool is refused rather than printed there. It also refuses an entry for a slot that reaches several tools without naming one, and, on a Printer with more than 15 tools, an entry that names a tool other than 0 or whose slot cannot reach tool 0, whether or not it names a tool.
- The map is job-scoped: the Printer MUST NOT write it into slot records and MUST NOT report it in status. It replaces any map of a previous job and ends when the job reaches a terminal state (finished, cancelled, failed). A later unmapped start MUST NOT inherit a previous map.
- The Printer MUST apply the map atomically with the start: either the whole map is in force and the print starts, or the request fails and no print starts. A request refused before the Printer begins to install the map leaves the map state as it was. After that point a failed request leaves no usable map behind: the Printer clears the map it installed, and when it cannot clear it, or cannot tell whether it is installed, it treats the map as possibly in force until it has cleared it ([Errors](#errors)). A Printer MUST NOT start a mapped print with the map partly applied or silently dropped.
- A Printer that does not advertise `filament_mapping` MUST refuse a request that carries a non-empty `filament_mapping` rather than ignore it.

What the Slicer sends:

- It sends one entry per filament the plate uses, keyed by the filament's position in the project's filament list, with the tool that prints it in `extruder_id`; filaments the plate does not use are left out and nothing is renumbered. When no used filament has a slot, the field is omitted.
- It sends nothing when the Printer reports no box at all (no `ams.ams[]` units): on such a Printer every filament is on an external spool and the tool numbers already decide where filament comes from.
- It never sends a mapped start to a Printer that does not advertise `filament_mapping`, and never a map that covers only some of the used filaments.
- It publishes the start and does not wait for the ack; a refused start is visible to the user only because the job never begins. A Printer SHOULD therefore keep its failure `reason` strings meaningful for logs.

### Errors

| Condition | Result |
|---|---|
| `filament_mapping` not an array, an entry not an object, a field missing, of the wrong type or out of range, or a duplicate `filament_index` | `result` −19, no start |
| An address does not resolve to a configured slot | `result` −19, no start |
| An entry names a tool its slot cannot reach, or none for a slot that reaches several tools | `result` −19, no start |
| On a Printer with more than 15 tools, an entry names a tool other than 0, or its slot cannot reach tool 0 | `result` −19, no start |
| Mapping requested but not available on this Printer | `result` −19 (`"filament mapping is not configured"`), no start |
| A job is in progress: `gcode_state` `PREPARE`, `RUNNING`, `PAUSE` or `SLICING` ([Print state machine](04-status-reporting.md#print-state-machine)) | `result` −19, no start, map unchanged |
| The Printer cannot determine whether it is idle, or cannot verify that mapping is available | `result` −4, no start, map unchanged |
| The map could not be applied | `result` −4, no start |
| An unmapped start arrives while a map of an earlier job may still be in force, and the Printer cannot clear it or cannot verify that it is cleared | `result` −4, no start |
| The start was sent to the firmware but its outcome is unknown | `result` −4; the Printer resolves the outcome itself. Until it has, it refuses with `result` −4 every further mapped start, and every unmapped start while a map may still be in force |

```json
{ "print": { "command": "gcode_file", "sequence_id": "20056", "result": 0 } }
```

```json
{ "print": { "command": "gcode_file", "sequence_id": "20057", "result": -19, "reason": "filament_mapping address does not resolve to a configured slot" } }
```

```mermaid
sequenceDiagram
    participant User
    participant Slicer
    participant Printer
    participant Firmware
    User->>Slicer: Print (filaments matched to slots)
    Note over Slicer: leave out unused filaments,<br/>refuse if filament_mapping not advertised<br/>or a used filament has no slot
    Slicer->>Printer: print.gcode_file {param, filament_mapping[]}
    Printer->>Printer: validate every entry, address and tool, check idle
    alt valid
        Printer->>Firmware: install map atomically (replaces previous map)
        Printer->>Firmware: start file
        Printer-->>Slicer: ack result=0
        Printer-->>Slicer: push_status gcode_state RUNNING
        Firmware->>Firmware: tool change to filament n feeds from its mapped slot
        Printer-->>Slicer: push_status FINISH / FAILED
        Printer->>Firmware: clear map
    else invalid / unavailable / busy
        Printer-->>Slicer: ack result=-19 (or -4), nothing started
    end
```

## Loading, unloading and box control

`print.ams_change_filament` and the box control commands act on the filament hardware. The Slicer sends them only to a Printer that advertises `fms` and lists the command ([Capability advertisement](#capability-advertisement)). Drying a unit has a gate of its own ([`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit)).

### `print.ams_change_filament` — load or unload

Asks the Printer to physically load a slot into a tool, or to unload a tool. Gated by `fms` and the command listing. The Slicer sends:

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_change_filament"` |
| `sequence_id` | string | yes | |
| `ams_id` | integer | yes | Load: the box of the slot, or `255 − n` for tool *n*'s external slot. Unload: carries no meaning. |
| `slot_id` | integer | yes | Load: the slot within the box, `0` for an external slot. `255` marks an unload. |
| `extruder_id` | integer | yes | Load: the tool to load into. Unload: the tool to unload. |
| `curr_temp` | integer | no | A hint, in °C, for the filament being removed. The Slicer always sends it (below). |
| `tar_temp` | integer | no | A hint, in °C, for the filament being loaded. The Slicer always sends it (below). |
| `target` | integer | no | Field with no meaning in this protocol. The Printer ignores it. |

`curr_temp` and `tar_temp` are hints the Slicer derives from the slot records it holds, each the midpoint of a slot's `nozzle_temp_min` and `nozzle_temp_max` as status reports them:

- Load from a box slot: `curr_temp` from the slot loaded in the current tool as the Slicer sees it, `tar_temp` from the target slot; both `-1` when it lacks the record of either slot.
- Load from a spool holder: both from that spool holder, `-1` when it reports no range.
- Unload: both `210`.

A Printer MUST NOT rely on them for safety: it heats to the temperatures its own records and firmware give, and MAY ignore the hints.

So "unload" is `slot_id` 255 with the tool in `extruder_id`, whichever slot fed it, and "load tool *n*'s external spool" is `ams_id` 255 − *n*, `slot_id` 0, `extruder_id` *n*. The Printer refuses with `result` −19 a load whose slot cannot reach the named tool ([Units](#units)), an `extruder_id` that names no tool, and, on a Printer with more than 15 tools, any `extruder_id` other than 0. For a unit behind a switch, a load to another tool in its `feeds` makes the Printer route the unit to that tool first, and the unit's `tool_now` then names it.

The Printer acknowledges acceptance of the request, then reports progress through status: `ams_status` and the loading bits of `device.extruder.state` while the change runs, the tool's `star` naming the slot being loaded, or the none value during an unload, and its `snow` once the load is done ([Filament change progress](04-status-reporting.md#filament-change-progress), [Active slot](#active-slot)).

Load box 0's slot 2 into tool 0, unload tool 0, and load tool 1's external spool:

```json
{
  "print": {
    "command": "ams_change_filament",
    "sequence_id": "20050",
    "ams_id": 0,
    "slot_id": 2,
    "extruder_id": 0,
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
    "ams_id": 0,
    "slot_id": 255,
    "extruder_id": 0,
    "curr_temp": 210,
    "tar_temp": 210
  }
}
```

```json
{
  "print": {
    "command": "ams_change_filament",
    "sequence_id": "20056",
    "ams_id": 254,
    "slot_id": 0,
    "extruder_id": 1,
    "curr_temp": 245,
    "tar_temp": 245
  }
}
```

A Printer that refuses a load because the filament would soften answers `-2` when the chamber, or `-4` when the feeder unit, is above the filament's softening temperature, and gives that temperature in the failure reply as `soft_temp`, an integer in °C. The Slicer then shows a notice that names it. A `-2` without `soft_temp` tells the Slicer that the chamber is too hot for low-temperature filament ([Error model](03-message-envelope.md#error-model)). A Printer SHOULD NOT use −2 for other failures of this command.

A reply refusing a load of PLA because the feeder unit is too warm:

```json
{ "print": { "command": "ams_change_filament", "sequence_id": "20059", "result": -4, "reason": "feeder unit above the filament's softening temperature", "soft_temp": 45 } }
```

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    participant Firmware
    Slicer->>Printer: print.ams_change_filament {ams_id, slot_id, extruder_id, curr_temp, tar_temp}
    Printer-->>Slicer: ack result=0 (or -19, -4 or -2)
    Printer->>Firmware: heat, unload current filament, load target slot
    Printer-->>Slicer: push_status: ams_status main 1, state bit 19, the tool's star = slot being loaded
    Firmware-->>Printer: load complete
    Printer-->>Slicer: push_status: ams_status main 0, bit 19 clear, the tool's snow = star
```

### Box control and maintenance commands

All are gated by `fms` and the command listing, and are acknowledged with the plain ack. A Printer that receives one of these commands without supporting it MUST answer `result` −19 and MUST NOT acknowledge success. It MUST NOT list a command in `supported_commands` that it would refuse as unsupported.

| Command | Fields the Slicer sends | Meaning |
|---|---|---|
| `print.ams_control` | `param`: `"resume"`, `"reset"`, `"pause"`, `"done"` or `"abort"` (string) | Continue, retry or abort a stalled filament change. |
| `print.ams_user_setting` | `ams_id`: `-1` (integer, meaning all boxes); `startup_read_option`, `tray_read_option`, `calibrate_remain_flag` (booleans) | Box behaviour settings: read RFID at power-on, read RFID on insertion, estimate remaining filament. The Printer reports the current values back as `ams.power_on_flag`, `ams.insert_flag` and `ams.calibrate_remain_flag`. |
| `print.ams_get_rfid` | `ams_id`, `slot_id` (integers) | Re-read the RFID tag of a slot. The Printer ignores `tray_id`. The tray's `rfid_state` shows the read ([Trays](#trays-amsamstray-and-vir_slot)). |
| `print.auto_stop_ams_dry` | none | Stop the drying of every unit; [`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit) stops one. |

```json
{ "print": { "command": "ams_control", "sequence_id": "20052", "param": "resume" } }
```

```json
{ "print": { "command": "ams_user_setting", "sequence_id": "20053", "ams_id": -1, "startup_read_option": false, "tray_read_option": true, "calibrate_remain_flag": false } }
```

```json
{ "print": { "command": "ams_get_rfid", "sequence_id": "20054", "ams_id": 0, "slot_id": 1 } }
```

```json
{ "print": { "command": "auto_stop_ams_dry", "sequence_id": "20055" } }
```

### `print.ams_filament_drying` — dry a unit

Starts or stops drying the filament in one unit. A client offers it for a unit whose manifest entry has `dryer` `true` when the manifest lists the command; `fms` does not gate it. A Printer that lists it accepts it for every unit whose entry has `dryer` `true`.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_filament_drying"` |
| `sequence_id` | string | yes | |
| `ams_id` | integer | yes | The unit, 0–239. |
| `mode` | integer | yes | `0` stops drying, `1` dries for `duration` hours. |
| `filament` | string | with `mode` 1 | The type of the filament in the unit, as `tray_type` names it, such as `"PLA"`; `""` when stopping. |
| `temp` | integer | with `mode` 1 | Drying temperature, °C, from the unit's `dry_temp_min` to its `dry_temp_max`. |
| `duration` | integer | with `mode` 1 | Hours, 1 to 24. |
| `rotate_tray` | boolean | no | `true`: turn the spools while drying, so that they dry evenly; a unit that cannot turn them dries them as they are. Absent means `false`. |
| `cooling_temp` | integer | no | °C: after drying, the unit cools below it, reporting `dry_status` `3`, before drying ends. A client sends the softening temperature of the filament. Absent, the Printer chooses. |
| `humidity` | integer | no | No meaning in this protocol: a client sends `0`, and the Printer ignores it. |
| `close_power_conflict` | boolean | no | No meaning in this protocol: a client sends `false`, and the Printer ignores it. |

With `mode` `0` the Printer stops the unit's drying and ignores every field but `ams_id`; a stop for a unit that does not dry changes nothing and is answered `result` `0`. With `mode` `1` it dries the unit at `temp` for `duration` hours. A client offers to start drying while the unit's `dry_status` is `0` or `3` and its `dry_sf_reason` holds no reason other than `6`, and offers to stop it while `dry_status` is `1`, `2` or `5`.

The Printer acknowledges once the unit has started or stopped, then reports the drying in the unit's `ams.ams[]` entry ([Units](#units)):

- `dry_status` for every unit whose manifest entry has `dryer` `true`, and `dry_time`, the minutes left, while it dries.
- `dry_sub_status` while `dry_status` is `2`, `dry_setting` while `dry_status` is not `0`, and `dry_sf_reason` while any reason below holds. The drying fields travel in the slot group, which a Printer sends whole whenever any of it changes ([The slot group](#the-slot-group)), so it leaves out each of these three while it has nothing to report, and a receiver, which replaces the group whole, then drops it.

| Condition | Result |
|---|---|
| `ams_id` names no unit, or a unit whose manifest entry does not have `dryer` `true` | `result` −19 |
| `mode` other than `0` and `1`; with `mode` `1`, `filament`, `temp` or `duration` missing, a `temp` outside the unit's `dry_temp_min` to `dry_temp_max`, or a `duration` outside 1 to 24 | `result` −19 |
| `mode` `1` while the unit cannot start: `dry_status` other than `0` and `3`, or a reason in `dry_sf_reason` other than `6` | `result` −19 |
| The unit failed to start or to stop | `result` −4 |

`dry_sf_reason` lists every reason that holds:

| Reason | Why the unit cannot start drying |
|---|---|
| `0` | The Printer runs a task that needs the unit. |
| `1` | Not enough power: other units dry at the same time. |
| `2` | The unit is busy: calibrating, reading a spool tag, loading or unloading. |
| `3` | Filament sits in the unit's outlet, where the heat could jam it; unloading it clears the reason. |
| `4` | The unit is starting to dry. |
| `6` | A job is in progress and may use the unit. This reason alone does not stop drying from starting. |
| `7` | A firmware update runs. |
| `8` | The unit needs its own power supply plugged in to dry. |
| `10` | Filament sits in the unit's outlet and has to be unloaded by hand. |

Other values are reserved; a client shows a value it does not know as a reason that holds.

[`print.auto_stop_ams_dry`](#box-control-and-maintenance-commands) stops the drying of every unit at once, and `print.ams_filament_drying` with `mode` `0` stops one. A Printer that lists both ends a drying the same way whichever command stops it, and reports it the same way.

Dry unit 0 at 55 °C for 8 hours, a refusal of a temperature outside the unit's range, and a stop:

```json
{ "print": { "command": "ams_filament_drying", "sequence_id": "20096", "ams_id": 0, "mode": 1, "filament": "PLA", "temp": 55, "duration": 8, "humidity": 0, "rotate_tray": false, "cooling_temp": 45, "close_power_conflict": false } }
```

```json
{ "print": { "command": "ams_filament_drying", "sequence_id": "20096", "result": 0 } }
```

```json
{ "print": { "command": "ams_filament_drying", "sequence_id": "20098", "result": -19, "reason": "drying temperature must be 45 to 65 °C" } }
```

```json
{ "print": { "command": "ams_filament_drying", "sequence_id": "20097", "ams_id": 0, "mode": 0, "filament": "", "temp": 0, "duration": 0, "humidity": 0, "rotate_tray": false, "cooling_temp": 0, "close_power_conflict": false } }
```

The slot group while unit 0 heats, eight hours to go, from a single-tool Printer whose unit 0 is a 4-slot box with `dryer` `true`:

```json
{
  "print": {
    "command": "push_status",
    "msg": 1,
    "sequence_id": "30210",
    "structure_hash": "sha256:7ce8c2f1e2540fdd",
    "ams": {
      "ams": [
        {
          "id": "0",
          "tray": [
            { "id": "0", "tray_type": "PLA", "tray_info_idx": "OFDSrzZ8", "tray_color": "FFFFFFFF", "nozzle_temp_min": "190", "nozzle_temp_max": "230", "tag_uid": "0000000000000000" },
            { "id": "1", "tray_type": "PLA", "tray_info_idx": "OFDSrzZ8", "tray_color": "000000FF", "nozzle_temp_min": "190", "nozzle_temp_max": "230", "tag_uid": "0000000000000000" },
            { "id": "2", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000" },
            { "id": "3", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000" }
          ],
          "temp": "52.5",
          "humidity": "2",
          "dry_time": 480,
          "dry_status": 2,
          "dry_sub_status": 1,
          "dry_setting": { "dry_filament": "PLA", "dry_temperature": 55, "dry_duration": 8 }
        }
      ]
    },
    "vir_slot": [
      { "id": "255", "tray_type": "", "tray_info_idx": "", "tray_color": "00000000", "nozzle_temp_min": "0", "nozzle_temp_max": "0", "tag_uid": "0000000000000000" }
    ]
  }
}
```

### Calibration commands that address slots

Pressure-advance and flow calibration commands (`print.extrusion_cali`, `print.extrusion_cali_set`, `print.extrusion_cali_sel`, `print.extrusion_cali_get`, `print.extrusion_cali_get_result`, `print.flowrate_cali`, `print.flowrate_get_result`) address a slot by `ams_id` and `slot_id` in every entry, `print.flowrate_get_result`'s reply included, and carry `filament_id`; a Printer ignores `tray_id`. The fields that pick where a calibration runs or where its result is saved keep their meaning: `extruder_id`, and `nozzle_id` in `print.extrusion_cali` and `print.extrusion_cali_set`. For a slot that reaches more than one tool, the entry's `extruder_id` decides. When the Slicer sends them, and their request shapes, are in [Calibration](05-commands.md#calibration). A Printer that does not implement them MUST NOT advertise them.

## Spool inventory (`filament_state`)

Every client reads units from the manifest ([Units](#units)) and their trays from `ams` and `vir_slot`. A client may also read spool inventory from `filament_state`: the spool on each slot and how much filament it has left, which `ams` has no field for. The Slicer does not read `filament_state`, and a Printer that leaves it out stays fully compatible with it.

`filament_state` is a key of the slot group in `print.push_status` ([The slot group](#the-slot-group)). A Printer that reports inventory sends it in every report of the group; one that reports none never sends it. All integers are JSON numbers.

| Field | Type | Required | Description |
|---|---|---|---|
| `filament_schema` | string | yes | `"orca.filament.v1"`. |
| `revision_hash` | string | yes | Changes whenever any entry changes, and only then. Its form is the Printer's choice: a client compares it only for equality. |
| `slots[]` | array | yes | One entry per slot with inventory; `[]` when no slot has any. A slot with no entry has no inventory, and a client clears the record it holds for it. On a Printer with more than 15 tools, only slots that the report lists in `ams` and `vir_slot` have an entry. |
| `slots[].ams_id`, `slots[].slot_id` | integer | yes | The slot address. |
| `slots[].spool_id` | integer or string | no | The spool's id in the inventory the Printer uses: an integer, or a string of 1–64 characters from `[A-Za-z0-9._:-]`. |
| `slots[].remaining_weight_g` | integer | no | Grams left, ≥ 0, multiple of 5. |
| `slots[].initial_weight_g` | number | no | Net weight of a full spool, > 0. |
| `slots[].remaining_source` | string | no | Where the remaining weight comes from: `afc`, `spoolman`, `manual`, `estimate` or `rfid`. |

The percentage of filament left is the tray's `remain` ([Trays](#trays-amsamstray-and-vir_slot)).

Example for the 4-slot box above, where slots 0 and 1 have inventory and slot 2, slot 3 and the external slot have none:

```json
{
  "filament_state": {
    "filament_schema": "orca.filament.v1",
    "revision_hash": "sha256:9ba734e5ddf6543b",
    "slots": [
      { "ams_id": 0, "slot_id": 0, "spool_id": 42, "remaining_weight_g": 640, "initial_weight_g": 1000, "remaining_source": "spoolman" },
      { "ams_id": 0, "slot_id": 1, "spool_id": "lot-2026.11:7", "remaining_weight_g": 215, "remaining_source": "manual" }
    ]
  }
}
```

## Topology

`capabilities.topology`, in the `info.get_capabilities` reply ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)), describes the hardware: the tools, how they move, the units, and which tools each unit can feed. It says what the printer is, not which firmware object stands behind each part. What changes while the printer runs is in status: each tool in `device.extruder` and `device.nozzle` ([Tool status](04-status-reporting.md#tool-status), [Nozzle status](04-status-reporting.md#nozzle-status)), each unit's trays and climate in `ams`, and each external slot in `vir_slot`. An absent field means unknown.

| Field | Type | Required | Description |
|---|---|---|---|
| `topology_schema` | string | yes | `"orca.topology.v1"`. |
| `structure_hash` | string | yes | A hash of the block ([`structure_hash`](#structure_hash)). |
| `tools[]` | array | no | One entry per tool, every tool listed, on a Printer with more than 15 tools too. |
| `tools[].id` | string | yes | `"T0"`, `"T1"`, …, as the Printer numbers its tools, 0 to *n* − 1. |
| `tools[].filament_sensor` | boolean | no | `true` when the tool has a filament sensor. |
| `tools[].part_fan` | boolean | no | `true` when the tool has its own part-cooling fan, `false` when it has none; absent means unknown. A client offers fan index 1 of [`print.set_fan`](05-commands.md#printset_fan) unless the current tool's `part_fan` is `false`. |
| `motion.kind` | string | no | `single`: one tool. `idex`: two independent carriages. `toolchanger`: a toolchanger. `multi_tool`: several tools on one carriage. |
| `motion.carriages` | integer | no | `2` when `kind` is `idex`. |
| `material_units[]` | array | no | The units ([Units](#units)). `[]` means the Printer has none. |

Slot records come from `ams` and `vir_slot`; what each unit is, and which tools each slot reaches, come from the topology. Like the rest of the manifest, the topology holds for the connection, except that a client reads it again when status advertises another `structure_hash`.

### `structure_hash`

`structure_hash` is `"sha256:"` followed by 16 lower-case hex digits, a hash of the topology block computed as [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) defines. The Printer sends the same value in two places: in the manifest's `capabilities.topology`, and at the top level of the `print` object in status, as part of the slot group ([The slot group](#the-slot-group)). It changes whenever the topology does, for example when a unit is plugged in, moved to another tool or removed, or an id is reused ([Units](#units)).

A client compares the hash of the manifest it holds with the latest one status advertised:

- It keeps at most one `info.get_capabilities` request in flight. It sends one when status advertises a hash its manifest does not carry, and again after a failed request or a reply whose hash differs from the latest one status advertised, so it always ends with the manifest for the latest hash.
- While the hashes differ, it shows slots but offers no load, unload, RFID read, drying, calibration or mapping, and it shows a status unit its manifest does not list too, without controls. It resumes when a manifest with the matching hash arrives, and a unit plugged in, moved or removed then shows as that manifest describes it.
- No command carries `structure_hash`. A command sent in the moment before a client sees a new hash can reach a unit that took a reused id; a Printer refuses a slot that cannot reach the named tool.

The hash covers `capabilities.topology` only: a change elsewhere in the manifest takes effect at the next connection ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)).

## Implementation checklist

- [ ] Address every slot as `(ams_id, slot_id)`: external slots as `ams_id = 255 − tool`, `slot_id = 0`, with one `vir_slot` entry per tool, `id` `"255"`, `"254"`, …; send no slot masks, flat index, `ams.ams[].info`, `tray_now` or `tray_tar`.
- [ ] A Printer without a box: report `ams` with an empty `ams[]`, `material_units` `[]` and the external slots, and support slot edits on them.
- [ ] Describe every unit in `material_units[]` with `ams_id`, `sn` when it has one, `model`, `lane_count`, `feeds`, `lane_feeds` where its lanes go to different tools, `dryer`, `dry_temp_min` and `dry_temp_max` with `dryer` `true`, and `rfid`. Keep each unit's id for its serial, within 0–239; give each unit 1–64 lanes, and report at most 64 box slots in all, configured units included.
- [ ] Send the slot group (`ams`, `vir_slot`, `structure_hash`, and `filament_state` if you report inventory) whole in every full snapshot and in every diff that changes any part of it.
- [ ] Use the exact JSON types: string ids, string temperatures in status, `RRGGBBAA` colours, 16-digit `tag_uid`.
- [ ] Report an empty configured slot with empty `tray_type`/`tray_info_idx`, `"00000000"` colour and a zero `tag_uid`; keep it listed.
- [ ] Send the topology's `structure_hash` in status, and change it whenever the topology changes.
- [ ] Store and echo back `tray_info_idx` verbatim; report Orca `filament_id`s (or an empty id plus `tray_type`) for materials learned on the Printer.
- [ ] Advertise `filament_slots`, `fms` and `filament_mapping` truthfully in `info.get_capabilities`, and list only commands you accept.
- [ ] Implement `print.ams_filament_setting`: address by `ams_id`/`slot_id`, ignore `tray_id`, clear on empty type + id (and report the cleared slot with colour `"00000000"`, not the request's colour), persist, reply (SHOULD) with the complete slot as stored, named by `ams_id` and `slot_id`, then publish status; `result` −19 for bad input, −4 for storage failure, with no slot fields in a failure reply.
- [ ] If you advertise `filament_mapping`: validate every entry, refuse one whose slot cannot reach its `extruder_id` or that names no tool for a slot that reaches several, refuse while a job is in progress (`PREPARE`, `RUNNING`, `PAUSE`, `SLICING`), apply the whole map atomically with the start, keep it job-scoped, clear it at the end of the job, and never start with the map dropped.
- [ ] If you implement loading: accept `print.ams_change_filament` with `extruder_id` (`slot_id` 255 = unload of that tool; `ams_id` 255 − *n* + `slot_id` 0 = tool *n*'s external spool), refuse a slot that cannot reach the tool, never rely on `curr_temp` and `tar_temp` for safety, give `soft_temp` in a `-2` or `-4` that refuses a load because the filament would soften, and keep each tool's `snow`, `star` and `spre` in `device.extruder` current.
- [ ] If you list `print.ams_filament_drying`: accept it for every unit with `dryer` `true`; refuse with −19 a unit without a dryer, a `temp` outside its range, a `duration` outside 1 to 24 and a start the unit cannot make; ignore `humidity` and `close_power_conflict`; report `dry_status` for each such unit, and `dry_sub_status`, `dry_setting` and `dry_sf_reason` while they hold anything.
- [ ] If you report `ams_status`: `main` 1 and the loading bits of `device.extruder.state` from accepting a load or an unload until it ends; a step's `sub` only when you can see it, else `0x09`.
- [ ] With more than 15 tools: report tool 0's external slot alone and only the units that reach tool 0, with a switched unit's `tool_now` only while it is 0; list every tool and unit in the manifest; refuse any `extruder_id` other than 0, and any mapping entry whose slot cannot reach tool 0, whether or not it names a tool.
- [ ] Refuse with `result` −19 an address that names no configured slot, a filament command you do not support, and a non-empty `filament_mapping` you do not advertise.
- [ ] If you report spool inventory: send `filament_state` in every report of the slot group, with an empty `slots[]` when no slot has any.
