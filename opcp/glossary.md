# Glossary

Part of the [Orca Printing Communication Protocol](README.md) specification.

| Term | Meaning |
|---|---|
| Access code | The printer's LAN secret: 8 to 12 ASCII letters and digits, used as the MQTT password of the LAN session ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)). |
| Account session | A client's Cloud relay session at `/api/v1/printers/mqtt`, opened with the user's access token or a relay ticket and covering every printer the account can access ([Endpoints](10-cloud-client.md#endpoints)). |
| Active slot | The slot that feeds a tool at a given moment, reported in `ams.tray_now` and `ams.tray_tar` on a single-tool Printer ([Active slot](06-filament.md#active-slot)). |
| Agent | The part of a Slicer that speaks one printer protocol. The Slicer's **Orca agent** speaks this protocol. |
| AMS | Unit type 1 of the unit `info` field, and the name of the status object, `ams`, in which OPCP reports every box, whatever the hardware ([Status model](06-filament.md#status-model)). |
| `api_url` | The Cloud's API base URL that a paired Printer calls; the production Cloud's is `https://api.orcaslicer.com` ([Overview](09-cloud-printer.md#overview)). |
| Automatic staging | A `print.project_file` with `start: false` that the Cloud MAY send right after an upload, so the Printer can download the file before the job starts ([Automatic staging](07-files-and-print-jobs.md#automatic-staging)). |
| Bit-field status form | A `print.push_status` that carries all four of `cfg`, `fun`, `aux` and `stat`. A Printer SHOULD NOT send it: it switches the Slicer to `device.*` parsing and to commands OPCP does not define ([Temperatures](04-status-reporting.md#temperatures)). |
| Box | A multi-material unit (an AMS, MMU or AFC unit) with a stable `ams_id`. A box feeds exactly one tool ([Slot identity](06-filament.md#slot-identity)). |
| Camera viewer | A client socket on the Cloud that watches one printer's camera. The Cloud counts camera viewers as the camera's demand ([Camera through the Cloud](10-cloud-client.md#camera-through-the-cloud)). |
| Capabilities | Three different things: the **capability manifest**, the **connector capability map** and the manifest's **`capabilities.flags`** (each in this table). |
| Capability flags (`capabilities.flags`) | The `support_*` hardware flags inside the capability manifest: `true`, `false`, an integer or an object is authoritative, `null` or absent means unknown ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)). |
| Capability manifest | The reply to `info.get_capabilities`: the commands and features a Printer supports. The Slicer uses it to enable or refuse optional commands ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)). |
| Cloud leg | One of the two connections of the Cloud path: the Printer's connection to the Cloud ([Cloud relay: printer side](09-cloud-printer.md#overview)) or a client's ([Cloud relay: client side](10-cloud-client.md#overview)). Unqualified, it means the Printer's. |
| Cloud-minted `sequence_id` | A `sequence_id` in `2000000000`–`2899999999`, which the Cloud generates for its own requests and for REST commands sent without one. A Printer never uses this band ([`sequence_id`](03-message-envelope.md#sequence_id)). |
| Connectivity check | The upload of a 16-byte `verify_job.gcode` with which the Slicer tests the LAN upload path before a print or a send ([Connectivity check upload](07-files-and-print-jobs.md#connectivity-check-upload)). |
| Connector | The Printer's outbound session to the Cloud, and the credentials that identify it ([Identities and credentials](09-cloud-printer.md#identities-and-credentials)). |
| Connector capability map | The `capabilities` object a Printer sends to the Cloud at `register` or to `/capabilities` (`files`, `camera`, `timelapse`, …). The Cloud uses it to offer dashboard features; it is unrelated to the capability manifest ([Capabilities](09-cloud-printer.md#capabilities)). |
| Connector token | The connector's bearer credential, returned once at registration and valid until the pairing ends ([Identities and credentials](09-cloud-printer.md#identities-and-credentials)). |
| Console stream | The firmware's console lines that a Printer advertising `console_stream`, and with it `hibernate`, sends as `event.console.output` on the Cloud leg from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`, starting with a backlog of recent lines. Each line carries a number `n`; a gap shows dropped lines, and a new `run` value a restart of the Printer's service ([Console stream](09-cloud-printer.md#console-stream)). |
| Core minimum | What the manifest schema requires of a manifest that declares `conformance_level` `Core`: a minimum list of commands and, depending on the `profile`, of status fields or bridge requirements ([The manifest's `profile` and `conformance_level`](13-conformance.md#the-manifests-profile-and-conformance_level)). |
| Demand | What the Cloud tells a Printer about who is watching: its own `pushing.hibernate` and `pushing.awake` for status ([Hibernation](09-cloud-printer.md#hibernation)), and `viewer_count` in `camera.start` and `camera.stop` for the camera ([Demand](08-camera.md#demand)). |
| Device description | The UPnP XML document at the SSDP `LOCATION` URL from which discovery reads the device id, name and model ([Device description](01-discovery.md#device-description-slicer--printer-http)). |
| Device id | The Printer's stable identifier on the LAN, `device_id`. It appears in discovery and in the LAN topic names ([Device identity](01-discovery.md#device-identity)). |
| Diff | A `print.push_status` report with `msg` 1 that carries only changed fields ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Diff base | The full snapshot a Printer's later diffs build on. Each new full snapshot replaces it ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Download token | The 15-minute token in the download URL of a `print.project_file`, valid only for that printer and job ([`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer)). |
| Event | A message the Printer publishes on its own initiative, with an `event` key instead of `command` and no `sequence_id`, such as `client.disconnected` ([Message classes](03-message-envelope.md#message-classes)). |
| External slot | The spool holder of a tool, outside any box: `ams_id` 255 − tool number, `slot_id` 0 ([Slot identity](06-filament.md#slot-identity)). |
| Fake Cloud gateway | A stand-in for the Cloud's connector routes, for testing a Printer's Cloud leg locally. It is not part of this specification ([Test tools outside this specification](13-conformance.md#test-tools-outside-this-specification)). |
| Filament id | The `filament_id` of an OrcaSlicer filament preset, carried in `tray_info_idx`: the key between a spool and a preset ([Filament identity](06-filament.md#filament-identity)). |
| Filament track switch | An accessory that routes one box to either of two tools; the unit `info` value `0xE` is reserved for it ([Units](06-filament.md#units-amsams)). |
| File export | A transfer in which a Printer pushes a file from its storage to the Cloud with `files.upload`, so that a browser can download it ([Downloading a printer file through the Cloud](07-files-and-print-jobs.md#downloading-a-printer-file-through-the-cloud-filesupload-optional)). |
| Flat index | `4 × ams_id + slot_id` for a box slot; the slot's bit position in `tray_exist_bits` ([Box ids and the flat index](06-filament.md#box-ids-and-the-flat-index)). |
| `fms` | The manifest feature that says the Printer bridges physical filament commands (load and unload, box control, RFID refresh, drying stop) ([Capability advertisement](06-filament.md#capability-advertisement)). |
| Full snapshot | A `print.push_status` report with `msg` 0 that carries the complete state ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Gate signal | The field or flag whose value makes the Slicer offer a control and send its command, such as `support_prompt_sound` for `print.print_option` `sound_enable` ([Summary](05-commands.md#summary), [Capability flags](04-status-reporting.md#capability-flags)). |
| `gcodes` root | The Printer's one print-storage area; every file path in the protocol is relative to it ([The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root)). |
| Generic filament | One of the Orca filament library's `Generic …` presets, whose `filament_id` and type a Printer reports for a material it recognises ([Generic filaments](06-filament.md#generic-filaments)). |
| Golden trace | A published JSON Lines file that shows a correct exchange for one flow ([What each trace covers](13-conformance.md#what-each-trace-covers)). |
| Hibernation | The state in which a Printer sends no status reports on the Cloud leg, because nobody watches it there; the Cloud's own `pushing.hibernate` starts it and `pushing.awake` ends it ([Hibernation](09-cloud-printer.md#hibernation)). |
| HMS | Health-management items, reported in the `hms` status array ([Errors](04-status-reporting.md#errors)). |
| Identity page | The `text/plain` page at `GET /` with `device_id=`, `device_name=` and `model_id=` lines, read when a printer is added by address ([Manual add by IP address](01-discovery.md#manual-add-by-ip-address)). |
| In-band signaling | Camera signaling carried as text frames on the Printer's Cloud `/mqtt` WebSocket instead of the `/camera` socket, once the Cloud acknowledges the Printer's `camera.hello` ([In-band on the MQTT socket](08-camera.md#in-band-on-the-mqtt-socket-preferred)). |
| Live token | A token, valid for 12 h, that a client mints from its user session for one printer; it opens a signaling socket or a printer session ([Live token](10-cloud-client.md#live-token)). |
| Merged document | A client's copy of a Printer's state: the last full snapshot with every later diff merged in. Every report is read from it ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)). |
| Moonraker | Klipper's web API server. The camera orientation fields carry the names and meaning of its webcam settings ([Camera orientation](08-camera.md#camera-orientation)). |
| Namespace | The single top-level key of a message (`print`, `pushing`, `info`, `system`, `files`, …) that groups related commands ([Envelope](03-message-envelope.md#envelope)). |
| Negative trace | A published JSON Lines file that shows a malformed or refused exchange and the required outcome ([What each trace covers](13-conformance.md#what-each-trace-covers)). |
| `orca.printer_state.v1` | The schema of the status checkpoint a paired Printer posts to the Cloud ([Status checkpoints](09-cloud-printer.md#status-checkpoints)). |
| `ota` module | The `info.get_version` module that carries the Printer's main firmware version. It needs no `sn` ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)). |
| Owner, operator, viewer | The Cloud access roles for a printer. The owner paired it, and only the owner may update it or change its update channel; an operator may also control it and start prints; a viewer may read state and send read commands ([List printers](10-cloud-client.md#list-printers)). |
| PA table | A Printer's table of pressure-advance calibration results, which the Slicer reads with `print.extrusion_cali_get` ([`print.extrusion_cali_get`](05-commands.md#printextrusion_cali_get)). |
| Pairing code | The one-time code an owner gets from the Cloud and enters on the Printer to pair it; valid for 600 s by default ([Pairing codes](09-cloud-printer.md#pairing-codes)). |
| Policy strike | A client command the Cloud drops for breaking its relay policy. Eight strikes within 60 s close the session ([Publishing commands](10-cloud-client.md#publishing-commands)). |
| Print job | A print through the Cloud: a file uploaded to the Cloud and delivered to the Printer with `print.project_file` ([Printing through the Cloud](10-cloud-client.md#printing-through-the-cloud)). |
| Printer band | The `sequence_id` range `30000`–`999999999` for the Printer's own status reports of state, taken from one counter, normally one value per report on either leg. The idle keep-alive carries no `sequence_id` ([`sequence_id`](03-message-envelope.md#sequence_id)). |
| Printer id | The identifier the Cloud assigns to a paired Printer. It replaces the device id in topic names on the Cloud path ([Identities and credentials](09-cloud-printer.md#identities-and-credentials)). |
| Printer session | A client's read-only Cloud relay session for one printer, at `/api/v1/printers/{printer_id}/mqtt` ([Endpoints](10-cloud-client.md#endpoints)). |
| Producer band | A `sequence_id` range reserved for one sender: the Slicer, the Printer's status reports, the Cloud's own commands (`pushing.hibernate`, `pushing.awake`, `pushing.pushall`, `timelapse.wake`), the web dashboard, and the Cloud-minted band ([`sequence_id`](03-message-envelope.md#sequence_id)). |
| `profile` | The capability manifest's statement of how the Printer is built: `vendor_backend` when the firmware implements OPCP itself, `bridge_adapter` when a separate service translates ([The manifest's `profile` and `conformance_level`](13-conformance.md#the-manifests-profile-and-conformance_level)). |
| Publishable key | A client application's public key, sent as `apikey` to the Cloud's auth host. It is not a secret ([Headers](10-cloud-client.md#headers)). |
| Relay buffer budget | The amount of incomplete MQTT packet data (packets split across WebSocket frames) the Cloud holds for a printer's connector sessions, at most 16 MiB; exceeding it closes the session with `4009` ([Close codes](09-cloud-printer.md#close-codes)). |
| Relay reply | An error reply the Cloud makes itself for a command it does not pass on to the Printer, sent only on a client session that asked for such replies. It carries `relay_code` ([Relay replies](10-cloud-client.md#relay-replies)). |
| Relay ticket | A token, valid for 60 s, that a client requests with its access token and passes in the query string to open an account session where it cannot set headers ([Relay ticket](10-cloud-client.md#relay-ticket)). |
| Relay viewer | A Cloud camera viewer socket that has not declared WebRTC. The Cloud relays no video for it and always reports `relay_viewer_count` 0 ([Signaling frames](10-cloud-client.md#signaling-frames)). |
| Reply | The Printer's one answer to a request, on the report topic, with the request's namespace, `command` and `sequence_id` plus `result` and `errno` ([Reply fields](03-message-envelope.md#reply-fields)). |
| Report topic | `device/{id}/report`. The Printer publishes replies, status reports and events here ([Topics and QoS](02-lan-connection.md#topics-and-qos)). |
| Request | A command sent to the Printer on the request topic: a namespace object with `command` and `sequence_id` ([Message classes](03-message-envelope.md#message-classes)). |
| Request topic | `device/{id}/request`. Clients publish commands here ([Topics and QoS](02-lan-connection.md#topics-and-qos)). |
| Self-deauth | A Printer clearing its own pairing once the Cloud has rejected its token as unknown or revoked for 24 hours of wall-clock and watched time, confirmed by `verify` ([Self-deauth](09-cloud-printer.md#self-deauth)). |
| `sequence_id` | A string of digits chosen by the sender of a request and echoed in the reply ([`sequence_id`](03-message-envelope.md#sequence_id)). |
| Serial prefix | The first three characters of a device id, by which the Slicer looks up error texts ([Errors](04-status-reporting.md#errors)). |
| Signaling socket | The WebSocket on which a camera viewer exchanges WebRTC signaling frames with the Printer through the Cloud. The Printer's own signaling sockets are `/camera` and `/timelapse` ([Signaling socket](10-cloud-client.md#signaling-socket), [Printer side: signaling transports](08-camera.md#printer-side-signaling-transports)). |
| Simulator | A simulated complete Printer to compare a Printer's answers against. It is not part of this specification ([Test tools outside this specification](13-conformance.md#test-tools-outside-this-specification)). |
| Slot | One filament position: a lane of a box, or an external spool ([Slot identity](06-filament.md#slot-identity)). |
| Stage | The current step of a job (heating, levelling, printing, …), reported as `stg_cur`, whose label the Slicer shows ([Stage fields](04-status-reporting.md#stage-fields)). |
| Status checkpoint | A summary of printer state that a paired Printer posts to the Cloud over HTTPS for the dashboard, history and notifications ([Status checkpoints](09-cloud-printer.md#status-checkpoints)). |
| Status report | A `print.push_status` message: a full snapshot or a diff ([`print.push_status`](04-status-reporting.md#printpush_status)). |
| Status-page lease | A `?watch=1` status request by a Cloud client. It counts as watching, so the Printer's live status keeps flowing for about 20 s ([One printer](10-cloud-client.md#one-printer)). |
| Tool | An independent hotend, numbered from 0 like the G-code tool numbers ([Slot identity](06-filament.md#slot-identity)). |
| Virtual tray id | An external slot's id in status: the string `"255"`, `"254"`, …, equal to its `ams_id` ([Slot identity](06-filament.md#slot-identity)). |
| Watched time | The rejection time that counts toward self-deauth: each rejection adds the time since the previous one, capped at 10 min ([Self-deauth](09-cloud-printer.md#self-deauth)). |
| Watcher | A client the Cloud counts as watching a printer's status: a relay session subscribed to its report topic, or a `?watch=1` status poll ([Status flow](10-cloud-client.md#status-flow)). |
| `xm` | A module name that, like `ota`, needs no `sn` in an `info.get_version` reply. An OPCP Printer has no use for it ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)). |
