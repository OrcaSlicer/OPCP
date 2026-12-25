# Testing an implementation

This document says how to check an implementation of OPCP with the artifacts of this repository. It is not part of the specification: the text of [`opcp/`](opcp/README.md) decides what an implementation has to do, and each check below links to the section that states the rule. [Conformance](opcp/13-conformance.md) defines what it means to conform and which artifacts are published.

## What each trace covers

A trace is a file that shows one exchange, message by message. The traces in `golden/` follow the specification. Those in `negative/` show malformed, refused and out-of-order exchanges, with the outcome that the specification gives. The Level column names the levels whose rules a trace shows; `—` marks what lies [outside the levels](opcp/13-conformance.md#outside-the-levels). A flow can also use a command of another level, as `golden/12_chamber_drying_camera` ends with a print start.

| Trace | Level | Flow | Rules it shows |
|---|---|---|---|
| [`golden/01_connect_initial_sync`](golden/01_connect_initial_sync.jsonl) | 2 | The three handshake requests of chapter 2 and their answers | [Handshake](opcp/02-lan-connection.md#handshake), [Required fields](opcp/04-status-reporting.md#required-fields), [Version reporting](opcp/04-status-reporting.md#version-reporting-infoget_version), [Capability reporting](opcp/04-status-reporting.md#capability-reporting-infoget_capabilities) |
| [`golden/02_print_lifecycle_pause_resume_cancel`](golden/02_print_lifecycle_pause_resume_cancel.jsonl) | 3, 4 | A `print.project_file` start, then `print.pause`, `print.resume` and `print.stop` | [Print state machine](opcp/04-status-reporting.md#print-state-machine), [Job control](opcp/07-files-and-print-jobs.md#job-control-pause-resume-stop) |
| [`golden/03_filament_change`](golden/03_filament_change.jsonl) | 5 | `print.ams_change_filament`: a load into tool 1 of a two-tool Printer | [`print.ams_change_filament`](opcp/06-filament.md#printams_change_filament--load-or-unload), [Filament change progress](opcp/04-status-reporting.md#filament-change-progress), [Tool status](opcp/04-status-reporting.md#tool-status) |
| [`golden/04_camera_control`](golden/04_camera_control.jsonl) | 6 | `camera.ipcam_timelapse` and `xcam.xcam_control_set`, then the settings and the stream URLs in status | [Camera control commands](opcp/08-camera.md#camera-control-commands), [Camera AI modules](opcp/08-camera.md#camera-ai-modules-xcam), [`streams` entries](opcp/08-camera.md#streams-entries) |
| [`golden/05_upgrade_flow`](golden/05_upgrade_flow.jsonl) | 3 | An offered firmware update, `upgrade.upgrade_confirm`, the progress in status, then `info.get_version` | [Firmware and upgrade](opcp/05-commands.md#firmware-and-upgrade), [Firmware update state](opcp/04-status-reporting.md#firmware-update-state) |
| [`golden/06_filament_slots`](golden/06_filament_slots.jsonl) | 5 | A manifest with a six-slot unit, then `print.ams_filament_setting` for an external slot and for a slot of the unit | [Units](opcp/06-filament.md#units), [The slot group](opcp/06-filament.md#the-slot-group), [`print.ams_filament_setting`](opcp/06-filament.md#printams_filament_setting--write-a-slot-record) |
| [`golden/07_filament_mapping`](golden/07_filament_mapping.jsonl) | 5 | A mapped `print.project_file` on a two-tool Printer, then an unmapped one | [Mapping rules](opcp/06-filament.md#mapping-rules) |
| [`golden/09_slot_group`](golden/09_slot_group.jsonl) | 5 | A unit is unplugged: a manifest push, then the slot group without the unit. Then the record of an external slot changes | [Topology changes](opcp/06-filament.md#topology-changes), [Manifest lifetime](opcp/04-status-reporting.md#manifest-lifetime), [The slot group](opcp/06-filament.md#the-slot-group) |
| [`golden/10_motion_controls`](golden/10_motion_controls.jsonl) | 3 | `print.home`, `print.xyz_ctrl` as a jog and as a move to a position, `print.set_extrusion_length`, `print.set_fan`, `print.motors_off` and `print.emergency_stop` | [Motion and temperature](opcp/05-commands.md#motion-and-temperature), [`print.set_fan`](opcp/05-commands.md#printset_fan), [`print.emergency_stop`](opcp/05-commands.md#printemergency_stop), [Homed axes and print options](opcp/04-status-reporting.md#homed-axes-and-print-options) |
| [`golden/11_file_commands`](golden/11_file_commands.jsonl) | 4 | `files.list`, `files.metadata` and `files.delete` in the `gcodes` root, `files.list` and `files.delete` in the `timelapse` root, then a filtered and sorted page of a list | [File commands and transfers](opcp/07-files-and-print-jobs.md#file-commands-and-transfers), [Listing a directory](opcp/07-files-and-print-jobs.md#listing-a-directory), [File metadata](opcp/07-files-and-print-jobs.md#file-metadata), [Deleting and moving files](opcp/07-files-and-print-jobs.md#deleting-and-moving-files), [Timelapse](opcp/07-files-and-print-jobs.md#timelapse) |
| [`golden/12_chamber_drying_camera`](golden/12_chamber_drying_camera.jsonl) | 3, 5, 6 | `print.close_air_filt` during a purification; a start and a stop of `print.ams_filament_drying`; `camera.ipcam_cap_pic_set`; the timelapse storage check and the delete that makes room before a print start | [`print.close_air_filt`](opcp/05-commands.md#printclose_air_filt), [`print.ams_filament_drying`](opcp/06-filament.md#printams_filament_drying--dry-a-unit), [Camera control commands](opcp/08-camera.md#camera-control-commands), [Timelapse storage](opcp/08-camera.md#timelapse-storage) |
| [`golden/13_skip_objects`](golden/13_skip_objects.jsonl) | — | A `print.project_file` start, `GET /files/project_file` for the objects of the plate, then `print.skip_objects` | [`print.skip_objects`](opcp/05-commands.md#printskip_objects), [Objects of a job](opcp/07-files-and-print-jobs.md#objects-of-a-job), [Files of the current project](opcp/07-files-and-print-jobs.md#files-of-the-current-project) |
| [`golden/14_pa_table`](golden/14_pa_table.jsonl) | 3 | `print.extrusion_cali_get` for the whole pressure-advance table, then a nozzle swap in status | [`print.extrusion_cali_get`](opcp/05-commands.md#printextrusion_cali_get), [Nozzle status](opcp/04-status-reporting.md#nozzle-status) |
| [`golden/15_job_options`](golden/15_job_options.jsonl) | 4 | A `print.project_file` with job options, and the stages they run as | [Job options](opcp/07-files-and-print-jobs.md#job-options), [Stage fields](opcp/04-status-reporting.md#stage-fields) |
| [`golden/16_error_contract`](golden/16_error_contract.jsonl) | 2, 3, 5 | Temperature notices in the replies to `print.ams_change_filament` and `print.set_ctt`; then device conditions and HMS items in status, a cancel, and the reports that clear them | [Temperature notifications](opcp/14-error-identifiers.md#temperature-notifications), [Boxes and slots](opcp/14-error-identifiers.md#boxes-and-slots), [Errors](opcp/04-status-reporting.md#errors) |
| [`golden/17_batch_files_and_history`](golden/17_batch_files_and_history.jsonl) | 4 | `files.delete` and `files.metadata` with `paths`; a search with `info.get_print_history`; `info.delete_print_history` by `ids`, by a range and with `all` | [Deleting several files](opcp/07-files-and-print-jobs.md#deleting-several-files), [Metadata of several files](opcp/07-files-and-print-jobs.md#metadata-of-several-files), [`info.get_print_history`](opcp/05-commands.md#infoget_print_history), [`info.delete_print_history`](opcp/05-commands.md#infodelete_print_history) |
| [`golden/18_commands_while_busy`](golden/18_commands_while_busy.jsonl) | 3 | A `print.gcode_line` that waits for heat, a `print.set_bed_temp` behind it, and a `print.home` that fails | [Firmware commands](opcp/03-message-envelope.md#firmware-commands), [Outcome after the reply](opcp/03-message-envelope.md#outcome-after-the-reply) |
| [`golden/19_extensions`](golden/19_extensions.jsonl) | — | A manifest and status with two extensions, a `system.ext_cmd` that is accepted and two that are refused, then a manifest push without one of the extensions | [The `extensions` object](opcp/12-versioning.md#the-extensions-object), [Extension commands](opcp/12-versioning.md#extension-commands), [`system.ext_cmd`](opcp/05-commands.md#systemext_cmd) |
| [`golden/20_console_output`](golden/20_console_output.jsonl) | 2 | `console` in full snapshots and in diffs, around two `print.gcode_line` commands | [Console output](opcp/04-status-reporting.md#console-output) |
| [`negative/01_malformed_sequence_id`](negative/01_malformed_sequence_id.jsonl) | 2 | A request whose `sequence_id` is a number | [Malformed requests](opcp/03-message-envelope.md#malformed-requests) |
| [`negative/02_unsupported_command`](negative/02_unsupported_command.jsonl) | 2 | A command that OPCP does not define, and a `print.push_status` sent to the Printer | [Unknown fields and forward compatibility](opcp/03-message-envelope.md#unknown-fields-and-forward-compatibility) |
| [`negative/03_stale_diff_recovery`](negative/03_stale_diff_recovery.jsonl) | 2 | A diff before any full snapshot, then `pushing.pushall` and the full snapshot that answers it | [Full snapshots and diffs](opcp/04-status-reporting.md#full-snapshots-and-diffs) |
| [`negative/06_filament_mapping_errors`](negative/06_filament_mapping_errors.jsonl) | 5 | Print starts whose map is refused or cannot be applied, and starts whose outcome is not known after the reply | [Mapping rules](opcp/06-filament.md#mapping-rules), [Errors](opcp/06-filament.md#errors) |
| [`negative/08_slot_tool_reach`](negative/08_slot_tool_reach.jsonl) | 5 | Print starts and loads that name a tool the slot cannot reach, or no tool for a slot that reaches two; then a load that is accepted | [Units](opcp/06-filament.md#units), [Mapping rules](opcp/06-filament.md#mapping-rules), [`print.ams_change_filament`](opcp/06-filament.md#printams_change_filament--load-or-unload) |
| [`negative/09_more_than_15_tools`](negative/09_more_than_15_tools.jsonl) | 2, 3, 5 | A Printer with 16 tools: its manifest and status, and the commands it refuses | [Tool status](opcp/04-status-reporting.md#tool-status), [Slot identity](opcp/06-filament.md#slot-identity) |
| [`negative/10_print_start`](negative/10_print_start.jsonl) | 4 | Refused print starts, then a second start while the first still waits in the firmware | [What the Printer does](opcp/07-files-and-print-jobs.md#what-the-printer-does), [Job options](opcp/07-files-and-print-jobs.md#job-options), [Reply](opcp/07-files-and-print-jobs.md#reply) |
| [`negative/11_batch_requests`](negative/11_batch_requests.jsonl) | 4 | Malformed `files.delete`, `files.metadata`, `info.get_print_history` and `info.delete_print_history` requests; a well-formed `info.delete_print_history` to a Printer without `support_print_history_delete`; then deletes that reach the reply time after an entry failed | [File commands and transfers](opcp/07-files-and-print-jobs.md#file-commands-and-transfers), [Deleting several files](opcp/07-files-and-print-jobs.md#deleting-several-files), [`info.get_print_history`](opcp/05-commands.md#infoget_print_history), [`info.delete_print_history`](opcp/05-commands.md#infodelete_print_history) |

## Trace record format

Each line of a trace file is one JSON object:

| Field | Type | Required | Description |
|---|---|---|---|
| `trace_id` | string | yes | The name of the flow, the same on every line of a file |
| `step` | integer | yes | The order within the flow, from 1 |
| `direction` | string | yes | `client_to_printer`, `printer_to_client`, or `client_internal` for a step that is not an OPCP message: an HTTP exchange, or a note on the state that the steps around it depend on. Such a step states no requirement |
| `tunnel` | string | yes | Always `lan`: OPCP defines one transport |
| `expectation` | string | golden traces | What the step shows, for people. A step of a negative trace has it where the messages alone do not show the case |
| `expected_result` | string | negative traces | A short label for the outcome of the step, such as `reject_schema` or `error_response`. The labels are free text, not a vocabulary |
| `message` | object | yes | The message exactly as on the wire, with a status report's `t_utc` beside `print` ([Timestamps](opcp/03-message-envelope.md#timestamps)). For a `client_internal` step, a free-form object that is not an OPCP message |

```text
{"trace_id":"golden_print_lifecycle","step":5,"direction":"client_to_printer","tunnel":"lan","expectation":"pause request","message":{"print":{"command":"pause","sequence_id":"21002"}}}
{"trace_id":"golden_print_lifecycle","step":6,"direction":"printer_to_client","tunnel":"lan","expectation":"pause ack","message":{"print":{"command":"pause","sequence_id":"21002","result":0}}}
{"trace_id":"neg_stale_diff_recovery","step":1,"direction":"printer_to_client","tunnel":"lan","expected_result":"diff_rejected_no_base","message":{"print":{"command":"push_status","sequence_id":"35001","msg":1,"print_percent":44}}}
```

## Limits of the artifacts

A message that validates, or traffic that matches a trace, can still break a rule of a chapter, and the chapter decides.

- The schema checks the shape of one message at a time. It does not check the order of messages, how diffs merge, or whether fields agree with one another: a reply with its request, a slot with the topology, a mapping entry with the tools its slot reaches, the number of `lane_feeds` entries with `lane_count`. Nor does it check that ids are unique ([Units](opcp/06-filament.md#units)).
- No artifact checks that a Printer clears `message` and replaces `hms` as [Errors](opcp/04-status-reporting.md#errors) says, or that the `console` entries of a diff are new and that each holds a whole answer ([Console output](opcp/04-status-reporting.md#console-output)). Check these on the implementation.
- The schema tells a reply from a request by `result` ([Message classes](opcp/03-message-envelope.md#message-classes)). A reply that lacks `result` can therefore pass as a request. The two scripts below look for it in the messages that a Printer sends.
- The schema does not require every field that a chapter requires of a request, a reply or a full snapshot ([Command reference](opcp/05-commands.md), [Required fields](opcp/04-status-reporting.md#required-fields)), and it does not give every status field a type: `nozzle_temper`, `nozzle_target_temper`, `bed_temper` and `bed_target_temper` have none.
- The schema allows fields that it does not know, so it does not notice a misspelled one, nor a field or a flag that an extension puts outside its entry ([Extensions](opcp/12-versioning.md#extensions)). It is closed in three places only: an entry of `filament_mapping`, an entry of `device.extruder.info`, and `capabilities.machine_model`. That is a property of the schema, not a rule of the protocol. It does reject a command name that OPCP does not define, also in the `-19` reply with which a Printer has to answer such a command ([Unknown fields and forward compatibility](opcp/03-message-envelope.md#unknown-fields-and-forward-compatibility)).
- The schema checks that an entry of `extensions` is an object under a valid name, and that a `system.ext_cmd` has a `name` and an `action`. Everything else inside an extension's entry or command is the extension's own, and the schema does not check it.
- No schema covers what does not travel as an OPCP message: discovery, the identity page, the byte transfers and the camera streams.
- The traces are examples of exchanges, not test scripts. Their ids, values and timing are examples too.

## Validating an implementation

The steps check a Printer. They go from offline checks to a live session, and end with the conformance checklist. For a Client, [step 1](#step-1-validate-the-manifest-and-your-messages) validates the requests it sends, and a Printer, real or simulated, shows how they are answered.

### Step 1: Validate the manifest and your messages

`tools/conformance/validate_messages.py` reads records in the [trace record format](#trace-record-format), so one file can hold captured traffic and hand-written cases. It needs Python with `jsonschema` 4.0 or later:

```sh
python3 tools/conformance/validate_messages.py records.jsonl my_capabilities_reply.json
```

The second file is optional and holds the Printer's reply to `info.get_capabilities`. The script prints each message that does not match the schema and each reply without `result`, with the number of its line, and prints nothing when it finds no problem. On the golden traces it prints nothing. On the negative traces it reports the requests that break the schema on purpose, and the `-19` reply in [`negative/02_unsupported_command`](negative/02_unsupported_command.jsonl). That reply is correct: the schema defines no command of that name, so it rejects the request and its reply alike.

[Conformance artifacts](opcp/13-conformance.md#conformance-artifacts) says which messages are expected to validate. Any other validator for JSON Schema 2020-12 checks a message against the schema as well.

### Step 2: Capture real traffic

Record what the Printer publishes during the flows of the traces of each level it claims, write it in the trace record format, and run step 1 on it. Then compare the replies and reports with the golden traces for the fields they carry and the types of those fields, and the error replies with the negative traces for their `result`. The values, the timing and the order among the replies to different requests are examples.

### Step 3: Probe the WebSocket endpoint

`tools/conformance/opcp_ws_check.py` opens the LAN session at `/mqtt` with the user name and the subprotocol of the protocol, sends the three [handshake](opcp/02-lan-connection.md#handshake) requests and listens for 40 s. It needs Python with `paho-mqtt` 2.0 or later and `jsonschema` 4.0 or later:

```sh
python3 tools/conformance/opcp_ws_check.py 192.0.2.10 8280 printer-0a1b2c3d4e <access-code>
```

It prints one line for every message on the report topic: the command, the `sequence_id`, and `ok` or the problems found. It checks the `push_status`, `get_version` and `get_capabilities` messages, against the schema and for the `result` of a reply; any other message counts as `ok`. The last line gives the longest silence on the topic, which [Keep-alive and liveness](opcp/02-lan-connection.md#keep-alive-and-liveness) limits.

Run it while no other Client is connected, because the Printer sends every Client the replies to all of them. The script subscribes at QoS 0, so it does not show how the Printer delivers to a QoS 1 subscription whose PUBACKs come late or never ([Topics and QoS](opcp/02-lan-connection.md#topics-and-qos)).

### Step 4: Fill in the conformance checklist

[`conformance_checklist.md`](conformance_checklist.md) is the form for the outcome. Its introduction says how to fill it in.

## Checks per level

Each check says what to do, what to expect and where the rule is. An outcome that the specification recommends or leaves optional is marked as such, and a Printer without it can still pass. The checks do not cover a level completely: [Levels](opcp/13-conformance.md#levels) lists what belongs to each. A Printer that has a feature of a level it does not claim, such as a camera, takes the checks of that feature too.

A check that publishes a command needs an MQTT client that opens the session at `/mqtt` and shows the report topic. `opcpcheck`, the checking tool of the OPCP printer simulator, runs checks of these levels against any Printer that serves `/mqtt`.

### Level 1: Visible

1. Send an `M-SEARCH` for `urn:orcaslicer-org:device:orcasonar`. One response arrives, with the Printer's `device_id` in its `USN` and with a `LOCATION`. The name and model headers are recommended. ([M-SEARCH request](opcp/01-discovery.md#m-search-request-client--printer), [Search response](opcp/01-discovery.md#search-response-printer--client))
2. Run `curl -s http://192.0.2.10:8280/` with the Printer's address and the port of its `LOCATION`. The body has a `device_id=` line with the same id. The `model_id=` and `device_name=` lines are recommended. ([Manual add by IP address](opcp/01-discovery.md#manual-add-by-ip-address), [Device identity](opcp/01-discovery.md#device-identity))

### Level 2: Connected

1. Run the probe of [step 3](#step-3-probe-the-websocket-endpoint). The full snapshot and the replies to `info.get_version` and `info.get_capabilities` arrive, no line for them says `reply lacks result`, and the longest silence is within the limit. That they validate against the schema is recommended. ([Reply fields](opcp/03-message-envelope.md#reply-fields), [Handshake](opcp/02-lan-connection.md#handshake), [Keep-alive and liveness](opcp/02-lan-connection.md#keep-alive-and-liveness))
2. Validate the manifest and a captured full snapshot with the script of [step 1](#step-1-validate-the-manifest-and-your-messages), and check that the snapshot has every required field. ([Capability reporting](opcp/04-status-reporting.md#capability-reporting-infoget_capabilities), [Required fields](opcp/04-status-reporting.md#required-fields))
3. Read the modules of the `info.get_version` reply. One is named `ota`, and every module has a `sw_ver` that is not empty. ([Version reporting](opcp/04-status-reporting.md#version-reporting-infoget_version))

### Level 3: Controllable

1. Pause, resume and stop a print. Each command is answered `result` `0`, and `gcode_state` goes to `PAUSE`, to `RUNNING`, and to `FAILED` with the cancel code. ([Job control](opcp/07-files-and-print-jobs.md#job-control-pause-resume-stop), [Print state machine](opcp/04-status-reporting.md#print-state-machine))
2. Publish `{"print":{"command":"pause","sequence_id":"20101"}}` to an idle Printer. Nothing changes, the next print starts without pausing, and its first pause works. The reply `-19` is recommended. ([Job control](opcp/07-files-and-print-jobs.md#job-control-pause-resume-stop))
3. Publish `print.set_bed_temp`, `print.set_nozzle_temp`, `print.print_speed` and `print.home` to an idle Printer and, once the homing has succeeded, `print.xyz_ctrl`. Each is answered `result` `0`, and the targets and `home_state` follow in status. So do `homed_axes`, `spd_lvl` and `spd_mag` where the Printer reports them. ([Motion and temperature](opcp/05-commands.md#motion-and-temperature), [`print.print_speed`](opcp/05-commands.md#printprint_speed), [Homed axes and print options](opcp/04-status-reporting.md#homed-axes-and-print-options), [Fans, speed and lights](opcp/04-status-reporting.md#fans-speed-and-lights))
4. Publish `system.ledctrl` for `chamber_light` and then for `chamber_light2`. A node with a light is answered `result` `0`, and one without a light `-19`. `lights_report` follows where the Printer reports it. ([`system.ledctrl`](opcp/05-commands.md#systemledctrl))
5. Publish a command that OPCP does not define, such as the `print.teleport_head` of [`negative/02_unsupported_command`](negative/02_unsupported_command.jsonl). The reply is `-19`. A command outside the levels is no test, because a Printer can implement it. ([Unknown fields and forward compatibility](opcp/03-message-envelope.md#unknown-fields-and-forward-compatibility))
6. With `support_air_purification` `1` or more, skip a purification with `print.close_air_filt`, and compare the reply and `stg_cur` with [`golden/12_chamber_drying_camera`](golden/12_chamber_drying_camera.jsonl). ([`print.close_air_filt`](opcp/05-commands.md#printclose_air_filt))

### Level 4: Printable

1. Publish `{"files":{"command":"space","sequence_id":"20110"}}`. The reply carries `free_bytes`. Then list, read and delete files with `files.list`, `files.metadata` and `files.delete`, and compare the replies with [`golden/11_file_commands`](golden/11_file_commands.jsonl). ([Free space](opcp/07-files-and-print-jobs.md#free-space), [Listing a directory](opcp/07-files-and-print-jobs.md#listing-a-directory), [File metadata](opcp/07-files-and-print-jobs.md#file-metadata), [Deleting and moving files](opcp/07-files-and-print-jobs.md#deleting-and-moving-files))
2. Download a file and its picture with the commands below this list. The first answers `200` with the file's picture as PNG or JPEG, or `204` when the file has none. The second answers `206` with the first 100 bytes of the file, and the third, without the access code, `401`. ([Downloading a file](opcp/07-files-and-print-jobs.md#downloading-a-file), [File commands and transfers](opcp/07-files-and-print-jobs.md#file-commands-and-transfers))
3. Publish `print.project_file` for a file that does not exist, and for a file that exists while a print runs. Both replies are `-19`, and nothing starts. ([What the Printer does](opcp/07-files-and-print-jobs.md#what-the-printer-does), [Reply](opcp/07-files-and-print-jobs.md#reply))
4. Capture a print with a pause, a resume and a stop, and compare it with [`golden/02_print_lifecycle_pause_resume_cancel`](golden/02_print_lifecycle_pause_resume_cancel.jsonl) as [step 2](#step-2-capture-real-traffic) says. ([Job status](opcp/07-files-and-print-jobs.md#job-status-in-printpush_status))
5. With a flag that offers a job option, start a print that carries the option, and compare the reply and the stages with [`golden/15_job_options`](golden/15_job_options.jsonl). ([Job options](opcp/07-files-and-print-jobs.md#job-options))
6. Publish `info.get_print_history` with a `filter`, a `status` and an `offset`. `total` counts the matching jobs, `jobs` holds only matching ones, and `stats` counts every finished job. A `filter` that is not valid RE2 syntax is answered `-19`. ([`info.get_print_history`](opcp/05-commands.md#infoget_print_history))
7. With `support_files_batch` or `support_print_history_delete`, read and delete several files with `paths`, and delete jobs by `ids`, by a range and with `all`, and compare the replies with [`golden/17_batch_files_and_history`](golden/17_batch_files_and_history.jsonl). Then send the malformed requests of [`negative/11_batch_requests`](negative/11_batch_requests.jsonl). Each is answered `-19`, and nothing is read or deleted. Step 7 of that trace is not one of them: it is well formed, and a Printer with `support_print_history_delete` deletes the job. In the steps where a delete reaches the reply time after an entry failed, the reply keeps the earlier entry's `result`, and `failed` lists every entry that is not known to be deleted, the one that failed included. ([Metadata of several files](opcp/07-files-and-print-jobs.md#metadata-of-several-files), [Deleting several files](opcp/07-files-and-print-jobs.md#deleting-several-files), [`info.delete_print_history`](opcp/05-commands.md#infodelete_print_history))

```sh
curl -i -H 'X-Api-Key: <access-code>' 'http://192.0.2.10:8280/files/download?root=gcodes&path=Cube.gcode&part=thumbnail'
curl -i -H 'X-Api-Key: <access-code>' -H 'Range: bytes=0-99' 'http://192.0.2.10:8280/files/download?root=gcodes&path=Cube.gcode'
curl -i 'http://192.0.2.10:8280/files/download?root=gcodes&path=Cube.gcode'
```

### Level 5: Multi-material

1. With `support_filament_slots`, write a slot with `print.ams_filament_setting`. The reply is `result` `0`, a status report with the new record follows, and the record survives a restart of the Printer. ([`print.ams_filament_setting`](opcp/06-filament.md#printams_filament_setting--write-a-slot-record), [Delivery rules](opcp/06-filament.md#delivery-rules))
2. With `support_fms`, load and unload a slot with `print.ams_change_filament`. During the load the tool's `star` in `device.extruder` names the slot, then its `snow` does. After the unload its `snow` names no slot. ([`print.ams_change_filament`](opcp/06-filament.md#printams_change_filament--load-or-unload), [Tool status](opcp/04-status-reporting.md#tool-status))
3. With `support_filament_mapping`, start a print with `print.project_file` and a `filament_mapping` of two entries. The job feeds from the mapped slots, and no status report carries the map. ([Mapping rules](opcp/06-filament.md#mapping-rules))
4. Publish a `print.project_file` whose `filament_mapping` names a slot that is not configured. The reply is `-19`, and nothing starts. ([Slot identity](opcp/06-filament.md#slot-identity), [Errors](opcp/06-filament.md#errors))
5. Compare captured traffic with the traces of this level ([What each trace covers](#what-each-trace-covers)).

### Level 6: Camera

1. In a captured full snapshot, every URL in `ipcam.streams` has a host that a Client on the network can reach, and none carries a credential. ([`streams` entries](opcp/08-camera.md#streams-entries))
2. Fetch the URL of an `http_snapshot` entry twice with `curl`, the second time with the query parameter `_orca_frame=1` added. Both answers are complete, current images. ([LAN playback](opcp/08-camera.md#lan-playback))
3. Change a camera setting and an AI detector, and compare with [`golden/04_camera_control`](golden/04_camera_control.jsonl). Compare a change of the print snapshots and a timelapse storage check with [`golden/12_chamber_drying_camera`](golden/12_chamber_drying_camera.jsonl). ([Camera control commands](opcp/08-camera.md#camera-control-commands), [Camera AI modules](opcp/08-camera.md#camera-ai-modules-xcam), [Timelapse storage](opcp/08-camera.md#timelapse-storage))
