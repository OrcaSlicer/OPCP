# Appendix C: Known limitations of current implementations

Part of the [Orca Printing Communication Protocol](README.md) specification.

This appendix is informative. It lists behaviours of the named implementations, at the time of writing, that differ from the protocol or that a Printer has to tolerate to interoperate with them today. The chapters state the protocol's rule and link here where an implementer needs to know the difference. Each entry describes what is observable on the wire, its effect, and what a Printer (or a client) should do about it; an entry disappears when the implementation is fixed. OrcaCloud entries cover wire-visible behaviour only.

## OrcaSlicer

These entries describe OrcaSlicer's built-in Orca printer agent.

### L-SLICER-01

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The LAN session always dials TCP port 8280. A port in the discovery `LOCATION` URL, in an address the user typed or in the printer preset is used only to fetch the printer's identity. | A Printer that serves `/mqtt` on any other port is discovered but never connects. | Serve `/mqtt` on 8280 ([Addressing](02-lan-connection.md#addressing)). |

### L-SLICER-02

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| Older Slicers send the free-space check and G-code upload to `http://{host}` (port 80), or `https://{host}` (443) with an `https://` address, whatever port the Printer's address or session uses. | A Printer whose web server listens only on another port cannot receive uploads from those clients. | Serve the legacy endpoints on port 80, directly or through a reverse proxy. Native clients use the session port ([LAN HTTP surface](02-lan-connection.md#lan-http-surface)). |

### L-SLICER-03

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The legacy free-space check reads `result.disk_usage.free` into a signed 32-bit integer and compares it with the file size as an unsigned 64-bit number. | Depending on the free space, every upload passes, or uploads larger than `free` modulo 4 GiB are refused although space is free. | Report `min(free, 2147483647)` for legacy clients. Native clients use `free_bytes` ([Free-space check](07-files-and-print-jobs.md#free-space-check)). |

### L-SLICER-04

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The Slicer subscribes to the report topic requesting QoS 1, accepts QoS 1 deliveries, and never sends PUBACK. | A broker that caps unacknowledged QoS 1 messages per session stops delivering to the Slicer once the cap is reached. | Deliver reports and replies at QoS 0; at QoS 1, never stall, retransmit endlessly or disconnect over missing PUBACKs ([Topics and QoS](02-lan-connection.md#topics-and-qos)). |

### L-SLICER-05

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| `print.gcode_file` and every `files.*` request carry a 19-digit `sequence_id` (nanoseconds since the epoch). | On the LAN this is harmless. Through the Cloud, which accepts 1 to 16 digits, each such request is dropped and counted as a policy strike; eight strikes in 60 s close the Slicer's Cloud session, which it reopens a second later. The Slicer's Cloud file browser never loads and its Cloud print never reaches the Printer. | Accept `sequence_id`s of any length on the LAN ([`sequence_id`](03-message-envelope.md#sequence_id)). No workaround is possible on the Cloud leg. |

### L-SLICER-06

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| Discovery ignores an SSDP response whose non-empty `SERVER` header does not contain `OrcaSonar`. | A Printer that sends its own `SERVER` header never appears in the device list. | Omit `SERVER` ([Search response](01-discovery.md#search-response-printer--slicer)). |

### L-SLICER-07

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| On macOS, *Connect* in the add-by-address dialog skips the identity probe and opens a manual form that accepts only a 15-character serial number and a model from the Slicer's fixed built-in list. | On macOS a Printer can be added only through discovery. | Answer SSDP on every network interface the Slicer can reach ([Manual add by IP address](01-discovery.md#manual-add-by-ip-address)). |

### L-SLICER-08

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The Slicer uses `wss://` only for a stored address that begins with `https://`. It probes the identity page of such an address in plain HTTP, and a later discovery sighting rewrites the address without the scheme. | LAN TLS works only in a narrow configuration and is lost after any discovery sighting. | Serve plain `ws://`; do not depend on TLS ([TLS](02-lan-connection.md#tls)). |

### L-SLICER-10

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| A Cloud print uploads the G-code (print-job steps 1 and 2) but never calls `/start`; the Slicer then publishes `print.gcode_file` on the relay, which the Cloud drops ([L-SLICER-05](#l-slicer-05)). | No print started from OrcaSlicer through the Cloud reaches the Printer. Where the Cloud stages uploads, the Printer receives the file under `orca-cloud-<id>.gcode` with `start: false`. | Implement `print.project_file` ([`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer)). Answer a `print.gcode_file` for a missing file with an error and never print an older file of the same name. |

### L-SLICER-11

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The Slicer's Cloud printer list derives "online" from the last checkpoint's `connection.state == "online"`, not from `relay.connector_online`. | A Printer whose last checkpoint says `printing`, `paused` or `error` is listed offline; a disconnected one whose last checkpoint said `online` is listed online. | Report `connection.state` as [Status checkpoints](09-cloud-printer.md#status-checkpoints) defines it; do not bend it to this behaviour. |

### L-SLICER-14

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| Selecting a printer preset whose print host matches no known printer makes the Slicer create a printer keyed by that address and connect to it with the preset's API key (or `88888888`) as access code. | The Printer sees a session whose client id and topics carry an address instead of its device id. | Nothing: publish only on `device/{device_id}/report`; such a session shows no status ([Manual add by IP address](01-discovery.md#manual-add-by-ip-address)). |

### L-SLICER-15

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| `print.ams_change_filament` carries `ams_id` 255 for the external spool of tool 1 as well as tool 0. To a Printer in the bit-field status form, `print.ams_get_rfid` carries the slot index within a box and no box id. | On a multi-tool or multi-box Printer these requests do not say which spool or box is meant. | Refuse an ambiguous request with `errno -19` rather than guess ([`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload)). |

### L-SLICER-16

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The Slicer reads per-tool state (`device.extruder`) only when a report carries all of `cfg`, `fun`, `aux` and `stat`, and that same status form switches it to commands outside the protocol (`print.set_fan`, `print.set_extrusion_length`) and to bit fields for speed level and lamp. | A multi-tool Printer cannot show its other tools without leaving OPCP's command set. | Report as a single tool until the protocol defines a multi-tool form ([Temperatures](04-status-reporting.md#temperatures)). |

### L-SLICER-17

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The device page's *Update* tab shows "Update failed" only for `upgrade_state.status` `UPGRADE_FAIL`, and "Update successful" for every other finished value, `DOWNLOAD_FAIL`, `FLASH_FAIL` and `PRE_FLASH_FAIL` included. | A download or flashing failure reported under its own value is shown to the user as a success. | Report every failed update as `UPGRADE_FAIL` ([Firmware and upgrade](05-commands.md#firmware-and-upgrade)). |

### L-SLICER-18

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The device page shows its *Print Options* button only when `support_first_layer_inspect`, `support_ai_monitoring`, `support_build_plate_marker_detect` or `support_auto_recovery_step_loss` is `true`, although the dialog also holds the prompt-sound, tangle-detection and print-cache switches. | A Printer that has only a buzzer, a tangle sensor or a print cache cannot expose its switch. | Nothing: report each flag truthfully; never set one of the four to reach the dialog ([Capability flags the Slicer reads](04-status-reporting.md#capability-flags-the-slicer-reads)). |

### L-SLICER-19

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The *Send print job* dialog disables *Send* when the Printer's `model_id` and the `model_id` of the active printer preset are both present and differ. A Printer that reports no `model_id` is given the model `orcasonar`, which counts as present. | A Printer without a `model_id`, or with one that differs from the preset's, cannot be printed to from any vendor preset. Only a custom printer preset without a vendor model sends, with a note that the printer's model is unknown. | Report the `model_id` of the OrcaSlicer system profile its users select ([Device identity](01-discovery.md#device-identity)). |

### L-SLICER-20

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| For a printer preset whose vendor OrcaSlicer does not assign to another agent, the native *Device* page, the device selection list and printing through the Orca agent exist only while the preference *Use printer agents instead of print hosts* (`use_printer_agents`, among the experimental features of the developer preferences) is on. It is off by default; the *Device* tab then asks for a print-host connection. | With default preferences the user never reaches the device selection list, so a Printer that is not already stored is neither searched for nor connectable. | Nothing on the wire. Tell users to turn the preference on ([When the Slicer searches](01-discovery.md#when-the-slicer-searches)). |

### L-SLICER-21

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The Slicer reads `print_error` for its error dialog only while its device page is shown, about once a second, and compares it with the value it read the time before. | A `0` between two reports of the same code goes unseen when it lasts less than about a second or while the device page is closed, and the second fault then opens no dialog. | Raise a different code for a new fault than for the one before it ([Errors](04-status-reporting.md#errors)). |

### L-SLICER-22

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The Slicer does not read `ipcam.flip_horizontal`, `ipcam.flip_vertical` or `ipcam.rotation`, and shows the camera's frames as the Printer sends them, over the LAN and through the Cloud. | A camera mounted upside down plays upside down in the device view, while Mainsail and Fluidd show it upright. | Report the orientation anyway, and do not turn the frames on the Printer to make up for it: a viewer that applies the orientation would then turn them twice ([Camera orientation](08-camera.md#camera-orientation)). |

### L-SLICER-23

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The Slicer's silence probe runs for a printer selected through the Cloud too: while the user is signed in and the Printer has not reported `support_mqtt_alive: true`, it publishes `pushing.start` on its Cloud session after 20 s without a message, at most once per 15 s. | The Cloud drops each such publish and counts it as a strike ([Status flow](10-cloud-client.md#status-flow)), which brings the session closer to the eight strikes in 60 s that close it. | Publish at least every 10 s on the Cloud leg while awake, and report `support_mqtt_alive: true`, so that the probe never runs ([Capability flags the Slicer reads](04-status-reporting.md#capability-flags-the-slicer-reads)). |

## OrcaSonar

These entries describe the reference implementation. A Printer that copies it inherits them.

### L-SONAR-05

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar's `info.get_version` reply lists one module per micro-controller without `sn`. | The Slicer re-sends `info.get_version` 11 times on every connect. | Give every module other than `ota` and `xm` an `sn`, or report a single `ota` module ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)). |

### L-SONAR-06

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar delivers reports and replies to the Slicer at QoS 1 and, after 8192 unacknowledged messages in one session (about 4.5 hours of continuous status changes), silently stops QoS 1 delivery to that session. Its empty diffs go out at QoS 0 and still arrive, but only when nothing else has gone out for 2 s. | During a long print the Slicer stops receiving status and replies and shows the printer as disconnected. Once the printer is idle the empty diffs arrive again, so the Slicer shows it as connected with the status frozen where delivery stopped, for example still printing, until it is selected again. | Deliver at QoS 0 ([Topics and QoS](02-lan-connection.md#topics-and-qos), [L-SLICER-04](#l-slicer-04)). |

### L-SONAR-07

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar reports the string fan fields as percentages (`"0"`–`"100"`) instead of the 0–15 scale, and sends neither `fan_gear` nor `spd_lvl`. | The Slicer shows wrong fan speeds and selects no speed level. | Report fans as `fan_gear` or as string fields on the 0–15 scale, and send `spd_lvl` if the speed menu should show the level ([Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights)). |

### L-SONAR-08

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar refuses `print.ams_user_setting` with an `ams_id` below 0, which is what the Slicer sends (`-1`, all boxes). | The Slicer's box settings never apply to OrcaSonar. | Accept `ams_id` `-1` as "all boxes" ([Box control](06-filament.md#box-control-and-maintenance-commands)). |

### L-SONAR-09

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar sets `ams.tray_now` and `ams.tray_tar` only when the macro of a `print.ams_change_filament` it ran has finished. It does not read the box's own state. | The Slicer never shows a load in progress. A slot loaded or unloaded any other way does not show: on the printer itself, by a print, or by a macro that finishes after OrcaSonar has stopped waiting for it. `tray_now` goes on naming the slot of OrcaSonar's last load or unload. | Report the slot being loaded in `tray_tar` while it loads, and keep `tray_now` current from the box's own state ([Active slot](06-filament.md#active-slot)). |

### L-SONAR-10

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar answers any firmware failure of `print.set_ctt` with `errno -4`. | The Slicer shows the "targets below 40 °C disable chamber control" notice for an unrelated failure. | Answer a firmware failure of `print.set_ctt` with `-1` ([Error model](03-message-envelope.md#error-model)). |

### L-SONAR-11

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar's first streamed report after it starts is a diff, not a full snapshot, and a report that fails its own schema check is dropped without a following full snapshot. | A Slicer connected at start-up discards the first diffs until it asks for `pushing.pushall`; a dropped report leaves a stale field. | Send a full snapshot first and after any lost diff ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |

### L-SONAR-12

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar never reports `PREPARE` for a Klipper print: a job goes straight from `IDLE`, `FINISH` or `FAILED` to `RUNNING`. | The Slicer never shows its "Downloading…" stage, and until the first `RUNNING` report it does not count the Printer as printing. | Report `PREPARE` from the moment a job is accepted until it runs ([Print state machine](04-status-reporting.md#print-state-machine)). |

### L-SONAR-13

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar forwards `print.pause`, `print.resume` and `print.stop` to the firmware in every state and answers `success`; a `pause` outside a print leaves the firmware's pause flag set. | A no-op is reported as success, and a stray `pause` can make the first `pause` of the next print do nothing. | Answer a command with nothing to act on `errno -19` and change nothing ([Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop)). |

### L-SONAR-14

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar executes some commands it does not list in `supported_commands` (`camera.*`, `xcam.*`, the upgrade confirms), and acknowledges a command it forwards to an undefined firmware macro with `success`. | A client cannot trust the manifest or a `success` reply from it. | List exactly the commands you execute, and answer a command that did nothing with an error ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)). |

### L-SONAR-15

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar does not normally listen on port 80, and its Moonraker-compatible upload API checks a separate key; legacy Slicer uploads succeed only from trusted address ranges, through a front end on port 80. | Without such a front end, or from an untrusted address, a legacy Slicer cannot upload. | Serve the legacy endpoints on port 80 and accept the access code. Native clients use the access-code-protected endpoints on the session port ([Native LAN upload](07-files-and-print-jobs.md#native-lan-upload)). |

### L-SONAR-16

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| The protocol test tool `opcp-test` speaks only plain TCP MQTT (`--target orcasonar`, port 2026) or MQTT over TLS on 8883 (its default target), has no WebSocket mode, ignores `--port` in `test`, and `test` always exits non-zero because its offline trace check fails `golden/07_filament_mapping`. | A Printer that serves only `/mqtt` cannot be driven by the tool, and the tool's exit status says nothing. | Probe `/mqtt` with the WebSocket script of [Validating an implementation](13-conformance.md#validating-an-implementation), and judge `opcp-test` runs by their individual results. |

### L-SONAR-18

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar never sends `"stream_mode": []`: its diffs leave out a camera object that disappeared. | A withdrawn camera stream stays visible in the Slicer until the next full snapshot. | Withdraw a stream with `"stream_mode": []` in a diff ([`stream_mode` entries](08-camera.md#stream_mode-entries)). |

### L-SONAR-20

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar's `reason` for a `print.gcode_file` naming a missing file carries the file's absolute path on the host (`print file not found: stat /home/<user>/printer_data/gcodes/<name>: no such file or directory`). | Every LAN subscriber, and the requesting Cloud client, learns the host's directory layout and user name. | Keep host paths out of `reason` ([Reply fields](03-message-envelope.md#reply-fields)). |

### L-SONAR-22

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar starts a print only when Klipper's job state is `standby`, `complete`, `cancelled` or `error`, and answers `errno` −19 only for `printing` and `paused`. For any other state it answers `errno` −4, `printer print state is unknown`. That includes a firmware fork's `starting` and `preparing`, which it reports as `PREPARE`, and the spellings `completed` and `canceled`, which it reports as `FINISH` and `FAILED`. | A start that arrives in such a state is answered as retryable, although OrcaSonar's own status shows a loaded job or a finished one. | Answer `errno` −19 in every state reported as `PREPARE`, `RUNNING` or `PAUSE`, start the print after a finished or cancelled job, and keep `errno` −4 for a state that cannot be read ([What the Printer does](07-files-and-print-jobs.md#what-the-printer-does), [Reply](07-files-and-print-jobs.md#reply)). |

### L-SONAR-23

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar masks a secret in its logs by keeping its first two and last two characters (one at each end for five or six characters; four characters or fewer become `****`). | Four characters of any secret of seven characters or more stay readable in the log. | Replace the value entirely or with a short one-way fingerprint ([Secrets in logs and reports](11-security.md#secrets-in-logs-and-reports)). |

### L-SONAR-24

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| After `upgrade.upgrade_confirm` or `upgrade.consistency_confirm`, OrcaSonar reports `upgrade_state.status` `UPGRADING`, a value the Slicer does not recognise, and it never sends `dis_state`. | The Slicer treats the update as neither in progress nor finished, so it does not block printing while the update runs. | Report one of the recognised `status` values, or `dis_state` ([Firmware update state](04-status-reporting.md#firmware-update-state)). |

### L-SONAR-26

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| When a late `camera.hello_ack` moves camera signaling to the MQTT session, OrcaSonar handles a viewer's frames from `/camera` and from the MQTT session one at a time, but in no defined order between the two. It drops a frame it reads from `/camera` after the switch, and frames still unread when it closes `/camera` are lost with the socket. | A viewer negotiating at that moment can lose its offer, which then goes unanswered, or a candidate that arrives on the MQTT session and is handled before its offer, which came on `/camera`. A lost offer fails that attempt; a lost candidate fails it unless another candidate pair connects. The viewer then has to offer again. Only a Cloud that acknowledges `camera.hello` causes it; the production Cloud does not ([L-CLOUD-02](#l-cloud-02)). | Handle every frame already read from `/camera`, also after the ack. Frames still unread when the Printer closes `/camera`, as a late ack has it do, are lost for any Printer ([Printer side: signaling transports](08-camera.md#printer-side-signaling-transports)). |

### L-SONAR-27

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar keeps a job fault's `print_error` after `print.clean_print_error` until the next job starts or Klipper's file is reset; it only runs the `ORCA_CLEAN_PRINT_ERROR` macro. | A client that dismisses the error with `print.clean_print_error` keeps seeing the code. The Slicer sends the command only from a catalogue's buttons, which a device id without a catalogued serial prefix never has. | Return `print_error` to `0` on `print.clean_print_error` ([Errors](04-status-reporting.md#errors)). |

### L-SONAR-28

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| On a Klipper whose `[virtual_sdcard]` runs `CANCEL_PRINT` as its `on_error_gcode`, as the Mainsail and Fluidd client configs do, the cancel ends a failed job before Klipper records the error, so the job ends `cancelled` with no message. OrcaSonar reports it as `FAILED` with `print_error: 0`, like a user cancel. | The Slicer opens no error dialog for the fault, and the Cloud shows a cancelled print. | Report a fault as `FAILED` with a non-zero `print_error` ([Print state machine](04-status-reporting.md#print-state-machine)), for example by taking the firmware's error output just before such a cancel as the fault. |

### L-SONAR-29

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar tells a job that started and failed between two of Klipper's status batches from the fault before it only after a print start that it sent itself. A reprint that something else starts, such as Klipper's own screen, a macro that wraps `SDCARD_PRINT_FILE` or `M23`/`M24`, and that fails that fast keeps the previous fault's code. | The Slicer opens no dialog for that fault ([L-SLICER-21](#l-slicer-21)). | Give each new fault a different code than the one before it ([Errors](04-status-reporting.md#errors)). |

### L-SONAR-30

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| While its Klipper connection is down, OrcaSonar sends no empty diffs, and nothing in `push_status` reports the loss: the status stays as Klipper last left it. | 30 s after the loss the Slicer shows the printer as disconnected, so a firmware that cannot be reached looks like a lost network link, until Klipper is back and the reports resume. | Keep publishing at least every 10 s, and report the unreachable firmware in the status ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness), [Errors](04-status-reporting.md#errors)). |

### L-SONAR-31

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| After a `print.ams_change_filament` its macro accepts, OrcaSonar sets `ams.tray_tar` to the command's `target` as it is. A load of the external spool carries `target` `255`, so `tray_tar` reads `"255"`. | A client that reads `tray_tar` sees a load of the external spool as an unload. | Report `"254"` in `tray_tar` for a load of the external spool ([Active slot](06-filament.md#active-slot)). |

### L-SONAR-32

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| On a printer with more than one tool, OrcaSonar runs the `ORCA_AMS_CHANGE_FILAMENT` macro for a load of the external spool that names no `extruder_id`, instead of refusing it. It does not pass `extruder_id` to the macro. | Only the macro can refuse such a load, and its refusal is answered `-4`, not `-19`. A macro that does not refuse it has to guess which tool's spool is meant. | Refuse an external-spool load that names no `extruder_id` with `errno -19` ([`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload)). |

### L-SONAR-33

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar switches `toolhead_light` with `SET_LED` on every LED of the strips the mapping gives it. On a toolchanger the same strip often shows the tool's status colours, which the toolchanger's own macros set. | Switching the toolhead light overwrites the status colours, and the toolchanger's next status change overwrites the light. | Give `toolhead_light` lights that the firmware's status macros do not use, or leave it hidden ([`system.ledctrl`](05-commands.md#systemledctrl)). |

### L-SONAR-34

| Behaviour | Effect | What a Printer should do |
|---|---|---|
| OrcaSonar reports a fan that Klipper runs by itself (`heater_fan`, `controller_fan`, `temperature_fan`) only as the hotend fan, in `heatbreak_fan_speed`. It never puts one on the auxiliary or chamber slot, whose controls set a speed. | A printer whose exhaust or auxiliary fan is such a fan shows no reading and no control for it. | Report a fan as the auxiliary or chamber fan only when the Printer can set its speed ([Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights)). |

## OrcaCloud

These entries describe wire-visible behaviour of the production Cloud.

### L-CLOUD-01

| Behaviour | Effect | What a Printer (or client) should do |
|---|---|---|
| The Cloud accepts a `sequence_id` of 1 to 16 digits only, drops any other, and counts each drop as a policy strike. | A client that numbers requests with longer ids loses them, and eight strikes in 60 s close its session ([L-SLICER-05](#l-slicer-05)). | Clients: use ids of at most 16 digits ([`sequence_id`](03-message-envelope.md#sequence_id)). |

### L-CLOUD-02

| Behaviour | Effect | What a Printer (or client) should do |
|---|---|---|
| The production Cloud does not acknowledge `camera.hello`: in-band camera signaling on the `/mqtt` session is not offered. | Every Printer that supports Cloud viewing uses the dedicated `/camera` socket. | Implement the `/camera` socket; a Printer that sends `camera.hello` falls back to it after 10 s ([Printer side: signaling transports](08-camera.md#printer-side-signaling-transports)). |

### L-CLOUD-03

| Behaviour | Effect | What a Printer (or client) should do |
|---|---|---|
| Automatic staging (`print.project_file` with `start: false` right after an upload) is not active in production. | A Printer receives a Cloud print only when the client calls `/start`, or with the single-request route. | Handle both forms; recognise a repeat by the `job_id` in the URL ([Automatic staging](07-files-and-print-jobs.md#automatic-staging)). |

### L-CLOUD-04

| Behaviour | Effect | What a Printer (or client) should do |
|---|---|---|
| The member (sharing) routes are not enabled in production and answer `404`. | A printer cannot be shared with other accounts. | Clients: treat sharing as unavailable ([Remove and share](10-cloud-client.md#remove-and-share)). |

### L-CLOUD-06

| Behaviour | Effect | What a Printer (or client) should do |
|---|---|---|
| The single-request print-job route accepts up to 200 MiB, but a request body over 100 MiB can be refused with `413` before it reaches the route. | Large files fail on the single-request route. | Clients: use the three-step print-job flow for files over 100 MiB ([Printing through the Cloud](10-cloud-client.md#printing-through-the-cloud)). |

### L-CLOUD-07

| Behaviour | Effect | What a Printer (or client) should do |
|---|---|---|
| The *Add Printer* dialog shows the pairing code with an OrcaSonar install command or with a link that opens an OrcaSonar admin page, and the Cloud names a connector `OrcaSonar` when `register` carries no `connector_name`. | Owners of other Printers see OrcaSonar instructions and an OrcaSonar label. | Printers: accept the code on their own user interface and send `connector_name` ([Register request](09-cloud-printer.md#register-request)). |

### L-CLOUD-08

| Behaviour | Effect | What a Printer (or client) should do |
|---|---|---|
| The production Cloud mints no TURN credentials: the answer to `POST …/live-token` carries no `ice_servers`. | A camera or timelapse viewer gets no relay, and no STUN server from the Cloud either. A session connects only where the two peers can reach each other directly. | Printers: configure at least one STUN server ([Cloud camera (WebRTC)](08-camera.md#cloud-camera-webrtc)). Clients: treat `ice_servers` as optional and bring STUN servers of their own ([Live token](10-cloud-client.md#live-token)). |

### L-CLOUD-09

| Behaviour | Effect | What a Printer (or client) should do |
|---|---|---|
| Downloading a printer file through the Cloud is not enabled in production: the Cloud never sends `files.upload`, and it leaves `file_download` out of the connector capabilities it returns to clients. | A Printer that advertises `file_download` receives no `files.upload`, and the dashboard offers no download. | Printers: no workaround is needed; implement `files.upload` as specified ([Downloading a printer file through the Cloud](07-files-and-print-jobs.md#downloading-a-printer-file-through-the-cloud-filesupload-optional)). |

### L-CLOUD-10

| Behaviour | Effect | What a Printer (or client) should do |
|---|---|---|
| The production Cloud takes a `print.push_status` whose `sequence_id` equals that of a pending sequence-keyed request (a REST command sent with its own `sequence_id`, or one of the Cloud's own requests) as that request's answer. | The REST caller gets the status report as its `200` body in place of the Printer's echo, and the report reaches no viewer and does not refresh the Cloud's live status. | Clients: send REST commands without a `sequence_id`, so the Cloud mints one from its own band, which a Printer MUST NOT use ([Commands over REST](10-cloud-client.md#commands-over-rest)). |
