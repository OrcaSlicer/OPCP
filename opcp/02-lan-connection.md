# LAN connection and handshake

Part of the [Orca Printing Communication Protocol](README.md) specification.

The LAN transport carries every OPCP message between the Slicer and a Printer on the same network: commands from the Slicer, and status reports, command replies and events from the Printer. A Printer needs this part to accept a connection from a Slicer, authenticate it, complete the handshake that ends with the first full status snapshot, and keep the session healthy. How the Slicer learns the printer's address and device id is covered in [Discovery](01-discovery.md); the [message envelope](03-message-envelope.md), [status fields](04-status-reporting.md) and [individual commands](05-commands.md) have their own chapters.

## What a Printer must do

1. MUST accept plain `ws://` WebSocket upgrades at `/mqtt` on TCP port 8280, answering `101` with `Sec-WebSocket-Protocol: mqtt` exactly ([Addressing](#addressing), [WebSocket upgrade](#websocket-upgrade)).
2. MUST send the CONNACK as the first four bytes of the first WebSocket message, within 10 s of the client opening the TCP connection ([WebSocket upgrade](#websocket-upgrade), [CONNACK](#connack)).
3. MUST accept an MQTT 3.1.1 CONNECT with a clean session, a keep-alive of 60 s, no Will and a client id of up to 106 characters, and let a new CONNECT take over a session with the same client id ([MQTT CONNECT](#mqtt-connect)).
4. MUST authenticate the user name `orcasonar` with an access code of 8 to 12 ASCII letters and digits as the password, and refuse a wrong code at CONNECT ([LAN authentication and the access code](#lan-authentication-and-the-access-code)).
5. SHOULD refuse every authentication failure with return code `5` ([CONNACK](#connack)).
6. MUST grant the subscription to `device/{device_id}/report` ([Topics and QoS](#topics-and-qos)).
7. SHOULD deliver to the Slicer at QoS 0, and MUST, when delivering at QoS 1, keep delivering without PUBACKs ([Topics and QoS](#topics-and-qos)).
8. MUST accept QoS 0 commands on `device/{device_id}/request`, including a burst of requests, some of them repeats, right after the SUBACK ([Handshake](#handshake)).
9. MUST answer `pushing.pushall` with a full `push_status`, and answer `info.get_version` and `info.get_capabilities` ([Handshake](#handshake)).
10. SHOULD send that full `push_status` within a few seconds ([Handshake](#handshake)).
11. SHOULD publish on the report topic at least every 10 s whether or not anything changed, an empty diff with no `sequence_id` when nothing else went out, and SHOULD report `support_mqtt_alive: true` when it keeps that cadence on the Cloud leg too while awake ([Keep-alive and liveness](#keep-alive-and-liveness)).
12. MUST answer PINGREQ, and SHOULD close a session that has sent nothing for 90 s ([Keep-alive and liveness](#keep-alive-and-liveness)).
13. SHOULD publish `client.disconnected` before an orderly shutdown ([Keep-alive and liveness](#keep-alive-and-liveness)).
14. MUST treat an abrupt close as a normal end of session, and MUST NOT assume that anything survives into the next session ([Disconnect](#disconnect), [Reconnection and backoff](#reconnection-and-backoff)).
15. MUST execute every request, and expect every reply to reach every subscriber ([Multiple clients and flow control](#multiple-clients-and-flow-control)).
16. MUST, for level 4, serve the file API on the LAN session port, every route behind the access code: free space, list, metadata, download, uploads with their commit, and delete ([LAN HTTP surface](#lan-http-surface)).

## Transport stack

| Layer | Value |
|---|---|
| Network | TCP, port **8280** on the Printer |
| Security | none (`ws://`); version 1.1 defines no LAN TLS ([TLS](#tls)) |
| Session | HTTP/1.1 Upgrade to WebSocket (RFC 6455) at path **`/mqtt`**, subprotocol **`mqtt`** |
| Framing | binary WebSocket messages carrying a raw MQTT byte stream |
| Messaging | MQTT **3.1.1** (protocol level 4), clean session, no Will |
| Payload | UTF-8 JSON, one OPCP message per MQTT PUBLISH |

A Slicer connects only with MQTT over WebSocket at `/mqtt`; plain TCP MQTT and MQTT over TLS are not part of the LAN transport.

## Addressing

A Printer MUST serve `/mqtt` on TCP port 8280, so the session URL is:

```text
ws://{host}:8280/mqtt
```

`{host}` is the address the printer answered discovery from, or the address the user typed when adding the printer by IP. A Slicer may also use the port of the discovery `LOCATION` URL or of a typed `host:port` for the session, which is why a Printer serves its identity on 8280 too ([Ports and the LAN connection](01-discovery.md#ports-and-the-lan-connection)).

## WebSocket upgrade

- The Printer MUST answer `101` and MUST return `Sec-WebSocket-Protocol: mqtt` exactly. The Slicer abandons the attempt when the header is missing or carries any other value, such as `mqttv3.1.1`.
- The Printer MAY split one MQTT packet across several WebSocket messages and MAY pack several packets into one message. The Slicer reassembles the byte stream. It accepts WebSocket messages up to 16 MiB and MQTT packets with a declared size up to 16 MiB. A larger declared size, or a Remaining Length field longer than four bytes, makes the Slicer drop the connection.
- The CONNACK is the exception: it MUST be the first four bytes of the first WebSocket message the Printer sends. The Slicer reads the CONNACK from that message alone: it requires at least four bytes and a first byte of `0x20`, takes the return code from the fourth byte, and treats any bytes after it as the start of the MQTT stream.

```http
GET /mqtt HTTP/1.1
Host: 192.0.2.10
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==
Sec-WebSocket-Version: 13
User-Agent: <client>/<version>
Sec-WebSocket-Protocol: mqtt
```

```http
HTTP/1.1 101 Switching Protocols
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=
Sec-WebSocket-Protocol: mqtt
```

The Slicer sends `Host` without a port. It sends no `Origin` and, on LAN, no `Authorization`, and it offers no extensions (no permessage-deflate). Every MQTT packet the Slicer sends fills exactly one binary WebSocket message. Slicer frames are masked, as RFC 6455 requires of clients.

## MQTT CONNECT

A Printer MUST accept protocol level 4, clean sessions, a keep-alive of 60 s and a CONNECT without a Will. It MUST accept client identifiers longer than the 23 characters MQTT 3.1.1 guarantees, up to 106 characters; a broker that refuses them with return code `2` never gets past the CONNECT. It MUST accept the user name `orcasonar` and authenticate by comparing the password with its access code. When a CONNECT arrives with a client id that already has a session, the Printer MUST close the old session and keep the new one (MQTT 3.1.1 §3.1.4). The Slicer relies on this to recover from half-open connections.

| Field | Type | Required | Description |
|---|---|---|---|
| Protocol name | string | yes | `MQTT` |
| Protocol level | integer (1 byte) | yes | `4` (MQTT 3.1.1). The Slicer never uses MQTT 5. |
| Clean session | boolean (flag bit 1) | yes | always `1` |
| Will flag, Will QoS, Will retain | boolean | no | always `0`; the Slicer sends no Will |
| Keep alive | integer (uint16, seconds) | yes | `60` |
| Client identifier | string | yes | A client id of at most 106 characters that the Slicer keeps for all its connections to the Printer, so a reconnect takes over its own earlier session and two Slicers do not share one. |
| User name | string | yes | the literal `orcasonar` |
| Password | string | when an access code is stored | the printer's access code; when the Slicer has none, the password flag is `0` and the field is absent |

The connect-flags byte is `0xC2` with a password and `0x82` without one.

## CONNACK

The Printer answers `20 02 00 {rc}`. It MUST send the CONNACK within 10 s of the client opening the TCP connection: a Slicer abandons an attempt that has not reached the CONNACK by then.

A Printer SHOULD refuse a wrong access code, a wrong user name and a missing password alike with return code `5`, which a Slicer takes to mean that its access code is wrong. It SHOULD NOT send `4`: a Slicer stops retrying on `4` as on `5`, but does not take it as a wrong access code.

| `rc` | What a Slicer does |
|---|---|
| `0` | session accepted; the Slicer subscribes and starts the handshake |
| `1`, `2`, `3`, or a first message that is not a CONNACK | failed attempt, retried |
| `4`, `5` | terminal: retries stop |
| no CONNACK within 10 s of the start of the TCP connect | failed attempt: the Slicer closes the socket and retries |

## LAN authentication and the access code

Each printer has one shared secret, the **access code**. It is the MQTT password; the MQTT user name is always `orcasonar`.

- A Printer MUST use an access code of 8 to 12 ASCII letters and digits, the codes a Slicer accepts from its user, and SHOULD show it to its owner. A Slicer sends the code as the user typed it, letter case included.
- A wrong code MUST be refused at CONNECT, with the return code given in [CONNACK](#connack). A Printer SHOULD compare the code exactly, letter case included, because the Slicer sends it as the user typed it, and SHOULD show the code in the case it compares.
- Topic permissions: the Slicer only publishes on the request topic and only subscribes to the report topic, so a Printer can make the request topic write-only and the report topic read-only for clients without affecting it.
- `system.get_access_code` returns the code to any authenticated client. A Slicer on the LAN already holds the code and does not request it; the Cloud sends it to answer an owner's or operator's printer-information request ([One printer](10-cloud-client.md#one-printer)).

  ```json
  {"system":{"command":"get_access_code","sequence_id":"2000004710"}}
  ```

  ```json
  {"system":{"access_code":"<access-code>","command":"get_access_code","errno":0,"result":"success","sequence_id":"2000004710"}}
  ```

## Topics and QoS

| Topic | Direction | QoS | Retain | Content |
|---|---|---|---|---|
| `device/{device_id}/request` | Slicer → Printer | Slicer publishes at QoS 0 | no | commands |
| `device/{device_id}/report` | Printer → Slicer | Slicer subscribes requesting QoS 1 | no | status reports, command replies, events |

Neither the Slicer nor the Cloud subscribes to any other topic under `device/{device_id}/`.

- `{device_id}` is the id the printer advertises in discovery, byte for byte. It MUST NOT contain `/`, `+` or `#`. A Slicer does not subscribe to a report topic longer than 96 bytes.
- A Slicer subscribes to the report topic right after the CONNACK, one topic per SUBSCRIBE, and sends no request before its SUBACK, so no reply goes out before the Slicer can receive it.
- A Slicer cannot use a session whose report subscription is refused, so the Printer MUST grant it with `0x00` or `0x01`. A Printer MAY refuse a SUBSCRIBE to another device's report topic.
- A Slicer accepts QoS 0 and QoS 1 deliveries and may leave QoS 1 ones unacknowledged, so a Printer SHOULD deliver to the Slicer at QoS 0, either by granting QoS 0 in the SUBACK or by publishing at QoS 0. A Printer that delivers at QoS 1 MUST keep delivering to the session although no PUBACK ever arrives: it MUST NOT retransmit without end, disconnect the Slicer, or stop delivery once some number of messages is unacknowledged.

## Handshake

After the SUBACK a Slicer sends these three requests, in this order:

```json
{"pushing":{"command":"pushall","sequence_id":"20002","version":1,"push_target":1}}
```

```json
{"info":{"command":"get_version","sequence_id":"20003"}}
```

```json
{"info":{"command":"get_capabilities","sequence_id":"20004"}}
```

A Slicer may repeat `pushing.pushall` and `info.get_version` right after these, so a Printer receives a burst of requests within milliseconds of the SUBACK and MUST answer each one on its own merits.

The Printer answers on the report topic:

| Request | Printer reply | What the Slicer requires |
|---|---|---|
| `pushing.pushall` | a full `print.push_status` with `msg: 0` | REQUIRED. A Slicer shows no state for the Printer until the first `push_status` arrives. The reply's `sequence_id` is the Printer's own status counter, not the request's. |
| `info.get_version` | `module` list, echoing `sequence_id` | REQUIRED for version-dependent features. A reply with an incomplete module makes a Slicer request it again ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)). |
| `info.get_capabilities` | the capability manifest, echoing `sequence_id` | gates optional commands, such as feeder-unit commands and filament mapping, until it arrives. |

Example replies:

```json
{"print":{"command":"push_status","msg":0,"sequence_id":"30001","gcode_state":"IDLE","mc_percent":0,"print_error":0,"nozzle_temper":24.8,"bed_temper":23.9,"sdcard":true}}
```

```json
{"info":{"command":"get_version","sequence_id":"20003","module":[{"name":"ota","sw_ver":"1.4.2","product_name":"printer-host","visible":true},{"name":"mcu","sw_ver":"1.4.2","sn":"MCU0001","product_name":"stm32f446xx","visible":true}],"result":"success","errno":0}}
```

```json
{"info":{"command":"get_capabilities","sequence_id":"20004","result":"success","errno":0,"protocol_version":"1.1.0","schema_version":"1.1.0","profile":"vendor_backend","conformance_level":"Core","supported_commands":["info.get_capabilities","info.get_version","print.gcode_file","print.gcode_line","print.pause","print.push_status","print.resume","print.set_bed_temp","print.set_nozzle_temp","print.stop","pushing.pushall","system.get_access_code"],"required_status_fields":["command","msg","gcode_state","mc_percent","print_error","nozzle_temper","bed_temper"],"supported_features":{"lan":true,"cloud":false,"diff_updates":true,"fms":false,"filament_slots":false,"filament_mapping":false}}}
```

The status snapshot fields and the capability manifest are defined in [Status reporting](04-status-reporting.md); the examples show only the shape. [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) gives the three answers complete.

Timing:

- No individual handshake reply has a timeout, but a Slicer treats a Printer that has published nothing for 30 s as disconnected ([Keep-alive and liveness](#keep-alive-and-liveness)). The Printer SHOULD send the full `push_status` within a few seconds.
- On the LAN nothing gates the report stream: the Printer publishes reports for every subscriber.
- A Slicer may send `pushing.pushall` again at any time, for example when it cannot apply a diff ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)).

A Slicer may probe a silent Printer with `pushing.start`, a command this protocol does not define. A Printer answers it `errno -19` `"unsupported command"`, like any command it does not implement, and the reply counts as a sign of life. A Printer that reports `support_mqtt_alive: true` is not probed.

```json
{"pushing":{"command":"start","sequence_id":"20031"}}
```

```json
{"pushing":{"command":"start","sequence_id":"20031","result":"fail","errno":-19,"reason":"unsupported command"}}
```

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: TCP connect to port 8280
    Slicer->>Printer: GET /mqtt (Upgrade: websocket, Sec-WebSocket-Protocol: mqtt)
    Printer-->>Slicer: 101 Switching Protocols (Sec-WebSocket-Protocol: mqtt)
    Slicer->>Printer: CONNECT (orcasonar / access code, keep-alive 60)
    Printer-->>Slicer: CONNACK rc=0
    Slicer->>Printer: SUBSCRIBE device/{id}/report QoS 1
    Printer-->>Slicer: SUBACK
    Slicer->>Printer: request: pushing.pushall (20002)
    Slicer->>Printer: request: info.get_version (20003)
    Slicer->>Printer: request: info.get_capabilities (20004)
    Printer-->>Slicer: report: push_status msg=0 (first full status)
    Printer-->>Slicer: report: get_version reply
    Printer-->>Slicer: report: get_capabilities reply
    Slicer->>Printer: request: pushing.pushall
    Slicer->>Printer: request: info.get_version
    Printer-->>Slicer: report: push_status msg=0, get_version reply
    loop keep-alive: PINGREQ / PINGRESP
        Slicer->>Printer: PINGREQ
        Printer-->>Slicer: PINGRESP
    end
```

<details>
<summary>The first nine packets, byte by byte</summary>

This walkthrough uses the example device id `printer-0a1b2c3d4e` (18 bytes), the client id `orcaslicer-lan-printer-0a1b2c3d4e-1a2b3c4d` (42 bytes) and a 12-character access code. Bytes are the WebSocket message payloads in hex, with quoted strings standing in for their ASCII bytes.

| # | Dir | Bytes | Meaning |
|---|---|---|---|
| 1 | S→P | `GET /mqtt HTTP/1.1 …` | WebSocket upgrade request (shown above) |
| 2 | P→S | `HTTP/1.1 101 Switching Protocols …` | upgrade accepted, subprotocol `mqtt` |
| 3 | S→P | `10 4F` `00 04 "MQTT"` `04` `C2` `00 3C` `00 2A "orcaslicer-lan-printer-0a1b2c3d4e-1a2b3c4d"` `00 09 "orcasonar"` `00 0C <access-code>` | CONNECT, 81 bytes: level 4, clean session + user name + password, keep-alive 60 |
| 4 | P→S | `20 02 00 00` | CONNACK, accepted |
| 5 | S→P | `82 25` `00 01` `00 20 "device/printer-0a1b2c3d4e/report"` `01` | SUBSCRIBE, packet id 1, requested QoS 1, 39 bytes |
| 6 | P→S | `90 03 00 01 00` | SUBACK, granted QoS 0 (`01` is also accepted) |
| 7 | S→P | `30 76` `00 21 "device/printer-0a1b2c3d4e/request"` `{"pushing":{"command":"pushall","sequence_id":"20002","version":1,"push_target":1}}` | PUBLISH QoS 0, 120 bytes |
| 8 | S→P | `30 5B` `00 21 "device/…/request"` `{"info":{"command":"get_version","sequence_id":"20003"}}` | PUBLISH QoS 0, 93 bytes |
| 9 | S→P | `30 60` `00 21 "device/…/request"` `{"info":{"command":"get_capabilities","sequence_id":"20004"}}` | PUBLISH QoS 0, 98 bytes |

The Printer's first reply then follows: the full `push_status` that answers `pushing.pushall`. With the 170-byte example snapshot above and delivered at QoS 0 it is `30 CC 01 00 20 "device/printer-0a1b2c3d4e/report" {"print":{"command":"push_status","msg":0,…}}` (207 bytes); the remaining length takes two bytes, as it does for every payload that brings it past 127. Delivered at QoS 1, it carries packet identifier 1 after the topic: `32 CE 01 00 20 "device/…/report" 00 01 {…}` (209 bytes).

</details>

## Keep-alive and liveness

On the LAN session a Printer SHOULD publish on the report topic at least every 10 s, whether or not anything changed. Every message the Slicer counts as a sign of life (below) restarts those 10 s, so a Printer that is sending status reports, replies or events sends nothing extra. One that has had nothing else to send publishes a diff that carries only `command`, `msg` and, optionally, `t_utc`, which changes no state the Printer reports. It carries no `sequence_id`: the idle report says that nothing has changed since the last report, so it is not a report of state and takes no value from the Printer's counter. When processing an otherwise valid keep-alive as telemetry, a receiver MUST accept one that carries a decimal-string `sequence_id`, as Printers built to earlier versions of this specification send ([`sequence_id`](03-message-envelope.md#sequence_id)). The same rule holds on the Cloud leg while the Printer is awake ([Hibernation](09-cloud-printer.md#hibernation)):

```json
{"print":{"command":"push_status","msg":1}}
```

A Printer that publishes at least every 10 s, on the LAN and on the Cloud leg while awake, SHOULD report `support_mqtt_alive: true` in its manifest ([Capability flags](04-status-reporting.md#capability-flags)). A client that reads the flag relies on that cadence for liveness and sends no silence probe of its own; through the Cloud such a probe is a command the Cloud drops and counts against the client's session ([Publishing commands](10-cloud-client.md#publishing-commands)).

Application liveness is separate from the MQTT link. A Slicer treats a Printer that has published nothing on the report topic for 30 s as disconnected until its next message, even while the session stays open; it keeps the session and re-sends nothing. Every message on the report topic counts, command replies and events included.

On the MQTT link:

- A Slicer sends PINGREQ (`C0 00`) every 30 s, half its keep-alive, whatever other traffic flows, and drops the session when 30 s pass without a PINGRESP ([Reconnection and backoff](#reconnection-and-backoff)); status reports and replies do not stand in for it. The Printer answers with PINGRESP (`D0 00`), as MQTT requires.
- The Printer SHOULD close a session that has sent nothing for 1.5 × 60 = 90 s, as the MQTT keep-alive rule requires of servers.

A Printer SHOULD publish `client.disconnected` before an orderly shutdown. On this event the Slicer treats the printer as offline at once, and as online again at its next report.

```json
{"event":{"event":"client.disconnected"}}
```

## Disconnect

A Printer MUST treat an abrupt close as a normal end of session and MUST NOT depend on receiving UNSUBSCRIBE.

A Slicer may end a session by closing the TCP connection without an MQTT DISCONNECT or a WebSocket close frame, sometimes after an UNSUBSCRIBE that does not arrive.

## Reconnection and backoff

- Every new session repeats the whole handshake: CONNECT with a clean session, SUBSCRIBE and the handshake requests, often with the same client id and sequence ids as before. The Printer MUST NOT assume any subscription or state survives from an earlier session.
- A Printer that limits connection attempts SHOULD allow at least one per second per client, the Slicer's fastest retry rate.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Note over Slicer,Printer: session established, reports flowing
    Printer--xSlicer: TCP reset or WebSocket close
    Note over Slicer: connection lost
    Slicer->>Printer: (Slicer connects again) TCP + GET /mqtt
    Printer-->>Slicer: 101 Switching Protocols
    Slicer->>Printer: CONNECT (same client id, clean session)
    Printer-->>Slicer: CONNACK rc=0
    Slicer->>Printer: SUBSCRIBE device/{id}/report
    Printer-->>Slicer: SUBACK
    Slicer->>Printer: pushing.pushall, info.get_version, info.get_capabilities
    Printer-->>Slicer: replies, push_status msg=0
```

## Multiple clients and flow control

- Several Slicers and other MQTT clients MAY be connected at once. Each Slicer uses a client id of its own.
- Replies are not addressed to the requester: every client subscribed to the report topic receives every reply and every status report. Slicers match replies by namespace, command and `sequence_id`.
- Sequence ids are not unique across clients or sessions. A Slicer's ids recur: it numbers its requests within `20000`–`29999`, may begin anywhere in that band at each launch and wraps within it, and may reuse the same handshake ids on every connection ([`sequence_id`](03-message-envelope.md#sequence_id)). A Printer executes every request; the only suppression of repeats it may apply is the one in [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency).

The Slicer's limits:

| Limit | Slicer |
|---|---|
| MQTT packet size | declared size ≤ 16 MiB; larger closes the connection |
| WebSocket message size | ≤ 16 MiB |
| Device id | ≤ 82 bytes, so that the report topic stays within the 96 bytes the Slicer subscribes to ([Topics and QoS](#topics-and-qos)) |
| Command rate | no limit |

## LAN HTTP surface

Besides `/mqtt`, the Slicer uses HTTP endpoints on the Printer. The file API uses the session's host and port, and every file route requires the access code as `X-Api-Key` ([One file API at two addresses](07-files-and-print-jobs.md#one-file-api-at-two-addresses)).

| Method and path | Port | Used by a Slicer | Purpose |
|---|---|---|---|
| `GET /mqtt` | 8280 | yes | MQTT over WebSocket (this chapter) |
| `GET /upnp/device.xml` | port of the SSDP `LOCATION` (8280 recommended) | yes, discovery | UPnP device description: identity ([Device description](01-discovery.md#device-description-slicer--printer-http)) |
| `GET /` | port typed by the user (default 8280) | yes, add by IP | `text/plain` identity page with `device_id=`, `device_name=`, `model_id=` lines, or a web page for a request whose `Accept` names `text/html` ([Manual add by IP address](01-discovery.md#manual-add-by-ip-address)) |
| `GET /files/space` | session port | yes, before an upload | available bytes ([Free space](07-files-and-print-jobs.md#free-space)) |
| `GET /files/list`, `GET /files/metadata` | session port | yes, file listing | one directory level, and a file's print time, filament and temperatures ([Listing a directory](07-files-and-print-jobs.md#listing-a-directory), [File metadata](07-files-and-print-jobs.md#file-metadata)) |
| `GET /files/download` | session port | yes, file listing | a file's bytes, with ranges, or with `part=thumbnail` its picture: `200` with `image/png` or `image/jpeg`, `204` when the file has none ([Downloading a file](07-files-and-print-jobs.md#downloading-a-file)) |
| `POST /files/uploads`, `PUT /files/uploads/{upload_id}`, `POST /files/uploads/{upload_id}/commit` | session port | yes, G-code upload | create an upload, send its bytes, commit it ([Uploading a file](07-files-and-print-jobs.md#uploading-a-file)) |
| `POST /files/delete`; optionally `POST /files/move`, `/files/mkdir`, `/files/rmdir` | session port | yes, file listing | delete, rename and move files, manage directories ([Deleting and moving files](07-files-and-print-jobs.md#deleting-and-moving-files)) |

A thumbnail request and its answer:

```http
GET /files/download?root=gcodes&path=benchy.gcode&part=thumbnail HTTP/1.1
Host: 192.0.2.10:8280
User-Agent: <client>/<version>
X-Api-Key: <access-code>
Accept: */*
```

```http
HTTP/1.1 200 OK
Content-Type: image/png
Content-Length: 5123
ETag: "<etag>"

<PNG bytes>
```

## TLS

Version 1.1 defines no LAN TLS: a Printer MUST serve plain `ws://` on `/mqtt` at TCP 8280. A Printer MAY offer TLS in addition; nothing in 1.1 requires it or tells a Slicer to use it.

## Implementation checklist

- [ ] Listen on TCP port 8280 and accept WebSocket upgrades at `/mqtt`, answering `101` with `Sec-WebSocket-Protocol: mqtt`.
- [ ] Speak MQTT 3.1.1 (level 4) over binary WebSocket messages. Accept one packet per client message, and put the CONNACK at the start of the first message you send, within 10 s of the TCP connect.
- [ ] Accept clean sessions, a keep-alive of 60 s, no Will and client ids of up to 106 characters, and let a new CONNECT replace an existing session with the same client id.
- [ ] Authenticate CONNECT with user name `orcasonar` and password equal to the access code. Refuse a wrong code with return code 5.
- [ ] Use an access code of 8 to 12 ASCII letters and digits.
- [ ] Grant SUBSCRIBE `device/{device_id}/report` with return code `0x00` or `0x01`. Deliver reports to the Slicer never retained and preferably at QoS 0; at QoS 1, keep delivering when PUBACKs do not arrive.
- [ ] Use a device id without `/`, `+` or `#`, at most 82 bytes, identical to the id advertised in discovery.
- [ ] Accept QoS 0 PUBLISH on `device/{device_id}/request`, including a burst of requests, some of them repeats, right after SUBACK.
- [ ] Answer `pushing.pushall` with a full `push_status` (`msg: 0`) within a few seconds. Answer `info.get_version` and `info.get_capabilities` echoing `sequence_id`. Answer a command you do not implement, the Slicer's `pushing.start` probe included, with `-19`.
- [ ] On the LAN, publish on the report topic at least every 10 s (an empty diff will do); after 30 s of silence a Slicer treats the printer as disconnected. When you keep that cadence on the Cloud leg too while awake, report `support_mqtt_alive: true` in the manifest.
- [ ] Answer PINGREQ, and close sessions that stay silent for 90 s.
- [ ] Publish `{"event":{"event":"client.disconnected"}}` before an orderly shutdown.
- [ ] Treat an abrupt TCP close as a normal disconnect. Do not depend on UNSUBSCRIBE.
- [ ] Expect every reply to reach every subscriber. Execute every request; suppress repeats only as [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency) allows.
- [ ] For level 4, serve the file API on the session port, every route behind the access code: free space, list, metadata, download (with ranges and `part=thumbnail`), uploads with their commit, and delete.
- [ ] Serve plain `ws://` on 8280; LAN TLS is not defined in 1.1.
