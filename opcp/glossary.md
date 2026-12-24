# Glossary

Part of the [Orca Printing Communication Protocol](README.md) specification.

| Term | Meaning |
|---|---|
| Access code | The printer's LAN secret: 8 to 12 ASCII letters and digits, used as the MQTT password of the LAN session ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)). |
| Active slot | The slot loaded in a tool at a given moment, reported as the tool's `snow` in `device.extruder` ([Active slot](06-filament.md#active-slot)). |
| Agent | The part of a Slicer that speaks one printer protocol. The Slicer's **Orca agent** speaks this protocol. |
| AMS | The name of the status object, `ams`, in which OPCP reports every box, whatever the hardware ([Status model](06-filament.md#status-model)). |
| Box | A multi-material unit (an AMS, MMU or AFC unit) with a stable `ams_id`, 0 to 239, described in the `topology` with the tools it can feed ([Units](06-filament.md#units)). |
| Byte transfer | An HTTP request on the LAN session's port that moves a file's bytes: a download, a file's picture or an upload, each with the access code as `X-Api-Key` ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)). |
| Capabilities | Two different things: the **capability manifest** and the manifest's **`capabilities.flags`** (each in this table). |
| Capability flags (`capabilities.flags`) | The `support_*` hardware flags inside the capability manifest: `true`, `false`, an integer or an object is authoritative, `null` or absent means unknown ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)). |
| Capability manifest | The reply to `info.get_capabilities`: the features a Printer has, as flags, and its hardware. The Slicer uses it to enable or refuse optional commands ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)). |
| Connectivity check | The upload of a 16-byte `verify_job.gcode` with which the Slicer tests the LAN upload path before a LAN print or a send, and when the user re-enters a Printer's address after a failed send ([Connectivity check upload](07-files-and-print-jobs.md#connectivity-check-upload)). |
| Console output | What the printer firmware and the Printer's own service print, and the commands sent to the firmware, reported in status `console` for clients that show a console, one entry for each thing printed or sent in one go ([Console output](04-status-reporting.md#console-output)). |
| Device id | The Printer's stable identifier on the LAN, `device_id`. It appears in discovery and in the LAN topic names ([Device identity](01-discovery.md#device-identity)). |
| Diff | A `print.push_status` report with `msg` 1 that carries only changed fields ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Diff base | The full snapshot a Printer's later diffs build on. Each new full snapshot replaces it ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Event | A message the Printer publishes on its own initiative, with an `event` key instead of `command` and no `sequence_id`, such as `client.disconnected` ([Message classes](03-message-envelope.md#message-classes)). |
| Extension | Something added to a Printer that OPCP does not define, by its manufacturer or by a plugin's author. It has a name of its own, under which its state and its capabilities stand in the `extensions` object of status and of the capability manifest, and by which `system.ext_cmd` addresses it ([Extensions](12-versioning.md#extensions)). |
| External slot | The spool holder of a tool, outside any box: `ams_id` 255 − tool number, `slot_id` 0 ([Slot identity](06-filament.md#slot-identity)). |
| Filament id | The `filament_id` of an OrcaSlicer filament preset, carried in `tray_info_idx`: the key between a spool and a preset ([Filament identity](06-filament.md#filament-identity)). |
| Filament track switch | An accessory that routes one box to either of two tools. The box's topology entry lists both tools in `feeds`, and status reports the tool it is routed to now as `tool_now` ([Units](06-filament.md#units)). |
| Firmware command | A command that the Printer sends on to the printer firmware to carry out, such as a move or a print start. It is answered once it was successfully sent to the firmware, not once it has ended ([Firmware commands](03-message-envelope.md#firmware-commands)). |
| File command | An MQTT command in the `files` namespace that reports free space or lists, describes or changes the Printer's files, such as `files.list`, sent on the LAN session like any other command ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)). |
| `support_fms` | The manifest flag that says the Printer bridges physical filament commands (load and unload, box control, RFID refresh, drying stop) ([Capability advertisement](06-filament.md#capability-advertisement)). |
| Full snapshot | A `print.push_status` report with `msg` 0 that carries every field the Printer reports ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Gate signal | The field or flag whose value makes the Slicer offer a control and send its command, such as `support_prompt_sound` for `print.print_option` `sound_enable` ([Summary](05-commands.md#summary), [Capability flags](04-status-reporting.md#capability-flags)). |
| `gcodes` root | The Printer's print-storage area, which every upload, move and print file path is relative to; `files.list`, `files.metadata`, `files.delete` and downloads also take the `timelapse` root, where the Printer keeps its timelapse videos ([The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root)). |
| Generic filament | One of the Orca filament library's `Generic …` presets, whose `filament_id` and type a Printer reports for a material it recognises ([Generic filaments](06-filament.md#generic-filaments)). |
| Golden trace | A published JSON Lines file that shows a correct exchange for one flow ([What each trace covers](13-conformance.md#what-each-trace-covers)). |
| HMS | Health-management items, reported in the `hms` status array ([Errors](04-status-reporting.md#errors)). |
| Identity page | The `text/plain` page at `GET /` with `device_id=`, `model_id=` and `device_name=` lines, read when a printer is added by address ([Manual add by IP address](01-discovery.md#manual-add-by-ip-address)). |
| Merged document | A client's copy of a Printer's state: the last full snapshot with every later diff merged in. Every report is read from it ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Namespace | The one namespace key at the top level of a message (`print`, `pushing`, `info`, `system`, `camera`, …), which groups related commands; only optional metadata, such as a status report's `t_utc`, rides beside it ([Envelope](03-message-envelope.md#envelope)). |
| Negative trace | A published JSON Lines file that shows a malformed or refused exchange and the required outcome ([What each trace covers](13-conformance.md#what-each-trace-covers)). |
| `ota` module | The `info.get_version` module that carries the Printer's main firmware version. It needs no `sn` ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)). |
| PA table | A Printer's table of pressure-advance calibration results, which the Slicer reads with `print.extrusion_cali_get` ([`print.extrusion_cali_get`](05-commands.md#printextrusion_cali_get)). |
| Print history | The jobs a Printer has printed, which it keeps itself, returns with `info.get_print_history`, searched and a page at a time, and deletes with `info.delete_print_history` when it reports `support_print_history_delete` ([`info.get_print_history`](05-commands.md#infoget_print_history), [`info.delete_print_history`](05-commands.md#infodelete_print_history)). |
| Printer band | The `sequence_id` range `30000`–`999999999` for the Printer's own status reports of state, taken from one counter, normally one value per report. The idle keep-alive carries no `sequence_id` ([`sequence_id`](03-message-envelope.md#sequence_id)). |
| Producer band | A `sequence_id` range reserved for one sender: the Slicer, or the Printer's status reports ([`sequence_id`](03-message-envelope.md#sequence_id)). |
| Reply | The Printer's one answer to a request, on the report topic, with the request's namespace, `command` and `sequence_id` plus `result` ([Reply fields](03-message-envelope.md#reply-fields)). |
| Report topic | `device/{id}/report`. The Printer publishes replies, status reports and events here ([Topics and QoS](02-lan-connection.md#topics-and-qos)). |
| Request | A command sent to the Printer on the request topic: a namespace object with `command` and `sequence_id` ([Message classes](03-message-envelope.md#message-classes)). |
| Request topic | `device/{id}/request`. Clients publish commands here ([Topics and QoS](02-lan-connection.md#topics-and-qos)). |
| `sequence_id` | A string of digits chosen by the sender of a request and echoed in the reply ([`sequence_id`](03-message-envelope.md#sequence_id)). |
| Serial prefix | The first three characters of a device id, by which the Slicer looks up error texts ([Errors](04-status-reporting.md#errors)). |
| Simulator | A simulated complete Printer to compare a Printer's answers against. It is not part of this specification ([Test tools outside this specification](13-conformance.md#test-tools-outside-this-specification)). |
| Slot | One filament position: a lane of a box, or an external spool, always named by the pair `(ams_id, slot_id)` ([Slot identity](06-filament.md#slot-identity)). |
| Slot group | `ams` and `vir_slot`: the status keys a level-5 Printer sends together, and that a receiver replaces whole instead of merging them ([The slot group](06-filament.md#the-slot-group)). |
| Stage | The current step of a job (heating, levelling, printing, …), reported as `stg_cur`, whose label the Slicer shows ([Stage fields](04-status-reporting.md#stage-fields)). |
| Status report | A `print.push_status` message: a full snapshot or a diff ([`print.push_status`](04-status-reporting.md#printpush_status)). |
| Topology | `capabilities.topology` in the capability manifest: the Printer's tools, its units and which tools each unit can feed. Status names units and tools by id, and the Printer publishes a new manifest whenever its topology changes ([Topology](06-filament.md#topology)). |
| Tool | An independent hotend, numbered from 0 like the G-code tool numbers. A Printer reports up to 15 tools in `device.extruder` ([Tool status](04-status-reporting.md#tool-status)). |
| Virtual tray id | An external slot's id in status: the string `"255"`, `"254"`, …, equal to its `ams_id` ([Slot identity](06-filament.md#slot-identity)). |
| `xm` | A module name that, like `ota`, needs no `sn` in an `info.get_version` reply. An OPCP Printer has no use for it ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)). |
