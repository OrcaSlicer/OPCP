# Filament system

Part of the [Orca Printing Communication Protocol](README.md) specification.

The filament system reports what material is in every place a Printer can feed from: the external slot of each tool, and the slots of every multi-material unit. It also defines the commands that edit those records, load and unload filament and dry a unit, and the map that binds the filaments of a job to slots when a print starts. A Printer with no multi-material unit can implement it, and then reports its external slots alone.

This chapter defines slot addresses, the slot group that carries filament state in status, the commands that act on slots and units, the flags that gate them, the per-print `filament_mapping` field, and the topology. It applies from level 5 ([What a printer has to implement](README.md#what-a-printer-has-to-implement)), where the [command summary](05-commands.md#summary) gives the gate of each command that has one. The commands are in the `print` namespace and follow [Message envelope](03-message-envelope.md): its [reply fields](03-message-envelope.md#reply-fields), its [error model](03-message-envelope.md#error-model) and, for a load, an unload, a drying and a print start, its rules for [firmware commands](03-message-envelope.md#firmware-commands).

## Slot identity

Every slot has a two-part address, `(ams_id, slot_id)`, used wherever a message names a slot. A Printer MUST address every unit and every slot as this table defines.

| Term | Definition |
|---|---|
| Tool | An independent hotend. Tools are numbered 0 to *n* − 1, in the order of the G-code tool numbers ([Tool status](04-status-reporting.md#tool-status)). |
| Unit | A multi-material unit, also called a box, the `ams` of the field names: hardware that feeds one or more tools from slots of its own. Its `ams_id`, 0 to 239, belongs to no other unit of the Printer; the ids need not be consecutive ([Units](#units)). |
| Slot | One filament position: slot `slot_id` of a unit, 0 to `lane_count` − 1, or the external slot of a tool. |
| External slot | The filament position of a tool outside any unit. Tool *n*'s is `ams_id` 255 − *n*, `slot_id` 0: 255 for tool 0, 254 for tool 1, down to 241 for tool 14. |
| Tray | The status object that reports one slot ([Trays](#trays-amsamstray-and-vir_slot)). |
| Filament track switch | A device that routes one unit to one of several tools at a time ([Units](#units)). |

In status, a unit's `id` is its `ams_id`, a tray's `id` is its `slot_id`, an external slot's `id` is its `ams_id`, and `snow`, `star` and `spre` pack the pair into one integer ([Active slot](#active-slot)). A command names a slot by the two fields `ams_id` and `slot_id`.

For an external slot the `ams_id` alone names the slot: a receiver ignores the `slot_id` that comes with an `ams_id` from 241 to 255. The exception is a `slot_id` of 255 (`0xFF`), which keeps its meaning whatever the `ams_id`: an unload in [`print.ams_change_filament`](#printams_change_filament--load-or-unload), and no slot in `snow`, `star` and `spre`. `ams_id` 240 stays unused.

A Printer MUST NOT report a unit that has no slot or more than 64, nor more than 64 unit slots in all. A `slot_id` is therefore at most 63, never the 255 that marks an unload or no slot, and a full report can stay within the [size limit](03-message-envelope.md#size-limits).

No field numbers a slot with a single flat index, and no bit mask lists units or slots: a unit that status lists is present, and a tray it lists is a configured slot, whatever that slot holds. A Printer MUST NOT send `ams_exist_bits`, `tray_exist_bits`, `tray_read_done_bits`, `tray_reading_bits`, `tray_is_bbl_bits`, `ams.ams[].info`, `ams.tray_now` or `ams.tray_tar`. In a command, it MUST take the slot from `ams_id` and `slot_id` alone and MUST ignore `tray_id` and `target`.

A Printer MUST refuse with `result` `-19` a command whose address names no configured slot: an `ams_id` that belongs neither to a unit nor to the external slot of a tool it has, or a `slot_id` that is not a configured slot of the unit.

A Printer with more than 15 tools reports as a single-tool Printer and refuses every tool but tool 0, while its topology lists every tool and every unit ([Tool status](04-status-reporting.md#tool-status)).

## Status model

Filament state is not a message of its own. It travels in `print.push_status` as the slot group: `ams`, the units and their slots, and `vir_slot`, the external slots. What each unit is, and which tools it feeds, is in the topology ([Topology](#topology)). The slot each tool holds is in `device.extruder` ([Active slot](#active-slot)).

### A Printer without a multi-material unit

A level-5 Printer with no unit sends the slot group like any other: `ams` with `"ams": []`, and its external slots in `vir_slot`. Its topology has `material_units` `[]` ([Example: single tool, no box](#example-single-tool-no-box)). It SHOULD report `support_filament_slots` `true`, and then accepts `print.ams_filament_setting` for its external slots ([Slot editing](#slot-editing)).

### Delivery rules

- A Printer MUST send every field of this chapter's tables with exactly the JSON type its table gives, the ids and temperatures sent as strings included. A Client MAY ignore a value of another type, and the rest of the slot group that carries it.
- After a slot record ([Slot editing](#slot-editing)) changes, whatever changed it, the Printer publishes the slot group. The reply to a slot edit does not stand in for that report.

### The slot group

`ams` and `vir_slot` form one group at the top level of the `print` object.

- A Printer that reports any filament slot, an external slot included, implements level 5, and every full snapshot it sends MUST carry the group. A Printer below level 5 sends neither key.
- A diff carries the group when something inside it changed. A report that carries either key MUST carry both, each whole: every unit with every tray, and every external slot.
- The group is the exception to the key-by-key merge of [Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs): the value a report carries for a key of the group replaces the stored value whole. A unit, a tray, an external slot or a key such as `ams.cfs` that the new value leaves out is gone.

### Status flow

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: pushing.pushall
    Client->>Printer: info.get_capabilities
    Printer-->>Client: print.push_status msg=0 (the whole slot group)
    Printer-->>Client: manifest: the flags and the topology
    Note over Printer: a slot record changes
    Printer-->>Client: print.push_status msg=1 (the whole slot group)
    Note over Client: each key of the group replaced whole:<br/>units, trays and external slots it leaves out are gone
    Note over Printer: a unit is plugged in
    Printer-->>Client: info.get_capabilities, no sequence_id (the new manifest)
    Printer-->>Client: print.push_status msg=1 (slot group with the new unit)
    Note over Client: holds the new topology before status names the new unit
```

### External slots (`vir_slot`)

`vir_slot` is an array of tray objects, one per external slot. A Printer that reports `vir_slot` MUST report one entry per tool it reports, whether or not a unit also feeds the tool. Each entry carries the [tray fields](#trays-amsamstray-and-vir_slot).

In `vir_slot`, in `ams.ams[]` and in a unit's `tray[]`, an entry is identified by its `id`, which no other entry of the array has. The order of the entries carries no meaning.

### Trays (`ams.ams[].tray[]` and `vir_slot[]`)

A unit's trays and the external slots carry the same fields; only the meaning of `id` differs. A tray whose contents are unknown is the exception to the Required column ([Empty, unknown and unconfigured slots](#empty-unknown-and-unconfigured-slots)).

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string (decimal) | yes | A unit's tray: its `slot_id`, `"0"`, `"1"`, …. An external slot: its `ams_id`, `"255"`, `"254"`, …. |
| `tray_type` | string | yes | Material type as the Orca filament library names it: the preset's `filament_type`, such as `"PLA"`, `"PETG"` or `"ABS"` ([Generic filaments](#generic-filaments)). `""` when nothing is loaded. |
| `tray_info_idx` | string | yes | Filament id of the loaded material ([Filament identity](#filament-identity)). `""` when nothing is loaded or the id is unknown. |
| `tray_color` | string | yes | `RRGGBBAA`, 8 hex digits, in upper or lower case; alpha `FF` for an opaque filament. `"00000000"` when no colour is recorded. A Printer MUST NOT send `""`. |
| `nozzle_temp_min` | string (decimal °C) | yes | `"0"` when unset. |
| `nozzle_temp_max` | string (decimal °C) | yes | `"0"` when unset. |
| `tag_uid` | string (16 hex digits) | yes | The UID of the spool's RFID tag; `"0000000000000000"` when the spool has no tag. Any non-zero digit marks a vendor RFID spool. |
| `setting_id` | string | no | The `setting_id` of the slot's filament preset, when known. Informational ([Filament identity](#filament-identity)). |
| `rfid_state` | string | no | `"reading"` while the Printer reads the slot's spool tag, `"done"` once a read has ended. Absent before any read. |
| `remain` | integer | no | Percent of filament remaining, `-1` for unknown. |
| `cols` | array of strings | no | Multi-colour filament: one `RRGGBBAA` per colour. |
| `ctype` | integer | no | Colour type of a multi-colour spool. The request values of [`print.ams_filament_setting`](#printams_filament_setting--write-a-slot-record) do not restrict the values in status. |
| `tray_sub_brands`, `tray_weight`, `tray_diameter`, `tray_temp`, `tray_time`, `bed_temp`, `bed_temp_type`, `tray_uuid`, `xcam_info` | string | no | Spool metadata, for example as read from the spool's RFID tag. |
| `k`, `n` | number | no | Pressure-advance values of the slot. |
| `cali_idx` | integer | no | The entry of the Printer's pressure-advance table that is selected for the slot ([Calibration](05-commands.md#calibration)), `-1` for none. |
| `tray_slot_placeholder` | any | no | Its presence marks a placeholder, a tray that stands for no real slot. A Printer MUST NOT send it for a real slot. |

### Example: single tool, no box

A Printer with one tool, whose external slot holds a spool of PETG. Its manifest's `capabilities.topology` lists the one tool and no unit.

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

| The slot is | How the Printer reports it |
|---|---|
| Not configured | No tray entry |
| Configured, its contents unknown | A tray with `id` alone, or with `id` and `rfid_state` |
| Configured, nothing loaded | A tray whose `tray_type` and `tray_info_idx` are `""`, whose `tray_color` is `"00000000"` and whose `tag_uid` is all zeros |
| Configured, holding the filament the tray records | A tray with a non-empty `tray_type`; its `tray_info_idx` is `""` when the Printer does not know the filament's id ([Filament identity](#filament-identity)) |

A Printer SHOULD report each slot in the form its state has, and SHOULD keep a configured slot listed while it is empty or its contents are unknown. In a tray whose contents are unknown it sends `id` and MAY send `rfid_state`; every other tray carries the fields the [tray table](#trays-amsamstray-and-vir_slot) requires.

A tray that lacks `tray_type` or `tray_info_idx` carries no material information. A tray in which both are `""`, but `tray_color` or `tag_uid` is not all zeros, does not report an empty slot: its contents are unknown.

### The `ams` object

| Field | Type | Required | Description |
|---|---|---|---|
| `ams` | array of unit objects | yes | One entry per unit present now ([Units](#units)). `[]` when no unit is present. |
| `insert_flag`, `power_on_flag`, `calibrate_remain_flag` | boolean | no | The units' settings: read a spool's tag when it is inserted, read the tags at power-on, estimate the filament remaining. [`print.ams_user_setting`](#box-control-and-maintenance-commands) sets them. |
| `version`, `cali_stat` | integer | no | State of the units' own firmware. |
| `cfs` | array of integer | no | The steps of a filament change that the Printer runs, in the order it runs them, each as its `sub` code, `0x02` to `0x08`; `ams_status` marks the one that runs ([Filament change progress](04-status-reporting.md#filament-change-progress)). |
| `backup_groups` | array of object | no | Interchangeable refill candidate groups ([Backup groups](#backup-groups)). |
| `backup_groups[].tool_id` | string | yes | Tool id `"T0"`, `"T1"`, …. |
| `backup_groups[].slots` | array of SlotRef | yes | At least two slots in the group. |
| `backup_groups[].slots[].ams_id` | integer | yes | Unit id `0`–`239`, or `255 − n` for tool *n*'s external slot. |
| `backup_groups[].slots[].slot_id` | integer | yes | Slot within the unit; `0` for an external slot. |

### Units

A unit's entry in `ams.ams[]` and its entry in the topology's `material_units[]` carry the same `ams_id`. A Printer MUST give every unit that is present an entry in `material_units[]`, except a unit that would exceed the limit on unit slots (below). A unit the topology lists and `ams` does not is absent now, or left out by a Printer with more than 15 tools ([Tool status](04-status-reporting.md#tool-status)). When a unit is unplugged, a Printer MAY keep its topology entry, so that the unit is in the topology and not in `ams`, or MAY publish a topology without it ([Topology changes](#topology-changes)).

Each unit in `ams.ams[]`:

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string (decimal) | yes | The unit's `ams_id`, such as `"0"`. |
| `tray` | array of tray objects | yes | One entry per configured slot of the unit ([Trays](#trays-amsamstray-and-vir_slot)). A slot that is not configured is not listed ([Empty, unknown and unconfigured slots](#empty-unknown-and-unconfigured-slots)). |
| `tool_now` | integer | no | For a unit behind a filament track switch, the tool the switch routes it to now. |
| `temp` | string (decimal °C) | no | The temperature in the unit. |
| `humidity` | string | no | Humidity level, `"1"` (wettest) to `"5"` (driest). A Printer that measures relative humidity reports the level as 5 below 20 %, 4 below 40 %, 3 below 60 %, 2 below 80 %, else 1. |
| `humidity_raw` | string (decimal) | no | Relative humidity, percent. |
| `dry_time` | integer | when [drying](#printams_filament_drying--dry-a-unit) requires it | Remaining drying time, minutes. |
| `dry_status` | integer | when [drying](#printams_filament_drying--dry-a-unit) requires it | The unit's drying: `0` off, `1` checking, `2` drying, `3` cooling down after drying, `4` stopping, `5` failed, `6` the heater runs out of control and the unit cannot stop it. |
| `dry_sub_status` | integer | when [drying](#printams_filament_drying--dry-a-unit) requires it | While `dry_status` is `2`: `0` neither, `1` heating, `2` dehumidifying. Absent while `dry_status` is `2`: the Printer does not report the stage. |
| `dry_setting` | object | when [drying](#printams_filament_drying--dry-a-unit) requires it | The drying that runs: `dry_filament` (string, the filament type), `dry_temperature` (integer, °C) and `dry_duration` (integer, hours). |
| `dry_sf_reason` | array of integer | when [drying](#printams_filament_drying--dry-a-unit) requires it | The conditions that hold now and, `6` excepted, stop the unit from starting to dry. Absent or `[]` when none holds. |
| `dry_fan1_on` | boolean | no | Whether drying fan 1 is on. |
| `dry_fan2_on` | boolean | no | Whether drying fan 2 is on. |
| `zone_info` | array of object | no | Per-zone status ([Drying zones](#drying-zones)). |

Each entry of `material_units[]`:

| Field | Type | Required | Description |
|---|---|---|---|
| `ams_id` | integer | yes | The unit's address ([Slot identity](#slot-identity)): `ams.ams[].id` in status, `ams_id` in commands and mapping entries. |
| `sn` | string | when the hardware has a serial | The unit's hardware serial. |
| `model` | string | yes | The product's name, for display, such as `"Box 4"`. |
| `unit_name` | string or null | no | The unit's own display name, when it has one besides its model; `null` when it has none. |
| `lane_count` | integer | yes | The number of the unit's slots, within the limits of [Slot identity](#slot-identity). |
| `feeds` | array of tool ids | yes | The tools the unit can reach, as `"T0"`, `"T1"`, …: `["T0"]` for a unit on tool 0, `["T0", "T1"]` for a unit behind a filament track switch that routes it to either. |
| `lane_feeds` | array of tool ids | for a unit whose slots go to different tools | The tool each slot reaches: `lane_count` entries in `slot_id` order. `feeds` then lists every tool that `lane_feeds` names. |
| `dryer` | boolean | yes | The unit can dry filament. |
| `dry_temp_min`, `dry_temp_max` | integer | with `dryer` `true` | The lowest and the highest drying temperature the unit takes, °C ([`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit)). |
| `zones` | array of zone objects | no | Drying and sensor zones of the unit ([Drying zones](#drying-zones)). |
| `rfid` | boolean | yes | The unit reads spool tags. |
| `environment.humidity_sensor` | boolean | no | The unit measures humidity; absent means unknown. |

A unit's slot reaches the tool its `lane_feeds` entry names, or, when the unit has no `lane_feeds`, every tool in `feeds`. An external slot reaches its own tool only.

The Printer assigns each unit its `ams_id`:

- The Printer MUST keep the `ams_id` of a unit with a serial, unless the next rule gives the id away: unplugged and plugged in again, moved to another tool or swapped with another unit, the unit comes back under the same id.
- The id of a unit with a serial goes to another unit only when every other id is taken, and never while the unit is present.
- An id names the same unit for as long as its topology entry carries the same `sn`: an entry with another `sn` describes another unit.
- A unit that would exceed the limit on unit slots ([Slot identity](#slot-identity)) is left out of the topology and of `ams`.

The manifest topology of a four-tool toolchanger: unit 0 has 4 slots on tool 0 and dries filament at 45 to 65 °C, unit 1 has 9 slots on tool 2, and unit 2 has 4 slots, of which slots 0 and 1 go to tool 1 and slots 2 and 3 to tool 3.

```json
{
  "topology": {
    "tools": [ { "id": "T0" }, { "id": "T1" }, { "id": "T2" }, { "id": "T3" } ],
    "material_units": [
      { "ams_id": 0, "sn": "SN-A0017", "model": "Dryer Box 4", "lane_count": 4, "feeds": ["T0"], "dryer": true, "dry_temp_min": 45, "dry_temp_max": 65, "rfid": true },
      { "ams_id": 1, "model": "Box 9", "lane_count": 9, "feeds": ["T2"], "dryer": false, "rfid": false },
      { "ams_id": 2, "model": "Split Box 4", "lane_count": 4, "feeds": ["T1", "T3"], "lane_feeds": ["T1", "T1", "T3", "T3"], "dryer": false, "rfid": false }
    ]
  }
}
```

Its `ams` lists the trays of each unit present under the same ids, nine for unit 1, and `vir_slot` one external slot per tool, `"255"` to `"252"`.

### Backup groups

Each entry of `ams.backup_groups[]` lists interchangeable refill candidates for `tool_id`. Each item of `slots` is a `SlotRef`, the pair `ams_id` and `slot_id` ([Slot identity](#slot-identity)).

### Drying zones

`capabilities.topology.material_units[].zones[]` lists drying or sensor zones of a unit; `ams.ams[].zone_info[]` lists zone status.

Zone topology entries have these fields:

| Field | Type | Required | Description |
|---|---|---|---|
| `zone_id` | integer | yes | The zone's number in its parent unit, `0` or more. |
| `zone_slots` | array of integer | yes | The parent unit's lanes in the zone, each `0` to `63`. |
| `dryer` | boolean | yes | The zone can dry filament. |
| `dry_temp_min`, `dry_temp_max` | integer | no | Lowest and highest drying temperature for the zone, °C. |
| `humidity_sensor` | boolean | no | The zone measures humidity; absent means unknown. |

Each entry of `ams.ams[].zone_info[]` has these fields:

| Field | Type | Required | Description |
|---|---|---|---|
| `zone_id` | integer | yes | The zone id. |
| `temp` | string (decimal °C) | no | Zone temperature. |
| `humidity` | string | no | Humidity level, `"1"` (wettest) to `"5"` (driest), as for the unit. |
| `humidity_raw` | string | no | Relative humidity, percent. |
| `dry_time` | integer | no | Remaining drying time, minutes. |
| `dry_status` | integer | no | The zone's drying: `0` off, `1` checking, `2` drying, `3` cooling down after drying, `4` stopping, `5` failed, `6` the heater runs out of control and the zone cannot stop it. |
| `dry_sub_status` | integer | no | `0` none, `1` heating, `2` dehumidifying. |
| `dry_setting` | object | no | The drying that runs: `dry_filament` (string, the filament type), `dry_temperature` (integer, °C) and `dry_duration` (integer, hours). |
| `dry_sf_reason` | array of integer | no | Reason codes for drying status, as defined for the unit. |

### Example: one 4-slot box

One tool fed by unit 0, which its manifest's topology describes with `lane_count` 4 and `feeds` `["T0"]`. Slots 0 and 1 hold filament, slot 2 is empty and the contents of slot 3 are unknown; the external slot is empty.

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

The slot each tool holds is reported in `device.extruder`, not in `ams`: for each tool, `snow` gives the slot loaded now, `star` the slot being loaded and `spre` the slot loaded before, each as one integer that packs the slot's address or stands for none ([Tool status](04-status-reporting.md#tool-status)). Tool 0's external slot, for example, is 65280. A Printer that loads filament MUST keep the three fields current through every load and unload.

Whether a load or an unload runs, and on which tool, is in `device.extruder.state`, and its step in `ams_status` ([Filament change progress](04-status-reporting.md#filament-change-progress)).

### Example: two tools, a box on each

Tool 0 is fed by unit 0, with 4 slots, and tool 1 by unit 1, with 2 slots. Each tool also has an external slot. Tool 0 has slot 1 of unit 0 loaded and a sensor that sees it; tool 1 has the filament of its external slot loaded, and no sensor to see it. Its manifest's topology lists the two units and says which tool has a filament sensor.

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

Its status, with other `push_status` fields trimmed. `state` 2 says two tools, tool 0 current, and no tool change, load or unload running:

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
          { "id": 0, "diameter": 0.4, "material": "hardened_steel", "flow_class": "standard" },
          { "id": 1, "diameter": 0.4, "material": "hardened_steel", "flow_class": "standard" }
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

Tool 0's `snow` 1 is `(0 << 8) | 1`, slot 1 of unit 0, and its `info` 65546 sets bits 1, 3 and 16: filament present, by a current reading, and a nozzle mounted. Tool 1's `snow` 65024 is `(254 << 8) | 0`, its own external slot, and its `info` 8 leaves bit 16 clear, so whether filament is in the tool is unknown. Each `hnow` names the nozzle mounted on the tool, an entry of `device.nozzle` ([Nozzle status](04-status-reporting.md#nozzle-status)).

## Filament identity

`tray_info_idx` carries the filament id of the material in a slot.

- A filament id is the `filament_id` of an OrcaSlicer filament preset: one id per filament product, shared by the product's presets for different printers. The presets that the [OrcaSlicer](https://github.com/OrcaSlicer/OrcaSlicer) project publishes, the Orca filament library among them, are the registry of these ids. [Generic filaments](#generic-filaments) lists the ids of the library's generic presets, such as `OFDSrzZ8` for Generic PLA. A filament that a user created has an id of its own, which the registry does not hold.
- An id of another catalogue, for example one that starts with `GF`, is not a filament id: a Printer that knows a material only by such an id reports it as material it has no id for (below).
- A filament id is an opaque string to a Printer. After a slot edit that it accepts, the Printer MUST report the edit's `tray_info_idx` in the slot's tray exactly as it received it, until the slot's record changes again ([`print.ams_filament_setting`](#printams_filament_setting--write-a-slot-record)).
- A Printer that learns a slot's material by itself, without a slot edit, SHOULD report the material's filament id when it knows it. Otherwise it SHOULD report `tray_info_idx` `""` and the material's type in `tray_type`, spelled exactly as [Generic filaments](#generic-filaments) spells it. When no type listed there fits, `tray_type` carries the type as the Printer knows it.
- `tray_info_idx` identifies the material, and `tray_type` repeats its type.
- `setting_id` names one preset of a filament, for example the one for a printer model. It is informational: `tray_info_idx` alone identifies the material. A tray, a slot edit and the entries of the calibration commands ([Calibration](05-commands.md#calibration)) can carry it.

### Generic filaments

This table lists the generic presets of the Orca filament library, with the filament id to report in `tray_info_idx` and the type to report in `tray_type`. The type is the preset's `filament_type`; several presets share one type. The library is the authority for both values: the table holds them as of this version of the specification, and a type that the library adds later is reported in the same way.

<details>
<summary>The generic presets</summary>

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

## Capability advertisement

At level 5 a Printer MUST report these four flags truthfully in the manifest's `capabilities.flags` ([Capability flags](04-status-reporting.md#capability-flags)). The Gate column of the [command summary](05-commands.md#summary) names the commands and the field they gate.

| Flag | Feature |
|---|---|
| `support_filament_slots` | [Slot editing](#slot-editing) |
| `support_fms` | [Loading, unloading and box control](#loading-unloading-and-box-control) |
| `support_filament_mapping` | [Per-print filament mapping](#per-print-filament-mapping) |
| `support_remote_dry` | [Drying a unit](#printams_filament_drying--dry-a-unit) |

The four are independent of each other: a Printer without a unit, for example, can report `support_filament_slots` `true` and the others `false` ([A Printer without a multi-material unit](#a-printer-without-a-multi-material-unit)).

The optional boolean manifest flags `support_manual_multicolor`, `support_filament_setting_while_printing`, `support_filament_change_abort`, `support_filament_32_colors` and `support_zone_drying` describe additional filament features ([Capability flags](04-status-reporting.md#capability-flags)).

### Calibration capability

Optional manifest calibration capability under `capabilities` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)).

| Field | Type | Meaning |
|---|---|---|
| `capabilities.calibration.pa_auto_method` | string or null | Automatic pressure-advance calibration method: `standard` or `slot_aware`; absent or `null` means unknown. |

## Slot editing

A slot record is what the Printer stores about the filament in a slot and reports in the slot's tray ([Trays](#trays-amsamstray-and-vir_slot)). `print.ams_filament_setting` edits it.

### `print.ams_filament_setting` — write a slot record

Records what is loaded in one slot. The command changes the stored record only and never moves filament. A Printer that reports `support_filament_slots` `true` MUST accept it, whatever its `support_fms` says.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_filament_setting"` |
| `sequence_id` | string | yes | Echoed in the reply. |
| `ams_id` | integer | yes | The `ams_id` of the slot's address ([Slot identity](#slot-identity)). |
| `slot_id` | integer | yes | The `slot_id` of the slot's address. |
| `tray_info_idx` | string | yes | The filament id ([Filament identity](#filament-identity)); `""` together with an empty `tray_type` clears the slot. |
| `tray_type` | string | yes | The material type, as a [tray](#trays-amsamstray-and-vir_slot) reports it. |
| `tray_color` | string | yes | `RRGGBBAA`, 8 hex digits, in upper or lower case, which mean the same. Not stored on a clear. |
| `cols` | array of strings | no | Multi-colour spool colours, one `RRGGBBAA` per colour. |
| `ctype` | integer | no | Multi-colour type in a request: `0` gradient, `1` segmented, `2` single. |
| `nozzle_temp_min` | integer | yes | °C (a JSON number here, unlike in status). `0` on a clear. |
| `nozzle_temp_max` | integer | yes | °C. `0` on a clear. |
| `setting_id` | string | no | The filament's `setting_id` ([Filament identity](#filament-identity)), `""` when it has none. Absent means `""`. |

Rules:

- A request whose `tray_type` and `tray_info_idx` are both `""` clears the slot, whatever its other fields carry: the Printer stores none of them, and the slot then reports as configured with nothing loaded ([Empty, unknown and unconfigured slots](#empty-unknown-and-unconfigured-slots)), with `tray_color` `"00000000"` and both temperatures `"0"`.
- Any other request replaces the slot's `tray_type`, `tray_info_idx`, `setting_id`, `tray_color`, `nozzle_temp_min` and `nozzle_temp_max` with the request's values.
- A Printer MUST keep the record across its own restarts. It SHOULD accept the command while the firmware is busy or not connected, because the command moves nothing.
- A Printer MUST accept a `tray_type`, `tray_info_idx` or `setting_id` of up to 32 characters made of ASCII letters, digits, space, `-`, `_`, `.` and `+`, and MAY refuse a longer one. It MUST refuse with `result` `-19` one that holds a control character (U+0000–U+001F, U+007F).
- On success the Printer SHOULD reply with the complete slot as it is now stored: its address in `ams_id` and `slot_id`, and `tray_type`, `tray_info_idx`, `setting_id`, `tray_color`, `nozzle_temp_min` and `nozzle_temp_max` with the values the slot now holds, the temperatures as JSON numbers, as in the request. The reply for a cleared slot therefore holds empty strings, `"00000000"` and `0`. When the record changed, the Printer publishes the slot group ([Delivery rules](#delivery-rules)).
- A success reply MAY also carry the stored `cols` and `ctype`. In a reply `ctype` is an integer, not restricted to the request values.
- A Printer MUST NOT send `ams_id` in a reply that does not carry the complete slot, nor in any failure reply: every Client receives every reply ([Reply fields](03-message-envelope.md#reply-fields)), and a Client MAY apply the slot fields of a reply that names a slot to its copy of that slot, whatever the reply's `result`.

| Condition | Result |
|---|---|
| The Printer does not report `support_filament_slots` `true` | `result` `-19` |
| `ams_id` or `slot_id` missing or not an integer | `result` `-19` |
| The address names no configured slot | `result` `-19` |
| `tray_color` not 8 hex digits; a temperature not an integer; a string field not a string | `result` `-19` |
| A string field the Printer does not accept (above) | `result` `-19` |
| The record could not be stored | `result` `-4`; the slot keeps its previous content |

A request for unit 0, slot 2:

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

A request for tool 1's external slot, and a clear of tool 0's external slot:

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

The reply to the first request, and the refusal of another:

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

A multicolour slot write and its stored reply shape:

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

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Note over Client,Printer: support_filament_slots is true
    Client->>Printer: print.ams_filament_setting {ams_id, slot_id, ...}
    alt address valid and stored
        Printer-->>Client: reply result=0 with the stored slot
        Printer-->>Client: print.push_status msg=1 with the whole slot group
    else invalid address or bad field
        Printer-->>Client: reply result=-19, no ams_id
    else storage failure
        Printer-->>Client: reply result=-4, no ams_id
    end
```

## Per-print filament mapping

A print start, `print.project_file` or `print.gcode_file`, can carry a map from the job's filaments to slots, in the optional array `filament_mapping`. The map is valid for that job only.

### Request

| Field | Type | Required | Description |
|---|---|---|---|
| `filament_mapping` | array | no | Absent and `[]` mean the same: the job has no map, and the start is an unmapped start. On a Printer without a unit, the tool numbers in the job's G-code then decide which external slot each filament comes from. A start with at least one entry is a mapped start. |
| `filament_mapping[].filament_index` | integer ≥ 0 | yes | The filament's 0-based number in the job: the `n` of the `T<n>` that changes to it in the job's G-code. In a mapped job `T<n>` therefore selects filament *n*, not tool *n*. Unique within the array. A filament that is left out does not renumber the others. |
| `filament_mapping[].ams_id` | integer | yes | The `ams_id` of the slot's address ([Slot identity](#slot-identity)). |
| `filament_mapping[].slot_id` | integer 0–63 | yes | The `slot_id` of the slot's address. |
| `filament_mapping[].extruder_id` | integer | when the slot reaches more than one tool | The tool that prints this filament, by its number ([Tool status](04-status-reporting.md#tool-status)). The Printer checks it in every entry that carries it ([Mapping rules](#mapping-rules)). |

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

- A Printer that reports `support_filament_mapping` `true` MUST accept `filament_mapping` on `print.project_file` and `print.gcode_file`, and MUST check every entry before it starts the print.
- A Printer that does not report `support_filament_mapping` `true` MUST refuse with `result` `-19` a start that carries a non-empty `filament_mapping`. This is an exception to the rule that a receiver ignores fields it does not know ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)): a job printed without its map would use the wrong filament.
- A Client that sends a map MUST include an entry for every filament the job uses; it leaves out only filaments the job does not use. "Unmapped" is never encoded as an address.
- The order of the entries carries no meaning. A Client MAY name the same slot in more than one entry.
- When the job changes to filament *n*, the Printer feeds from the slot of the entry whose `filament_index` is *n*, and prints the filament with the entry's `extruder_id`, or, without one, with the one tool the slot reaches ([Units](#units)).
- A Printer MUST refuse the start with `result` `-19` when an entry names a tool its slot cannot reach, or names none for a slot that reaches several. [Tool status](04-status-reporting.md#tool-status) gives the entries that a Printer with more than 15 tools refuses as well.
- The map is job-scoped: the Printer MUST NOT write it into slot records and MUST NOT report it in status. It replaces any map of a previous job and ends with the job, when `gcode_state` becomes `FINISH` or `FAILED` ([Print state machine](04-status-reporting.md#print-state-machine)). The Printer MUST NOT let a later unmapped start inherit a previous map.
- The Printer MUST apply the map atomically with the start: either the whole map is in force and the print starts, or no print starts, whether the start fails before its reply or after it. A success reply says that the map is in force, or that it was successfully sent to the firmware together with the start ([Firmware commands](03-message-envelope.md#firmware-commands)). A Printer MUST NOT start a mapped print with the map partly applied or silently dropped.
- A start that is refused, or that fails after its reply, leaves none of its map in force for a later job, and leaves as it was the map of a job that is running or whose start was sent before it ([Reply](07-files-and-print-jobs.md#reply)). [Errors](#errors) gives the replies while a Printer cannot be sure which map is in force.

### Errors

A start with a map is refused for every reason a start without one is ([Reply](07-files-and-print-jobs.md#reply)). Maps add these conditions:

| Condition | Result |
|---|---|
| `filament_mapping` not an array, an entry not an object, a field missing, of the wrong type or out of range, or a `filament_index` given twice | `result` `-19`, no start |
| An address names no configured slot | `result` `-19`, no start |
| An entry names a tool its slot cannot reach, or none for a slot that reaches several tools | `result` `-19`, no start |
| On a Printer with more than 15 tools, an entry names a tool other than 0, or its slot cannot reach tool 0 | `result` `-19`, no start |
| A non-empty `filament_mapping` while the Printer does not report `support_filament_mapping` `true` | `result` `-19`, no start |
| The Printer cannot verify that it can apply a map now, or could not apply the map before it sent the start to the firmware | `result` `-4`, no start |
| An unmapped start arrives while the map of an earlier job may still be in force, and the Printer cannot clear that map or cannot verify that it is cleared | `result` `-4`, no start |
| The map and the start were successfully sent to the firmware, and the firmware fails to apply the map or refuses the start | `result` `0`, no start ([Outcome after the reply](03-message-envelope.md#outcome-after-the-reply)) |
| The start was successfully sent to the firmware, and the firmware disconnects or restarts before the Printer knows whether the job started | `result` `0`. Until the Printer knows, it answers every further mapped start with `result` `-4`, and every unmapped start too while a map may still be in force |

The success reply to the request above, and the refusal of another:

```json
{ "print": { "command": "project_file", "sequence_id": "20056", "result": 0 } }
```

```json
{ "print": { "command": "project_file", "sequence_id": "20057", "result": -19, "reason": "filament_mapping address does not resolve to a configured slot" } }
```

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Note over Client,Printer: support_filament_mapping is true
    Client->>Printer: print.project_file {param, file, filament_mapping[]}
    Note over Printer: checks every entry, address and tool,<br/>and that no job is in progress
    alt accepted
        Printer-->>Client: reply result=0
        Printer-->>Client: push_status gcode_state RUNNING
        Note over Printer: a change to filament n feeds from its mapped slot
        Printer-->>Client: push_status gcode_state FINISH or FAILED
        Note over Printer: the map ends with the job
    else refused
        Printer-->>Client: reply result=-19 or -4, nothing started
    end
```

## Loading, unloading and box control

`print.ams_change_filament` and the [box control commands](#box-control-and-maintenance-commands) act on the filament hardware. Their gate is the manifest flag `support_fms` ([Command gating](04-status-reporting.md#command-gating)). Drying a unit has a gate of its own ([`print.ams_filament_drying`](#printams_filament_drying--dry-a-unit)).

### `print.ams_change_filament` — load or unload

Loads the filament of a slot into a tool, in place of any filament the tool holds, or unloads a tool. A Printer that loads filament and reports `support_fms` `true` MUST accept the command.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_change_filament"` |
| `sequence_id` | string | yes | |
| `ams_id` | integer | yes | Load: the `ams_id` of the slot's address ([Slot identity](#slot-identity)). Unload: required too, and the Printer ignores its value. |
| `slot_id` | integer | yes | Load: the `slot_id` of the slot's address. `255` marks an unload. |
| `extruder_id` | integer | yes | The tool to load into or to unload, by its number ([Tool status](04-status-reporting.md#tool-status)). |
| `curr_temp` | integer | no | A hint, in °C: a nozzle temperature for the filament loaded now. `-1`: no hint. |
| `tar_temp` | integer | no | A hint, in °C: a nozzle temperature for the filament being loaded. `-1`: no hint. |

Either hint can be a default value, and `curr_temp` can come from another slot than the one loaded in the tool that `extruder_id` names. A Printer MAY ignore the two hints and MUST NOT rely on them for safety.

The Printer MUST refuse with `result` `-19`:

- a load whose address names no configured slot ([Slot identity](#slot-identity));
- a load whose slot cannot reach the tool in `extruder_id` ([Units](#units)).

It also answers `result` `-19` to an `extruder_id` that names no tool the Printer reports. A Printer with more than 15 tools reports tool 0 alone, and [Tool status](04-status-reporting.md#tool-status) gives the rule for every other tool.

For a load from a unit behind a filament track switch into a tool that the unit is not routed to, the Printer routes the unit to that tool first, and the unit's `tool_now` then names it.

**Reply:** [plain ack](03-message-envelope.md#reply-fields), once the load or the unload was successfully sent to the firmware ([Firmware commands](03-message-envelope.md#firmware-commands)). Status then shows the change. `device.extruder.state` says that it runs and on which tool, unless the Printer cannot see that. The tool's `star` names the slot being loaded, and when the change has ended the tool's `snow` names the slot loaded now, or none ([Tool status](04-status-reporting.md#tool-status)). A Printer that reports `ams_status` names the step that runs there ([Filament change progress](04-status-reporting.md#filament-change-progress)).

A Printer that refuses a load because the filament would soften answers `result` `-19`. In the reply, a notice in `err_code` says whether the chamber or the unit is too warm, and `soft_temp`, an integer, is the filament's softening temperature in °C. [Temperature notifications](14-error-identifiers.md#temperature-notifications) defines the notices and says when a reply carries either field.

Load unit 0's slot 2 into tool 0, unload tool 0, and load tool 1's external slot:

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

A reply refusing a load of PLA because unit 0 is too warm; its `err_code`, 117493761, is `0700D001`:

```json
{ "print": { "command": "ams_change_filament", "sequence_id": "20059", "result": -19, "err_code": 117493761, "soft_temp": 45 } }
```

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: print.ams_change_filament {ams_id, slot_id, extruder_id}
    Printer-->>Client: reply result=0
    Printer-->>Client: push_status: device.extruder shows the load, and star the slot
    Note over Client,Printer: a Printer that reports ams_status also names each step
    Note over Printer: the load ends
    Printer-->>Client: push_status: snow names the loaded slot
```

### Box control and maintenance commands

Each of these commands is answered with a plain ack. A Printer MUST answer `result` `-19`, never `0`, to one that it does not implement ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)).

| Command | Request fields | Meaning |
|---|---|---|
| `print.ams_control` | `param` (or `action`), a string: `"resume"`, `"reset"`, `"pause"`, `"done"` or `"abort"` | Act on the filament change that runs. `"done"`: the user has seen the filament come out of the nozzle, and the change goes on from `ams_status` `sub` `0x06` ([Filament change progress](04-status-reporting.md#filament-change-progress)). `"resume"`: continue a stalled change, or, at `0x06`, push the filament again and keep waiting. `"abort"`: end the change. This protocol does not define what `"reset"` and `"pause"` ask for. |
| `print.ams_user_setting` | `ams_id` (integer): `-1`, every unit, the only value this protocol defines; `startup_read_option`, `tray_read_option`, `calibrate_remain_flag` (booleans) | Set the units' options: read the spool tags at power-on, read a spool's tag when it is inserted, estimate the filament remaining. `support_update_remain` says that the Printer accepts the last one ([Capability flags](04-status-reporting.md#capability-flags)). Status reports the three as `ams.power_on_flag`, `ams.insert_flag` and `ams.calibrate_remain_flag`, in that order ([The `ams` object](#the-ams-object)). |
| `print.ams_get_rfid` | `ams_id`, `slot_id` (integers) | Read the spool tag of a slot again. The Printer MUST refuse with `result` `-19` a slot of a unit whose topology entry does not have `rfid` `true`, and an external slot. The tray's `rfid_state` shows the read ([Trays](#trays-amsamstray-and-vir_slot)). |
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

Starts or stops drying the filament in one unit. Its gate is the manifest flag `support_remote_dry`, for a unit whose topology entry has `dryer` `true` ([Command gating](04-status-reporting.md#command-gating)); `support_fms` does not gate it. A Printer that reports the flag `true` MUST accept the command for every such unit.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_filament_drying"` |
| `sequence_id` | string | yes | |
| `ams_id` | integer | yes | The unit's id ([Slot identity](#slot-identity)). |
| `mode` | integer | yes | `0` stops drying, `1` dries for `duration` hours. |
| `filament` | string | with `mode` 1 | The filament type the unit is to dry, as `tray_type` names it, such as `"PLA"`. |
| `temp` | integer | with `mode` 1 | Drying temperature, °C, from the unit's `dry_temp_min` to its `dry_temp_max`. |
| `duration` | integer | with `mode` 1 | Hours, 1 to 24. |
| `rotate_tray` | boolean | no | `true`: turn the spools while drying, so that they dry evenly; a unit that cannot turn them dries them as they are. Absent means `false`. |
| `cooling_temp` | integer | no | °C: after drying, the unit cools below it, reporting `dry_status` `3`, before drying ends. Absent, the Printer chooses. |
| `humidity` | integer | no | No meaning in this protocol; the Printer MUST ignore it. |
| `close_power_conflict` | boolean | no | No meaning in this protocol; the Printer MUST ignore it. |

With `mode` `0` the Printer stops the unit's drying and ignores every field but `ams_id`; a stop for a unit that does not dry changes nothing and is answered `result` `0`. A drying that [`print.auto_stop_ams_dry`](#box-control-and-maintenance-commands) stops shows in status as one that `mode` `0` stops.

The Printer MUST refuse with `result` `-19`:

- a unit whose topology entry does not have `dryer` `true`;
- with `mode` `1`, a `temp` or a `duration` outside the range the table gives;
- `mode` `1` while the unit cannot start: its `dry_status` is neither `0` nor `3`, or its `dry_sf_reason` holds a reason other than `6`.

It also answers `result` `-19` to an `ams_id` that names no unit, to a `mode` other than `0` and `1`, and to `mode` `1` without `filament`, `temp` or `duration`.

**Reply:** plain ack, once the start or the stop was successfully sent to the firmware ([Firmware commands](03-message-envelope.md#firmware-commands)). The unit's `ams.ams[]` entry then shows what the command did, also when the unit fails to start or to stop ([Units](#units)).

A Printer that reports `support_remote_dry` `true` MUST report `dry_status` in the `ams.ams[]` entry of every unit whose topology entry has `dryer` `true`, and `dry_sf_reason` while a reason below holds. It SHOULD report the other three fields while they apply, when it knows them:

| Field | Reported |
|---|---|
| `dry_status` | always |
| `dry_sf_reason` | while a reason below holds |
| `dry_time` | while the unit dries, when the Printer knows it |
| `dry_sub_status` | while `dry_status` is `2`, when the Printer knows it |
| `dry_setting` | while `dry_status` is not `0`, when the Printer knows it |

It leaves out each field but `dry_status` while it has nothing to report, and the field is then gone, because the slot group is replaced whole ([The slot group](#the-slot-group)). `dry_status` alone tells whether the unit dries: a unit without `dry_time` or `dry_setting` can be drying. A Printer that does not report `support_remote_dry` `true` MAY send any of the five fields.

`dry_sf_reason` lists every condition that holds. Each but `6` stops the unit from starting to dry:

| Reason | Condition |
|---|---|
| `0` | The Printer runs a task that needs the unit. |
| `1` | Not enough power: other units dry at the same time. |
| `2` | The unit is busy: calibrating, reading a spool tag, loading or unloading. |
| `3` | Filament sits in the unit's outlet, where the heat could jam it; unloading it clears the reason. |
| `4` | The unit is starting to dry. |
| `6` | A job is in progress and may use the unit. |
| `7` | A firmware update runs. |
| `8` | The unit needs its own power supply plugged in to dry. |
| `10` | Filament sits in the unit's outlet and has to be unloaded by hand. |

Other values are reserved; like every reason but `6`, a reserved one stops a start.

Dry unit 0 at 55 °C for 8 hours, with its reply; a reply that refuses a temperature outside the unit's range; and a stop, whose other fields the Printer ignores:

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

The slot group while unit 0 heats, eight hours to go, from a single-tool Printer whose topology describes unit 0 with 4 slots and `dryer` `true`:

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

Starts or stops drying one topology zone of a unit.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"ams_zone_drying"` |
| `sequence_id` | string | yes | |
| `ams_id` | integer | yes | The parent unit, 0–239. |
| `zone_id` | integer | yes | The zone of that unit. |
| `mode` | integer | yes | `0` stops drying that zone, `1` dries for `duration` hours. |
| `filament` | string | with `mode` 1 | The type of the filament in the zone, as `tray_type` names it. |
| `temp` | integer | with `mode` 1 | Drying temperature, °C. |
| `duration` | integer | with `mode` 1 | Hours, 1 to 24 when starting; `0` is allowed when stopping. |
| `rotate_tray` | boolean | no | Turn the spools while drying. |
| `cooling_temp` | integer | no | Cooling temperature, °C. |

**Reply:** plain ack.

```json
{ "print": { "command": "ams_zone_drying", "sequence_id": "20099", "ams_id": 0, "zone_id": 1, "mode": 1, "filament": "PLA", "temp": 55, "duration": 8, "rotate_tray": false, "cooling_temp": 45 } }
```

```json
{ "print": { "command": "ams_zone_drying", "sequence_id": "20099", "result": 0 } }
```

Stop-mode request shape:

```json
{ "print": { "command": "ams_zone_drying", "sequence_id": "20100", "ams_id": 0, "zone_id": 1, "mode": 0, "filament": "", "temp": 0, "duration": 0, "rotate_tray": false, "cooling_temp": 0 } }
```

### Calibration commands that address slots

A calibration command that names a slot names it by `ams_id` and `slot_id`. [Calibration](05-commands.md#calibration) defines the fields these commands share. A Printer MUST NOT report the gate of a calibration command that it does not implement ([Command gating](04-status-reporting.md#command-gating)).

## Topology

`capabilities.topology`, in the capability manifest ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)), describes the tools, the material units, which tools each unit can feed, and any nozzle racks. Status names a unit or a tool only by its id. A Printer that implements level 5 MUST send the topology, with every tool in `tools[]`, and with `material_units` `[]` when it has no unit; a Printer below level 5 MAY send it to describe its tools. Where a row does not say what its absence means, an absent field means unknown.

| Field | Type | Required | Description |
|---|---|---|---|
| `tools[]` | array | for level 5 | One entry per tool, every tool listed. |
| `tools[].id` | string | yes | `"T0"`, `"T1"`, …, as the Printer numbers its tools, 0 to *n* − 1. |
| `tools[].filament_sensor` | boolean | no | `true` when the tool has a filament sensor, `false` when it has none. |
| `tools[].part_fan` | boolean | no | `true` when the tool has its own part-cooling fan ([`print.set_fan`](05-commands.md#printset_fan)), `false` when it has none. |
| `tools[].material_support` | object of boolean | no | Optional map from material name to whether this tool supports it, such as `{"PLA": true, "PETG": false}`. |
| `nozzle_racks[]` | array | no | Static physical nozzle racks and positions ([Nozzle racks](#nozzle-racks)). |
| `nozzle_racks[].id` | string | yes | Non-empty rack id. |
| `nozzle_racks[].kind` | string | yes | `shared` or `direct`. |
| `nozzle_racks[].positions[]` | array | yes | Physical positions of the rack. |
| `nozzle_racks[].positions[].id` | integer | yes | Position id, `0` or more. |
| `nozzle_racks[].positions[].tools` | array of tool ids | yes | Non-empty list of tools the position can serve, such as `["T0"]`. |
| `material_units[]` | array | for level 5 | The units ([Units](#units)). `[]` means the Printer has none. |

A Printer that implements level 3 SHOULD report `part_fan` for each tool, and so sends the topology with its tools also below level 5.

### Nozzle racks

`capabilities.topology.nozzle_racks[]` describes the physical racks and their positions. Status `device.nozzle` reports live occupancy, nozzle home positions and exchanges ([Nozzle status](04-status-reporting.md#nozzle-status)). A Printer that reports `support_nozzle_rack_control` `true` accepts [`print.nozzle_rack_move`](05-commands.md#printnozzle_rack_move), [`print.nozzle_rack_read`](05-commands.md#printnozzle_rack_read) and [`print.nozzle_rack_confirm`](05-commands.md#printnozzle_rack_confirm) for the racks its topology lists.

### Topology changes

The topology is part of the manifest, so [Manifest lifetime](04-status-reporting.md#manifest-lifetime) governs a change to it, such as a unit plugged in, moved to another tool or removed, or an id reused ([Units](#units)): the Printer publishes its whole new manifest before the first status report that reflects the change. From a Printer that sends the topology, every unit that status names, every tool that it names and every tool that a slot of such a unit reaches therefore has an entry in the topology it last sent.
