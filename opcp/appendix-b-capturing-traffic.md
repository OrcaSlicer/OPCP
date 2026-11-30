# Appendix B: Capturing and inspecting traffic

Part of the [Orca Printing Communication Protocol](README.md) specification.

OrcaSlicer can record every message its device layer sends to or receives from printers and clouds, together with discovery, connection lifecycle, camera, file-tunnel and HTTP events, as a line-per-record JSON file. The capture works with any printer agent. Use it to see what the Slicer actually sent your Printer and how it classified each reply, and to compare your Printer's conversation with a capture of the reference implementation.

## In brief

- Capture is on by default. The `printer_comm_log` key in `OrcaSlicer.conf` turns it off; edit it only while the Slicer is not running ([Enabling capture](#enabling-capture)).
- Each Slicer process writes one file, `{data_dir}/log/printer_comm/printer_comm_{YYYYMMDD}_{HHMMSS}_{pid}.jsonl`; quit the Slicer to flush the newest records ([Where files are written](#where-files-are-written)).
- The capture is the device layer's view: the Orca agent's own requests (its connect sequence, `print.gcode_file`, `files.*`) and its `files.*` replies are not in it ([What a capture does and does not show](#what-a-capture-does-and-does-not-show)).
- `scripts/printer_comm_report.py`, a few `jq` one-liners and a short pairing script summarise a capture ([Reading a capture](#reading-a-capture)).
- To debug a Printer, check the connect, the version reply and first full snapshot, a reply for every request, the `rc` values and any unparsed messages ([Debugging a Printer with a capture](#debugging-a-printer-with-a-capture)).
- Each line is one JSON object: an `mqtt` record for a message sent or received, or an `event` record ([Record format](#record-format)).
- Frequent messages are throttled; Slicer requests with a `sequence_id` from 20000 to 29999 never are ([Throttling](#throttling)).
- Credentials and device ids are replaced by fingerprints, but addresses, names and file names are not, and a short fingerprint of an access code can be brute-forced: review a capture before sharing it ([Redaction](#redaction)).

## Enabling capture

Capture is on by default. It is controlled by the `printer_comm_log` key in the `app` section of the Slicer configuration file `OrcaSlicer.conf` in the data directory. The Slicer writes it as a JSON boolean; `true` (or the strings `"true"` and `"1"`) enables capture, `false` or any other string disables it, and a missing key is reset to `true` at start-up. The key is read once at start-up, so quit the Slicer before editing the file and restart it afterwards. There is no setting in the Preferences dialog.

```json
{
  "app": {
    "printer_comm_log": false
  }
}
```

## Where files are written

| Platform | Data directory |
|---|---|
| macOS | `~/Library/Application Support/OrcaSlicer` |
| Windows | the user's application-data folder, `OrcaSlicer` |
| Linux | `$XDG_CONFIG_HOME/OrcaSlicer`, or `~/.config/OrcaSlicer` |
| Portable install | a `data_dir` folder next to the executable (next to the `.app` bundle on macOS), used when it exists; `--datadir` on the command line overrides all of the above |

Files are written to `{data_dir}/log/printer_comm/printer_comm_{YYYYMMDD}_{HHMMSS}_{pid}.jsonl`, one file per Slicer process, created when the first record is written. A file that reaches 200 MiB is closed and a new one, with a new time stamp, opened; throttling state starts afresh in it. The Slicer flushes the file when it writes a record at least 1 s after the previous flush, and on exit, so the newest records can stay in the write buffer until the next record or until the Slicer quits. The Slicer's log clean-up does not touch this folder, so old captures accumulate until deleted.

## What a capture does and does not show

A capture records the device layer's view, not the socket. Requests are logged with the return code of the hand-off to the agent; received messages are logged when the Slicer processes them, so `ts` is processing time.

MQTT CONNECT and SUBSCRIBE and the requests an agent sends on its own do not appear: for the Orca agent, its connect sequence (`pushing.pushall` 20002, `info.get_version` 20003, `info.get_capabilities` 20004), `print.gcode_file`, its `files.*` requests and the payloads of the typed commands it rewrites (only their `agent.command_*` events are recorded). Replies the agent passes on to the device layer still appear as received records, so `info.get_capabilities` replies show up without their requests; `files.*` replies, which the Orca agent consumes itself, do not.

Received payloads appear after the agent's adaptation (the Orca agent adds `nozzle_diameter` and `nozzle_type: "N/A"` to status reports). `transport` names the path the device layer chose, not the physical transport: an OPCP LAN session over WebSocket is labelled `lan-mqtt`.

## Reading a capture

The report script in the OrcaSlicer source tree summarises or renders a capture:

```text
python3 scripts/printer_comm_report.py capture.jsonl
python3 scripts/printer_comm_report.py capture.jsonl --md transcript.md
python3 scripts/printer_comm_report.py capture.jsonl --cmd print.push_status --dev '#a3e19b42' --md -
```

Without `--md` it prints record and device counts, the time span, and per channel (`{transport} {dir}` or event category) the count of each message. The "rate-limited" figure next to a message is the total for that message name across all channels, so `print.push_status` shows the same sum under `cloud-mqtt recv` and `lan-mqtt recv`. `--md` writes a Markdown transcript with one heading per record; `--cmd` keeps records whose `cmd` or `{cat}.{name}` contains the text; `--dev` keeps the `mqtt` records of one device pseudonym and drops every `event` record.

Useful one-liners:

```text
# Message flow, one line per MQTT record
jq -c 'select(.kind=="mqtt") | [.seq, .t_ms, .dir, .transport, .dev, .cmd, .msg_kind, .rate_limited]' capture.jsonl

# Every failed reply
jq -c 'select(.kind=="mqtt" and .dir=="recv") | .payload | objects | to_entries[] | .value | objects | select(.result=="fail")' capture.jsonl

# Keys of the first full snapshot
jq -c 'select(.msg_kind=="full") | .payload.print | keys' capture.jsonl | head -1

# Connection lifecycle
jq -c 'select(.cat=="lifecycle" or .cat=="agent")' capture.jsonl
```

Pair each request with its reply and measure latency:

```text
python3 - capture.jsonl <<'EOF'
import json, sys
sent = {}
for line in open(sys.argv[1]):
    r = json.loads(line)
    if r.get("kind") != "mqtt" or not isinstance(r.get("payload"), dict):
        continue
    for ns, body in r["payload"].items():
        if not isinstance(body, dict) or "sequence_id" not in body:
            continue
        key = (r["dev"], ns, body.get("command"), str(body["sequence_id"]))
        if r["dir"] == "send":
            sent[key] = r["t_ms"]
        elif key in sent:
            print(f'{ns}.{body.get("command")} seq={key[3]} {r["t_ms"] - sent.pop(key)} ms result={body.get("result")}')
for key in sent:
    print("no reply:", key)
EOF
```

`pushing.pushall` always appears under "no reply": its answer is the next full snapshot. A reply dropped by throttling also shows its request under "no reply", and a reply to a request the capture did not record (the Orca agent's own requests) is not paired.

## Debugging a Printer with a capture

1. Select your printer with the Orca printer agent, connect, exercise the features under test, then quit the Slicer so the file is flushed.
2. Find `lifecycle.local_connect`. `state` 1 with `msg` `"4"` or `"5"` is a CONNACK refusal (the Slicer reports `"5"` to the user as an incorrect password; the reference implementation answers a wrong user name or access code with 5); `state` 2 is a lost session; no record means the connection attempt never finished (the Orca agent keeps retrying after network errors without reporting them).
3. Check that a `get_version` reply and a `msg_kind: "full"` record follow the connect. The Slicer treats the printer as ready only after both.
4. Pair every send with a reply (the script in [Reading a capture](#reading-a-capture)). A send or `agent.command_*` event with `rc` −7010 never left the Slicer: the Orca agent refused it, either because the Printer did not advertise the capability (`print.ams_*`) or because the agent has no translation (AMS calibration, camera start).
5. Look for `cmd: "unparsed"`: `raw` shows the first 4 KiB of a message your Printer sent that is not valid JSON.
6. Compare key sets and cadence with a capture of the reference implementation: snapshot keys, difference size and interval, `sequence_id` echo, `result`/`errno` shapes.

A healthy connect and command appear in a capture as:

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: connect (lifecycle.local_connect in the capture)
    Slicer->>Printer: pushing.pushall, info.get_version (mqtt send, rc)
    Printer-->>Slicer: info.get_version reply (mqtt recv, cmd info.get_version)
    Printer-->>Slicer: print.push_status msg=0 (mqtt recv, msg_kind full)
    Slicer->>Printer: user command (agent.command_* event, then mqtt send)
    Printer-->>Slicer: reply with the same sequence_id (mqtt recv)
```

## Record format

Each line is one compact JSON object. Keys inside every object, payloads included, are sorted by byte value (upper case before lower case); wire key order is not preserved.

### Common fields

| Field | Type | Required | Description |
|---|---|---|---|
| `kind` | string | yes | `mqtt` or `event` |
| `seq` | integer | yes | Record number, from 1, unique within the process |
| `ts` | string | yes | Local wall-clock time, `YYYY-MM-DDTHH:MM:SS.mmm±HHMM` |
| `t_ms` | integer | yes | Milliseconds since the capture was initialised at Slicer start-up (monotonic clock), not since the file was opened |

### `mqtt` records sent by the Slicer

| Field | Type | Required | Description |
|---|---|---|---|
| `dir` | string | yes | `send` |
| `transport` | string | yes | `lan-mqtt` (sent through the LAN path) or `cloud-mqtt` (cloud path) |
| `dev` | string or null | yes | `#` + 8 hex digits, a pseudonym of the device id |
| `cmd` | string | yes | `{namespace}.{command}` for the first of `print`, `pushing`, `system`, `info`, `upgrade`, `camera`, `xcam`, `event` present in the payload; that bare namespace when its object has no string `command`; `unknown` for any other payload, including `files`, `timelapse`, `liveview`, `security` and an empty `{}` |
| `msg_kind` | string | no | `full` when `print.msg` is the number 0, `diff` for any other number |
| `qos` | integer | no | QoS passed with the send; typed commands that an agent builds itself are always recorded with 0 |
| `rc` | integer | yes | Return code of the hand-off to the agent: `0` success; negative values are network error codes, for example `-1` (no agent or no session object), `-2` and `-4` (another agent's network plug-in: session not ready, send failed), `-6020` (Orca agent: not connected, request not queued; a Slicer-side code that only shares its number with the Printer's reply `errno -6020`, [Error model](03-message-envelope.md#error-model)) or `-7010` (refused by the agent) |
| `rate_limited` | integer | no | Frames of the same kind dropped since the previous record of that kind |
| `payload` | object | yes | Message after redaction |

```json
{"cmd":"pushing.pushall","dev":"#5d0c1f7a","dir":"send","kind":"mqtt","payload":{"pushing":{"command":"pushall","push_target":1,"sequence_id":"20006","version":1}},"qos":0,"rc":0,"seq":65,"t_ms":120111,"transport":"lan-mqtt","ts":"2026-11-13T03:11:36.604+0800"}
```

### `mqtt` records received by the Slicer

| Field | Type | Required | Description |
|---|---|---|---|
| `dir` | string | yes | `recv` |
| `transport` | string | yes | Callback it arrived on: `lan-mqtt`, `cloud-mqtt`, or `user-mqtt` (account-level messages; `dev` then pseudonymises the user id) |
| `dev` | string or null | yes | Device pseudonym |
| `bytes` | integer | yes | Size of the received payload |
| `consumed` | boolean | yes | `true` when the message was a network-layer signal handled before parsing |
| `cmd` | string | yes | As for sends; `unparsed` when the payload is not JSON |
| `msg_kind` | string | no | `full` or `diff` |
| `rate_limited` | integer | no | As for sends |
| `payload` | object | when parsed | Message after redaction |
| `raw` | string | when `unparsed` | First 4096 bytes of the payload |
| `truncated` | boolean | when `unparsed` | `true` when the payload was longer than 4096 bytes |

```json
{"bytes":88,"cmd":"print.push_status","consumed":false,"dev":"#a3e19b42","dir":"recv","kind":"mqtt","msg_kind":"diff","payload":{"print":{"command":"push_status","msg":1,"sequence_id":"22865","wifi_signal":"-43dBm"}},"rate_limited":9,"seq":202,"t_ms":260079,"transport":"lan-mqtt","ts":"2026-11-13T03:13:56.572+0800"}
```

```json
{"bytes":21,"cmd":"unparsed","consumed":true,"dev":"#a3e19b42","dir":"recv","kind":"mqtt","raw":"device_cert_installed","seq":105,"t_ms":136597,"transport":"cloud-mqtt","truncated":false,"ts":"2026-11-13T03:11:53.091+0800"}
```

### `event` records

| Field | Type | Required | Description |
|---|---|---|---|
| `cat` | string | yes | Category, below |
| `name` | string | yes | Event name |
| `fields` | object | no | Event data after redaction |

| `cat` | `name` | `fields` |
|---|---|---|
| `discovery` | `ssdp` | The discovery record as the agent reported it, after redaction |
| `lifecycle` | `server_connected` | `provider` (`orca` for the Orca agent; other agents report their own id), `return_code`, `reason_code` |
| `lifecycle` | `printer_connected`, `subscribe_failure` | `topic`: device id, optionally prefixed `tunnel/` |
| `lifecycle` | `local_connect` | `dev_id`, `state` (0 ok, 1 failed, 2 lost), `state_name`, `msg` (the Orca agent reports `"0"` on success, the CONNACK return code or `"initial_connect_failed"` on failure, and `"connection_lost"`; other agents report their own texts) |
| `agent` | `connect_printer` | `dev_id`, `host`, `port`, `username`, `password`, `use_ssl`, `rc` |
| `agent` | `disconnect_printer`, `start_discovery`, `start_subscribe`, `stop_subscribe`, `add_subscribe`, `del_subscribe`, `ping_bind`, `bind_detect`, `bind.result`, `unbind` | call arguments and `rc` |
| `agent` | `command_*` (`command_set_bed`, `command_axis_control`, …) | arguments of the typed command and `rc`. Another agent's payload can appear as a separate `mqtt` record; the Orca agent's rewritten payload does not |
| `bind` | `bind` | `dev_ip`, `dev_id`, `dev_model`, `sec_link`, `timezone`, `improved` |
| `printjob` | `start_print`, `start_local_print`, `start_local_print_with_record`, `start_send_gcode_to_sdcard`, `start_sdcard_print` | the print parameters |
| `printjob` | `stage`, `wait` | progress callbacks: `entry`, `dev_id`, `stage`, `code`, `info` / `status`, `job_info`; `stage` is also recorded for binding, with `entry` `bind` |
| `agent` | `{entry}.result` | `dev_id`, `rc` of the print call |
| `mqtt` | `send_unparsed` | a send whose payload was not JSON: `transport`, `dev_id`, `qos`, `rc`, `raw` |
| `video` | `play`, `url_lan`, `url_remote`, `stop`, `camera_url_request`, `camera_url`, `agora_refresh` | camera selection inputs and stream URLs |
| `tunnel`, `filetransfer` | any | events of another agent's file, camera and file-transfer modules; none is written for an Orca-agent printer |
| `http` | `GET`, `POST`, … | `url`, `headers[]`, `post_bytes`, `post` (first 2 KiB), `curl_code`, `http_status`, `resp_bytes`, `resp` (first 8 KiB) |
| `cloud` | `get_user_print_info`, `get_subtask_info`, `get_my_profile`, `get_my_token`, `get_my_message`, `get_user_tasks`, `get_printer_firmware`, `query_bind_status` | another agent's cloud REST calls: arguments, `rc`, `http_code`, `http_body` (parsed when JSON) |
| `cloud` | `http_error` | `provider`, `status`, `body` (as a string) |

```json
{"cat":"lifecycle","fields":{"dev_id":"#a3e19b42","msg":"0","state":0,"state_name":"ok"},"kind":"event","name":"local_connect","seq":102,"t_ms":136512,"ts":"2026-11-13T03:11:53.006+0800"}
```

```json
{"cat":"agent","fields":{"dev_id":"#a3e19b42","host":"192.0.2.10","password":"<redacted:0c41e8d2>","port":"","rc":0,"use_ssl":false,"username":""},"kind":"event","name":"connect_printer","seq":100,"t_ms":133558,"ts":"2026-11-13T03:11:50.051+0800"}
```

### Throttling

`mqtt` records are throttled per device, transport, `cmd` and `msg_kind`: the first 20 of each kind are written, then at most one every 30 s, and that record's `rate_limited` says how many were skipped. Sends whose payload carries a `sequence_id` from 20000 to 29999 are never throttled; replies are throttled like any other received message, and `unparsed` messages are never throttled. `event` records are never throttled, so discovery events dominate long captures.

## Redaction

Redaction is by key name, applied to `payload` and `fields` before writing:

| Key (case-insensitive) | Replacement |
|---|---|
| `access_code`, `user_access_code`, `dev_access_code`, `passwd`, `password`, `pwd`, `ticket`, `token`, `access_token`, `refresh_token`, `auth_token`, `authkey`, `auth_key`, `secret`, `sec_link`, `license` | `<redacted:{8 hex}>` |
| `dev_id`, `sn`, `uid`, `user_id`, `userid`, `machine_id` (string values) | `#{8 hex}` |
| `url`, `rtsp_url` (string values) | the password of `user:password@` and the values after `passwd=`, `password=`, `authkey=`, `token=`, `license=`, `uid=`, `device=`, `cli_id=` (matched anywhere in the URL) replaced with `<redacted:{8 hex}>` |
| `topic`, `request` | leading device id replaced with `#{8 hex}`; a `tunnel/` prefix and anything after the first pipe character kept |
| `headers[]` entries | values of headers named exactly `Authorization`, `apikey`, `api-key`, `Cookie`, `Set-Cookie`, `X-Auth-Token` (any case) replaced |

The 8 hex digits are the low 32 bits of the 64-bit FNV-1a hash of the value (of its JSON text for a non-string value): equal values get equal fingerprints across records and files, so a reader can correlate a device or a credential without seeing it. URLs in `video`, `tunnel`, `filetransfer` and `http` events are redacted twice, so a value inside them carries the fingerprint of its first `<redacted:…>` text; it matches the same value in other such URLs but not under a key such as `password` or in the `dev` column.

**Review a capture before sharing it.** The fingerprint is unsalted and short, so a low-entropy value such as an access code can be recovered by brute force. Keys spelled differently (for example `accessToken`, `refreshToken`) and numeric `uid`/`user_id` values are not matched, nor is the `X-Api-Key` header, which carries print-host API keys and the OPCP upload key (the access code). String bodies are not parsed, so HTTP `post`/`resp` text (token requests and responses included), `raw` messages and free-text log messages pass through. IP addresses, printer names, account details, file and model names, and hardware identifiers other than `sn` (for example an AMS unit's serial under `ams_id`) are not redacted.

## Implementation checklist

- [ ] Reproduce with capture enabled (default) and keep the matching Slicer log for context.
- [ ] Confirm the connect sequence: `local_connect` ok, `get_version` reply, first full snapshot.
- [ ] Confirm every request has a reply with the same `namespace.command` and `sequence_id`, except `pushing.pushall`.
- [ ] Check `unparsed` and `rc` values for malformed messages and agent-side refusals.
- [ ] Remove IP addresses, names, account data and file names before sharing a capture.
