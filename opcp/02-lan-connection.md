# LAN connection and handshake

Part of the [Orca Printing Communication Protocol](README.md) specification.

The LAN transport carries every OPCP message between the Slicer and a Printer on the same network: commands from the Slicer, and status reports, command replies and events from the Printer. A Printer needs this part to accept a connection from OrcaSlicer's Orca printer agent, authenticate it, complete the handshake that ends with the first full status snapshot, and keep the session healthy. How the Slicer learns the printer's address and device id is covered in [Discovery](01-discovery.md); the [message envelope](03-message-envelope.md), [status fields](04-status-reporting.md) and [individual commands](05-commands.md) have their own chapters.

## What a Printer must do

1. MUST accept plain `ws://` WebSocket upgrades at `/mqtt` on TCP port 8280, answering `101` with `Sec-WebSocket-Protocol: mqtt` exactly ([Addressing](#addressing), [WebSocket upgrade](#websocket-upgrade)).
2. MUST send the CONNACK as the first four bytes of the first WebSocket message ([WebSocket upgrade](#websocket-upgrade)).
3. MUST accept an MQTT 3.1.1 CONNECT with a clean session, a keep-alive of 60 s, no Will and a client id of up to 106 characters, and let a new CONNECT take over a session with the same client id ([MQTT CONNECT](#mqtt-connect)).
4. MUST authenticate the user name `orcasonar` with an access code of 8 to 12 ASCII letters and digits as the password, and refuse a wrong code at CONNECT ([LAN authentication and the access code](#lan-authentication-and-the-access-code)).
5. SHOULD refuse every authentication failure with return code `5` ([CONNACK](#connack)).
6. MUST grant the subscription to `device/{device_id}/report` ([Topics and QoS](#topics-and-qos)).
7. SHOULD deliver to the Slicer at QoS 0, and MUST, when delivering at QoS 1, keep delivering without PUBACKs ([Topics and QoS](#topics-and-qos)).
8. MUST accept QoS 0 commands on `device/{device_id}/request`, including the five that arrive together right after the SUBACK ([Handshake](#handshake)).
9. MUST answer `pushing.pushall` with a full `push_status`, answer `info.get_version` and `info.get_capabilities`, and ack `pushing.start` whenever it arrives ([Handshake](#handshake)).
10. SHOULD send that full `push_status` within a few seconds ([Handshake](#handshake)).
11. SHOULD publish on the report topic at least every 10 s whether or not anything changed, an empty diff with no `sequence_id` when nothing else went out ([Keep-alive and liveness](#keep-alive-and-liveness)).
12. MUST answer PINGREQ, and SHOULD close a session that has sent nothing for 90 s ([Keep-alive and liveness](#keep-alive-and-liveness)).
13. SHOULD publish `client.disconnected` before an orderly shutdown ([Keep-alive and liveness](#keep-alive-and-liveness)).
14. MUST treat an abrupt close as a normal end of session, and MUST NOT assume that anything survives into the next session ([Disconnect](#disconnect), [Reconnection and backoff](#reconnection-and-backoff)).
15. MUST execute every request, and expect every reply to reach every subscriber ([Multiple clients and flow control](#multiple-clients-and-flow-control)).
16. MUST, to accept uploads from the Slicer, serve `/files/space` and `/files/upload` on the LAN session port, and retain the legacy upload endpoints on port 80 for older clients. It SHOULD serve `/files/thumbnail` on the session port ([LAN HTTP surface](#lan-http-surface)).

## Transport stack

| Layer | Value |
|---|---|
| Network | TCP, port **8280** on the Printer |
| Security | none (`ws://`). The Slicer's TLS path is not interoperable in 1.1 (see [TLS](#tls)) |
| Session | HTTP/1.1 Upgrade to WebSocket (RFC 6455) at path **`/mqtt`**, subprotocol **`mqtt`** |
| Framing | binary WebSocket messages carrying a raw MQTT byte stream |
| Messaging | MQTT **3.1.1** (protocol level 4), clean session, no Will |
| Payload | UTF-8 JSON, one OPCP message per MQTT PUBLISH |

The Orca agent connects only with MQTT over WebSocket. It never opens plain TCP MQTT, and never uses MQTT over TLS on port 8883.

> **Reference implementation.** OrcaSonar also accepts plain TCP MQTT (default port 2026) with the same credentials and topic ACL as `/mqtt`. Tooling and generic MQTT clients use it; the Slicer never does. OrcaSonar does not implement TLS.

## Addressing

A Printer MUST serve `/mqtt` on TCP port 8280 ([L-SLICER-01](appendix-c-known-limitations.md#l-slicer-01)). The Slicer builds the session URL from the printer's host and that fixed port:

```text
ws://{host}:8280/mqtt     address discovered, or typed without a scheme or with http://
wss://{host}:8280/mqtt    stored address begins with https://
```

`{host}` is the address the printer answered discovery from, or the address the user typed when adding the printer by IP. A port in the discovery `LOCATION` URL, or in a typed `host:port`, is used only to fetch the printer's identity (see [LAN HTTP surface](#lan-http-surface)), never for the MQTT session.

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
User-Agent: OrcaSlicer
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

> **Reference implementation.** OrcaSonar also accepts the subprotocols `mqttv3.1`, `mqttv3.1.1`, `MQTT4` and `MQTT5`, upgrades without a `Sec-WebSocket-Protocol` header when the client offers none of them, and answers `403` to an `Origin` header that is not same-origin with an allowed `Host` and not configured as allowed. It sends the CONNACK as a 4-byte message of its own; after that, each read of up to 8 KiB from its broker becomes one binary message, so one message can carry several packets (the `pushing.start` reply and the full `push_status` arrive together) and replies over 8 KiB span several messages.

## MQTT CONNECT

A Printer MUST accept protocol level 4, clean sessions, a keep-alive of 60 s and a CONNECT without a Will. It MUST accept client identifiers longer than the 23 characters MQTT 3.1.1 guarantees, up to 106 characters; a broker that refuses them with return code `2` never gets past the CONNECT. It MUST accept the user name `orcasonar` and authenticate by comparing the password with its access code. When a CONNECT arrives with a client id that already has a session, the Printer MUST close the old session and keep the new one (MQTT 3.1.1 §3.1.4). The Slicer relies on this to recover from half-open connections.

| Field | Type | Required | Description |
|---|---|---|---|
| Protocol name | string | yes | `MQTT` |
| Protocol level | integer (1 byte) | yes | `4` (MQTT 3.1.1). The Slicer never uses MQTT 5. |
| Clean session | boolean (flag bit 1) | yes | always `1` |
| Will flag, Will QoS, Will retain | boolean | no | always `0`; the Slicer sends no Will |
| Keep alive | integer (uint16, seconds) | yes | `60` |
| Client identifier | string | yes | `orcaslicer-lan-{device_id}-{suffix}`. `{suffix}` is 8 lowercase hex digits drawn at random once per Slicer process, so reconnects from one process reuse the same id and two Slicer processes are very unlikely to share one. The id is 24 characters plus the device id: 42 for the example id `printer-0a1b2c3d4e`, up to 106 for an 82-byte id. |
| User name | string | yes | the literal `orcasonar` |
| Password | string | when an access code is stored | the printer's access code; when the Slicer has none, the password flag is `0` and the field is absent |

The connect-flags byte is `0xC2` with a password and `0x82` without one.

> **Reference implementation.** OrcaSonar's broker accepts long client ids and takes over a session on a duplicate id, over WebSocket and TCP alike. Before closing the old connection it sends that connection an MQTT `DISCONNECT` packet (`E0 00`), which MQTT 3.1.1 defines only for clients; the Slicer ignores it.

## CONNACK

The Printer answers `20 02 00 {rc}`. The Slicer ignores the session-present flag and does not check the second byte.

A Printer SHOULD refuse a wrong access code with return code `5`, the only code the Slicer reports to the user as a password problem. A wrong user name or a missing password SHOULD also get `5`, not `4`: the Slicer shows `4` only as a generic connect failure. Because every authentication failure gets `5`, a Printer has no case for `4` and SHOULD NOT send it; the Slicer stops retrying on `4` as on `5`, but tells the user nothing useful.

| `rc` | What the Slicer does |
|---|---|
| `0` | session accepted; the Slicer subscribes and starts the handshake |
| `1`, `2`, `3`, or a first message that is not a CONNACK | failed attempt: the transport retries after 1 s |
| `4`, `5` | terminal: retries stop |
| no CONNACK within 10 s of the start of the TCP connect | failed attempt: the Slicer closes the socket and the transport retries after 1 s |

What the user sees in each case is in [CONNACK outcomes in the device view](#connack-outcomes-in-the-device-view).

> **Reference implementation.** OrcaSonar answers every authentication failure (wrong access code, wrong or missing user name, missing password) with `20 02 00 05` and then closes the connection, over WebSocket and TCP alike. The access code is compared case-sensitively, so a code typed in lower case is refused with return code `5`.

## LAN authentication and the access code

Each printer has one shared secret, the **access code**. It is the MQTT password; the MQTT user name is always `orcasonar`.

- A Printer MUST use an access code of 8 to 12 ASCII letters and digits, and SHOULD show it to its owner. It is the only kind of code both of the Slicer's dialogs accept: the access-code dialog for a discovered printer accepts at most 12 ASCII letters and digits, and the add-by-IP dialog requires at least 8 characters. Both send a field left empty as `88888888`, and neither changes the letter case the user typed.
- A wrong code MUST be refused at CONNECT, with the return code given in [CONNACK](#connack). A Printer SHOULD compare the code exactly, letter case included, because the Slicer sends it as the user typed it, and SHOULD show the code in the case it compares.
- Topic permissions: the Slicer only publishes on the request topic and only subscribes to the report topic, so a Printer can make the request topic write-only and the report topic read-only for clients without affecting it.
- `system.get_access_code` returns the code to any authenticated client. OrcaSlicer's Orca agent never sends it; the Cloud sends it to answer an owner's or operator's printer-information request ([One printer](10-cloud-client.md#one-printer)).

  ```json
  {"system":{"command":"get_access_code","sequence_id":"2000004710"}}
  ```

  ```json
  {"system":{"access_code":"<access-code>","command":"get_access_code","errno":0,"result":"success","sequence_id":"2000004710"}}
  ```

> **Reference implementation.** OrcaSonar generates a 12-character code from `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` on first run. Its management page refuses a new code, typed or restored from a backup, that is not 8 to 12 ASCII letters and digits; a code an older build stored keeps working. Its broker limits failed CONNECTs per client address (an IPv4-mapped address counts as IPv4): after three failures in a row, an attempt that comes less than 0.9 s after that address's previous attempt is refused with return code `5` without the code being compared, so this limit never refuses a client retrying once a second. All addresses together may fail 20 times at once and then 2 times a second; while that budget is empty every CONNECT, a correct one too, is refused the same way. A correct code clears its own address's count, and an address idle for 10 minutes starts afresh. A client on the `/mqtt` WebSocket is counted under its own address, and wrong codes on the native file endpoints and on the management page's changes count in the same limits. Its broker refuses a SUBSCRIBE to the request topic with `0x80` and never delivers request messages through a wildcard; a PUBLISH to the report or capability topic is dropped silently at QoS 0 and closes the publisher's connection at QoS 1.

## Topics and QoS

| Topic | Direction | QoS | Retain | Content |
|---|---|---|---|---|
| `device/{device_id}/request` | Slicer → Printer | Slicer publishes at QoS 0 | no | commands |
| `device/{device_id}/report` | Printer → Slicer | Slicer subscribes requesting QoS 1 | no | status reports, command replies, events |
| `device/{device_id}/capability` | Printer → other clients | not subscribed by the Slicer | yes | capability manifest. Not part of the protocol: OrcaSonar publishes it, no Slicer or Cloud reads it, and a Printer need not publish it |

- `{device_id}` is the id the printer advertises in discovery, byte for byte. It MUST NOT contain `/`, `+` or `#`. The Slicer refuses to subscribe when `device/{device_id}/report` is longer than 96 bytes, which caps the id at 82 bytes; with a longer id it still publishes its requests but never receives a report.
- The Slicer subscribes after CONNACK with one topic per SUBSCRIBE. Packet identifiers start at 1 for each new connection to a printer, so the report SUBSCRIBE carries identifier 1. It holds every outgoing request for that device until the SUBACK arrives, so the Printer never answers before the Slicer is subscribed.
- SUBACK return code `0x00` or `0x01` releases the held requests. With any other code, such as `0x80`, the Slicer discards the held requests and holds every later request until it reconnects, so the session is unusable. The Printer MUST grant the report subscription.
- Inbound, the Slicer accepts a PUBLISH on any topic beginning `device/`. It takes the text between `device/` and the last `/` as the device id and drops other topics. It accepts QoS 0 and QoS 1 PUBLISH packets but **never sends PUBACK** ([L-SLICER-04](appendix-c-known-limitations.md#l-slicer-04)). A Printer SHOULD deliver to the Slicer at QoS 0, either by granting QoS 0 in the SUBACK or by publishing at QoS 0. A Printer that delivers at QoS 1 MUST keep delivering to the session although no PUBACK ever arrives: it MUST NOT retransmit without end, disconnect the Slicer, or stop delivery once some number of messages is unacknowledged.

> **Reference implementation.** OrcaSonar grants QoS 1 to the Slicer's subscription (`90 03 00 01 01`) and publishes status reports and command replies at QoS 1, with packet identifiers 1, 2, 3 and so on, and events and the empty diffs of [Keep-alive and liveness](#keep-alive-and-liveness) at QoS 0, none retained. It neither retransmits nor disconnects over the missing PUBACKs, but once 8192 messages are unacknowledged in one session it silently stops QoS 1 delivery to that session ([L-SONAR-06](appendix-c-known-limitations.md#l-sonar-06)). It publishes the capability manifest retained at QoS 1.

## Handshake

After SUBACK the Orca agent sends three requests in this order, with these fixed sequence ids on every connection:

```json
{"pushing":{"command":"pushall","sequence_id":"20002","version":1,"push_target":1}}
```

```json
{"info":{"command":"get_version","sequence_id":"20003"}}
```

```json
{"info":{"command":"get_capabilities","sequence_id":"20004"}}
```

When the connection is reported up, OrcaSlicer's device layer sends its own `pushing.pushall` and `info.get_version`; it does so on a LAN connection only, not through the Cloud. Their sequence ids come from a per-process counter that starts at `20000`, so the first one a Slicer process sends is `20000`. If the SUBACK has not arrived yet these requests wait in the same queue, so they always follow the agent's three. A Printer therefore receives five requests within milliseconds of the SUBACK and MUST answer each one on its own merits.

The agent sends no `pushing.start` at connect, and no handshake request carries the fixed id `20001`.

The Printer answers on the report topic:

| Request | Printer reply | What the Slicer requires |
|---|---|---|
| `pushing.pushall` | a full `print.push_status` with `msg: 0` | REQUIRED. The device view shows "connecting" until the first `push_status` arrives. The reply's `sequence_id` is the Printer's own status counter, not the request's. |
| `info.get_version` | `module` list, echoing `sequence_id` | REQUIRED for version-dependent features. A reply with an incomplete module makes the device layer re-request it, up to 11 times after each fresh request such as the one of every connect ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)). |
| `info.get_capabilities` | the capability manifest, echoing `sequence_id` | gates optional commands, such as AMS and filament mapping, until it arrives. |

Example replies:

```json
{"print":{"command":"push_status","msg":0,"sequence_id":"30001","gcode_state":"IDLE","mc_percent":0,"print_error":0,"nozzle_temper":24.8,"bed_temper":23.9,"sdcard":true}}
```

```json
{"info":{"command":"get_version","sequence_id":"20003","module":[{"name":"ota","sw_ver":"1.4.2","product_name":"printer-host","visible":true},{"name":"mcu","sw_ver":"1.4.2","sn":"MCU0001","product_name":"stm32f446xx","visible":true}],"result":"success","errno":0}}
```

```json
{"info":{"command":"get_capabilities","sequence_id":"20004","result":"success","errno":0,"protocol_version":"1.1.0","schema_version":"1.1.0","profile":"vendor_backend","conformance_level":"Core","supported_commands":["info.get_capabilities","info.get_version","print.gcode_file","print.gcode_line","print.pause","print.push_status","print.resume","print.set_bed_temp","print.set_nozzle_temp","print.stop","pushing.pushall","pushing.start","pushing.stop","system.get_access_code"],"required_status_fields":["command","msg","gcode_state","mc_percent","print_error","nozzle_temper","bed_temper"],"supported_features":{"lan":true,"cloud":false,"diff_updates":true,"fms":false,"filament_slots":false,"filament_mapping":false}}}
```

The status snapshot fields and the capability manifest are defined in [Status reporting](04-status-reporting.md); the examples show only the shape. [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) gives the three answers complete.

> **Reference implementation.** OrcaSonar's `get_version` reply makes every Slicer connection to it run the full series of `get_version` retries ([L-SONAR-05](appendix-c-known-limitations.md#l-sonar-05)).

Timing:

- No individual handshake reply has a timeout. The device view, however, treats a printer that has sent no report within 30 s of being selected as disconnected. The Printer SHOULD send the full `push_status` within a few seconds.
- On LAN, `pushing.start` does not gate the report stream. The Printer publishes reports for every subscriber whether or not `pushing.start` was received.
- The Slicer's later `pushing.pushall` requests are listed in [Keep-alive and liveness](#keep-alive-and-liveness).

A Printer MUST ack `pushing.start` with a plain success reply whenever it arrives. It is not part of the handshake, but a signed-in Slicer sends it, with a `sequence_id` from its device-layer counter, as the silence probe of [The Slicer's liveness timers](#the-slicers-liveness-timers). The Slicer does not wait for the reply; any reply counts as a sign of life.

```json
{"pushing":{"command":"start","sequence_id":"20031"}}
```

```json
{"pushing":{"command":"start","errno":0,"result":"success","sequence_id":"20031"}}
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
    Slicer->>Printer: request: pushing.pushall (device layer)
    Slicer->>Printer: request: info.get_version (device layer)
    Printer-->>Slicer: report: push_status msg=0, get_version reply
    loop every 30 s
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
| 6 | P→S | `90 03 00 01 01` | SUBACK, granted QoS 1 as OrcaSonar answers (`00` is also accepted) |
| 7 | S→P | `30 76` `00 21 "device/printer-0a1b2c3d4e/request"` `{"pushing":{"command":"pushall","sequence_id":"20002","version":1,"push_target":1}}` | PUBLISH QoS 0, 120 bytes |
| 8 | S→P | `30 5B` `00 21 "device/…/request"` `{"info":{"command":"get_version","sequence_id":"20003"}}` | PUBLISH QoS 0, 93 bytes |
| 9 | S→P | `30 60` `00 21 "device/…/request"` `{"info":{"command":"get_capabilities","sequence_id":"20004"}}` | PUBLISH QoS 0, 98 bytes |

The Printer's first reply then follows: the full `push_status` that answers `pushing.pushall`. With the 170-byte example snapshot above and delivered at QoS 0 it is `30 CC 01 00 20 "device/printer-0a1b2c3d4e/report" {"print":{"command":"push_status","msg":0,…}}` (207 bytes); the remaining length takes two bytes, as it does for every payload that brings it past 127. OrcaSonar delivers it at QoS 1, with packet identifier 1 after the topic: `32 CE 01 00 20 "device/…/report" 00 01 {…}` (209 bytes).

</details>

## Keep-alive and liveness

On the LAN session a Printer SHOULD publish on the report topic at least every 10 s, whether or not anything changed. Every message the Slicer counts as a sign of life (below) restarts those 10 s, so a Printer that is sending status reports, replies or events sends nothing extra. One that has had nothing else to send publishes a diff that carries only `command`, `msg` and, optionally, `t_utc`, which changes no state the Printer reports. It carries no `sequence_id`: the idle report says that nothing has changed since the last report, so it is not a report of state and takes no value from the Printer's counter. When processing an otherwise valid keep-alive as telemetry, a receiver MUST accept one that carries a decimal-string `sequence_id`, as Printers built to earlier versions of this specification send ([`sequence_id`](03-message-envelope.md#sequence_id)). The same rule holds on the Cloud leg while the Printer is awake ([Hibernation](09-cloud-printer.md#hibernation)):

```json
{"print":{"command":"push_status","msg":1}}
```

Application liveness is separate from the MQTT link. A Printer that has published nothing on the report topic for 30 s is shown as disconnected until its next message, even with the session still open. Any message on the report topic counts, command replies and events included, except a `files.*` reply to one of the Slicer's own file requests.

On the MQTT link:

- The Slicer sends PINGREQ (`C0 00`) every 30 s, half the keep-alive, starting 30 s after the CONNACK, whether or not other traffic is flowing. The Printer answers with PINGRESP (`D0 00`), as MQTT requires. When 30 s pass after a PINGREQ without a PINGRESP, the Slicer closes the socket and the session is lost ([Reconnection and backoff](#reconnection-and-backoff)). Only a PINGRESP stops that count; status reports and replies do not. A link that goes dead without a socket event is therefore noticed 30 to 60 s later.
- The Printer SHOULD close a session that has sent nothing for 1.5 × 60 = 90 s, as the MQTT keep-alive rule requires of servers.
- Apart from that PINGRESP deadline, the Slicer notices a dead link only through a socket event: TCP reset or close, a WebSocket close frame, a failed write, or a malformed MQTT packet. Once the CONNACK has arrived it sets no read timeout.

A Printer SHOULD publish `client.disconnected` before an orderly shutdown. On this event the Slicer marks the printer offline at once; any later report marks it online again.

```json
{"event":{"event":"client.disconnected"}}
```

### The Slicer's liveness timers

All of these timers apply only to the device selected on the device page. The probes run on a 5 s tick and only while the user is signed in to the Cloud, so a Slicer whose user is not signed in sends no request after the connect sequence, only PINGREQs, and only the Printer's own messages keep it shown as connected.

| Timer | Value | Runs |
|---|---|---|
| Device view shows the printer disconnected | No message of any kind for 30 s. Opening the device page restarts the count. The connection is kept and nothing is re-sent; the next message restores the view | Always, on the LAN and through the Cloud |
| `pushing.start` probe | After 20 s without any message, at most once per 15 s; not sent once `support_mqtt_alive: true` has arrived in a `push_status` or in the manifest flags. The reply counts as a message | Signed in |
| `pushing.pushall` until the first status | Every 5 s (non-forced) while no `push_status` has arrived | Signed in |
| `pushing.pushall` keep-alive | Every 5 min (non-forced) | Signed in |
| Minimum gap between the Slicer's own `pushing.pushall` requests | 3 s; the connect-time requests are exempt | Always |
| MQTT PINGREQ | Every 30 s, from 30 s after the CONNACK | Always, LAN session |
| MQTT PINGRESP deadline | 30 s after a PINGREQ that has no PINGRESP yet; the Slicer then closes the session, which counts as lost | Always, LAN session |

> **Reference implementation.** OrcaSonar publishes `push_status` when a field changes, at most one frame per 2 s outside job-state changes, and, while its firmware connection is up, an empty diff at QoS 0 whenever nothing has gone out on the report topic for 2 s; a `files.*` reply does not count as something gone out. Without a firmware connection it sends no empty diff, so the Slicer shows the printer as disconnected after 30 s instead of showing a stale status as live ([L-SONAR-30](appendix-c-known-limitations.md#l-sonar-30)). It sends `support_mqtt_alive: true` in its manifest, so a signed-in Slicer sends it no `pushing.start` probe. It closes a session that sends nothing for 1.5 × the client's keep-alive (observed: exactly 90 s for a keep-alive of 60, 15 s for 10; no timeout for a keep-alive of 0). It publishes `client.connected` when the service starts and `client.disconnected` when it stops, at QoS 0 and not retained, so a client that connects later never sees `client.connected`.

## Disconnect

A Printer MUST treat an abrupt close as a normal end of session and MUST NOT depend on receiving `pushing.stop` or UNSUBSCRIBE.

When the user deselects the printer or switches to another one, the Slicer:

1. if the session is up, sends an UNSUBSCRIBE for the report topic;
2. closes the TCP connection straight away, without an MQTT DISCONNECT and without a WebSocket close frame.

It sends no `pushing.stop`. Step 1 is best effort and often does not reach the Printer before the socket closes. The Slicer holds at most one LAN session: connecting to a printer first closes any previous LAN session.

## Reconnection and backoff

- Every new session repeats the whole handshake: CONNECT with a clean session and the same client id, SUBSCRIBE, and the three requests with sequence ids 20002–20004. The Printer MUST NOT assume any subscription or state survives from an earlier session.
- A Printer that limits connection attempts SHOULD allow at least one per second per client, the Slicer's fastest retry rate.
- The Slicer's transport gives each attempt 10 s from the start of the TCP connect to the CONNACK. It retries a failed attempt or a dropped session after 1 s, then 2, 4, 8 and 16 s, then every 30 s, without jitter, for as long as the attempts fail before the CONNACK. After a session that reached the CONNACK, the sequence starts over at 1 s. CONNACK return code 4 or 5 stops the retries.
- OrcaSlicer's device view responds to a lost session by deselecting the printer, which also stops the transport. The same happens on the second failed attempt when the first attempt failed. The user reconnects by selecting the printer again. A Printer therefore sees a fresh connection rather than a long series of automatic retries.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Note over Slicer,Printer: session established, reports flowing
    Printer--xSlicer: TCP reset or WebSocket close
    Note over Slicer: connection lost: device view deselects the printer
    Slicer->>Printer: (user selects the printer again) TCP + GET /mqtt
    Printer-->>Slicer: 101 Switching Protocols
    Slicer->>Printer: CONNECT (same client id, clean session)
    Printer-->>Slicer: CONNACK rc=0
    Slicer->>Printer: SUBSCRIBE device/{id}/report
    Printer-->>Slicer: SUBACK
    Slicer->>Printer: pushing.pushall, info.get_version, info.get_capabilities
    Printer-->>Slicer: replies, push_status msg=0
```

## Multiple clients and flow control

- Several Slicers and other MQTT clients MAY be connected at once. Each Slicer process uses its own client-id suffix.
- Replies are not addressed to the requester: every client subscribed to the report topic receives every reply and every status report. Slicers match replies by namespace, command and `sequence_id`.
- Sequence ids are not unique across clients or sessions. Every Slicer process starts its device-layer counter at 20000, and the handshake always uses 20002–20004. A Printer executes every request; the only suppression of repeats it may apply is the one in [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency).

The Slicer's limits:

| Limit | Slicer |
|---|---|
| MQTT packet size | declared size ≤ 16 MiB; larger closes the connection |
| WebSocket message size | ≤ 16 MiB |
| Unacknowledged QoS 1 messages per session | never acknowledges |
| Report topic length | ≤ 96 bytes, checked before subscribing |
| Command rate | no limit; a non-forced `pushall` is sent at most once per 3 s |

> **Reference implementation.** OrcaSonar accepts at most 20 commands per 1 s window, shared by all LAN clients and applied to every command, an emergency stop included, and at most 64 waiting commands per client; it drops the excess without a reply. It executes each client's commands one at a time in arrival order, each with a 10 s timeout; a `print.gcode_line` containing `M112` skips the queue, and `print.gcode_file` runs outside it.

## LAN HTTP surface

Besides `/mqtt`, the Slicer uses HTTP endpoints on the Printer. Native uploads use the session's host and port, and both the space check and upload require the access code. Older Slicers use legacy endpoints on the default HTTP(S) port; retain those endpoints directly or through a proxy for compatibility ([L-SLICER-02](appendix-c-known-limitations.md#l-slicer-02)).

| Method and path | Port | Used by the Orca agent | Purpose |
|---|---|---|---|
| `GET /mqtt` | 8280 | yes | MQTT over WebSocket (this chapter) |
| `GET /upnp/device.xml` | port of the SSDP `LOCATION` (8280 recommended) | yes, discovery | UPnP device description: identity ([Device description](01-discovery.md#device-description-slicer--printer-http)) |
| `GET /` | port typed by the user (default 8280) | yes, add by IP | `text/plain` identity page with `device_id=`, `device_name=`, `model_id=` lines; 4 s connect / 6 s total timeout ([Manual add by IP address](01-discovery.md#manual-add-by-ip-address)) |
| `GET /files/thumbnail?root=gcodes&path={path}` | 8280 | yes, LAN file browser | widest embedded thumbnail: `200` with `image/png` or `image/jpeg`, `204` when the file has none, `404` when unknown; 5 s connect / 15 s total timeout |
| `GET /files/space` | session port | yes, before native upload | available bytes, authenticated with access code ([Native LAN upload](07-files-and-print-jobs.md#native-lan-upload)) |
| `POST /files/upload` | session port | yes, native G-code upload | multipart `file`; authenticated with access code ([Native LAN upload](07-files-and-print-jobs.md#native-lan-upload)) |
| `GET /server/files/directory?path=gcodes` | 80 (443 with TLS) | older Slicers | legacy free-space check ([Free-space check](07-files-and-print-jobs.md#free-space-check)) |
| `POST /server/files/upload` | 80 (443 with TLS) | older Slicers | legacy multipart upload ([Upload](07-files-and-print-jobs.md#upload)) |

A thumbnail request and its answer:

```http
GET /files/thumbnail?root=gcodes&path=benchy.gcode HTTP/1.1
Host: 192.0.2.10:8280
User-Agent: OrcaSlicer/2.5.0
Accept: */*
```

```http
HTTP/1.1 200 OK
Content-Type: image/png
Content-Length: 5123
Cache-Control: no-store

<PNG bytes>
```

> **Reference implementation.** OrcaSonar serves `/files/thumbnail` without credentials to requests from trusted source networks (loopback, RFC 1918, link-local and IPv6 ULA by default); other requests need an `X-Api-Key` that is separate from the access code. Its native space check and upload require the access code on its HTTP listener. It does not normally listen on port 80, so older Slicers need a front end that forwards `/server/`, as the nginx configuration in OrcaSonar's simulator image does.

## TLS

LAN TLS is not interoperable in version 1.1. A Printer MUST serve plain `ws://` on `/mqtt` at TCP 8280: it is the only LAN transport that every Slicer path reaches. The Slicer does have a `wss://` path, but how it chooses and keeps the scheme leaves almost no configuration in which a Printer can rely on it ([L-SLICER-08](appendix-c-known-limitations.md#l-slicer-08)):

| Slicer behaviour | Consequence for a Printer that wants TLS |
|---|---|
| It dials `wss://{host}:8280/mqtt` only when the stored address begins with `https://`. A printer found by discovery is stored without a scheme. | Discovery never leads to TLS. |
| Adding a printer by address probes `GET http://{host}:{port}/` in plain HTTP, even when the user typed `https://`, on the typed port or 8280 when none is typed. | The identity page must be plain HTTP. With no typed port it is on 8280, where the session then expects TLS. |
| A later discovery sighting replaces the stored address with `{source address}:{LOCATION port}`. | From then on the Slicer connects with `ws://`. |
| Adding by address is not available on macOS ([Manual add by IP address](01-discovery.md#manual-add-by-ip-address)). | macOS users cannot reach the TLS path at all. |
| Older Slicers send the free-space check and upload to `https://{host}` (port 443) and thumbnails to `https://{host}:8280`. | Those legacy endpoints need TLS as well. Native uploads use the session port. |

The only configuration that reaches `wss://` is therefore a Printer added by address on Windows or Linux as `https://{host}:{port}`, with a plain-HTTP identity page on that port (not 8280), TLS on `/mqtt` and `/files/thumbnail` at 8280, TLS uploads on 443, and no SSDP answers. A Printer MAY offer it; nothing in 1.1 requires or recommends it.

When the Slicer does connect with TLS, it verifies the Printer like this:

| Aspect | Slicer behaviour |
|---|---|
| SNI | `{host}` |
| Peer verification | always on: chain validation plus a host check, which is an IP-address SAN match when `{host}` is an IP literal and a DNS-name match otherwise |
| Trust anchors | the CA file set in the printer preset (`printhost_cafile`) if any, otherwise the system default store; the platform root store is added in both cases |
| Self-signed certificates | accepted only when the certificate or its CA is in the configured CA file |

A certificate that does not match the address the user typed fails this check, and the session never opens.

## How OrcaSlicer behaves (informative)

This section describes how OrcaSlicer's user interface reports connection outcomes. None of it changes what a Printer must do; it helps when testing against OrcaSlicer.

### CONNACK outcomes in the device view

| `rc` | What the user sees |
|---|---|
| `1`, `2`, `3`, or a first message that is not a CONNACK | the printer stays in its connecting state; if the retry fails too, the device view deselects the printer without a message |
| `4` | when it answers the first attempt, a generic "Connect … failed" message with `code=4` |
| `5` | when it answers the first attempt, "Incorrect password", and the stored access code is cleared |
| no CONNACK | the printer stays in its connecting state until the attempt's 10 s deadline passes; the device view then deselects the printer without a message, at once or, depending on timing, when the retry fails too |

A return code of `4` or `5` that answers a retry rather than the first attempt stops the transport without telling the user: the printer stays selected with no session, and the device view shows it as disconnected 30 s after it was selected.

## Implementation checklist

- [ ] Listen on TCP port 8280 and accept WebSocket upgrades at `/mqtt`, answering `101` with `Sec-WebSocket-Protocol: mqtt`.
- [ ] Speak MQTT 3.1.1 (level 4) over binary WebSocket messages. Accept one packet per client message, and put the CONNACK at the start of the first message you send.
- [ ] Accept clean sessions, a keep-alive of 60 s, no Will and client ids of up to 106 characters, and let a new CONNECT replace an existing session with the same client id.
- [ ] Authenticate CONNECT with user name `orcasonar` and password equal to the access code. Refuse a wrong code with return code 5.
- [ ] Use an access code of 8 to 12 ASCII letters and digits.
- [ ] Grant SUBSCRIBE `device/{device_id}/report` with return code `0x00` or `0x01`. Deliver reports to the Slicer never retained and preferably at QoS 0; at QoS 1, keep delivering although PUBACKs never arrive.
- [ ] Use a device id without `/`, `+` or `#`, at most 82 bytes, identical to the id advertised in discovery.
- [ ] Accept QoS 0 PUBLISH on `device/{device_id}/request`, including a burst of five commands right after SUBACK.
- [ ] Answer `pushing.pushall` with a full `push_status` (`msg: 0`) within a few seconds. Answer `info.get_version` and `info.get_capabilities` echoing `sequence_id`. Ack `pushing.start` whenever it arrives.
- [ ] On the LAN, publish on the report topic at least every 10 s (an empty diff will do); after 30 s of silence the Slicer shows the printer as disconnected.
- [ ] Answer PINGREQ, and close sessions that stay silent for 90 s.
- [ ] Publish `{"event":{"event":"client.disconnected"}}` before an orderly shutdown.
- [ ] Treat an abrupt TCP close as a normal disconnect. Do not depend on `pushing.stop` or UNSUBSCRIBE.
- [ ] Expect every reply to reach every subscriber. Execute every request; suppress repeats only as [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency) allows.
- [ ] Serve `/files/thumbnail` on the session port. For Slicer uploads, serve `/files/space` and `/files/upload` on that port and retain the legacy endpoints on port 80 for older clients.
- [ ] Serve plain `ws://` on 8280; do not rely on the Slicer's TLS path.
