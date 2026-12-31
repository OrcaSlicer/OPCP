# Glossary

Part of the [Orca Printing Communication Protocol](README.md) specification. The glossary is informative: each entry links to the section that defines its term, and where an entry and that section differ, the section governs.

| Term | Meaning |
|---|---|
| Access code | The Printer's one shared secret on the LAN: the MQTT password of the LAN session and the `X-Api-Key` of every byte transfer ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)). |
| Active slot | The slot loaded in a tool at a given moment, reported as the tool's `snow` in `device.extruder` ([Active slot](06-filament.md#active-slot)). |
| AMS | The name of the status object, `ams`, in which OPCP reports every unit, whatever the hardware ([Status model](06-filament.md#status-model)). |
| Base | The last full snapshot, into which the diffs that follow it are merged. A new full snapshot replaces it ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Box | Another name for a unit ([Units](06-filament.md#units)). |
| Byte transfer | An HTTP request, on the host and port of the LAN session, that moves a file's bytes: a download of a file, of its picture or of a file of the current project, or an upload ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)). |
| Cancel code | The code in status `print_error` which says that a user cancelled the job, not that a fault ended it ([Print state machine](04-status-reporting.md#print-state-machine)). |
| `capabilities` | The object of the capability manifest that holds `flags`, `topology` and `machine_model` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)). |
| Capability flags (`capabilities.flags`) | The `support_*` flags by which a Printer reports its features: in the capability manifest, in status or in both ([Capability flags](04-status-reporting.md#capability-flags)). |
| Capability manifest | The message in which a Printer reports its optional features, as flags, its hardware, as the topology, and its extensions: the reply to `info.get_capabilities`, which the Printer also publishes unasked when it changes ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities), [Manifest lifetime](04-status-reporting.md#manifest-lifetime)). |
| Client | The client role: any program that speaks the client side of the protocol ([The system at a glance](README.md#the-system-at-a-glance)). |
| Connectivity check | An ordinary upload of a small file named `verify_job.gcode`, with which a Client can test the upload path ([Connectivity check upload](07-files-and-print-jobs.md#connectivity-check-upload)). |
| Console output | What the firmware and the Printer's own service print, and the commands sent to the firmware, reported as the entries of status `console` ([Console output](04-status-reporting.md#console-output)). |
| Current job | The job the Printer started last. A job that has finished or failed stays current until the next job starts or `gcode_state` returns to `IDLE` ([Print state machine](04-status-reporting.md#print-state-machine)). |
| Device condition | A state of the printer, or an effect of a command, that a code names in status `print_error`, in a reply's `err_code` or in an HTTP error's `error.code` ([Device conditions](14-error-identifiers.md#device-conditions)). |
| Device id | The Printer's stable identifier, `device_id`. It appears in discovery and in the topic names ([Device identity](01-discovery.md#device-identity)). |
| Diff | A `print.push_status` report with `msg` 1 that carries only changed fields ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Event | A message of the `event` namespace, which the Printer publishes on its own initiative. It names an `event`, such as `client.disconnected`, instead of a `command` ([Message classes](03-message-envelope.md#message-classes)). |
| Extension | A named addition to a Printer that OPCP does not define. Its state and its capabilities stand under its name in the `extensions` object of status and of the capability manifest, and `system.ext_cmd` addresses it by that name ([Extensions](12-versioning.md#extensions)). |
| External slot | The filament position of a tool outside any unit ([Slot identity](06-filament.md#slot-identity)). |
| Filament box heater | A heater in a filament box whose target is set directly with [`print.set_filament_box_temp`](05-commands.md#printset_filament_box_temp) and reported in status `filament_box_heaters` ([Filament box heaters](04-status-reporting.md#filament-box-heaters)). |
| Filament id | The `filament_id` of an OrcaSlicer filament preset, carried in `tray_info_idx`: it says which filament a slot holds ([Filament identity](06-filament.md#filament-identity)). |
| Filament track switch | A device that routes a unit to one of several tools at a time. The unit's topology entry lists those tools in `feeds`, and status reports the tool it is routed to now as `tool_now` ([Units](06-filament.md#units)). |
| File command | A command in the `files` namespace, such as `files.list`, that reports free space or lists, describes or changes the Printer's files ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)). |
| Firmware | The motion controller behind the Printer. It is outside the protocol ([The system at a glance](README.md#the-system-at-a-glance)). |
| Firmware command | A command that the Printer sends on to the firmware to carry out, such as a move or a print start. Its reply says that it was successfully sent to the firmware, not that it has ended ([Firmware commands](03-message-envelope.md#firmware-commands)). |
| Full snapshot | A `print.push_status` report with `msg` 0 that carries every field the Printer reports ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Gate | The signal in the capability manifest or in status by which a Printer says that it accepts a command or a part of a request, such as `support_prompt_sound` for the `sound_enable` of `print.print_option` ([Command gating](04-status-reporting.md#command-gating), [Summary](05-commands.md#summary)). |
| `gcodes` root | The Printer's print-storage area, to which a path is relative unless the request names another root ([The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root)). |
| Generic filament | One of the Orca filament library's `Generic …` presets, whose `filament_id` and type stand for a material and not for one product ([Generic filaments](06-filament.md#generic-filaments)). |
| Golden trace | A published JSON Lines file that shows a correct exchange for one flow ([Conformance artifacts](13-conformance.md#conformance-artifacts)). |
| Handshake | The exchange that follows the SUBACK of a LAN session: the requests `pushing.pushall`, `info.get_version` and `info.get_capabilities`, and the Printer's answers to them ([Handshake](02-lan-connection.md#handshake)). |
| HMS item | A health item: an entry of the status array `hms`, which names a condition of a part of the printer by its `attr` and `code` ([HMS health items](14-error-identifiers.md#hms-health-items)). |
| Identity page | The `text/plain` answer to `GET /`, which carries the Printer's `device_id`, and its `model_id` and `device_name` when it gives them. It identifies a Printer that is added by address ([Manual add by IP address](01-discovery.md#manual-add-by-ip-address)). |
| Idle keep-alive | The diff a Printer publishes when it has nothing else to send. It reports no state ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)). |
| Job in progress | The current job until it has finished or failed. `gcode_state` says whether a job is in progress ([Print state machine](04-status-reporting.md#print-state-machine)). |
| LAN session | The MQTT connection over WebSocket between a Client and a Printer, which carries every OPCP message between them ([Transport stack](02-lan-connection.md#transport-stack)). The port it uses is called the session's port ([Addressing](02-lan-connection.md#addressing)). |
| Lane | A slot of a unit, in the topology fields `lane_count` and `lane_feeds` ([Units](06-filament.md#units)). |
| Level | One of the six levels of the protocol, 1 Visible to 6 Camera, each of which includes the levels before it ([What a printer has to implement](README.md#what-a-printer-has-to-implement), [Levels](13-conformance.md#levels)). |
| Manifest push | A capability manifest that the Printer publishes unasked, because the manifest changed ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)). |
| Merged document | The state a Printer reports, as one document: the base with every later diff merged into it. `console` is no part of it ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Namespace | The top-level key of a message that names its group of commands, such as `print` or `files`. Its value is the object that holds the command, reply, report or event. A message has exactly one; any other top-level key is optional metadata ([Envelope](03-message-envelope.md#envelope)). |
| Negative trace | A published JSON Lines file that shows a malformed or refused exchange and its required outcome ([Conformance artifacts](13-conformance.md#conformance-artifacts)). |
| `ota` module | The `info.get_version` module that carries the Printer's main firmware version ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)). |
| Plain ack | A reply with `result` `0` and no command data ([Reply fields](03-message-envelope.md#reply-fields)). |
| Pressure-advance table | A Printer's table of pressure-advance (PA) calibration results, versioned by status `cali_version` and read with `print.extrusion_cali_get` ([`print.extrusion_cali_get`](05-commands.md#printextrusion_cali_get)). |
| Print history | The print jobs the Printer keeps a record of, read with `info.get_print_history`. A Printer that reports `support_print_history_delete` deletes jobs from it on `info.delete_print_history` ([`info.get_print_history`](05-commands.md#infoget_print_history), [`info.delete_print_history`](05-commands.md#infodelete_print_history)). |
| Printer | The printer-side role: the implementation built into the printer or running as a service beside its firmware ([The system at a glance](README.md#the-system-at-a-glance)). |
| Printer band | The range from which a Printer numbers its status reports of state ([`sequence_id`](03-message-envelope.md#sequence_id)). |
| Reply | The Printer's one answer to a request, on the report topic, with the request's namespace, `command` and `sequence_id` plus `result`. `pushing.pushall` is answered by a full snapshot instead ([Reply fields](03-message-envelope.md#reply-fields)). |
| Reply time | The time the protocol gives a Printer to answer a request ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). |
| Report topic | `device/{device_id}/report`, on which the Printer publishes replies, status reports, manifest pushes and events ([Topics and QoS](02-lan-connection.md#topics-and-qos)). |
| Request | A command sent to the Printer on the request topic: a namespace object with `command` and `sequence_id` ([Message classes](03-message-envelope.md#message-classes)). |
| Request topic | `device/{device_id}/request`, on which Clients publish requests ([Topics and QoS](02-lan-connection.md#topics-and-qos)). |
| `sequence_id` | A string of decimal digits that ties a reply to its request: the sender of the request chooses it, and the reply repeats it. A status report of state carries one of the Printer's own ([`sequence_id`](03-message-envelope.md#sequence_id)). |
| Slot | One filament position, in a unit or as a tool's external slot, always named by the pair `(ams_id, slot_id)` ([Slot identity](06-filament.md#slot-identity)). |
| Slot group | The status keys `ams` and `vir_slot`, which a report carries together and which replace the receiver's copy whole instead of being merged into it ([The slot group](06-filament.md#the-slot-group)). |
| Slot record | What the Printer stores about the filament in a slot and reports in the slot's tray ([Slot editing](06-filament.md#slot-editing)). |
| Stage | The current step of a job (heating, levelling, printing, …), reported as an id in `stg_cur` ([Stage fields](04-status-reporting.md#stage-fields)). |
| Status report | A `print.push_status` message: a full snapshot or a diff ([`print.push_status`](04-status-reporting.md#printpush_status)). |
| Timelapse root | The root `timelapse`, which holds the Printer's timelapse videos ([Timelapse](07-files-and-print-jobs.md#timelapse)). |
| Tool | An independent hotend, numbered from 0 like the G-code tool numbers ([Tool status](04-status-reporting.md#tool-status)). |
| Topology | `capabilities.topology` in the capability manifest: the Printer's tools, its units and which tools each unit can feed ([Topology](06-filament.md#topology)). |
| Tray | The status object of one slot, in `ams.ams[].tray[]` or `vir_slot[]` ([Trays](06-filament.md#trays-amsamstray-and-vir_slot)). |
| Unit | A multi-material unit: a device with one or more slots that feeds one or more tools. Also called a box. It has an `ams_id` and an entry in the topology's `material_units[]` ([Units](06-filament.md#units)). |
