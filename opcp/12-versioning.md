# Versioning and extensions

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter explains how OPCP evolves without breaking deployed Slicers and Printers: which version identifiers exist on the wire, how each side learns what the other supports, and how a manufacturer adds data or commands of its own without colliding with future protocol additions. A Printer implementer needs it before adding anything that is not in the command and field catalogues.

## In brief

- Messages carry no version: the capability manifest's `protocol_version` `"1.1.0"` marks the protocol level, and clients do not require an exact match on it ([Version identifiers](#version-identifiers), [Compatibility within 1.x](#compatibility-within-1x)).
- From the first public release, the protocol only grows within 1.x: never rename, retype or remove a command or field, and ignore every field you do not know ([Compatibility within 1.x](#compatibility-within-1x)).
- Answer a command you do not implement, in a namespace you know, with `-19`; `reason` is optional ([Compatibility within 1.x](#compatibility-within-1x)).
- Send capability flags as a tristate, with `null` or an absent key for unknown, never `false` ([Compatibility within 1.x](#compatibility-within-1x)).
- Advertise your optional features as flags in the capability manifest ([Feature negotiation](#feature-negotiation)).
- Keep a replaced field, command or route accepted for at least two minor protocol versions ([Deprecation](#deprecation)).
- Put vendor data in an `ext` object, keyed by your vendor id, inside the namespace object ([Vendor fields](#vendor-fields)).
- Name vendor commands `{namespace}.{vendor}_{name}` and vendor flags `support_{vendor}_{feature}` ([Vendor commands](#vendor-commands), [Vendor capability flags](#vendor-capability-flags)).
- Use canonical named fields; put unrecognized vendor-specific telemetry in `ext.{vendor}` or behind vendor `support_{vendor}_{feature}` flags ([Extension boundaries](#extension-boundaries)).
- Never define a new namespace or a command name without a vendor prefix ([Reserved](#reserved)).

## Version identifiers

Individual messages carry no version. Version information exists in the places below, and only the capability manifest describes the protocol itself.

| Identifier | Where | Value | Read by |
|---|---|---|---|
| `protocol_version` | Capability manifest (top level of the `info.get_capabilities` reply) | `"1.1.0"` | No client changes its behaviour on it |
| `schema_version` | Capability manifest | `"1.1.0"` | Not read by any client |
| `version` | `pushing.pushall` request | `1` | Sent by the Slicer; Printers do not need to read it |
| Firmware version | `info.get_version`, `module[]` entry named `ota`, field `sw_ver` | Free-form string | Read by clients |
| Client version | The client's WebSocket and HTTP `User-Agent` | — | Informational |

The manifest's optional `agent_id` names the implementation (for example `"example-firmware"`); no client reads it. Beyond that, the protocol carries a Printer's software version only in `sw_ver` and a client's only in `User-Agent`.

The message schema also defines optional top-level metadata (`protocol_version`, `schema_version`, `sent_at_utc_ms`, `source`) next to the namespace object, and a status report may carry its timestamp `t_utc` there ([Timestamps](03-message-envelope.md#timestamps)). A receiver MUST ignore top-level keys it does not recognise.

## Compatibility within 1.x

The rules below hold from the first public release of the protocol. Until that release, the specification changes in place, under the same `protocol_version`. From it on, within protocol major version 1, the protocol only grows:

- New commands, fields, namespaces and manifest keys MAY be added, and they share `protocol_version` `"1.1.0"` with the base set: the value marks the major and minor level, not a revision. Clients MUST NOT require an exact match on it.
- Existing command names, field names, field types and meanings MUST NOT change or disappear. The Slicer reads most known fields without type checks: a known field with an unexpected JSON type can stop it from processing the rest of that message.
- A receiver MUST ignore fields it does not know, in every namespace object and in the manifest.
- A Printer MUST answer a command it does not implement in a namespace it knows with an error reply, `result` `-19`, rather than staying silent. It MAY include a `reason`:

  ```json
  {"print":{"command":"buzzer_ctrl","sequence_id":"20044","result":-19,"reason":"unsupported command"}}
  ```

- A request in a namespace the Printer does not know is dropped without a reply ([Malformed requests](03-message-envelope.md#malformed-requests)), so a client cannot tell it from a lost message.
- Capability flags follow a tristate contract: `true`, `false`, an integer or an object is authoritative; `null` or an absent key means unknown. A Printer MUST NOT send `false` to mean "unknown".

A breaking change requires protocol major version 2. Version 1 has no in-band way to negotiate a major version, so a Printer cannot offer two major versions on the same topics.

## Feature negotiation

The capability manifest, returned by `info.get_capabilities`, is the feature-negotiation mechanism. Its full field list is in [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities), and [Command gating](04-status-reporting.md#command-gating) gives the commands a Slicer sends only when a flag in it is `true`. The manifest lists no commands: a client sends every other command without a gate, and a Printer answers one it does not implement with `-19`. A client requests it when it connects, and again until it has a usable reply. Whenever the manifest changes, the Printer pushes the whole new manifest unasked, before the first status that reflects the change, and the client replaces its manifest; it keeps the manifest until it receives another usable manifest, a pushed one or a reply ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)). The hardware, the manifest's topology, changes the same way ([Topology changes](06-filament.md#topology-changes)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: info.get_capabilities (sequence_id 20004)
    Printer-->>Slicer: manifest (protocol_version, flags, topology)
    Note over Slicer: client keeps the manifest until it receives another usable manifest
    alt support_fms true
        Slicer->>Printer: print.ams_change_filament
        Printer-->>Slicer: reply with result 0
    else support_fms not true
        Note over Slicer: the client sends no load or unload
    end
    Slicer->>Printer: command the Printer does not implement
    Printer-->>Slicer: result -19, unsupported command
```

## Deprecation

From the first public release, a replaced field, command or route MUST stay accepted for at least two minor protocol versions after its replacement is published, and the replacement MUST be documented together with the deprecation. During that window both forms work; clients, for example, read both manifest locations. A Printer SHOULD emit the new form as soon as it implements it, and MAY keep emitting the old form until the window ends.

## Vendor extensions

A manufacturer MAY add data and commands of its own. The rules below keep extensions from colliding with each other and with future protocol additions, and keep them valid under the published schemas.

Pick a **vendor id**: a short lowercase name of letters only, such as `acme`. Letters only, because command names allow only `a`–`z` and `_`.

### Vendor fields

- Put vendor fields inside the namespace object of a message, in one object named `ext` that holds one object per vendor id. Never add them at the top level of a message.
- Never change the meaning or type of a canonical field. Put a variant of a canonical value under `ext` instead.
- Never add a `result` field to a report.

```json
{"print":{"command":"push_status","sequence_id":"31002","msg":1,"print_percent":42,"ext":{"acme":{"enclosure_door":"closed","filter_hours":118}}}}
```

The Slicer ignores `ext`, and the message schema accepts it. A `print` object's `ext` is unrelated to the boolean `online.ext`, which the protocol does not define.

### Vendor commands

- Name a vendor command `{namespace}.{vendor}_{name}` in an existing namespace, using `a`–`z` and `_` only, for example `print.acme_purge_nozzle`.
- Report a vendor flag for it, such as `support_acme_purge_nozzle`, so clients can discover it ([Vendor capability flags](#vendor-capability-flags)).
- Answer it like any command: echo `command` and `sequence_id`, and include `result`.
- The canonical message schema enumerates the commands it knows, so a vendor command does not validate against it. Validate vendor commands with a schema of your own.

```json
{"print":{"command":"acme_purge_nozzle","sequence_id":"20031","length_mm":40}}
```

```json
{"print":{"command":"acme_purge_nozzle","sequence_id":"20031","result":0,"reason":""}}
```

### Vendor capability flags

- Name a vendor flag `support_{vendor}_{feature}`. The message schema requires every key in a manifest's `capabilities.flags` to match `support_[a-z0-9_]+`. Values follow the tristate contract.
- A vendor feature switch is a vendor flag too.
- The Slicer ignores flags it does not know.

A manifest that advertises one vendor command and one vendor feature, each with its flag:

```json
{
  "protocol_version": "1.1.0",
  "schema_version": "1.1.0",
  "capabilities": {
    "flags": { "support_send_to_sd": true, "support_chamber": null, "support_acme_purge_nozzle": true, "support_acme_enclosure": true }
  }
}
```

### Extension boundaries

Canonical named fields are OPCP. Use canonical named fields whenever this specification defines one. Unrecognized vendor-specific telemetry belongs in the `ext.{vendor}` object of the relevant namespace object (`print.ext.{vendor}` in `push_status`, `info.ext.{vendor}` in manifest or version replies, and so on), or behind a vendor `support_{vendor}_{feature}` flag ([Vendor fields](#vendor-fields), [Vendor capability flags](#vendor-capability-flags)). Vendor commands follow their own schema ([Vendor commands](#vendor-commands)); senders put vendor data in `ext`, and receivers ignore unknown keys in open objects ([Compatibility within 1.x](#compatibility-within-1x)). Do not encode canonical data as vendor-specific packed fields, and a Printer MUST NOT send a vendor-defined duplicate or alias field where a canonical field exists; canonical aliases defined by this specification, such as `spaghetti_detector` for `printing_monitor`, remain valid.

| Area | Canonical boundary |
|---|---|
| Firmware and upgrade | `info.get_version` `module[]`; `upgrade_state.status`, `progress`, `new_version_state`, `force_upgrade`, `err_code`, `ota_new_version_number` and `new_ver_list`; consistency recovery uses `upgrade_state.consistency_request` and `upgrade.consistency_confirm` gated by `support_consistency_recovery`; module profile inventory and selection use `upgrade_state.module_profiles[]`. Recovery verification and module flash mechanics remain private; no firmware URL, image or rollback is defined |
| AMS and controller | Matching module versions in `info.get_version` and profile versions in `upgrade_state.module_profiles[]`; stage fields `stg`, `stg_cur`, `stg_cd`; `gcode_line_number`; `print_error`; tool `device.extruder.info[].info` bits 16 and 1; `device.links[]` `toolhead`/`material_unit` states; `device.firmware.build_channel`; `device.extruder.info[].filam_bak` stays empty-only while refill groups use `ams.backup_groups` |
| Job state and details | `gcode_state` is the only job-state representation; job details are flat `print` fields (`subtask_name`, `gcode_file`, `print_percent`, `print_remain_time`, `layer_num`, `total_layer_num`, `plate_idx`, `print_type`, etc.). There is no nested `job` object or `job_state` field |
| Camera transport | `ipcam.streams` entries `{mode, url}` where a verified usable LAN `stream_url` maps to `rtsp` (RTSP/RTSPS), `http` (continuous MJPEG) or `http_snapshot` (still image), best first and `[]` withdrawal, omitting unknown, opaque and credential-bearing URLs; optional `ipcam.rtsp_url` is display-only; `ipcam.virtual_camera`, `ipcam.recording`, orientation fields and `device.cam` storage; availability-only flags `support_remote_liveview`, `support_remote_file_transfer` and `support_model_download` carry no credentials, endpoints or new commands. Vendor-specific camera transport, relay, auth, session and credential fields are never published, even in `ext` |
| Camera AI halting | `halt_print_sensitivity` is `low`, `medium` or `high` with no `never_halt` value; `printing_monitor` keeps its canonical state field with the `spaghetti_detector` alias; detector states and sensitivities use their named fields and manifest-only `support_xcam_*` flags |
| Rack and nozzle | `device.extruder` and `device.nozzle` named fields (`hnow`, `id`, `diameter`, `type`, reader fields, `p_t`, `c_t`, `home_position`, `metadata_reliable`, `condition`, `thermal_state`, `wear_percent`); `device.extruder.info[].snow`; topology `nozzle_racks[]` with positions and tools; status `device.nozzle.racks[]` and `device.nozzle.exchange`; separate `support_refresh_nozzle`; `wear_percent` only from a verified normalized scale, never raw vendor `wear`; `upgrade.upgrade_confirm.src_id` is a separate canonical command field |
| Airflow and device modes | `device.airflow`, `print.set_airflow` and manifest flags `support_airflow_control`/`support_cooling_filter`; `device.airflow.parts[]` describes non-standard actuators only, while fixed fan indices `1`/`2`/`3`, `fan_gear`, fan speed strings, `print.set_fan` and `print_options.air_purification` remain canonical for existing fans and stay unchanged; `capabilities.device_modes[]`, status `device.mode`, `capabilities.extension_types[]` and complete status `device.extension_modules[]`; raw vendor airflow mode numbers, submodes (including unverified submode polarity), packed part ids and `255` sentinels are not canonical status, and only a verified adapter translation may map them to canonical airflow modes and parts. Non-FDM mode defines no laser/cutting job execution or interlocks. Tool and slot state remains in `device.extruder`, `ams` and `vir_slot` |
| Flags and packed bundles | Named status fields (`homed_axes`, `home_state`, `print_options`, temperatures and `device.settings`), canonical `support_*` flags and named fields. `support_internal_storage_print` pairs with `device.storage.print_medium` and `device.storage.removable_state` (separate from `sdcard`/free-space/timelapse rules, with `sdcard` authoritative); `support_upgrade_kit` pairs with `device.upgrade_kit_installed`; `capabilities.calibration.pa_auto_method`; `external_change_assist` job option; transport flags map to existing commands `print.home`, `print.xyz_ctrl` and `print.set_bed_temp` or remain internal or omitted. Truly internal transport/controller details and validity markers stay omitted, and only vendor data with no canonical home may use a vendor `support_{vendor}_{feature}` flag or `ext.{vendor}` |
| Multicolour and material capacity | Status keeps canonical tray `cols`/`ctype` permissive for historical and unknown values; controlled manual multicolour writes use paired `cols`/`ctype` on `print.ams_filament_setting` under `support_manual_multicolor`; capacity uses `capabilities.limits.max_job_filaments` and `max_slot_colors`; interchangeable refill candidates use `ams.backup_groups`; job options use `pa_profile_mode` and `external_change_assist` under their flags. A 32-colour capability `true` means 32 only when `max_job_filaments` is actually 32; `false` does not establish 16. Capacity is never inferred from a spool colour count, slot count or `filament_index` |
| Drying zones | Topology `material_units[].zones[]` and status `ams.ams[].zone_info[]` with shared drying and sensor definitions; zone `dry_temp_min`/`dry_temp_max` are optional overrides inheriting the unit range when omitted; `print.ams_zone_drying` gated by `support_zone_drying`; drying fans are reported once at unit scope in `dry_fan1_on`/`dry_fan2_on` |
| Safety controls | `device.settings` readbacks (`door_open_check`, `lamp_close_recheck`, `save_remote_print_file_to_storage`) and `print_options`; `door_open_check` is controlled by `system.set_door_stat`, `save_remote_print_file_to_storage` by `system.print_cache_set`, and idle heating protection through `print.print_option` with the manifest flag and the boolean `print_options.idle_heating_protection` readback; `lamp_close_recheck` remains readback-only |
| Device telemetry, storage, links and firmware | `device.storage.print_medium` paired with `support_internal_storage_print`, and `device.storage.removable_state` diagnostic enum (`absent`, `ready`, `error`, `read_only`, `unknown`) with `sdcard` authoritative for usability (separate from free-space/timelapse rules); `device.upgrade_kit_installed` paired with `support_upgrade_kit`; `device.power.input_voltage_v` as the canonical power measurement; complete `device.filament_switches[]` with unique switch ids and route ports and optional `filament_present` sensors; complete `device.links[]`; optional `device.firmware.build_channel`; `topology.tools[].material_support`; internal controller and transport details remain private or omitted |

The following representations are not part of OPCP status:

- **Job mapping.** `print.mapping`, `print.filament_mapping` and `print.ams_mapping` MUST NOT appear in `push_status`, including inside `print.ext.{vendor}` under any name that reports the job's map. The only canonical home is `filament_mapping` on `print.project_file` and `print.gcode_file` ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)). The message schema rejects the top-level status keys; a mapping smuggled into `ext` is still a protocol violation.
- **Nested job representation.** `print.job`, `print.job.job_state` and top-level `print.job_state` are not OPCP status; job state is `gcode_state` and job details are flat `print` fields ([Job and progress](04-status-reporting.md#job-and-progress)). The message schema rejects these keys.
- **AMS masks and unit `info`.** No `ams_exist_bits`, `tray_exist_bits`, `tray_read_done_bits`, `tray_reading_bits`, `tray_is_bbl_bits`, `tray_now`, `tray_tar` or `ams.ams[].info`; these are forbidden in status and MUST NOT be moved into `ext` to evade the prohibition ([Slot identity](06-filament.md#slot-identity)).
- **Packed temperature, home and nozzle fields.** `device.bed_temp`, `device.ctc`, `home_flag`, `cfg`, `fun`, `fun2`, `aux`, `stat`, `bambu_additive` and [packed rack/nozzle fields](04-status-reporting.md#nozzle-status) are not canonical status; use the named fields. `flag3` is a packed field a Printer SHOULD omit, not a named status field. Existing canonical packed fields such as `device.extruder.state`, `device.extruder.info[].temp`, `info`, `snow`/`star`/`spre`, `fan_gear` and `ams_status` remain valid and are not replaced.
- **Vendor sentinel collisions.** `device.fila_switch.out` `14` (`0xE`) is a vendor sentinel, not tool 14; it MUST NOT be projected into `device.extruder`, `filament_mapping` or any canonical tool field.

Job state uses `gcode_state` and job details use flat `print` fields, with no nested `job` object or `job_state`; drying zones use the canonical topology `zones[]` with optional per-zone temperature overrides inheriting the unit range, status `zone_info[]` and `print.ams_zone_drying` with no averages and unit-level drying fans; firmware consistency uses `upgrade_state.consistency_request`, `upgrade.consistency_confirm` and `support_consistency_recovery`, while module profile selection uses `upgrade_state.module_profiles[]`; multicolour metadata uses paired `cols`/`ctype` on slot writes under `support_manual_multicolor` with permissive status readback, material capacity uses `capabilities.limits`, and backup candidates use `ams.backup_groups`; job options use `pa_profile_mode` and `external_change_assist` under their flags; nozzle racks use static topology `nozzle_racks[]` with live `device.nozzle.racks[]`, `exchange` and named per-nozzle fields, free of installed identities in the topology and with slot reachability in material units' `feeds`/`lane_feeds`; airflow uses `device.airflow` and `print.set_airflow` under `support_airflow_control`/`support_cooling_filter`, with non-standard actuators only, fixed fan controls unchanged, and no raw vendor airflow numbers or unverified submode translation; device modes use `capabilities.device_modes[]` and `device.mode`, and extension modules use `capabilities.extension_types[]` and complete `device.extension_modules[]` with calibration categories rather than completion; camera and file transport availability flags are informational only and vendor-specific camera transport, relay, auth, session and credential fields are never published even in `ext`, while usable LAN `stream_url` values map only to verified `ipcam.streams` entries; remaining device telemetry uses `device.storage.print_medium`, `device.storage.removable_state` (diagnostic only, with `sdcard` still authoritative), `device.upgrade_kit_installed`, `device.power.input_voltage_v`, complete `device.filament_switches[]`/`device.links[]` and `device.firmware.build_channel`, with validity markers omitted; idle heating protection is controlled through `print.print_option` and read back as the boolean `print_options.idle_heating_protection`, `door_open_check` and `save_remote_print_file_to_storage` through `system.set_door_stat` and `system.print_cache_set`, and `lamp_close_recheck` remains readback-only. A vendor command reply uses the standard numeric `result` contract, never a string outcome ([Vendor commands](#vendor-commands)).

### Reserved

New namespaces and command names without a vendor prefix are reserved for the protocol. A vendor MUST NOT define them. A namespace of its own would not work anyway: Printers drop requests in a namespace they do not know without a reply, and the message schema knows no other namespace.
