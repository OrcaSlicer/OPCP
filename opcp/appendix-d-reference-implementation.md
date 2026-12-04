# Appendix D: Reference implementation notes

Part of the [Orca Printing Communication Protocol](README.md) specification.

This appendix is informative. It collects what the chapters leave out about OrcaSonar, the reference implementation of the Printer role: how it is configured, how it maps the protocol onto Klipper, and the limits and defaults it applies. Nothing here is a requirement on another Printer. Read it to compare your implementation with OrcaSonar, or to understand what you observe when you test against it or against its simulator. Where OrcaSonar departs from the protocol, the entry is in [Appendix C](appendix-c-known-limitations.md), and this appendix links to it rather than repeating it.

The sections follow the chapters. Each topic links back to the chapter section it belongs to.

## Discovery

### Device id, name and model

[Device identity](01-discovery.md#device-identity). OrcaSonar generates its `device_id` on first start as `orcasonar-` followed by 10 lowercase hex characters (40 random bits), for example `orcasonar-0a1b2c3d4e`. It writes the id to its configuration file and never rotates it. A hand-edited id must match `^[a-z0-9][a-z0-9-]{0,62}$` and must not end in `-`, or the daemon refuses to start. `device_name`, `model_id` and the UPnP `manufacturer` come from its configuration file. The owner sets them on the admin page, or passes them to the setup command. Pairing with the Cloud keeps them, except that a printer with no name takes its host name, else its model's name. A factory reset empties them again; a re-pair that replaces a pairing the Cloud no longer knows keeps them. While they are empty, which is the reference printer's default state, the device description carries an empty `friendlyName` and `manufacturer` and no `modelNumber` element, and the identity page has no `device_name=` or `model_id=` line, so the Slicer lists the printer as `orcasonar` with the model "OrcaSonar Printer". The UPnP `modelName` is fixed to `OrcaSonar Core LAN MVP`, and the Slicer does not read it. OrcaSonar sends the description as `application/xml`; with a name, manufacturer and model set it reads:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<root xmlns="urn:schemas-upnp-org:device-1-0">
  <specVersion>
    <major>1</major>
    <minor>0</minor>
  </specVersion>
  <device>
    <deviceType>urn:schemas-upnp-org:device:Basic:1</deviceType>
    <friendlyName>Workshop Q1 Pro</friendlyName>
    <manufacturer>Qidi</manufacturer>
    <modelName>OrcaSonar Core LAN MVP</modelName>
    <modelNumber>Qidi-Q1Pro</modelNumber>
    <UDN>uuid:orcasonar-0a1b2c3d4e</UDN>
  </device>
</root>
```

### Search response

[Search response (Printer → Slicer)](01-discovery.md#search-response-printer--slicer). OrcaSonar answers a search with the following datagram, header order included. Unlike a Printer that is not OrcaSonar, it sends a `SERVER` header, which carries the `OrcaSonar` token the Slicer's filter looks for. The header is the same constant whatever OrcaSonar's own version.

```http
HTTP/1.1 200 OK
EXT: 
ST: urn:schemas-upnp-org:device:Basic:1
USN: uuid:orcasonar-0a1b2c3d4e::urn:schemas-upnp-org:device:Basic:1
LOCATION: http://192.0.2.10:8280/upnp/device.xml
SERVER: OrcaSonar/1.1 UPnP/1.1
CACHE-CONTROL: max-age=180

```

Its `ssdp:alive` announcements carry the same `SERVER` header:

```http
NOTIFY * HTTP/1.1
HOST: 239.255.255.250:1900
NT: urn:schemas-upnp-org:device:Basic:1
NTS: ssdp:alive
USN: uuid:orcasonar-0a1b2c3d4e::urn:schemas-upnp-org:device:Basic:1
LOCATION: http://192.0.2.10:8280/upnp/device.xml
SERVER: OrcaSonar/1.1 UPnP/1.1
CACHE-CONTROL: max-age=180

```

### Identity page

[Manual add by IP address](01-discovery.md#manual-add-by-ip-address). OrcaSonar's identity page for a printer that has a name and model set reads as follows. With nothing configured, the page is just `OrcaSonar running`, `device_id=…` and `mqtt=…`. The `mqtt=` line is the broker address as seen from the printer itself and is not reachable from the LAN.

```text
OrcaSonar running
device_id=orcasonar-0a1b2c3d4e
device_name=Workshop Q1 Pro
model_id=Qidi-Q1Pro
mqtt=127.0.0.1:2026
```

### HTTP port and advertised address

[Network scope](01-discovery.md#network-scope). OrcaSonar serves `/upnp/device.xml`, `/` and `/mqtt` without HTTP authentication on the port set by its `http.port` configuration key (8280 by default), and stops at startup, before announcing anything, if that port cannot be bound. `LOCATION` and the mDNS records always name the configured `http.port`, so with any other value the Slicer discovers the printer but cannot connect to it. OrcaSonar chooses the `LOCATION` host as follows:

- an HTTP listener bound to one specific address always advertises that address;
- otherwise, a search response names the local address the kernel would use to reach the requester;
- otherwise, an announcement names the sending interface's IPv4 address, preferring a routable address over a 169.254/16 one;
- as a last resort it falls back to the first IPv4 address of any active non-loopback interface, and then to `127.0.0.1`.

It logs a warning when a listener is bound to loopback but still advertised. SSDP sends `max-age=180` and `ssdp:alive` every 60 s. Its SSDP socket joins `239.255.255.250` on every active multicast-capable IPv4 interface. Discovery can be switched off with the configuration keys `discovery.ssdp_enabled` and `discovery.mdns_enabled`, which are both on by default. The Cloud can also change these settings through `system.set_settings`, and the change applies after the daemon restarts.

### mDNS addresses and the second API port

[mDNS / DNS-SD advertisements (optional)](01-discovery.md#mdns--dns-sd-advertisements-optional). With a wildcard bind, OrcaSonar answers each mDNS query with the addresses of the interface the query arrived on. With one specific bind, every record names that address, even when only one of the two listeners is pinned. Two different specific binds each keep their own address. OrcaSonar also serves the Moonraker-compatible API on a second listener, port 7125, that it never advertises. Discovery always names `http.port`, because the 7125 bind is best-effort and may belong to a co-installed Moonraker.

## LAN connection and handshake

### Broker and WebSocket proxy

[Transport stack](02-lan-connection.md#transport-stack), [WebSocket upgrade](02-lan-connection.md#websocket-upgrade). OrcaSonar embeds an MQTT broker with a plain TCP listener (default port 2026, all interfaces) and serves `/mqtt` on its HTTP port (default 8280) as a WebSocket-to-TCP proxy onto that broker. Both entry points use the same credentials and topic ACL. Tooling and generic MQTT clients use the TCP listener; the Slicer never does. OrcaSonar implements no TLS on any LAN listener.

The proxy accepts the subprotocols `mqtt`, `mqttv3.1`, `mqttv3.1.1`, `MQTT4` and `MQTT5`, and upgrades without a `Sec-WebSocket-Protocol` header when the client offers none of them. It answers `403` when an `Origin` header is present and is neither same-origin with an allowed `Host` nor listed in the `cors_domains` configuration. It dials the local broker with a 5 s timeout; on failure it closes the WebSocket with close code `1013` ("mqtt unavailable"). Each read of up to 8 KiB from the broker becomes one binary message, so one message can carry several packets (a reply and the status report published right after it arrive together) and replies over 8 KiB span several messages. The broker writes the CONNACK on its own, so it arrives as a 4-byte message. Text messages from clients are forwarded as raw bytes, like binary ones. When the broker closes the connection, the proxy sends a WebSocket close frame with code `1000`.

### QoS 1 delivery and the in-flight store

[Topics and QoS](02-lan-connection.md#topics-and-qos). OrcaSonar grants QoS 1 to the Slicer's subscription (`90 03 00 01 01`) and publishes status reports and command replies at QoS 1 and events and empty diffs at QoS 0, none retained, so the Slicer receives reports and replies at QoS 1 with packet identifiers 1, 2, 3 and so on. Its broker neither retransmits nor disconnects over the missing PUBACKs; it keeps every unacknowledged message in the session's in-flight store until the session ends or the message is 24 h old. Once 8192 messages are unacknowledged in one session, it stops delivering QoS 1 messages to that session while the connection stays up; QoS 0 events and empty diffs still arrive. At OrcaSonar's pacing of at most one status frame per 2 s while fields change, plus command replies, this happens after roughly 4.5 hours of continuous status changes in one session ([L-SONAR-06](appendix-c-known-limitations.md#l-sonar-06)).

### Limits and command flow control

[Multiple clients and flow control](02-lan-connection.md#multiple-clients-and-flow-control). OrcaSonar applies these limits on the LAN:

| Limit | OrcaSonar |
|---|---|
| MQTT packet size | no broker limit beyond MQTT's own; a Remaining Length longer than four bytes closes the connection |
| WebSocket message size | no limit set on the proxy |
| Unacknowledged QoS 1 messages per session | 8192; further QoS 1 messages to that session are dropped |
| Report topic length | device id ≤ 63 characters |
| Command rate | 20 requests per 1 s window, shared by all LAN clients and applied to every request, malformed ones and an emergency stop included; the excess is dropped without a reply |
| Command queue | 64 waiting commands per client; the excess is dropped without a reply |
| Command execution | one at a time per client in arrival order, each with a 10 s timeout. A `print.gcode_line` containing `M112` skips the queue, and `print.gcode_file` runs outside it. |

### HTTP endpoints and access control

[LAN HTTP surface](02-lan-connection.md#lan-http-surface). Besides the endpoints the Slicer uses, OrcaSonar serves these on its HTTP port; the Orca agent uses none of them:

| Method and path | Port | Used by the Orca agent | Purpose |
|---|---|---|---|
| `GET /healthz` | 8280 | no | OrcaSonar diagnostics ([Health endpoint `/healthz`](#health-endpoint-healthz)) |
| `/websocket`, `/server/…`, `/printer/…`, `/machine/…`, `/access/…` | 8280 and 7125 | no (Moonraker host type) | Moonraker-compatible API (OrcaSonar) |
| `/api/…` | 8280 and 7125 | no (OctoPrint host type) | OctoPrint-compatible subset (OrcaSonar) |
| `/admin/`, `/api/admin/…` | 8280 | no | OrcaSonar local admin UI |

`/`, `/upnp/device.xml` and `/healthz` need no authentication. Native `/files/space` and `/files/upload` require the LAN access code, independently of the Moonraker façade. `/files/thumbnail` and the Moonraker and OctoPrint routes pass requests from OrcaSonar's trusted source ranges and need the API key, or a one-shot `?token=`, from anywhere else ([The Moonraker-compatible HTTP API](#the-moonraker-compatible-http-api)). `Host` must be an IP literal, `localhost`, a `*.local` name, the device id or a configured allowed host. The Moonraker routes are also served on port 7125 when that port is free. OrcaSonar does not normally listen on port 80 ([Where the upload endpoints live](#where-the-upload-endpoints-live)).

### Access code and topic ACL

[LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code). OrcaSonar generates a 12-character access code on first run from the 32-symbol alphabet `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (60 bits of entropy) and stores it in `config.json` as `auth.access_code`; its simulator uses a fixed, published code. The user name is `auth.username` (default `orcasonar`); if it is changed, the Slicer can no longer connect. The code is rotated by the admin UI's factory reset or the `reset-access-code` CLI command. The broker loads its credentials at start-up, so a new code takes effect after a restart.

The broker compares codes case-sensitively and answers a wrong access code, a wrong user name and a CONNECT without credentials with return code `5`, so a code typed in lower case is refused. A CONNECT that sets the password flag with an empty password gets `130`, which is not an MQTT 3.1.1 return code; the Slicer never sends one, because it omits the password when it has no access code. After three failed CONNECTs in a row from one client address, the broker refuses any attempt from that address that comes less than 0.9 s after its previous one, with return code `5` and without comparing the code; a correct code clears its own address's count, and a client on the `/mqtt` WebSocket is counted under its own address. All addresses together may fail 20 times at once and then 2 times a second; while that budget is empty, every CONNECT is refused the same way, so rotating addresses earns no extra guesses. The native file endpoints and the admin UI's writes check the access code in the same record and budget, and answer `429` where a CONNECT is refused, so spreading guesses over MQTT, those endpoints and the admin UI earns none either.

The broker's ACL makes `device/{id}/request` write-only, and `device/{id}/report`, `device/{id}/capability` and `$SYS/#` read-only; every other topic, including wildcard filters such as `#`, is open to read and write. A SUBSCRIBE to the request topic gets `0x80`, and request messages are never delivered through a wildcard. A PUBLISH to the report or capability topic is dropped silently at QoS 0 and closes the publisher's connection at QoS 1.

## Message envelope and conventions

### Echo of a malformed `sequence_id`

This supplements [Malformed requests](03-message-envelope.md#malformed-requests). OrcaSonar answers a request whose `sequence_id` is not a string of digits with `errno -19`, `reason` `"sequence_id must be numeric string"`, and echoes the value in Go's default formatting: `21001` comes back as `"21001"`, but a number of seven or more digits comes back in exponent form (`730187712` as `"7.30187712e+08"`) and `null` as `"<nil>"`. It answers an `event` object that carries `command` and `sequence_id` instead of `event` with `errno -4`, `reason` `"invalid canonical envelope: missing command"`.

### Commands outside the manifest and printer macros

This supplements [Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility). OrcaSonar answers commands outside its accept set with `-19`, but its accept set is wider than its manifest ([Which commands OrcaSonar advertises](#which-commands-orcasonar-advertises)). Many commands run as a printer-defined Klipper macro named `ORCA_<COMMAND>`, with the request fields as upper-case parameters whose values are JSON-encoded. Such a command is acknowledged with `success` even when the macro is not defined, because Klipper reports an unknown command as a console message, not an error; only the feeder macros are checked first and refused with `-19`. Both behaviours are [L-SONAR-14](appendix-c-known-limitations.md#l-sonar-14).

### Repeated requests

This supplements [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency). OrcaSonar keeps no reply cache. It runs every request, a repeated `sequence_id` included, on the LAN and the Cloud channel, and answers each with a reply of its own.

### Value coercion

This supplements [Value conventions](03-message-envelope.md#value-conventions). For most fields OrcaSonar coerces integers from JSON numbers (truncating fractions) or decimal strings, temperatures from numbers or numeric strings, and booleans from `true`/`false`, `0`/`1` and the strings `true`, `false`, `1`, `0`, `on`, `off`, `enable(d)`, `disable(d)`. Some fields are strict: `print_speed.param` must be a string, `xcam_control_set` `control`/`enable`/`print_halt` must be JSON booleans, and `set_extrusion_length.length`, `buzzer_ctrl.mode` and the `config` of `set_door_stat` / `print_cache_set` must be whole JSON numbers (or booleans for `config`).

## Status reporting and data model

### Report pacing and `sequence_id` counters

This supplements [Cadence and liveness](04-status-reporting.md#cadence-and-liveness). OrcaSonar emits a report when its canonical snapshot changes; such reports go out at QoS 1 ([QoS 1 delivery and the in-flight store](#qos-1-delivery-and-the-in-flight-store)).

Each report topic also has an idle timer. Whenever nothing has gone out on the topic for 2 s, OrcaSonar publishes an empty diff at QoS 0, `{"print":{"command":"push_status","msg":1,"t_utc":1764316800000}}`, so a quiet topic carries one every 2 s and a busy one none. On the LAN any status report, command reply or event resets the timer, except a `files.*` reply, which the Slicer does not count as a sign of life ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)). On the Cloud session only status reports and events reset it, the messages the Cloud passes to every watcher; a command echo or a `print.project_file` progress frame reaches only its sender or the Cloud ([Hibernation](09-cloud-printer.md#hibernation)). The 2 s stay well under the protocol's 10 s. An empty diff goes out only while OrcaSonar's Klipper connection is up: without it the status a client holds stops being current, and the Slicer then shows the printer as disconnected after 30 s rather than showing a stale status as live ([L-SONAR-30](appendix-c-known-limitations.md#l-sonar-30)). No empty diff follows `client.disconnected` at shutdown. On the Cloud session it goes out only while the session is up and OrcaSonar is awake ([Hibernation](09-cloud-printer.md#hibernation)), and the LAN and Cloud timers run apart, since the two legs carry different replies.

Steady-state diffs are paced to at least 2 s apart. `gcode_state` and `print_error` changes, forced full snapshots and filament edits bypass the pacing. A held change goes out once the 2 s have passed, even when the firmware sends nothing more. Temperatures are rounded to 0.1 °C before comparison. Diffs carry each changed top-level key whole, for example the complete `topology_state` when one temperature changes.

A full snapshot follows a reconnect to Klipper and any report dropped on an internal queue. The first streamed report after start is a diff against built-in defaults, and a report that fails OrcaSonar's own schema check ([Path confinement and schema validation](#path-confinement-and-schema-validation)) is dropped without a following full snapshot ([L-SONAR-11](appendix-c-known-limitations.md#l-sonar-11)).

One counter, the dispatcher's, numbers every `push_status` that reports state: the app stamps each report a state change causes with its next value as the report leaves for the two legs, so that report goes out on both under the one value, and the dispatcher stamps its own `pushall` answers. The first value is `30001`, whether a state change caused the report or a `pushall` asked for it, and on either leg. Every empty diff carries no `sequence_id` and takes no value, so a Printer that idles never moves the counter. The counter restarts when OrcaSonar starts and goes up without a practical limit, so a gap or a step backwards in `sequence_id` says nothing about a lost report. Every streamed report carries `t_utc`, an empty diff the time it was sent. A `pushall` answer carries the `t_utc` of the last streamed change, not the time it was sent, and none before the first streamed report. Every full snapshot includes `support_bed_leveling`.

### Mapping Klipper job states to `gcode_state`

This supplements [Print state machine](04-status-reporting.md#print-state-machine). OrcaSonar maps Klipper's `print_stats.state` to `gcode_state`: `standby` → `IDLE`, `printing` → `RUNNING`, `paused` → `PAUSE`, `complete` → `FINISH`, `cancelled` and `error` → `FAILED`. A cancel has `print_error: 0`. A job error, and the `fault` and `shutdown` job states that some vendor firmwares report, have `print_error` `16385` or `16386` (`0x4001` or `0x4002`, error-level codes in the bit layout of [Errors](04-status-reporting.md#errors)), which mean the same. Each new fault takes the other code than the last one, because the Slicer can miss the `0` in between ([L-SLICER-21](appendix-c-known-limitations.md#l-slicer-21)). The code returns to `0` when the next job starts and when Klipper's file is reset, but not on `print.clean_print_error` ([L-SONAR-27](appendix-c-known-limitations.md#l-sonar-27)). A fault is new when the job was in another state before, or when Klipper's job fields (its file, message, timers and filament used) change after OrcaSonar sent a print start (`SDCARD_PRINT_FILE`): a job that starts and fails between two of Klipper's status batches, such as a reprint that fails on its first move, shows as `error` before and after. Without a print start such a change is the same fault, so a firmware whose job timer keeps running in its fault state raises no new one ([L-SONAR-29](appendix-c-known-limitations.md#l-sonar-29)). After a reconnect to Klipper, the fault shown before keeps its code. A failed job that Klipper's `on_error_gcode` cancels ends `cancelled` and is reported as a cancel ([L-SONAR-28](appendix-c-known-limitations.md#l-sonar-28)). A job that Klipper reports as `printing` while `pause_resume.is_paused` is true is reported as `PAUSE`. A firmware `shutdown` or `error` state of the whole printer (Klipper's `webhooks.state`) gives `FAILED` with `print_error` `1`, whatever the job state says. `PREPARE` is produced only for native states named `starting`, `startup`, `initializing` or `preparing`, which stock Klipper does not report ([L-SONAR-12](appendix-c-known-limitations.md#l-sonar-12)). The raw native state is also sent as `klipper_state`, and a fault's reason as `klipper_message` (`print_stats.message` for a failed job, `webhooks.state_message` for a firmware `shutdown`/`error`); the `orca.printer_state.v1` status then reports that reason as its one `errors[]` entry (code: the `print_error`) and as `connection.message`. `FINISH` stays until the next job or until Klipper's file is reset.

### `info.get_version` modules

This supplements [Version reporting](04-status-reporting.md#version-reporting-infoget_version). OrcaSonar answers `info.get_version` with an `ota` module carrying the Klipper host's software version as `sw_ver` and its host name as `product_name`, plus one module per Klipper MCU, named after it, with that controller's firmware version as `sw_ver`, its chip as `product_name`, and `visible`, but no `sn` ([L-SONAR-05](appendix-c-known-limitations.md#l-sonar-05)). While no firmware has been detected it answers a single module `{"name": "orcasonar", "sw_ver": "1.1.0", "visible": true}`, and once the firmware is detected but before its versions are read, `{"name": "ota", "sw_ver": "unknown", "visible": true}`.

### Capability flags and the capability topic

This supplements [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities). OrcaSonar derives the hardware flags of its capability manifest from the firmware's object list and configuration, and `support_tool_select` also from Klipper's `gcode/help` ([Capability flags the Cloud reads](04-status-reporting.md#capability-flags-the-cloud-reads)). Flags it cannot observe are `null`, and before the first firmware connection every hardware flag is unknown.

Connector flags are always present: `support_tunnel_mqtt`, `support_mqtt_alive`, `support_print_all`, `support_print_without_sd`, `support_cloud_print_only`, `support_user_preset` and `support_save_remote_print_file_to_storage`. Of these, the Slicer does not read `support_print_all`, `support_print_without_sd` or `support_save_remote_print_file_to_storage` from the manifest, and OrcaSonar does not send them in `push_status`, so "print all plates" stays refused. `support_mqtt_alive` is always `true`, because while Klipper is connected the idle timers keep the LAN and, while watched, the Cloud report topic from going quiet for 10 s; a signed-in Slicer therefore sends no `pushing.start` probe on either leg.

OrcaSonar also publishes the manifest as a retained message on `device/{device_id}/capability` at QoS 1: at startup, on every content change and on transport changes. The Slicer does not read that topic, and the Cloud refuses client subscriptions to it ([Topics and QoS](02-lan-connection.md#topics-and-qos)).

### Health endpoint `/healthz`

This supplements [Health and self-diagnosis](04-status-reporting.md#health-and-self-diagnosis). OrcaSonar serves `GET /healthz` on its HTTP port, always with status 200, and adds the same issue list to its Cloud status snapshot ([Status checkpoints](09-cloud-printer.md#status-checkpoints)). The Slicer reads neither.

```json
{ "status": "degraded", "issues": [{ "component": "klipper", "code": "socket_missing", "detail": "Klipper API socket not found", "since": 1763020800 }], "version": "v0.0.29" }
```

`status` is `ok` or `degraded`, and `version` is the OrcaSonar build. Each issue has `component`, `code`, `detail`, an optional `hint`, and `since` (Unix seconds). There is at most one issue per component.

## Command reference

### How OrcaSonar handles each command

[Summary](05-commands.md#summary). The table gives, for every command of the command summary, how OrcaSonar handles it:

- `Yes`: implemented.
- `Macro`: forwarded to the printer-defined Klipper macro `ORCA_<COMMAND>` ([Commands outside the manifest and printer macros](#commands-outside-the-manifest-and-printer-macros)).
- `Cloud`: accepted only on the Cloud channel.
- `No`: answered `errno -19`.
- `Emits`: Printer-originated.
- `Not sent`: Printer-originated, not implemented.

| Command | OrcaSonar |
|---|---|
| `pushing.pushall` | Yes |
| `info.get_version` | Yes |
| `info.get_capabilities` | Yes |
| `info.get_macros` | Yes |
| `print.push_status` | Emits |
| `event.client.connected` | Emits |
| `event.client.disconnected` | Emits |
| `event.console.output` | Not sent |
| `print.pause` | Yes |
| `print.resume` | Yes |
| `print.stop` | Yes |
| `print.skip_objects` | Macro |
| `print.clean_print_error` | Macro |
| `print.idle_ignore` | Macro |
| `print.ignore` | Macro |
| `system.uiop` | Macro |
| `print.buzzer_ctrl` | Yes |
| `print.set_bed_temp` | Yes |
| `print.set_nozzle_temp` | Yes |
| `print.set_ctt` | Yes |
| `print.xyz_ctrl` | Yes |
| `print.back_to_center` | Yes |
| `print.select_extruder` | Yes |
| `print.set_extrusion_length` | Macro |
| `print.gcode_line` | Yes |
| `print.print_speed` | Yes |
| `print.print_option` | Yes |
| `system.ledctrl` | Yes |
| `print.gcode_file` | Yes |
| `print.project_file` | Cloud (LAN: Macro) |
| `print.project_prepare` | Macro |
| `files.list` | Yes |
| `files.metadata` | Yes |
| `files.delete` | Yes |
| `files.thumbnails` | Yes |
| `files.move` | Yes |
| `files.mkdir` | Yes |
| `files.rmdir` | Yes |
| `files.upload` | Cloud |
| `files.upload_cancel` | Cloud |
| `print.ams_change_filament` | Macro |
| `print.ams_control` | Macro |
| `print.ams_user_setting` | Macro |
| `print.ams_filament_setting` | Yes |
| `print.ams_get_rfid` | Macro |
| `print.auto_stop_ams_dry` | Macro |
| `camera.ipcam_record_set` | Macro |
| `camera.ipcam_timelapse` | Macro |
| `camera.ipcam_resolution_set` | Macro |
| `xcam.xcam_control_set` | Macro |
| `timelapse.wake` | Yes |
| `print.calibration` | Macro |
| `print.extrusion_cali` | Macro |
| `print.extrusion_cali_set` | Macro |
| `print.extrusion_cali_del` | Macro |
| `print.extrusion_cali_get` | Macro |
| `print.extrusion_cali_get_result` | Macro |
| `print.extrusion_cali_sel` | No |
| `print.flowrate_cali` | Macro |
| `print.flowrate_get_result` | Macro |
| `print.refresh_nozzle` | Macro |
| `pushing.hibernate` | Cloud |
| `pushing.awake` | Cloud |
| `upgrade.start` | Yes for `module: "orcasonar"`; other modules: No |
| `upgrade.upgrade_confirm` | Macro |
| `upgrade.consistency_confirm` | Macro |
| `system.get_access_code` | Yes |
| `system.set_door_stat` | Macro |
| `system.print_cache_set` | Macro |
| `system.set_update_policy` | Yes |
| `system.set_settings` | Yes |
| `system.get_settings` | Yes |
| `system.bind` | No |
| `system.connect` | No |
| `system.disconnect` | No |

### Which commands OrcaSonar advertises

[Summary](05-commands.md#summary). OrcaSonar advertises in `supported_commands` a subset of its accept set: `files.*` only with a file store, `print.ams_filament_setting` only with `filament_slots`, the other feeder commands only with `fms` and their macro, `camera.*` only with the `camera` feature, `xcam.*` only with `ai_detection`, and the two upgrade confirm commands only with `upgrade`. `upgrade.start` is always listed, `timelapse.wake` and `files.upload*` never. A simulated reference printer without a box lists 53 commands: every command the table above marks `Yes` or `Macro` except the five macro-backed feeder commands, the `camera.*` and `xcam.*` commands and the two confirm commands, plus `print.set_fan`, which the protocol does not define, and `print.push_status`. One with a box also lists `print.ams_change_filament`, whose macro its configuration carries, with `fms` turned on in its OrcaSonar configuration. The dispatcher still executes the unlisted `camera.*`, `xcam.*` and confirm commands ([L-SONAR-14](appendix-c-known-limitations.md#l-sonar-14)).

### `pushing.hibernate` and `pushing.awake`

[`pushing.hibernate` / `pushing.awake`](05-commands.md#pushinghibernate--pushingawake). On the Cloud channel OrcaSonar publishes a success reply to every `hibernate` or `awake`, whatever band its `sequence_id` is in, and switches its status reports, with no snapshot of its own ([Applying hibernation](#applying-hibernation)). On the LAN it answers both with `-19` `"unsupported command"`, whether or not Klipper is connected: no macro runs, and the report stream stays as it was.

### Print control and the error dialog

[Print control](05-commands.md#print-control), [Error dialog](05-commands.md#error-dialog). OrcaSonar runs `print.pause`, `print.resume` and `print.stop` through Klipper's `pause_resume/pause`, `pause_resume/resume` and `pause_resume/cancel` ([Pause, resume and stop](#pause-resume-and-stop)). `skip_objects`, `clean_print_error`, `idle_ignore`, `ignore`, `uiop`, `calibration` and `project_prepare` run `ORCA_<COMMAND>` macros. `buzzer_ctrl` runs `ORCA_BUZZER_CTRL` when present, otherwise beeps the configured beeper pin three times (`start`) or turns it off (`stop`).

### Motion and temperature

[Motion and temperature](05-commands.md#motion-and-temperature). OrcaSonar maps these commands onto Klipper as follows:

- `set_bed_temp` → `M140 S<t>`.
- `set_nozzle_temp` → `M104 [T<i>] S<t>`. `extruder_index` may be absent; an index the firmware does not have fails `-4`, `"Extruder not configured"`.
- `set_ctt` → the vendor `SET_CTT` command, or `SET_HEATER_TEMPERATURE` on a chamber heater, and a bare `SET_CTT` (acked `success`, no effect) on a printer with neither.
- `xyz_ctrl` → `G91 / G1 <axis><±d> F<f> / G90` at fixed feed rates (X/Y 6000, Z 600, E 300 mm/min). The axis letter is case-insensitive. An unhomed axis fails `-4` with the firmware's `"Must home axis first: …"`.
- `back_to_center` → `ORCA_BACK_TO_CENTER`, or a move to the XY centre of the axis limits.
- `select_extruder` → the tool's `T<n>` command: a `gcode_macro T<n>`, or a command Klipper's `gcode/help` lists, as klipper-toolchanger registers. It is refused with `-19` while a job is printing or paused, before the job state of the current Klipper connection has been read, for a tool without that command, and, for a tool without such a macro, until `gcode/help` has been read on the current Klipper connection.
- `set_extrusion_length` → `ORCA_SET_EXTRUSION_LENGTH`, acked `success` with no effect when the macro is not defined; a fractional `length` is `-19`.

### G-code passthrough

[`print.gcode_line`](05-commands.md#printgcode_line). OrcaSonar passes the script to Klipper unchanged; an `M112` script goes to Klipper's emergency-stop call instead. Klipper reports an unknown G-code as a console message, so an unknown command is acked `success`, with that message in `output`; an out-of-range move fails `-4` with the firmware's text. A success reply's `output` holds the lines Klipper wrote to `gcode/subscribe_output` between the request and Klipper's answer (at most 50 lines and 8 KiB, `output_truncated` when more), so another client's lines in that window are included; an absolute host path in a line is cut to its base name. A script that is still running when OrcaSonar's 10 s budget for a command ends is acknowledged as running ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). A script that is one fan line, `M106` with `P1`, `P2` or `P3` and `S0`–`S255`, does not go to Klipper, whose stock `M106` ignores `P`: OrcaSonar sets the part-cooling, auxiliary or chamber fan through its fan mapping (below), and answers `-19` when that fan is hidden.

### Fans, lights and speed

[Fans, lights and speed](05-commands.md#fans-lights-and-speed). OrcaSonar's `print_speed` runs `ORCA_PRINT_SPEED` or falls back to `M220 S50|100|124|166` (status `spd_mag` follows); a numeric `param` is `-19`. `print_option` runs `ORCA_PRINT_OPTION` for a request that carries an option other than a fan. A fan-only request, `set_fan` and a one-line `gcode_line` `M106 P<n> S<v>` set the fans through the mapping below, even when `ORCA_PRINT_OPTION` exists; a hidden fan is `-19`. `set_fan`, which the Slicer sends to a Printer whose status uses the bit-field status form, takes `fan_index` 1, 2 and 3 as the part-cooling, auxiliary and chamber fan, and the value `round(speed × 255 / 100)`, clamped to 0–255; another `fan_index` is `-19`. `ledctrl` drives the lights the mapping gives the `led_node`, with `SET_PIN`, or `SET_LED … SYNC=0` setting every channel. Every mode other than `"on"`, including `"flashing"`, switches them off; a `led_node` with no light is `-19` (`"no light on chamber_light"`), and before the mapping is ready `-1` (`"lights not ready"`).

The mapping says which Klipper objects fill the slots of [`system.set_settings` `devices`](05-commands.md#systemset_settings): the three lights, and the part-cooling, auxiliary, chamber and hotend fans. OrcaSonar reads Klipper's object list and configuration on every connection and fills each slot from, in order: the owner's choice, made on its admin page or through `system.set_settings`; objects whose names follow its naming contract; and, for the part-cooling fan only, Klipper's `[fan]`. The contract's role names are `ChamberLight`, `ToolheadLight`, `PartCoolingFan`, `AuxFan`, `ChamberFan` and `HotendFan`, matched without regard to case, `_` or `-`, with an optional tool marker `T<n>` at the start or end and an optional label after the role name, plus a short list of common names such as `caselight`, `sb_leds` and `exhaust_fan`. A slot that none of these fills is hidden: its command is `-19` and its status field is left out. OrcaSonar never guesses from an object's type or its place in name order, and it never puts a fan that Klipper runs by itself (`heater_fan`, `controller_fan`, `temperature_fan`) on the auxiliary or chamber slot ([L-SONAR-34](appendix-c-known-limitations.md#l-sonar-34)). The toolhead light and the part-cooling and hotend fans are filled per tool, and follow the active tool, which OrcaSonar reads from Klipper's `toolhead.extruder`. When the tool changes with the toolhead light on, it switches on the new tool's light and leaves the docked tool's light as it is ([L-SONAR-33](appendix-c-known-limitations.md#l-sonar-33)). An object that QIDI's vendor `M106` macro drives is set with that macro's `M106 P<n>` spelling. A saved mapping applies at once, also during a print, without a restart. The contract is in OrcaSonar's `docs/klipper-devices.md`.

### Calibration

[Calibration](05-commands.md#calibration). Every calibration command runs its `ORCA_<COMMAND>` macro with the request fields. `nozzle_diameter` must be a number above zero, so the Slicer's `"0"` for an unlisted nozzle size is `-19` (`"nozzle_diameter must be numeric"`). The `*_get` and `*_get_result` replies always carry an empty `filaments` array, because macro output is not returned. `extrusion_cali_sel` is not implemented.

### Firmware update

[Firmware and upgrade](05-commands.md#firmware-and-upgrade). OrcaSonar checks for a release of its own signed self-update 2 to 10 min after it starts and then once a day, and installs nothing by itself: it reports a newer release in the `software` object of its status checkpoints, in the `orcasonar` module of `info.get_version`, in `system.get_settings`, on its admin page and in the update panel of Mainsail and Fluidd. It installs one only when a person asks: `upgrade.start` with `module: "orcasonar"`, *Upgrade* on its admin page, or the update button of Mainsail or Fluidd, which all wait for the same conditions. `system.set_update_policy` sets only the channel and ignores `enabled`. `upgrade.start` with `module: "orcasonar"` starts a check and acks once the check is running. The check gives up after 30 s; an install it starts is not bounded by that. `system.get_settings` then reports the outcome. It answers `-1` with the reason while an update is already running, during a print, a file upload to the Cloud or the confirmation of a new build, while a restart that a `system.set_settings` scheduled is pending, and in a build that cannot update itself. It answers `upgrade.start` for any other module, or without one, `-19` `"unsupported command"`: no macro runs and no `upgrade_state` is reported. The confirm commands run `ORCA_UPGRADE_CONFIRM` / `ORCA_CONSISTENCY_CONFIRM`.

## Filament system

### Filament layout and its limits

[Slot identity](06-filament.md#slot-identity), [Box ids and the flat index](06-filament.md#box-ids-and-the-flat-index). OrcaSonar runs on a Klipper host and keeps the filament state itself. The layout is configuration: a tool count plus a list of boxes `{id, tool, slots}`. Without configuration it defaults to one external slot per hotend Klipper reports (`extruder`, `extruder1`, …) and remembers the last known count, so slots stay available while Klipper is disconnected. Box ids (including the ids a wide box reserves) are limited to 0..6, the tool a box feeds to 0..13, a box to 31 slots, the whole layout (box slots plus one external slot per tool) to 31 slots, and tools to 16. `ams_exist_bits` carries only each box's own id.

### Slot records

[Slot editing](06-filament.md#slot-editing). OrcaSonar persists slot records before it replies, and they survive restarts. Besides `print.ams_filament_setting`, the same records are written through a Moonraker-compatible `lane_data` database namespace, a Klipper remote method `orcasonar_set_filament` and a local admin API, all through one address resolver.

### Feature advertisement and the `fms` commands

[Capability advertisement](06-filament.md#capability-advertisement), [Loading, unloading and box control](06-filament.md#loading-unloading-and-box-control). OrcaSonar advertises `filament_slots` whenever a layout exists, `fms` when Klipper exposes an `ams` object, and each `fms` command only while its Klipper macro (`ORCA_AMS_CHANGE_FILAMENT`, `ORCA_AMS_CONTROL`, `ORCA_AMS_USER_SETTING`, `ORCA_AMS_GET_RFID`, `ORCA_AUTO_STOP_AMS_DRY`) exists. These commands pass their fields to the macro. OrcaSonar accepts the `print.ams_control` value under `action` as well as `param`, and refuses `print.ams_user_setting` with an `ams_id` below 0 ([L-SONAR-08](appendix-c-known-limitations.md#l-sonar-08)).

### Box state in `ams`

[The `ams` object](06-filament.md#the-ams-object), [Active slot](06-filament.md#active-slot). OrcaSonar copies the fields of the Klipper `ams` object into the `ams` status object as they are, adds `tray_tar`, `tray_now` and other bookkeeping string keys (`action`, `ams_id`, `rfid_tray_id`, `drying`), and never resets them. OrcaSonar sets `tray_tar` and `tray_now` once the macro of a `print.ams_change_filament` has finished, and at no other time ([L-SONAR-09](appendix-c-known-limitations.md#l-sonar-09)). `tray_tar` is the request's `target` ([L-SONAR-31](appendix-c-known-limitations.md#l-sonar-31)). `tray_now` is `"255"` after an unload, `"254"` after a load of the external spool, and the `target` after a load from a box.

### Multi-tool status

[Active slot](06-filament.md#active-slot). OrcaSonar sends the bit-field status form, empty `cfg`/`fun`/`aux`/`stat` plus `device.extruder`, when Klipper reports 2–15 hotends numbered contiguously from 0, with `snow`/`star`/`spre` set to 0 (which decodes as box 0, slot 0) and `info` bit 1 (filament present) clear.

### Filament mapping macros

[Per-print filament mapping](06-filament.md#per-print-filament-mapping). OrcaSonar advertises `filament_mapping` only when a layout exists and the owner has installed the Klipper macros `ORCA_FILAMENT_MAPPING_BEGIN`, `ORCA_FILAMENT_MAPPING_SET` and `ORCA_FILAMENT_MAPPING_COMMIT` (`ORCA_FILAMENT_MAPPING_ABORT` is optional). A mapped start runs `BEGIN JOB=… COUNT=n`, one `SET JOB=… FILAMENT_INDEX=… AMS_ID=… SLOT_ID=… LANE=… TOOL=…` per entry in ascending `filament_index` (`SLOT_ID` as received, even for an external slot), `COMMIT`, and only then the start script. The macros only record the map in volatile Klipper variables; the toolchange macros read it.

OrcaSonar clears the map (`BEGIN COUNT=0` + `COMMIT`) after the job ends and before an unmapped start while a map may still be active, re-checks that the macros exist before every transaction, and resolves an ambiguous start within a 60-second settle window. Its numeric mapping fields also accept decimal strings.

OrcaSonar refuses a mapped start with `errno` −19 when it has already seen the print running. A start that arrives before it has seen that state is refused by the `BEGIN` macro instead, with `errno` −4 and the macro's error as `reason`.

OrcaSonar applies `filament_mapping` on `print.gcode_file` (LAN and Cloud) and on a Cloud `print.project_file` whose `start` is true: it starts the downloaded file through the same path as `print.gcode_file`, so the map is committed before the print starts. A `print.project_file` that only stages the file ignores the map.

### Topology

[Topology: structure versus state](06-filament.md#topology-structure-versus-state). OrcaSonar derives `capabilities.topology` from Klipper alone, so a box that exists only in its filament layout appears in `ams` and `filament_state` while `material_units` is `[]`.

## Files and print jobs

### Where the upload endpoints live

This supplements [Endpoints and ports](07-files-and-print-jobs.md#endpoints-and-ports). OrcaSonar serves the native space and upload endpoints on its own HTTP port, independent of the Moonraker façade. Its Moonraker-compatible file API is also available on that port and on a compatibility listener (default 7125), only while its façade is enabled ([L-SONAR-15](appendix-c-known-limitations.md#l-sonar-15)). The installer disables the façade when a real Moonraker is present. On a typical Klipper host the web server for Mainsail or Fluidd already proxies `/server/` on port 80 to port 7125. That proxy reaches OrcaSonar's façade, or the real Moonraker where one runs, which stores the file in the same `gcodes` directory. The reference simulator ships the same nginx proxy on port 80.

### Printing a `.gcode.3mf`

This supplements [File types](07-files-and-print-jobs.md#file-types). OrcaSonar extracts `Metadata/plate_1.gcode` from a `.gcode.3mf`. If that entry is missing it takes the first `Metadata/plate_*.gcode`, then any `*.gcode` entry, and otherwise fails with `errno -19`, `reason: "no sliced G-code in Vase.3mf (not a sliced .gcode.3mf?)"`. Extraction is capped at 512 MiB of uncompressed data. The extracted G-code is staged as `<name>.gcode`, so on stock Klipper `Vase.gcode.3mf` prints and reports as `.cache/Vase.gcode`. A bare `.3mf` goes down the same path and normally fails.

### Upload authorisation and error answers

This supplements [Upload](07-files-and-print-jobs.md#upload). OrcaSonar answers an upload with `401` (`{"error":{"code":401,"message":"unauthorized"}}`) unless the client address is in its trusted ranges ([The Moonraker-compatible HTTP API](#the-moonraker-compatible-http-api)), `X-Api-Key` matches its own API key, or the URL carries a one-shot `token`. That API key is separate from the access code ([L-SONAR-15](appendix-c-known-limitations.md#l-sonar-15)). A browser request whose `Origin` is not the Printer's own or an allowed origin also gets `401`.

An unknown root answers `404` (`not found: root "<root>"`), path errors `400`, a missing file part `400` (`missing file field`), a read-only root `403`, and anything else, an oversized body included, `500`. The upload streams to disk and accepts the form fields before or after the file part.

### `print.gcode_file` parameters and reasons

This supplements [Starting a print](07-files-and-print-jobs.md#starting-a-print-printgcode_file). OrcaSonar also accepts `path`, `filename`, `file` or `name` in place of `param` and uses the first non-empty one; no known client sends them. Its failure reasons include `print.gcode_file requires a filename (param)`, `print.gcode_file has unsafe filename "<param>"` and `gcode filename contains reserved characters (; # *)`; the reason for a missing file carries its absolute path ([L-SONAR-20](appendix-c-known-limitations.md#l-sonar-20)).

### Print staging

This supplements [Starting a print](07-files-and-print-jobs.md#starting-a-print-printgcode_file). OrcaSonar copies the file into a staging directory before starting it with `SDCARD_PRINT_FILE`, because some firmware forks read print files from a fixed location. On stock Klipper that is `gcodes/.cache/<name>`, started as `.cache/<name>`. On Qidi firmware it is a sibling `printer_data/.cache` directory, started by the bare name. The staged copy always takes the flat base name, so `archive/Cube.gcode` starts as `.cache/Cube.gcode`. The name Klipper reports while printing, mirrored into `subtask_name` and `gcode_file`, therefore carries the `.cache/` prefix on stock Klipper (`.cache/Cube.gcode`), and the Slicer shows that string as the task name. Only the base name is checked for a leading `.`, so the staged copy `.cache/Cube.gcode` can itself be started, and `files.list` shows `.cache` as a directory.

The reply is published once Klipper answers the start script; OrcaSonar waits up to 10 s on the LAN and 30 s through the Cloud and answers `errno -4` past that. On the reference printer the reply arrives within milliseconds and the first `RUNNING` report about 0.1 s later.

### `print.project_file`

This supplements [`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer). When `param` is absent, OrcaSonar falls back to `subtask_name`, `filename`, `file` or `name`. How it treats `filament_mapping` is in [Filament mapping macros](#filament-mapping-macros). On the LAN session it does not download anything for `print.project_file`: it runs the firmware macro `ORCA_PROJECT_FILE` and answers `success` even when no such macro exists.

### Pause, resume and stop

This supplements [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop). OrcaSonar does not check the job state ([L-SONAR-13](appendix-c-known-limitations.md#l-sonar-13)). It calls Klipper's `pause_resume/pause`, `pause_resume/resume` and `pause_resume/cancel`, answers with what Klipper returns, acknowledges the command as running when Klipper has not answered within 10 s ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)), and answers `errno -4` only when Klipper rejects the call or is unreachable. A cancelled job reports `gcode_state: "FAILED"` together with `klipper_state: "cancelled"` until the next print starts.

A `pause` in `IDLE`, `FINISH` or `FAILED` leaves Klipper's pause flag set: the first `pause` of the next print is then answered `success` but does nothing, and with Klipper's stock `RESUME` the `resume` after it restores the toolhead position saved at that earlier pause. A `resume` or `stop` clears the flag. A `stop` outside a print runs the firmware's cancel macro, which on many printers turns the heaters off.

Observed on the reference printer:

| `gcode_state` | `pause` | `resume` | `stop` |
|---|---|---|---|
| `IDLE` | `success`, no change | `success`, no change | `success`, no change |
| `RUNNING` | `success`, `PAUSE` about 0.1–0.2 s later | `success`, no change | `success`, `FAILED` about 0.1–0.3 s later |
| `PAUSE` | `success`, no change | `success`, `RUNNING` about 0.3 s later | `success`, `FAILED` |
| `FINISH` | `success`, no change | `success`, no change | `success`, no change |
| `FAILED` | `success`, no change | `success`, no change | `success`, no change |

### Thumbnails

This supplements [Thumbnails over HTTP (LAN)](07-files-and-print-jobs.md#thumbnails-over-http-lan) and [`files.thumbnails` (Cloud)](07-files-and-print-jobs.md#filesthumbnails-cloud). OrcaSonar serves `GET /files/thumbnail` on its own HTTP port only, not on the 7125 compatibility listener, independently of its Moonraker-compatible API; there `root` defaults to `gcodes` and may name any registered root. For `files.thumbnails` it reads at most 8 uncached files per request, or 2 while printing, and these replies are never served from its duplicate-reply cache. It decodes a G-code thumbnail only up to 1,048,576 pixels and a JPEG only up to 64 scans, and a 3MF plate image up to 16,777,216 pixels. The JPEG fallback for a single path tries quality 80 and then 60, and halves the size down to 32 pixels until the image fits.

### Timelapse recording

This supplements [Timelapse](07-files-and-print-jobs.md#timelapse). OrcaSonar passes `camera.ipcam_timelapse` to a Klipper macro ([Camera and AI-detection commands on Klipper](#camera-and-ai-detection-commands-on-klipper)); the command does not switch its own recorder. The recorder follows its own settings, which use the keys of the Moonraker timelapse plugin and are on by default, and it runs only while OrcaSonar serves the Moonraker-compatible API and ffmpeg is installed. It then captures a frame per layer from the configured snapshot URL and renders an H.264 MP4 with ffmpeg when the print finishes, writing it to the `timelapse` root.

## Camera

### How OrcaSonar fills `stream_mode`

[Advertising the camera in status](08-camera.md#advertising-the-camera-in-status), [`stream_mode` entries](08-camera.md#stream_mode-entries). OrcaSonar fills `ipcam.stream_mode` from its configured camera source. The source `mjpeg` gives an `http` entry plus an optional `http_snapshot` entry, and `snapshot` gives an `http_snapshot` entry. The source `moonraker` gives URLs discovered through Moonraker's `/server/webcams/list` and probed, falling back to the classic `/webcam/?action=stream|snapshot` layout only when Moonraker lists no webcam and the probe passes. Probes time out after 2 s each. A working advertisement is re-checked every 10 minutes, an empty one every 30 s, and immediately when the LAN address changes. A Moonraker outage keeps the last good advertisement. OrcaSonar never emits `rtsp`, and sends `resolution`, `ipcam_record` and `timelapse` only after a `camera` command has set them. Its diffs carry each changed top-level object whole and leave out objects that disappeared ([L-SONAR-18](appendix-c-known-limitations.md#l-sonar-18)).

### Camera orientation

[Camera orientation](08-camera.md#camera-orientation). OrcaSonar reads the orientation from the webcam list that Mainsail edits: Moonraker's `/server/webcams/list` at `camera.moonraker_url`, or, where OrcaSonar's own Moonraker-compatible API holds Moonraker's port, its own list. Of the enabled webcams it takes the one its camera source streams. For the source `moonraker` that is the webcam whose stream it last opened for a Cloud viewer, since it falls back to the next webcam when one does not answer, and before that the first listed webcam with a stream URL. For `mjpeg` and `snapshot` it is the webcam whose stream or snapshot URL resolves to the configured URL, where every loopback host name counts as the same host, or else the only webcam when the list holds exactly one. With several webcams and none of them the configured one, it takes the webcam's orientation as upright. It reads the list every 30 s (every 5 s until a read first succeeds), and at once after a client saves or deletes a webcam in its own list with the `server.webcams` methods. A failed read keeps the last orientation, and a list without the webcam counts as upright. A flip that is not a JSON boolean reads as `false`, and a `rotation` that Moonraker would refuse reads as `0`. One reading serves the whole process, so a Klipper reconnect keeps the last orientation. Its own camera flips, the configuration keys `camera.flip_horizontal` and `camera.flip_vertical` set on its admin page, mirror that orientation once more: each one turns the matching flip it reports, so they work for every camera source, also one with no webcam in the list. A change of them applies at once, without a restart. It sends the three fields whenever the camera is enabled, and posts a checkpoint at once when they change.

### The manifest's `camera` feature

[Other camera signals](08-camera.md#other-camera-signals). OrcaSonar sets `supported_features.camera`, and its copy in `capabilities.protocol.features`, to true only when Klipper itself exposes an `ipcam` object, or the operator forces the feature on. While they are false it leaves the `camera.*` commands out of `supported_commands` ([Which commands OrcaSonar advertises](#which-commands-orcasonar-advertises)), so a reference printer on stock Klipper reports `camera: false` while it advertises a stream in `stream_mode`.

### Camera and AI-detection commands on Klipper

[Camera control commands](08-camera.md#camera-control-commands), [Camera AI modules](08-camera.md#camera-ai-modules-xcam). OrcaSonar on Klipper runs the `camera` commands and `xcam.xcam_control_set` as G-code macros. For example, `ipcam_timelapse` runs `ORCA_IPCAM_TIMELAPSE CONTROL="enable"`. Like every macro-backed command, the reply is `success` also when the macro is not defined ([Commands outside the manifest and printer macros](#commands-outside-the-manifest-and-printer-macros)). On success OrcaSonar stores the new value and publishes it in `ipcam` or `xcam`.

### WebRTC stack

[Cloud camera (WebRTC)](08-camera.md#cloud-camera-webrtc), [WebRTC session](08-camera.md#webrtc-session). OrcaSonar uses pion and STUN only. Its default STUN servers are `stun:stun.cloudflare.com:3478` and `stun:stun.l.google.com:19302`, configurable to `stun:` or `stuns:` URLs only. ICE timeouts are 5 s disconnected and 10 s failed, with a 2 s keepalive. It ignores loopback, `docker*`, `veth*` and `br-*` interfaces, and registers the default codecs only so that it can answer stray media sections.

## Cloud relay: printer side

### Stored Cloud credentials

[Identities and credentials](09-cloud-printer.md#identities-and-credentials). OrcaSonar keeps the four pairing values in its `config.json` as `cloud.api_url`, `cloud.connector_id`, `cloud.connector_token` and `cloud.printer_id`, together with the switch `cloud.enabled`. It writes the file atomically with mode 0600 and masks the connector token in its logs.

### Pairing from the command line

[Register errors and retries](09-cloud-printer.md#register-errors-and-retries). OrcaSonar pairs with `orcasonar setup --pairing-code CODE [--api-url URL]`. A running OrcaSonar service picks up a pairing made this way only after it restarts.

### Pairing from the admin page

[Pairing](09-cloud-printer.md#pairing). On the printer's network, OrcaSonar's admin page pairs with a code the owner pastes, with a code in a link the Cloud opens (`/admin/#pair=<code>`), or with one the Cloud's Connect window hands back to the page. It takes a handed-back code only from the window it opened and only from the web address the Cloud's `/connect` redirects to, which the service looks up without following the redirect. Pairing needs a signed-in local account, and a link's code waits for the owner to confirm. The page pairs with the printer's own `cloud.api_url`, never with an address the code or the link names, and follows the same re-pair rule as the command line without a way to force it. It then turns the Cloud on and restarts the service; during a print the restart waits until the print ends.

### Re-pairing

[Re-pairing an already paired Printer](09-cloud-printer.md#re-pairing-an-already-paired-printer). OrcaSonar refuses a re-pair without `--force-repair` unless `verify` proves the old pairing gone. A forced re-pair sends the previous credentials.

### Applying hibernation

[Hibernation](09-cloud-printer.md#hibernation). OrcaSonar applies every `pushing.hibernate` and `pushing.awake` on its Cloud session synchronously, in arrival order, and sets every new Cloud session awake before it subscribes to the request topic, so the Cloud's first command after the SUBACK is never undone. It checks their `sequence_id` only for the form every command needs, not for a band.

### Reply size caps

[Report size](09-cloud-printer.md#report-size). OrcaSonar's large replies (`files.list`, `files.thumbnails`) are capped well below the 64 KiB packet limit by the commands themselves.

### Session timers

[Keepalive and liveness](09-cloud-printer.md#keepalive-and-liveness). On its Cloud session OrcaSonar sets MQTT keep alive to 0, uses 360 s as the socket read deadline, bounds each frame write at 15 s, and drops inbound text frames over 64 KiB. When it closes the socket itself (no pong in time, a failed ping or control-frame write), the session ends and the reconnect backoff starts. It sends the [clock request](10-cloud-client.md#command-deadline) right after CONNACK and after each ping.

### Proxy handling

[Proxies](09-cloud-printer.md#proxies). OrcaSonar's HTTP calls to the Cloud use the standard proxy environment. For its WebSocket dials, a SOCKS proxy given without a port uses port 1080.

### Status checkpoint queue

[Cadence and queueing](09-cloud-printer.md#cadence-and-queueing). OrcaSonar queues status-checkpoint transitions in order, at most 32 (beyond that the oldest is dropped), and never merges them. Routine snapshots collapse to the newest, and a routine snapshot older than a queued transition is discarded. On a credential failure OrcaSonar drops the queue before it probes again.

### Self-deauth record

[Self-deauth](09-cloud-printer.md#self-deauth). OrcaSonar keeps the current rejection run in `cloud-rejected-since.json` next to its configuration file.

### Factory reset

[What the Printer clears](09-cloud-printer.md#what-the-printer-clears). OrcaSonar's factory reset is started from its admin UI and ends by restarting the service.

### Uninstall

[Unpair (factory reset)](09-cloud-printer.md#unpair-factory-reset). OrcaSonar can also be uninstalled from its admin UI. Its factory reset clears the pairing first and gives `unpair` at most 5 s; the uninstall instead calls `unpair` while it still holds the pairing, and waits at most 10 s. Both treat `401 CONNECTOR_UNKNOWN` and `403 CONNECTOR_REVOKED` as success. When the call fails, the uninstall removes nothing unless the owner confirms again; a printer uninstalled that way may stay in its owner's account as an offline printer until the owner removes it there. A `204` marks the printer `orphaned_reason: "reset"`, as a factory reset does. The uninstall then clears what self-deauth clears ([What the Printer clears](09-cloud-printer.md#what-the-printer-clears)) and stops its Cloud traffic before any file is removed.

## Security

### The Moonraker-compatible HTTP API

This supplements [Trust model](11-security.md#trust-model). Beside OPCP, OrcaSonar serves a Moonraker-compatible HTTP API on port 8280 and on port 7125; a Klipper host's web server usually proxies it on port 80, which is how older Slicers' uploads reach it ([Where the upload endpoints live](#where-the-upload-endpoints-live)). Native uploads use the session port and access code. Its LAN session listeners are described in [Broker and WebSocket proxy](#broker-and-websocket-proxy).

That API needs no credential from its trusted source ranges, by default `127.0.0.0/8`, `::1/128`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`, `fd00::/8` and `fe80::/10`. Those clients can upload, download and delete files in its `gcodes` and `config` roots (`config` holds the Klipper configuration), run G-code, start and cancel prints, and read the API key itself with `GET /access/api_key`. Every other source needs that key in `X-Api-Key` or a one-shot `?token=` (valid 5 minutes, issued only to authorised clients). Behind a reverse proxy on the same host every request arrives from loopback and is trusted. On a typical home network the access code therefore guards only the MQTT session: anyone on the network controls the printer through the HTTP API. The owner can replace the trusted ranges (`trusted_clients`, `["none"]` to trust no address).

### API key and admin credentials

This supplements [LAN credentials](11-security.md#lan-credentials). How OrcaSonar generates and checks the access code is in [Access code and topic ACL](#access-code-and-topic-acl). A 32-character API key, generated on first run separately from the access code, protects OrcaSonar's Moonraker-compatible HTTP surface and admin pages from sources outside the trusted ranges. Admin writes, the uninstall included, additionally require the access code in `X-Access-Code`; it is read from `config.json` at every request, and the attempts count against the broker's limits in [Access code and topic ACL](#access-code-and-topic-acl).

### Origin and Host checks

This supplements [Topic and endpoint permissions](11-security.md#topic-and-endpoint-permissions). OrcaSonar refuses a `/mqtt` upgrade with `403` when its `Origin` is neither same-origin with a recognised `Host` nor allowed by the owner, and answers such requests `401` on its Moonraker-compatible API. It applies the `Host` rule to every request only on `/files/thumbnail` (`403`) and its admin pages. On `/mqtt` and the Moonraker-compatible API it checks `Host` only inside the same-origin test, so a request without an `Origin` header is served whatever its `Host`. Browsers send no `Origin` on a same-origin `GET`, which leaves that API's read endpoints, `GET /access/api_key` included, open to DNS rebinding from a browser in the trusted ranges. Extra allowed origins and host names are owner settings (`cors_domains`, `allowed_hosts`); the device id and `{device_id}.local` are always recognised.

### Cloud command dispatch and reconnect

This supplements [Rate limiting and storm protection](11-security.md#rate-limiting-and-storm-protection) and [Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts). The LAN command limits are in [Limits and command flow control](#limits-and-command-flow-control). OrcaSonar dispatches Cloud commands concurrently, each with a 30 s budget.

Its Cloud reconnect uses half jitter (a wait drawn from [d/2, d)) on a 1 s to 32 s doubling. After a session that lasted at least 60 s it starts over, and its first retry is spread uniformly over [1 s, 45 s). It treats `Retry-After` R as a floor drawn from [R, 1.5R) with the extra capped at 5 min, clamps R to 1 s–10 min, assumes 60 s for a `429` without one, and retries a rejected token every 5 min with jitter ([Reconnection](09-cloud-printer.md#reconnection)).

### Path confinement and schema validation

This supplements [Input validation and path confinement](11-security.md#input-validation-and-path-confinement). OrcaSonar confines all file access under its roots with an operating-system root handle, which also refuses symbolic-link escapes. For a print start it strips a leading `/`, rejects `..`, control characters and file names that begin with `.`, rejects `;`, `#` and `*` in the name it passes to Klipper, and quotes that name. It caps a staged print file at 512 MiB. It validates every streamed `push_status` and the manifest it publishes on the capability topic against the published schemas and drops any that fail; `pushall` answers and command replies are not validated.

## Versioning and extensions

### Where OrcaSonar reports its versions

This supplements [Version identifiers](12-versioning.md#version-identifiers). The firmware versions OrcaSonar reports in `info.get_version` are described in [`info.get_version` modules](#infoget_version-modules). Its own build version travels outside OPCP: in `GET /healthz` ([Health endpoint `/healthz`](#health-endpoint-healthz)), in the `version` TXT value of its `_octoprint._tcp` mDNS record and in `local.connector_version` of the `system.get_settings` reply. Its SSDP `SERVER` header does not carry it ([Search response](#search-response)).

## Appendix A: Slicer compatibility

### Source of the status snapshot

This supplements [Status fields](appendix-a-slicer-compatibility.md#status-fields). OrcaSonar builds its `print.push_status` snapshot from Klipper state.

`layer_num` and `total_layer_num`, and their copies `current_layer` and `total_layer`, come from Klipper's `print_stats.info`, which a file fills with `SET_PRINT_STATS_INFO`. Where it has no value, OrcaSonar reads the file being printed once per job and counts its `;LAYER_CHANGE` lines (OrcaSlicer, PrusaSlicer) before Klipper's `virtual_sdcard.file_position`; the total is the file's `; total layer number: N` header, or the number of those lines. OrcaSlicer's generic Klipper printer profiles write no `SET_PRINT_STATS_INFO`, so without this their prints show no layers. The file's layers are used only while Klipper's `virtual_sdcard.file_size` matches the file read. After a cancel, which sets Klipper's file position and size to 0, the job keeps the layer it was on. A file without the markers reports no layers.
