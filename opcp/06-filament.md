# Filament system

Part of the [Orca Printing Communication Protocol](README.md) specification.

The filament system tells the Slicer what material sits in every place the Printer can feed from: one external spool per tool, and the slots of any multi-material boxes (AMS, MMU, AFC and similar feeders). It also lets the Slicer edit those records, load and unload filament, and bind the filaments of a sliced job to physical slots when a print starts. A Printer needs this part of the protocol as soon as a Slicer should show its spools, copy them into a project, or map a multi-material print onto its slots. This is level 5 of [What a printer has to implement](README.md#what-a-printer-has-to-implement): a Printer that implements it, including one with no multi-material hardware at all, reports one external slot per tool. A Printer below level 5 reports no filament at all: a Slicer then shows only an empty placeholder spool holder for each tool, with no record to copy or map.

Filament state travels in the slot group of `print.push_status`: the `ams` and `vir_slot` keys. What each unit is, and which tools it can feed, is in the topology, which the capability manifest carries. This chapter defines those objects, the slot addressing rules, the capability gating of the filament commands, the per-print `filament_mapping` field and the topology.

## What a Printer must do

1. MUST, once you implement this level, report the slot group in every full snapshot, with an `ams` object and one `vir_slot` entry per tool, also without a multi-material unit; a Printer with more than 15 tools reports tool 0's `vir_slot` entry alone ([A Printer without a multi-material unit](#a-printer-without-a-multi-material-unit), [Delivery rules](#delivery-rules), [Slot identity](#slot-identity)).
2. MUST address every slot as `(ams_id, slot_id)`: tool *n*'s external slot is `(255 − n, 0)`, and every unit has an `ams_id` from 0 to 239, kept for its serial, and 1 to 64 lanes, with at most 64 box slots in all ([Slot identity](#slot-identity), [Units](#units)).
3. MUST send every filament field with exactly the JSON type its table gives, including the ids and temperatures that are strings ([Delivery rules](#delivery-rules)).
4. MUST send the slot group whole in every report that carries any of its keys ([The slot group](#the-slot-group)).
5. SHOULD report empty, unknown and unconfigured slots in the defined forms, and keep a configured slot listed while it is empty or its contents are unknown ([Empty, unknown and unconfigured slots](#empty-unknown-and-unconfigured-slots)).
6. MUST store `tray_info_idx` verbatim and report it back unchanged ([Filament identity](#filament-identity)).
7. SHOULD report the Orca `filament_id`, or an empty id with the correct `tray_type`, for material you learn by yourself ([Filament identity](#filament-identity)).
8. MUST report `support_filament_slots`, `support_fms`, `support_filament_mapping` and `support_remote_dry` truthfully ([Capability advertisement](#capability-advertisement)).
9. SHOULD report `support_filament_slots` `true` also without a box, so that the spool holder can be recorded ([A Printer without a multi-material unit](#a-printer-without-a-multi-material-unit)).
10. MUST, when you report `support_filament_slots` `true`, accept slot edits through `print.ams_filament_setting`: address by `ams_id`/`slot_id`, ignore `tray_id`, persist the record, reply (SHOULD) with the complete slot as stored, then publish the new status ([Slot editing](#slot-editing)).
11. MUST, if you advertise `filament_mapping`, apply the map atomically with the start and for that job only, on `print.project_file` and `print.gcode_file`, and refuse an entry whose slot cannot reach the tool it names, or that names no tool for a slot that reaches several ([Per-print filament mapping](#per-print-filament-mapping)).
12. MUST, if you load filament, accept `print.ams_change_filament` with the tool in `extruder_id`, refuse a slot that cannot reach that tool, never rely on its `curr_temp` and `tar_temp` for safety, and keep each tool's slot fields in `device.extruder` current ([Loading, unloading and box control](#loading-unloading-and-box-control), [Active slot](#active-slot)).
13. MUST refuse with `result` −19 an address that names no configured slot, a filament command you do not support, and a non-empty `filament_mapping` while you do not report `support_filament_mapping` `true` ([Slot identity](#slot-identity), [Box control](#box-control-and-maintenance-commands), [Mapping rules](#mapping-rules)).
14. MUST describe every unit in the manifest topology's `material_units[]`, a unit that dries with its drying temperature range, and publish the new manifest whenever the topology changes, before the first status report that reflects the change ([Units](#units), [Topology changes](#topology-changes)).
15. MUST, if you report `ams_status`, keep its `main` at 1, and the loading bits of `device.extruder.state` set, from accepting a load or an unload until the change ends ([Filament change progress](04-status-reporting.md#filament-change-progress)).
16. MUST, when you report `support_remote_dry` `true`, accept `print.ams_filament_drying` for every unit whose topology entry has `dryer` `true`, refuse with `result` −19 a `temp` outside that entry's `dry_temp_min` to `dry_temp_max`, and report each such unit's drying in its `ams.ams[]` entry ([`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit)).
17. MUST, when a unit reports topology `zones[]`, give every zone a unique `zone_id` in its parent unit and slots belonging to the parent unit below its `lane_count`; a dryable zone's optional `dry_temp_min`/`dry_temp_max` override the parent unit's range and inherit it when omitted; dryable zones MUST NOT overlap, while sensor-only zones may cover multiple lanes or ambient sensing ([Drying zones](#drying-zones)).
18. MUST, when you report `support_zone_drying` `true`, accept `print.ams_zone_drying` for every topology zone with `dryer` `true`, address starts and stops to that zone alone, refuse invalid ownership, temperature, state or conflicts with `result` −19, and report `zone_info` with the whole slot group and no averages ([Drying zones](#drying-zones), [`print.ams_zone_drying`](#printams_zone_drying--dry-a-unit-zone)).

## Slot identity

Every slot has a two-part address `(ams_id, slot_id)`. The same address is used in every command, reply and status field that names a slot: status reports, `print.ams_filament_setting`, loads and unloads, RFID reads, calibration and per-print mapping entries.

| Term | Definition |
|---|---|
| Tool | An independent hotend. Tools are numbered 0 to *n* − 1 in the same order as the G-code tool numbers. A Printer reports at most 15 tools ([Tool status](04-status-reporting.md#tool-status)). |
| External slot | The spool holder of a tool (no box). Tool *n*'s external slot is `ams_id = 255 − n`, `slot_id = 0`; a receiver ignores `slot_id` for `ams_id` 241..255, except that in `snow`, `star` and `spre` a `slot_id` of `0xFF` marks none, whatever the `ams_id` ([Active slot](#active-slot)). Tool 0 → 255, tool 1 → 254, tool 2 → 253, … down to 241 for tool 14. `ams_id` 240, a sixteenth tool's, stays unused. |
| Virtual tray id | The external slot's id in status: the string `"255"`, `"254"`, … (the same number as its `ams_id`). |
| Box | A multi-material unit: a multi-slot material source (AMS, MMU, AFC unit). A box has a numeric `ams_id` from 0 to 239 that is unique on the Printer and kept for the unit; ids may be sparse. It reaches the tools its topology entry names ([Units](#units)). |
| Box slot | `(ams_id, slot_id)` with `slot_id` = 0 .. `lane_count` − 1 inside the box, at most 63. |

`device.extruder`'s `snow`, `star` and `spre` pack the same pair as `(ams_id << 8) | slot_id` ([Active slot](#active-slot)). No field numbers a slot with a single flat index, and no bit mask lists units or slots: a unit or tray listed in status is present. A Printer sends no `ams_exist_bits`, `tray_exist_bits`, `tray_read_done_bits`, `tray_reading_bits`, `tray_is_bbl_bits`, `ams.ams[].info`, `ams.tray_now` or `ams.tray_tar`, and it ignores `target` and `tray_id` wherever a client sends them, addressing the slot by `ams_id` and `slot_id`. These packed representations remain forbidden in status ([Canonical status fields](04-status-reporting.md#canonical-status-fields)).

A unit has 1 to 64 lanes, so `slot_id` never reaches the 255 that marks an unload or the `0xFF` that means "nothing" in `snow`. A Printer reports at most 64 box slots in all. The cap is sized by an estimate, not a bound: serialized without whitespace, the full report of a 15-tool Printer with 64 box slots comes to about 15 KiB when every tray carries only its required fields, and to about 39 KiB when every tray also carries an RFID spool's metadata. What binds a Printer is that every report fits 64 KiB ([`print.push_status`](04-status-reporting.md#printpush_status)), whatever its trays carry.

An address that names no configured slot (an unknown `ams_id`, a `slot_id` beyond the box's slot count, or a tool the Printer does not have) is invalid everywhere and is refused with `result` −19.

A Printer with more than 15 tools reports as a single-tool Printer ([Tool status](04-status-reporting.md#tool-status)): one `vir_slot` entry, `"255"`, and in `ams.ams[]` only the units with at least one lane that reaches tool 0, each with all its trays. Its topology still lists every tool and every unit, because the topology describes the hardware, and a client offers only the slots that reach tool 0. A unit it reports that sits behind a switch carries `tool_now` only while the switch routes it to tool 0, and leaves `tool_now` out while it feeds another tool. A client still offers the unit's lanes that reach tool 0, whatever its route: a load into tool 0 routes the switch there ([Loading, unloading and box control](#loading-unloading-and-box-control)). The Printer refuses with `result` −19 any `extruder_id` other than 0, in a load, an unload or a mapping entry, and a mapping entry whose slot cannot reach tool 0, whether or not it names a tool.

## Status model

Filament state is not a message of its own. It travels inside `print.push_status` on the report topic as the slot group, top-level keys of the `print` object: `ams` (boxes and their slots) and `vir_slot` (external slots). Status names a unit or a tool only by its id; what each one is comes from the manifest's topology ([Topology](#topology)). Which slot each tool holds is in `device.extruder` ([Active slot](#active-slot)). This section starts with a Printer that has no box, then adds boxes and a second tool.

### A Printer without a multi-material unit

The simplest Printer has one tool and a spool holder. It still takes part:

- It reports `ams` with `"ams": []` and one `vir_slot` entry per tool, and its manifest's topology has `material_units` `[]` ([Example: single tool, no box](#example-single-tool-no-box)). Sending the empty `ams` object lets the Slicer clear any boxes it remembered.
- It SHOULD report `support_filament_slots` `true` and accept `print.ams_filament_setting` for `ams_id` 255 (and 254 … for further tools), so users can record what is on the spool holder and sync it ([Slot editing](#slot-editing)).
- It advertises `fms: false` and `filament_mapping: false` unless it implements them; the Slicer never sends `filament_mapping` to a Printer that reports no box.

### Delivery rules

- A Printer that reports any filament slot, its spool holder included, implements level 5, and every full snapshot it sends (`msg` 0, for example the reply to `pushing.pushall`) MUST carry the slot group ([The slot group](#the-slot-group)). A Printer below level 5 sends neither `ams` nor `vir_slot`.
- A differential frame (`msg` 1) carries the slot group only when something inside it changed, and then MUST carry the whole group: every unit with every tray and every external slot. A receiver replaces each key of the group whole ([The slot group](#the-slot-group)), so a unit, a tray or a spool holder missing from a report of the group is gone, also when a Printer moves to the one-tool report of more than 15 tools ([Slot identity](#slot-identity)).
- After a slot record changes (by any means) the Printer SHOULD publish the new slot group promptly; the Slicer relies on the status frame, not on the command ack, to update the slot.
- The types in the tables below are REQUIRED, including the numbers sent as strings. The Slicer does not convert a field of the wrong JSON type (a number where a string is expected, or the reverse). Such a field in `ams` can stop it reading the slot group there, so the units, trays and external slots after it are not updated from that report; such a field in a `vir_slot` entry makes it drop that entry.

### The slot group

`ams` and `vir_slot` form one group at the top level of the `print` object.

- A report that carries any key of the group carries the whole group: every full snapshot of a level-5 Printer, and every diff in which anything in the group changed.
- The group is an exception to the key-by-key merge of [Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs): a receiver replaces each key of the group whole, and never merges inside `ams`. A key the new report leaves out, such as `ams.cfs` after a feeder is removed, is gone. The receiver's copy of the group therefore always comes from one report: a missed diff leaves it stale until the next report that carries the group, never mixed. A diff for one slot's change is the size of the whole group.
- The group reports on the hardware the manifest's topology describes ([Topology](#topology)): every unit in `ams.ams[]`, and every tool its lanes reach, has an entry in the topology the Printer last sent ([Topology changes](#topology-changes)).
- A Printer below level 5 sends neither `ams` nor `vir_slot`.

### Status flow

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: pushing.pushall
    Slicer->>Printer: info.get_capabilities
    Printer-->>Slicer: print.push_status msg=0 (the whole slot group)
    Printer-->>Slicer: manifest: the flags and the topology
    Note over Printer: a slot record changes
    Printer-->>Slicer: print.push_status msg=1 (the whole slot group)
    Note over Slicer: each key of the group replaced whole:<br/>units, trays and spool holders it leaves out are gone
    Note over Printer: a unit is plugged in
    Printer-->>Slicer: info.get_capabilities, no sequence_id (the new manifest)
    Printer-->>Slicer: print.push_status msg=1 (slot group with the new unit)
    Note over Slicer: the new unit shows as the new topology describes it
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
| `cols` | array of strings | no | Manual multi-colour spool colours, one `RRGGBBAA` per colour. Status reads historical and unknown values permissively; new writes pair it with `ctype` under `support_manual_multicolor`. |
| `ctype` | integer | no | Multi-colour type in status: `0` gradient, `1` segmented, `2` single. Historical or unknown values remain valid readback and do not invalidate the record. New writes use `0`, `1` or `2` and pair it with `cols`. |
| `tray_sub_brands`, `tray_weight`, `tray_diameter`, `tray_temp`, `tray_time`, `bed_temp`, `bed_temp_type`, `tray_uuid`, `xcam_info` | string | no | Spool metadata, shown for RFID spools. |
| `k`, `n` | number | no | Pressure-advance values of the slot. |
| `cali_idx` | integer | no | Selected calibration record, `-1` for none. |
| `tray_slot_placeholder` | any | no | Its presence marks a synthetic placeholder slot. A Printer MUST NOT send it for a real slot. |

An unknown tray carries `id` and may also carry `rfid_state`; every other tray object carries the required fields ([Empty, unknown and unconfigured slots](#empty-unknown-and-unconfigured-slots)). Status accepts a permissive `ctype` integer, including historical `1` with a single colour and unknown values, so existing records stay valid; the controlled write rules are in [`print.ams_filament_setting`](#printams_filament_setting--write-a-slot-record).

### Example: single tool, no box

A Printer with one hotend and a spool of PETG on its holder. Its manifest's `capabilities.topology` lists the one tool and no unit.

```json
{
  "topology": {
    "tools": [ { "id": "T0", "part_fan": true } ],
    "material_units": []
  }
}
```

Its status, with other `push_status` fields trimmed:

```json
{
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "30001",
    "gcode_state": "IDLE",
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
| Configured, nothing loaded | tray with `tray_type` `""`, `tray_info_idx` `""`, `tray_color` `"00000000"`, `tag_uid` all zeros | empty: nothing to load or map |
| State not known | tray object with only `id`, or only `id` and `rfid_state` | unknown: not mappable until reported |
| Not configured | no tray entry | not selectable or mappable |

A tray that lacks either `tray_type` or `tray_info_idx` is treated as "no material information". Send both in every tray object but an unknown one, empty when nothing is loaded. A slot counts as empty only when `tray_color` and `tag_uid` are all zeros as well; any other colour (for example the `"FFFFFF00"` of a clearing request) makes its contents unknown.

### The `ams` object

| Field | Type | Required | Description |
|---|---|---|---|
| `ams` | array of unit objects | yes | One entry per box present now, in any order. `[]` when the Printer has no box. The presence of `ams.ams` is what makes the Slicer parse the rest of this object. |
| `insert_flag`, `power_on_flag`, `calibrate_remain_flag` | boolean | no | Box behaviour settings (see `print.ams_user_setting`). |
| `version`, `cali_stat` | integer | no | Box firmware state. |
| `cfs` | array of integer | no | The steps of a filament change that the Printer runs, in the order it runs them, each as its `sub` code from `0x02` to `0x08`, which a client lists; `ams_status` marks the one running ([Filament change progress](04-status-reporting.md#filament-change-progress)). A Printer without the corresponding hardware omits this and the two rows above. |
| `backup_groups` | array of object | no | Interchangeable refill candidate groups, one per tool; `[]` clears all groups. Each group has at least two unique present, configured, reachable slots. Candidates are unordered hints, grant no commands and are not job mapping. The existing `support_filament_backup` flag and `auto_switch_filament` option control refill ([Backup groups](#backup-groups)). |
| `backup_groups[].tool_id` | string | yes | Tool id `"T0"`, `"T1"`, … that the candidate slots feed; unique within `backup_groups`. |
| `backup_groups[].slots` | array of SlotRef | yes | At least two unique present, configured slots that can reach `tool_id`; order is not significant. |
| `backup_groups[].slots[].ams_id` | integer | yes | Unit id `0`–`239`, or `255 − n` for tool *n*'s external slot. |
| `backup_groups[].slots[].slot_id` | integer | yes | Slot within the unit, below its `lane_count`; `0` for an external slot. |

### Units

A unit is described in two places, linked by its `ams_id`. `ams.ams[]` in status lists the units present now, with what is in them; `material_units[]` in the manifest's topology ([Topology](#topology)) says what each unit is and which tools it can feed. Every unit in `ams.ams[]` has a topology entry with the same `ams_id`. A unit the topology lists and `ams` does not is absent now, or, on a Printer with more than 15 tools, not reported because none of its lanes reaches tool 0 ([Slot identity](#slot-identity)). When a unit is unplugged, a Printer may keep its entry, so that status shows it absent, or send a topology without it ([Topology changes](#topology-changes)).

Each unit in `ams.ams[]`:

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string (decimal) | yes | The box's `ams_id`, e.g. `"0"`, the same as its topology entry's. |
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
| `dry_fan1_on` | boolean | no | Drying fan 1: `true` when on, `false` when off; omit when the fan is unavailable or its state is unknown. `null` is not a valid value. |
| `dry_fan2_on` | boolean | no | Drying fan 2: `true` when on, `false` when off; omit when the fan is unavailable or its state is unknown. `null` is not a valid value. |
| `zone_info` | array of object | no | Per-zone status linked to the parent unit's topology `zones[]` by `zone_id` ([Drying zones](#drying-zones)). Each entry has required `zone_id` and the shared optional drying and sensor fields. The array is part of the unit and travels whole with the slot group; omitting a zone drops its state when the group is replaced. No packed zone `info` is allowed. |

`dry_fan1_on` and `dry_fan2_on` are named telemetry fields for the unit's drying fans, not bits packed into a unit `info` object: `true` means on, `false` means off, and absent means the fan is unavailable or its state is unknown. The AMS mask and unit `info` prohibitions remain in force ([Canonical status fields](04-status-reporting.md#canonical-status-fields)), and zone telemetry is reported in named `zone_info[]` fields rather than packed zone `info`. Additional extension state belongs under `print.extensions.<name>`, not in unit `info` or packed vendor fields ([Extensions](12-versioning.md#extensions)).

Vendor-private AMS and controller aliases such as `ams_new_version_number`, `ahb_new_version_number`, `mc_print_stage`, `mc_print_sub_stage`, `hw_switch_state`, `link_th_state`, `link_ams_state`, `mess_production_state` and top-level backup filament are not canonical status fields. Their canonical homes, where they exist, are `info.get_version` modules, the stage fields, tool `device.extruder.info[].info` bits 16/1 for `hw_switch_state`, `device.links[]` for toolhead and material-unit link states, `device.firmware.build_channel` for the firmware channel and the empty-only `device.extruder.info[].filam_bak`; manual multi-colour metadata uses `cols` and `ctype` on slot records under `support_manual_multicolor`, material capacity uses `capabilities.limits`, and backup candidates use `ams.backup_groups` ([Canonical status fields](04-status-reporting.md#canonical-status-fields)).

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
| `zones` | array of zone objects | no | Drying and sensor zones of the unit ([Drying zones](#drying-zones)). Optional; a unit without zones has none. |
| `rfid` | boolean | yes | The unit reads spool tags. |
| `environment.humidity_sensor` | boolean | no | The unit measures humidity; absent means unknown. |

A box slot reaches the tool of its lane's `lane_feeds` entry, or, when the unit has no `lane_feeds`, every tool in `feeds`. An external slot reaches its own tool only. A unit behind a switch reports the tool it is routed to now in status, as `tool_now`, which a Printer with more than 15 tools sends only for tool 0 ([Slot identity](#slot-identity)). Loads, unloads and mapping entries name their tool, and a Printer refuses with `result` −19 a slot that cannot reach it ([Loading, unloading and box control](#loading-unloading-and-box-control), [Mapping rules](#mapping-rules)).

The Printer assigns the ids:

- A unit keeps its `ams_id` for its serial. The Printer remembers each serial's id while the unit is plugged in and after, so a unit re-plugged, moved to another tool or swapped with another keeps its id. A new serial takes the lowest id that is not reserved.
- A configured unit without a serial reserves the id its configuration gives.
- When all 240 ids are reserved, the Printer forgets the serial it saw least recently among the units not connected now, and reuses its id. It never takes the id of a connected unit.
- A Printer reports at most 64 box slots in all, counting each configured unit whether it is connected or not. A unit that would take it past 64 is not reported, in the topology or in `ams`, and the Printer tells the user through its own interface. Every unit has a lane, so the units present or configured hold at most 64 ids, and at least 176 of the 240 are always free or held by an absent unit with a serial: the ids cannot run out.
- When the units the topology describes change, for example a unit plugged in or moved, or an id reused, the Printer publishes the new manifest before status shows the change ([Topology changes](#topology-changes)). An id names the same unit for as long as its topology entry carries the same `sn`: an entry whose `sn` differs from the one the id had before describes another unit.

The manifest topology of a four-tool toolchanger: unit 0 is a 4-slot box on tool 0 that dries filament at 45 to 65 °C, unit 1 a 9-slot box on tool 2, and unit 2 a 4-slot box whose lanes 0 and 1 go to tool 1 and lanes 2 and 3 to tool 3.

```json
{
  "topology": {
    "tools": [ { "id": "T0" }, { "id": "T1" }, { "id": "T2" }, { "id": "T3" } ],
    "material_units": [
      { "ams_id": 0, "sn": "SN-A0017", "model": "Dryer Box 4", "lane_count": 4, "feeds": ["T0"], "dryer": true, "dry_temp_min": 45, "dry_temp_max": 65, "zones": [
        { "zone_id": 0, "zone_slots": [0, 1, 2], "dryer": true, "humidity_sensor": true },
        { "zone_id": 1, "zone_slots": [3], "dryer": true, "dry_temp_min": 50, "dry_temp_max": 65 },
        { "zone_id": 2, "zone_slots": [0, 1, 2, 3], "dryer": false, "humidity_sensor": true }
      ], "rfid": true },
      { "ams_id": 1, "model": "Box 9", "lane_count": 9, "feeds": ["T2"], "dryer": false, "rfid": false },
      { "ams_id": 2, "model": "Box Turtle", "lane_count": 4, "feeds": ["T1", "T3"], "lane_feeds": ["T1", "T1", "T3", "T3"], "dryer": false, "rfid": false }
    ]
  }
}
```

Its `ams` lists the trays of each unit present under the same ids, nine for unit 1, and `vir_slot` one external slot per tool, `"255"` to `"252"`.

### Backup groups

`ams.backup_groups[]` is optional status telemetry of interchangeable refill candidates. Each entry names `tool_id` and `slots`; slots are unique present, configured `SlotRef` addresses that can reach that tool, at least two per group, with one group per tool. The order of groups and slots carries no priority. A group or slot candidate grants no command, does not define a fallback order, and is never job mapping or a `filament_mapping` substitute. `ams.backup_groups` `[]` clears all groups; because it is part of the whole slot group, a report that omits it or leaves a group out also drops that candidate state.

The existing capability flag `support_filament_backup` and standing print option `auto_switch_filament` ([`print.print_option`](05-commands.md#printprint_option)) control automatic refill; backup groups only describe candidates for it. Whether the Printer reports them is optional, and a client shows them without inferring refill behaviour.

### Drying zones

A unit may divide its lanes into drying or sensor zones in the manifest's `capabilities.topology.material_units[].zones[]`. Zones are hardware of the parent unit: their slots belong to that unit, and a zone's readings and drying state are reported in status under the same unit's `zone_info[]`. A unit without `zones[]` uses only its unit-level drying fields.

Zone topology entries have these fields:

| Field | Type | Required | Description |
|---|---|---|---|
| `zone_id` | integer | yes | The zone's number in its parent unit, `0` or more, unique within that unit. A unit keeps a zone's id for as long as it knows the zone. |
| `zone_slots` | array of integer | yes | The parent unit's lanes in the zone, each `0` to `63` and below the unit's `lane_count`, each value once. A sensor-only zone may cover multiple lanes or be empty for ambient sensing. No fixed zone width is assumed; a zone may hold any number of the unit's lanes. |
| `dryer` | boolean | yes | The zone can dry filament. A dryable zone's parent unit has `dryer` `true`, and dryable zones of the same unit MUST NOT share a slot. Sensor-only zones, with `dryer` `false`, are not subject to the dryable-overlap rule and may cover multiple lanes or ambient sensing. |
| `dry_temp_min`, `dry_temp_max` | integer | no | The zone's lowest and highest drying temperature, °C, as optional overrides of the parent unit's `dry_temp_min` and `dry_temp_max`; an omitted bound inherits the unit's value. A Printer refuses a start outside the effective range. |
| `humidity_sensor` | boolean | no | The zone measures humidity; absent means unknown. |

Each entry of `ams.ams[].zone_info[]` reports one topology zone of its parent unit:

| Field | Type | Required | Description |
|---|---|---|---|
| `zone_id` | integer | yes | The topology zone of the parent unit this entry describes. Each zone id appears at most once in the unit's `zone_info[]`. |
| `temp` | string (decimal °C) | no | Zone temperature. |
| `humidity` | string | no | Humidity level, `"1"` (wettest) to `"5"` (driest), as for the unit. |
| `humidity_raw` | string | no | Relative humidity, percent. |
| `dry_time` | integer | no | Remaining drying time, minutes. |
| `dry_status` | integer | no | The zone's drying: `0` off, `1` checking, `2` drying, `3` cooling down after drying, `4` stopping, `5` failed, `6` the heater runs out of control and the zone cannot stop it. |
| `dry_sub_status` | integer | no | While `dry_status` is `2`: `1` heating, `2` dehumidifying. Absent means `0`, neither. |
| `dry_setting` | object | no | The drying that runs: `dry_filament` (string, the filament type), `dry_temperature` (integer, °C) and `dry_duration` (integer, hours). |
| `dry_sf_reason` | array of integer | no | Why the zone cannot start drying now; the reasons are those of [`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit). Absent or `[]` when it can. |

A zone's optional fields have the same JSON types and meanings as the unit-level drying and climate fields, and share their definitions. `zone_info` is an array in the unit and travels with the whole slot group: every report of the group replaces `ams` whole, so a zone entry the new report omits is gone, and a zone's state is never merged field by field. A zone reports named fields directly; no packed zone `info` object is sent. Zone slots are validated against the parent unit: each belongs to that unit below its `lane_count`, and two zones with `dryer` `true` MUST NOT overlap. Sensor-only zones may overlap and may cover multiple lanes.

A zone's optional `dry_temp_min` and `dry_temp_max` override the parent unit's range; when omitted the zone inherits the unit's bound, so identical repeated ranges are unnecessary. Drying fans are physical to the unit and are reported once in the unit-level `dry_fan1_on` and `dry_fan2_on` fields, not repeated in `zone_info[]`. The unit-level drying fields in `ams.ams[]` and the per-zone fields in `zone_info[]` stay independent; the Printer reports each field where it applies without averaging or synthesizing values from different zones.

### Example: one 4-slot box

One tool fed by box 0, which its manifest's topology describes with `lane_count` 4 and `feeds` `["T0"]`. Slots 0 and 1 hold filament, slot 2 is empty, slot 3 has not been reported yet; the external slot is empty.

```json
{
  "topology": {
    "tools": [ { "id": "T0" } ],
    "material_units": [
      { "ams_id": 0, "model": "Box 4", "lane_count": 4, "feeds": ["T0"], "dryer": false, "rfid": false }
    ]
  }
}
```

Its status:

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

- Per tool, `info[]`'s `snow` (loaded now), `star` (being loaded) and `spre` (loaded before) are integers packed as `(ams_id << 8) | slot_id`. The external spool of tool *n* is `ams_id` `255 − n` with slot `0`, so tool 0's external spool loaded is `65280`. Nothing loaded, or unknown, is 65535 on every tool. A client checks the low byte first: any value whose `slot_id` is `0xFF` is none, whatever its high byte, and only then does it read the high byte as an address.
- Bit 1 of `info[].info` means "filament present in the tool", and is valid only while bit 16 is set, which says the Printer has a current reading.
- While a load or an unload runs, `state` bits 15–18 name the tool it runs on and bit 19 is set. During a load that tool's `star` names the slot being loaded, and during an unload it is 65535. On a tool where no change runs, `star` equals `snow`. The step the change is on is in `ams_status` ([Filament change progress](04-status-reporting.md#filament-change-progress)).

### Example: two tools, a box on each

Tool 0 is fed by a 4-slot box with `ams_id` 0; tool 1 by a 2-slot box with `ams_id` 1. Each tool also has an external slot. Tool 0 has slot 1 of box 0 loaded and a sensor that sees it; tool 1 has its external spool loaded, which it has no sensor to see. Its manifest's topology lists the two boxes and says which tool has a filament sensor.

```json
{
  "topology": {
    "tools": [ { "id": "T0", "filament_sensor": true }, { "id": "T1", "filament_sensor": false } ],
    "material_units": [
      { "ams_id": 0, "model": "Box 4", "lane_count": 4, "feeds": ["T0"], "dryer": false, "rfid": false },
      { "ams_id": 1, "model": "Box 2", "lane_count": 2, "feeds": ["T1"], "dryer": false, "rfid": false }
    ]
  }
}
```

Its status, with other `push_status` fields trimmed. `state` 2 says two tools, tool 0 current, no switch or load running:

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
          { "id": 1, "info": 8, "temp": 25, "spre": 65535, "snow": 65024, "star": 65024, "hnow": 1 }
        ]
      },
      "nozzle": {
        "info": [
          { "id": 0, "diameter": 0.4, "type": "HS01" },
          { "id": 1, "diameter": 0.4, "type": "HS01" }
        ]
      }
    },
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

Tool 0's `snow` 1 is `(0 << 8) | 1`, box 0 slot 1, and its `info` 65546 sets bits 1, 3 and 16: filament present, by a current reading, and a nozzle mounted. Tool 1's `snow` 65024 is `(254 << 8) | 0`, its own external slot, and its `info` 8 leaves bit 16 clear, so whether filament is in the tool is unknown. Each `hnow` names the nozzle mounted on the tool, an entry of `device.nozzle`; these nozzles stay on their tools, so each has its tool's number ([Nozzle status](04-status-reporting.md#nozzle-status)).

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

The manifest flags in `capabilities.flags` of the `info.get_capabilities` reply gate the filament features ([Command gating](04-status-reporting.md#command-gating), [Capability flags](04-status-reporting.md#capability-flags)).

| Flag | Type | Meaning |
|---|---|---|
| `support_filament_slots` | boolean | The Printer stores slot records and accepts `print.ams_filament_setting`. |
| `support_manual_multicolor` | boolean | With `support_filament_slots` `true`, the Printer accepts manual multicolour metadata `cols` and `ctype` on [`print.ams_filament_setting`](#printams_filament_setting--write-a-slot-record) and promises the stored metadata is echoed and reported; `false` unsupported, absent or `null` unknown. |
| `support_fms` | boolean | The Printer bridges physical filament commands (load/unload, box control, RFID refresh, drying stop). |
| `support_filament_mapping` | boolean | The Printer accepts the `filament_mapping` field on `print.project_file` and `print.gcode_file`. |
| `support_remote_dry` | boolean | The Printer accepts unit-wide `print.ams_filament_drying` for every unit whose topology entry has `dryer` `true`; zone drying uses `support_zone_drying`. |
| `support_zone_drying` | boolean | The Printer accepts [`print.ams_zone_drying`](#printams_zone_drying--dry-a-unit-zone) for every topology zone with `dryer` `true`; manifest-only. |

These are mostly independent: a Printer with only external spools typically reports `support_filament_slots: true`, `support_manual_multicolor: false`, `support_fms: false`, `support_filament_mapping: false`. A Printer reports them in the manifest only. The Slicer reads only JSON booleans here, and treats each as `false` until the capabilities reply arrives.

```json
{
  "info": {
    "command": "get_capabilities",
    "sequence_id": "20004",
    "result": 0,
    "protocol_version": "1.1.0",
    "schema_version": "1.1.0",
    "capabilities": {
      "flags": {
        "support_filament_slots": true,
        "support_fms": true,
        "support_filament_mapping": true,
        "support_remote_dry": true
      }
    }
  }
}
```

The example carries only the flags this chapter is about. The rest of the reply, the versions, the other flags and the `topology` that describes the units ([Topology](#topology)), is described in [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities).

### Material capacity

Optional manifest fields under `capabilities` state material capacity separately from slot counts and colour lists ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)).

| Field | Type | Meaning |
|---|---|---|
| `capabilities.limits.max_job_filaments` | integer, 1 or more | Maximum logical materials or filament entries a job may use. It is not a spool colour count, a slot count or a `filament_index` range. A vendor 32-colour capability `true` implies 32 only when this actual limit is 32; `false` does not establish 16. |
| `capabilities.limits.max_slot_colors` | integer, 1 or more | Maximum colours describing one spool. |
| `capabilities.calibration.pa_auto_method` | `standard`, `slot_aware` or null | Portable automatic pressure-advance calibration method: `standard` or `slot_aware`; absent or `null` means unknown. Informational; it does not replace `support_pa_calibration`. |

A client reads these limits from the manifest rather than inferring them from `support_filament_32_colors` or from the number of slots or colours present.

## Slot editing

All commands in this chapter use the `print` namespace and the envelope, `sequence_id` echo and ack/error shapes of [Message envelope](03-message-envelope.md). Failures use a negative `result` and MAY include `reason`; `result` −19 is a validation or capability refusal, and −4 is a firmware or storage failure ([Error model](03-message-envelope.md#error-model)). A load, an unload, a drying or a print start is answered once it was successfully sent to the firmware, and status shows what it did ([Firmware commands](03-message-envelope.md#firmware-commands)).

### `print.ams_filament_setting` — write a slot record

Records what is loaded in one slot. It changes stored metadata only; it never moves filament. Gated by `support_filament_slots`, independent of `support_fms`; a write carrying `cols` and `ctype` additionally requires `support_manual_multicolor` `true`.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_filament_setting"` |
| `sequence_id` | string | yes | Echoed in the reply. |
| `ams_id` | integer | yes | Box id, or `255 − tool` for an external slot. |
| `slot_id` | integer | yes | Slot within the box; `0` for an external slot (ignored there). |
| `tray_id` | integer | no | Field with no meaning in this protocol. The Printer MUST address the slot by `ams_id`/`slot_id` and MUST ignore a `tray_id` it receives. |
| `tray_info_idx` | string | yes | Filament id; `""` together with an empty `tray_type` clears the slot. |
| `tray_type` | string | yes | Material type. |
| `tray_color` | string | yes | `RRGGBBAA`, 8 hex digits. The Slicer sends uppercase, normally with alpha `FF`. On a clear it sends `"FFFFFF00"` when the user clears the slot, and `"FFFFFFFF"` when it clears by itself a slot whose `tray_info_idx` names a user preset it no longer has. With `cols`, matches the first colour. |
| `cols` | array of strings | with `ctype` | Manual multicolour spool colours, each `RRGGBBAA`, paired with `ctype`; requires `support_manual_multicolor` `true`. Gradient `0` and segmented `1` need at least two colours; single `2` needs exactly one. The array length MUST NOT exceed `capabilities.limits.max_slot_colors`. |
| `ctype` | integer | with `cols` | Manual multicolour type: `0` gradient, `1` segmented, `2` single. Paired with `cols`; a pair is required when either is present. |
| `nozzle_temp_min` | integer | yes | °C (a JSON number here, unlike in status). `0` on a clear. |
| `nozzle_temp_max` | integer | yes | °C. `0` on a clear. |
| `setting_id` | string | no | The `setting_id` of the chosen filament preset, `""` when it has none and on a clear. The Slicer always sends it. |

Semantics:

- An empty `tray_type` and an empty `tray_info_idx` clear the slot, whatever the other fields carry: afterwards the slot reports as "configured, nothing loaded", with `tray_color` `"00000000"` and temperatures `"0"`, and previous multicolour `cols`/`ctype` are removed. The colour, multicolour metadata and temperatures of a clearing request are not stored. Clear semantics take precedence over replacement; explicit malformed input fields are still refused before any write.
- Any other write replaces the slot's material, colour, id and temperatures with the request's values.
- A write carrying `cols` or `ctype` MUST carry both and requires `support_manual_multicolor` `true`; a missing pair, `ctype` outside `0`, `1`, `2`, fewer than two colours for gradient/segmented, more than one for single, an invalid `RRGGBBAA`, a `tray_color` that does not match `cols[0]`, or a colour count above `max_slot_colors` is refused with `result` `-19` and no partial write.
- A write without `cols` and `ctype` is a single-colour replacement and removes any previous multicolour metadata from the slot.
- Box slots and external slots follow the same multicolour rules and limits. The stored metadata persists atomically with the rest of the slot record.
- The record MUST persist across Printer restarts and SHOULD be accepted while the motion firmware is busy or disconnected — it is metadata.
- A Printer MUST accept a `tray_type`, `tray_info_idx` or `setting_id` of up to 32 characters made of ASCII letters, digits, space, `-`, `_`, `.` and `+`, and MAY refuse a longer one. It MUST refuse a string holding a control character rather than store it.
- On success the Printer SHOULD reply with the complete slot as it is now stored, in the shape of an echo of the request: `ams_id` and `slot_id` of the stored address, which name the slot alone, so the reply need not echo `tray_id`; and `tray_type`, `tray_info_idx`, `setting_id`, `tray_color`, `nozzle_temp_min` and `nozzle_temp_max` with the values the slot now holds, so a cleared slot replies with empty strings, `"00000000"` and `0`. When the stored slot carries multicolour metadata, the complete reply echoes `cols` and `ctype` as stored; a single-colour or cleared slot omits them. The temperatures are JSON numbers, as in the request. The Printer then publishes the updated `ams` (box slot) or `vir_slot` (external slot) when the record changed.
- A reply MUST NOT carry `ams_id` unless it carries the complete slot, and a failure reply MUST NOT carry `ams_id`. Every subscriber receives every reply ([Reply fields](03-message-envelope.md#reply-fields)), and a client built on Bambu Studio's parser copies the slot fields of an `ams_filament_setting` reply that names a slot by `ams_id` and `tray_id` into its view of that slot, whatever the reply's `result`, up to the first field missing.
- The Slicer does not read the slot from the reply. When the user edits a slot, it shows the chosen colour at once and, for a box slot, holds it through the next few status reports; after that it shows the record as the status reports carry it ([Delivery rules](#delivery-rules)).

| Condition | Result |
|---|---|
| `support_filament_slots` not `true` on this Printer | `result` −19; optional `reason` `"unsupported command"` |
| `ams_id` or `slot_id` missing or not an integer | `result` −19 |
| Address resolves to no configured slot | `result` −19 |
| `cols` or `ctype` without the other, or unsupported `ctype`, wrong colour count for the type, invalid colour, or `tray_color` not matching `cols[0]` | `result` −19 |
| A multicolour write while `support_manual_multicolor` is not `true`, or a colour count above `capabilities.limits.max_slot_colors` | `result` −19 |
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

A multicolour box slot write and its complete stored reply:

```json
{
  "print": {
    "command": "ams_filament_setting",
    "sequence_id": "20049",
    "ams_id": 0,
    "slot_id": 3,
    "tray_info_idx": "OFDSrzZ8",
    "tray_type": "PLA",
    "tray_color": "F72323FF",
    "cols": ["F72323FF", "FFFFFFFF", "1E7F3CFF"],
    "ctype": 0,
    "nozzle_temp_min": 190,
    "nozzle_temp_max": 230
  }
}
```

```json
{
  "print": {
    "command": "ams_filament_setting",
    "sequence_id": "20049",
    "result": 0,
    "ams_id": 0,
    "slot_id": 3,
    "tray_info_idx": "OFDSrzZ8",
    "setting_id": "",
    "tray_type": "PLA",
    "tray_color": "F72323FF",
    "cols": ["F72323FF", "FFFFFFFF", "1E7F3CFF"],
    "ctype": 0,
    "nozzle_temp_min": 190,
    "nozzle_temp_max": 230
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
    Note over Slicer: refused locally unless support_filament_slots is true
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

When a print starts, the Slicer can tell the Printer which slot to use for each filament of the job. The map rides on the start, `print.project_file` or `print.gcode_file`, as the optional array `filament_mapping` and is valid for that job only.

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
    "command": "project_file",
    "sequence_id": "20056",
    "param": "Metadata/plate_1.gcode",
    "file": "Mixed.gcode.3mf",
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
- The map is job-scoped: the Printer MUST NOT write it into slot records and MUST NOT report it in status as `print.mapping`, `print.filament_mapping` or `print.ams_mapping`; mapping appears only in the start request. It replaces any map of a previous job and ends when the job reaches a terminal state (finished, cancelled, failed). A later unmapped start MUST NOT inherit a previous map.
- The Printer MUST apply the map atomically with the start: either the whole map is in force and the print starts, or the start fails, before its reply or after it, and no print starts. Installing the map is part of sending the start: a Printer that installs it through the firmware either waits for the firmware to confirm it, within the reply time, before it sends the start, or sends both together. A request refused before the Printer begins to install the map leaves the map state as it was. After that point a failed request leaves no usable map behind: the Printer clears the map it installed, and when it cannot clear it, or cannot tell whether it is installed, it treats the map as possibly in force until it has cleared it ([Errors](#errors)). A Printer MUST NOT start a mapped print with the map partly applied or silently dropped.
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
| The map could not be applied before the start was sent to the firmware | `result` −4, no start |
| The map and the start were successfully sent to the firmware together, and the firmware could not apply the map | `result` 0, no start |
| An unmapped start arrives while a map of an earlier job may still be in force, and the Printer cannot clear it or cannot verify that it is cleared | `result` −4, no start |
| The start was successfully sent to the firmware, and the firmware refuses it | `result` 0, no start; the Printer clears the map of this start, and leaves the map of a job that is running or was started before it ([Reply](07-files-and-print-jobs.md#reply)) |
| The start was successfully sent to the firmware, and the firmware disconnects or restarts before the outcome is known | `result` 0; the Printer resolves the outcome itself. Until it has, it refuses with `result` −4 every further mapped start, and every unmapped start while a map may still be in force |

```json
{ "print": { "command": "project_file", "sequence_id": "20056", "result": 0 } }
```

```json
{ "print": { "command": "project_file", "sequence_id": "20057", "result": -19, "reason": "filament_mapping address does not resolve to a configured slot" } }
```

```mermaid
sequenceDiagram
    participant User
    participant Slicer
    participant Printer
    participant Firmware
    User->>Slicer: Print (filaments matched to slots)
    Note over Slicer: leave out unused filaments,<br/>refuse if support_filament_mapping is not true<br/>or a used filament has no slot
    Slicer->>Printer: print.project_file {param, file, filament_mapping[]}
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

`print.ams_change_filament` and the box control commands act on the filament hardware. The Slicer sends them only to a Printer that reports `support_fms` `true` ([Capability advertisement](#capability-advertisement)). Unit-wide drying is gated by `support_remote_dry` ([`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit)); zone drying by `support_zone_drying` ([`print.ams_zone_drying`](#printams_zone_drying--dry-a-unit-zone)).

### `print.ams_change_filament` — load or unload

Asks the Printer to physically load a slot into a tool, or to unload a tool. Gated by `support_fms`. The Slicer sends:

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_change_filament"` |
| `sequence_id` | string | yes | |
| `ams_id` | integer | yes | Load: the box of the slot, or `255 − n` for tool *n*'s external slot. Unload: carries no meaning. |
| `slot_id` | integer | yes | Load: the slot within the box, `0` for an external slot. `255` marks an unload. |
| `extruder_id` | integer | yes | Load: the tool to load into. Unload: the tool to unload. |
| `curr_temp` | integer | no | A hint, in °C, from the slot loaded in the current tool. The Slicer always sends it (below). |
| `tar_temp` | integer | no | A hint, in °C, for the filament being loaded. The Slicer always sends it (below). |
| `target` | integer | no | Field with no meaning in this protocol. The Printer ignores it. |

`curr_temp` and `tar_temp` are hints the Slicer derives from the slot records it holds, each the midpoint of a slot's `nozzle_temp_min` and `nozzle_temp_max` as status reports them:

- Load from a box slot: `curr_temp` from the slot loaded in the current tool as the Slicer sees it, whichever tool the load names, `tar_temp` from the target slot; both `-1` when it lacks the record of either slot.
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

A Printer that refuses a load because the filament would soften answers `-19` and says why in `err_code`: `0300D001` when the chamber, or `0700D001` with the box's `ams_id` in its unit byte when the box, is above the filament's softening temperature. It gives that temperature as `soft_temp`, an integer in °C, so that the Slicer can show a notice that names it. The notice does not choose the `result` ([Temperature notifications](14-error-identifiers.md#temperature-notifications)).

A reply refusing a load of PLA because box 0 is too warm:

```json
{ "print": { "command": "ams_change_filament", "sequence_id": "20059", "result": -19, "err_code": 117493761, "soft_temp": 45 } }
```

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    participant Firmware
    Slicer->>Printer: print.ams_change_filament {ams_id, slot_id, extruder_id, curr_temp, tar_temp}
    Printer->>Firmware: heat, unload current filament, load target slot
    Printer-->>Slicer: ack result=0
    Printer-->>Slicer: push_status: ams_status main 1, state bit 19, the tool's star = slot being loaded
    Firmware-->>Printer: load complete
    Printer-->>Slicer: push_status: ams_status main 0, bit 19 clear, the tool's snow = star
```

### Box control and maintenance commands

All are gated by `support_fms`, and are acknowledged with the plain ack. A Printer that receives one of these commands without supporting it MUST answer `result` −19 and MUST NOT acknowledge success.

| Command | Fields the Slicer sends | Meaning |
|---|---|---|
| `print.ams_control` | `param`: `"resume"`, `"reset"`, `"pause"`, `"done"` or `"abort"` (string) | Act on the filament change that runs. `"done"`: the user has seen the filament come out of the nozzle, and the change goes on from `ams_status` `sub` `0x06`. `"resume"`: continue a stalled change, or, at `0x06`, push the filament again and keep waiting. `"abort"`: end the change. A client offers `"done"` and `"resume"` while `sub` is `0x06`. |
| `print.ams_user_setting` | `ams_id`: `-1` (integer, meaning all boxes); `startup_read_option`, `tray_read_option`, `calibrate_remain_flag` (booleans) | Box behaviour settings: read RFID at power-on, read RFID on insertion, estimate remaining filament. The Printer reports the current values back as `ams.power_on_flag`, `ams.insert_flag` and `ams.calibrate_remain_flag`. |
| `print.ams_get_rfid` | `ams_id`, `slot_id` (integers) | Re-read the RFID tag of a slot of a unit whose topology entry has `rfid` `true`; the Printer refuses any other slot, an external slot included, with `result` `-19`. The Printer ignores `tray_id`. The tray's `rfid_state` shows the read ([Trays](#trays-amsamstray-and-vir_slot)). |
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

Starts or stops drying the filament in one unit. A client offers it for a unit whose topology entry has `dryer` `true` when the manifest flag `support_remote_dry` is `true`; `support_fms` does not gate it. A Printer that reports the flag accepts the command for every unit whose entry has `dryer` `true`.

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

The Printer acknowledges once the start or stop command was successfully sent to the firmware, then reports the drying in the unit's `ams.ams[]` entry ([Units](#units)):

- `dry_status` for every unit whose topology entry has `dryer` `true`, and `dry_time`, the minutes left, while it dries.
- `dry_sub_status` while `dry_status` is `2`, `dry_setting` while `dry_status` is not `0`, and `dry_sf_reason` while any reason below holds. The drying fields travel in the slot group, which a Printer sends whole whenever any of it changes ([The slot group](#the-slot-group)), so it leaves out each of these three while it has nothing to report, and a receiver, which replaces the group whole, then drops it.
- `dry_fan1_on` and `dry_fan2_on` when the Printer knows the corresponding drying fan's state; omit either while the fan is unavailable or its state is unknown.

| Condition | Result |
|---|---|
| `ams_id` names no unit, or a unit whose topology entry does not have `dryer` `true` | `result` −19 |
| `mode` other than `0` and `1`; with `mode` `1`, `filament`, `temp` or `duration` missing, a `temp` outside the unit's `dry_temp_min` to `dry_temp_max`, or a `duration` outside 1 to 24 | `result` −19 |
| `mode` `1` while the unit cannot start: `dry_status` other than `0` and `3`, or a reason in `dry_sf_reason` other than `6` | `result` −19 |
| The unit fails to start or to stop after the command was successfully sent to the firmware | `result` 0; the unit's `ams.ams[]` entry shows its state |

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

[`print.auto_stop_ams_dry`](#box-control-and-maintenance-commands) stops the drying of every unit and zone at once; `print.ams_filament_drying` with `mode` `0` stops one unit, and `print.ams_zone_drying` with `mode` `0` stops one zone. Unit-wide drying (`support_remote_dry`) and zone drying (`support_zone_drying`) are separate gates; a Printer that implements them ends a drying the same way whichever command stops it, and reports it the same way.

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

The slot group while unit 0 heats, eight hours to go, from a single-tool Printer whose topology describes unit 0 as a 4-slot box with `dryer` `true`:

```json
{
  "print": {
    "command": "push_status",
    "msg": 1,
    "sequence_id": "30210",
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

### `print.ams_zone_drying` — dry a unit zone

Starts or stops drying one topology zone of a unit. A client sends it when the manifest flag `support_zone_drying` is `true`, for a parent unit and zone whose topology entry has `dryer` `true`; `support_remote_dry` gates only the unit-wide command, not this one, and `support_fms` does not gate it. A Printer that reports `support_zone_drying` `true` accepts the command for every such zone.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_zone_drying"` |
| `sequence_id` | string | yes | |
| `ams_id` | integer | yes | The parent unit, 0–239. |
| `zone_id` | integer | yes | The zone of that unit, matching a topology `zones[].zone_id`. |
| `mode` | integer | yes | `0` stops drying that zone, `1` dries for `duration` hours. |
| `filament` | string | with `mode` 1 | The type of the filament in the zone, as `tray_type` names it, such as `"PLA"`; `""` when stopping. |
| `temp` | integer | with `mode` 1 | Drying temperature, °C, from the zone's `dry_temp_min` to its `dry_temp_max`. |
| `duration` | integer | with `mode` 1 | Hours, 1 to 24. |
| `rotate_tray` | boolean | no | `true`: turn the spools while drying; absent means `false`. |
| `cooling_temp` | integer | no | °C: after drying, the zone cools below it, reporting `dry_status` `3`, before drying ends. |

`ams_id` and `zone_id` together address ownership: the zone MUST belong to that parent unit. With `mode` `1` the Printer starts drying only that zone at `temp` for `duration` hours; other zones keep their own state. It refuses with `result` `-19` a missing unit or zone, a zone owned by another unit, a zone whose `dryer` is not `true` (including a sensor-only zone), a `temp` outside the zone's effective range (its optional `dry_temp_min`/`dry_temp_max` overrides, else the parent unit's), a `duration` outside 1 to 24, a forbidden mode or value, a zone that cannot start now (the same state prerequisites as [`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit): `dry_status` other than `0` and `3` or a `dry_sf_reason` other than `6`), or a conflict with another active drying operation on the same zone. With `mode` `0` it stops only the addressed zone and ignores every other field; stopping a known non-drying zone changes nothing and answers `result` `0`, while an unknown unit or zone or a zone not owned by that unit is refused with `result` `-19`.

The Printer acknowledges once the command was successfully sent to the firmware and reports the whole slot group with `zone_info[]` as described in [Drying zones](#drying-zones). The existing unit-wide [`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit) is unchanged, and [`print.auto_stop_ams_dry`](#box-control-and-maintenance-commands) stops every unit and zone.

```json
{ "print": { "command": "ams_zone_drying", "sequence_id": "20099", "ams_id": 0, "zone_id": 1, "mode": 1, "filament": "PLA", "temp": 55, "duration": 8, "rotate_tray": false, "cooling_temp": 45 } }
```

```json
{ "print": { "command": "ams_zone_drying", "sequence_id": "20099", "result": 0 } }
```

```json
{ "print": { "command": "ams_zone_drying", "sequence_id": "20100", "ams_id": 0, "zone_id": 1, "mode": 0, "filament": "", "temp": 0, "duration": 0, "rotate_tray": false, "cooling_temp": 0 } }
```

### Calibration commands that address slots

Pressure-advance and flow calibration commands (`print.extrusion_cali`, `print.extrusion_cali_set`, `print.extrusion_cali_sel`, `print.extrusion_cali_get`, `print.extrusion_cali_get_result`, `print.flowrate_cali`, `print.flowrate_get_result`) address a slot by `ams_id` and `slot_id` in every entry, `print.flowrate_get_result`'s reply included, and carry `filament_id`; a Printer ignores `tray_id`. The fields that pick where a calibration runs or where its result is saved keep their meaning: `extruder_id`, and `nozzle_id` in `print.extrusion_cali` and `print.extrusion_cali_set`. For a slot that reaches more than one tool, the entry's `extruder_id` decides. When the Slicer sends them, and their request shapes, are in [Calibration](05-commands.md#calibration). A Printer that does not implement them MUST NOT advertise them.

## Topology

`capabilities.topology`, in the capability manifest ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)), describes the hardware: the tools, the units, and which tools each unit can feed. It says what the printer is, not which firmware object stands behind each part. A Printer that implements level 5 MUST send it, with `material_units` `[]` when it has no unit; a Printer below level 5 MAY send it to describe its tools. What changes while the printer runs is in status, which names a unit or a tool only by its id: each tool in `device.extruder` and `device.nozzle` ([Tool status](04-status-reporting.md#tool-status), [Nozzle status](04-status-reporting.md#nozzle-status)), each unit's trays and climate in `ams`, and each external slot in `vir_slot`. An absent field means unknown.

| Field | Type | Required | Description |
|---|---|---|---|
| `tools[]` | array | no | One entry per tool, every tool listed, on a Printer with more than 15 tools too. |
| `tools[].id` | string | yes | `"T0"`, `"T1"`, …, as the Printer numbers its tools, 0 to *n* − 1. |
| `tools[].filament_sensor` | boolean | no | `true` when the tool has a filament sensor. |
| `tools[].part_fan` | boolean | no | `true` when the tool has its own part-cooling fan, `false` when it has none; absent means unknown. A client offers fan index 1 of [`print.set_fan`](05-commands.md#printset_fan) unless the current tool's `part_fan` is `false`. |
| `tools[].material_support` | object of boolean | no | Optional map from material name to whether this tool supports it, such as `{"PLA": true, "PETG": false}`. Absent or missing material means unknown; informational, not a job gate. |
| `nozzle_racks[]` | array | no | Static physical nozzle racks and positions ([Nozzle racks](#nozzle-racks)). Free of installed nozzle identities; `[]` when none. Presence is not permission to move nozzles, and `support_refresh_nozzle` stays separate. |
| `nozzle_racks[].id` | string | yes | Non-empty rack id, unique within `nozzle_racks`. |
| `nozzle_racks[].kind` | string | yes | `shared` or `direct`. |
| `nozzle_racks[].positions[]` | array | yes | Physical positions of the rack; position ids unique within the rack. |
| `nozzle_racks[].positions[].id` | integer | yes | Position id, `0` or more. |
| `nozzle_racks[].positions[].tools` | array of tool ids | yes | Non-empty unique tools this position can serve, such as `["T0"]`. |
| `material_units[]` | array | no | The units ([Units](#units)). `[]` means the Printer has none. |

Slot records come from `ams` and `vir_slot`; what each unit is, and which tools each slot reaches, come from the topology.

### Nozzle racks

`capabilities.topology.nozzle_racks[]` describes the static physical racks: each rack has a non-empty `id`, a `kind` (`shared` or `direct`) and `positions[]`, each with a unique `id` within the rack and a non-empty unique `tools` list of tool ids it can serve. Tool ids reference `topology.tools[]`. Duplicate rack ids, duplicate position ids within one rack and unknown tools are invalid. Slot reachability stays in the material units' `feeds` and `lane_feeds`, not in rack positions.

The topology is free of installed nozzle identities and live occupancy: nozzle ids, mounted nozzles, occupancy, connectivity, exchange state, home positions, metadata reliability, condition, thermal state and normalized wear are reported in status `device.nozzle` ([Nozzle status](04-status-reporting.md#nozzle-status)). A manifest with `nozzle_racks[]` does not by itself permit moving or exchanging a nozzle; no rack command is added, and `support_refresh_nozzle` remains the separate gate for [`print.refresh_nozzle`](05-commands.md#printrefresh_nozzle).

### Topology changes

What counts as a change to the topology is the Printer's to decide, for example a unit plugged in, moved to another tool or removed, or an id reused ([Units](#units)). Whenever its topology changes, the Printer publishes its whole new manifest on the report topic without being asked, and MUST publish it before the first status report that reflects the change ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)). Status therefore never names a unit or a tool that the topology the Printer last sent does not describe, and a client holds the new topology before it reads status that depends on it.

- A Printer may keep an unplugged unit in its topology and leave it out of `ams.ams[]` alone, which a client reads as absent now ([Units](#units)), or send a topology without it. A client handles both.
- A client that sees status name a unit or a tool its topology does not describe, as it can between connecting and the manifest reply, shows that part without what the topology would say and requests the manifest again ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)).
- No command carries the topology. A command sent in the moment before a client sees a new topology can reach a unit that took a reused id; a Printer refuses a slot that cannot reach the named tool.

## Implementation checklist

- [ ] Address every slot as `(ams_id, slot_id)`: external slots as `ams_id = 255 − tool`, `slot_id = 0`, with one `vir_slot` entry per tool, `id` `"255"`, `"254"`, …; send no slot masks, flat index, `ams.ams[].info`, `tray_now` or `tray_tar`.
- [ ] A Printer without a box: report `ams` with an empty `ams[]` and the external slots, send `material_units` `[]` in the manifest's topology, and support slot edits on the external slots.
- [ ] Describe every unit in the manifest topology's `material_units[]` with `ams_id`, `sn` when it has one, `model`, `lane_count`, `feeds`, `lane_feeds` where its lanes go to different tools, `dryer`, `dry_temp_min` and `dry_temp_max` with `dryer` `true`, and `rfid`. Keep each unit's id for its serial, within 0–239; give each unit 1–64 lanes, and report at most 64 box slots in all, configured units included.
- [ ] When reporting topology `nozzle_racks[]`, give each rack a non-empty unique `id`, `kind` `shared` or `direct`, and unique position ids; each position lists non-empty unique existing tool ids. Keep the topology free of installed nozzle identities, with slot reachability left to `material_units[].feeds`/`lane_feeds`, and `support_refresh_nozzle` stays separate.
- [ ] Optionally report `topology.tools[].material_support` as a map of non-empty material names to booleans; it describes tool capability only and does not alter slot records, mapping or print-start gates. Keep `device.extruder.info[]` entries closed to the defined fields.
- [ ] Send the slot group (`ams` and `vir_slot`) whole in every full snapshot and in every diff that changes any part of it.
- [ ] Use the exact JSON types: string ids, string temperatures in status, `RRGGBBAA` colours, 16-digit `tag_uid`.
- [ ] Report an empty configured slot with empty `tray_type`/`tray_info_idx`, `"00000000"` colour and a zero `tag_uid`; keep it listed.
- [ ] Whenever your topology changes, publish the whole new manifest before the first status report that reflects the change, and name in status only units and tools the topology you last sent describes.
- [ ] Store and echo back `tray_info_idx` verbatim; report Orca `filament_id`s (or an empty id plus `tray_type`) for materials learned on the Printer.
- [ ] Report `support_filament_slots`, `support_fms`, `support_filament_mapping` and `support_remote_dry` truthfully in `info.get_capabilities`.
- [ ] Implement `print.ams_filament_setting`: address by `ams_id`/`slot_id`, ignore `tray_id`, clear on empty type + id (and report the cleared slot with colour `"00000000"`, not the request's colour, and remove multicolour metadata), persist, reply (SHOULD) with the complete slot as stored, named by `ams_id` and `slot_id`, then publish status; `result` −19 for bad input, −4 for storage failure, with no slot fields in a failure reply.
- [ ] With `support_manual_multicolor` `true`, handle `cols`/`ctype` as a pair: `ctype` `0` gradient and `1` segmented require at least two colours, `2` single exactly one, `tray_color` matches `cols[0]`, gradient/segmented/single capacity respects `capabilities.limits.max_slot_colors`, malformed pairs/colours/capacity are refused `-19` with no partial write, a successful reply echoes stored multicolour metadata, a single-colour replacement without them removes previous metadata, and status `ctype` remains permissive for historical and unknown values.
- [ ] Report optional `ams.backup_groups` with one group per tool, each at least two unique present, configured, reachable `SlotRef` addresses; `[]` clears all groups; candidates are unordered hints that grant no commands and are never job mapping, and `support_filament_backup` with `auto_switch_filament` still controls refill.
- [ ] Report `capabilities.limits.max_job_filaments` and `max_slot_colors` as 1 or more when known, keeping job material capacity distinct from spool colours, slots and `filament_index`, and report `capabilities.calibration.pa_auto_method` as `standard`, `slot_aware` or `null` without changing the `support_pa_calibration` gate.
- [ ] If you report `support_filament_mapping` `true`: validate every entry, refuse one whose slot cannot reach its `extruder_id` or that names no tool for a slot that reaches several, refuse while a job is in progress (`PREPARE`, `RUNNING`, `PAUSE`, `SLICING`), apply the whole map atomically with the start, keep it job-scoped, clear it at the end of the job, and never start with the map dropped. Never report the map in status as `print.mapping`, `print.filament_mapping` or `print.ams_mapping`.
- [ ] If you implement loading: accept `print.ams_change_filament` with `extruder_id` (`slot_id` 255 = unload of that tool; `ams_id` 255 − *n* + `slot_id` 0 = tool *n*'s external spool), refuse a slot that cannot reach the tool, never rely on `curr_temp` and `tar_temp` for safety, report any related temperature condition independently of `result`, and keep each tool's `snow`, `star` and `spre` in `device.extruder` current.
- [ ] If you report `support_remote_dry` `true`: accept `print.ams_filament_drying` for every unit with `dryer` `true`; refuse with −19 a unit without a dryer, a `temp` outside its range, a `duration` outside 1 to 24 and a start the unit cannot make; ignore `humidity` and `close_power_conflict`; report `dry_status` for each such unit, and `dry_sub_status`, `dry_setting` and `dry_sf_reason` while they hold anything.
- [ ] Report `dry_fan1_on` and `dry_fan2_on` once at the physical unit level as named booleans only when the fan state is known, omitting an unavailable or unknown fan; never repeat them in `zone_info[]`, send `null`, or pack fan state into a unit `info` field. Put additional extension state under `print.extensions.<name>` ([Extensions](12-versioning.md#extensions)), never in packed vendor keys.
- [ ] When reporting topology `zones[]`, validate each zone's `zone_id` is unique in its parent unit, `zone_slots` are unique lanes of that unit below `lane_count`, a dryable zone's optional `dry_temp_min`/`dry_temp_max` override the unit range and inherit it when omitted, dryable zones do not overlap, and sensor-only zones may cover multiple lanes or ambient sensing; no fixed zone width applies.
- [ ] If you report `support_zone_drying` `true`: accept `print.ams_zone_drying` for every dryable topology zone, validate parent-unit ownership, zone dryability, effective temperature range, duration, state and conflicts with `-19`, address stop mode to that zone alone, report the whole slot group with `zone_info[]` without averaging, and keep `support_remote_dry` and unit-wide `print.ams_filament_drying` separate.
- [ ] If you report `ams_status`: `main` 1 and the loading bits of `device.extruder.state` from accepting a load or an unload until it ends; a step's `sub` only when you can see it, else `0x09`.
- [ ] With more than 15 tools: report tool 0's external slot alone and only the units that reach tool 0, with a switched unit's `tool_now` only while it is 0; list every tool and unit in the topology; refuse any `extruder_id` other than 0, and any mapping entry whose slot cannot reach tool 0, whether or not it names a tool.
- [ ] Refuse with `result` −19 an address that names no configured slot, a filament command you do not support, and a non-empty `filament_mapping` while you do not report `support_filament_mapping` `true`.
