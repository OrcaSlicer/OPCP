# LAN connection and handshake

Part of the [Orca Printing Communication Protocol](README.md) specification.

The LAN session carries every OPCP message between a Client and a Printer on the same network: requests from the Client, and replies, status reports, [manifest pushes](04-status-reporting.md#manifest-lifetime) and events from the Printer. [Discovery](01-discovery.md) gives a Client the Printer's address and device id. The [message envelope](03-message-envelope.md), the [status fields](04-status-reporting.md) and the [commands](05-commands.md) have their own chapters.

This chapter defines the endpoint of the session, the WebSocket upgrade, the MQTT connection and its authentication, the topics, the handshake, liveness and the end of a session, and it lists the Printer's HTTP endpoints. It applies from level 2 ([What a printer has to implement](README.md#what-a-printer-has-to-implement)).

## Transport stack

The LAN session is MQTT 3.1.1 over WebSocket (RFC 6455), as MQTT 3.1.1 section 6 describes. The Printer is the MQTT server and the Client the MQTT client. This chapter gives the values and the rules that this protocol adds.

| Layer | Value |
|---|---|
| Network | TCP, port 8280 on the Printer ([Addressing](#addressing)) |
| Security | None: plain `ws://` ([TLS](#tls)) |
| Session | HTTP/1.1 Upgrade to WebSocket at path `/mqtt`, subprotocol `mqtt` |
| Framing | Binary WebSocket messages carrying the MQTT byte stream |
| Messaging | MQTT 3.1.1, clean session, no Will |
| Payload | UTF-8 JSON, one OPCP message per MQTT PUBLISH |

MQTT over WebSocket at `/mqtt` is the only LAN transport this version defines. MQTT over plain TCP and MQTT over TLS are not part of it ([TLS](#tls)).

## Addressing

A Printer MUST serve `/mqtt` on TCP port 8280 over plain `ws://`. The session URL is:

```text
ws://{host}:8280/mqtt
```

`{host}` is the address that discovery gives ([Network scope](01-discovery.md#network-scope)) or the address the Printer is added by ([Manual add by IP address](01-discovery.md#manual-add-by-ip-address)). [Ports and the LAN connection](01-discovery.md#ports-and-the-lan-connection) names the other ports a Client can use. **The session's port** is the port of the session in use, normally 8280.

## WebSocket upgrade

- A Client MUST offer the WebSocket subprotocol `mqtt` in its upgrade request. The Printer MUST answer `101`, unless it refuses the upgrade for its `Origin` ([Topic and endpoint permissions](11-security.md#topic-and-endpoint-permissions)), and MUST return `Sec-WebSocket-Protocol: mqtt` exactly: a `101` without the header, or with another value such as `mqttv3.1.1`, opens no session.
- The Client and the Printer MUST send the MQTT byte stream in binary WebSocket messages.
- The messages carry one byte stream, and MQTT packets need not align with them (MQTT 3.1.1 section 6): the Printer MAY split one packet across several messages and MAY pack several packets into one, the CONNACK included. [Size limits](03-message-envelope.md#size-limits) gives the largest packet and the largest message.

```http
GET /mqtt HTTP/1.1
Host: 192.0.2.10:8280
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

The upgrade request needs no credential, no `Origin` header and no WebSocket extension: a Client authenticates in the MQTT CONNECT.

## MQTT CONNECT

A Client MUST open the session with a CONNECT that has the values below, and the Printer MUST accept these values. [LAN authentication and the access code](#lan-authentication-and-the-access-code) says how the Printer checks the user name and the password.

| Field | Type | Required | Value |
|---|---|---|---|
| Protocol name | string | Yes | `MQTT` |
| Protocol level | integer (1 byte) | Yes | `4` (MQTT 3.1.1) |
| Clean session | boolean (flag bit 1) | Yes | `1` |
| Will flag, Will QoS, Will retain | boolean | Yes | `0`: there is no Will |
| Keep alive | integer (uint16, seconds) | Yes | `60` |
| Client identifier | string | Yes | The Client's own client id, within the rule below |
| User name | string | Yes | The literal `orcasonar` |
| Password | string | No | The access code. A CONNECT without it fails the authentication. |

The connect-flags byte is `0xC2`, or `0x82` without a password.

A Client MUST use a client id of at most 106 bytes that no other Client of the Printer uses. The Printer MUST accept a client id of up to that length, although MQTT 3.1.1 obliges a server to accept only 23 bytes. When a CONNECT arrives with the client id of an open session, the Printer MUST close the old session and keep the new one (MQTT 3.1.1 section 3.1.4), so that a Client can replace a half-open connection of its own.

## CONNACK

The Printer answers the CONNECT with `20 02 00 {rc}`. It MUST send this CONNACK within 10 s of the Client opening the TCP connection; a Client MAY abandon an attempt that has not reached the CONNACK by then.

| `rc` | Meaning |
|---|---|
| `0` | The session is accepted. |
| `5` | The Printer refused the authentication. |
| `1`, `2`, `3` | As MQTT 3.1.1 defines them. This protocol gives them no use of its own. |
| `4` | In MQTT 3.1.1, a bad user name or password. This protocol uses `5` for that. |

A Printer SHOULD answer a wrong access code, a wrong user name and a missing password alike with `5`, and SHOULD NOT send `4`.

A Client MAY stop its attempts for good after a `4` or a `5`.

## LAN authentication and the access code

Each Printer has one shared secret, the **access code**. It is the MQTT password of the LAN session, and the MQTT user name is always `orcasonar`.

- A Printer MUST use an access code of 8 to 12 ASCII letters and digits.
- A Client MUST send the access code unchanged, letter case included.
- The Printer MUST accept the user name `orcasonar` and authenticate the Client by comparing the password with its access code. It SHOULD compare them exactly, letter case included.
- The Printer MUST refuse a CONNECT whose password is missing or is not its access code, and SHOULD refuse one whose user name is not `orcasonar` ([CONNACK](#connack)).

## Topics and QoS

| Topic | Direction | QoS | Retain | Content |
|---|---|---|---|---|
| `device/{device_id}/request` | Client → Printer | 0 | no | requests |
| `device/{device_id}/report` | Printer → Client | 0 or 1 (below) | no | replies, status reports, manifest pushes, events |

The Printer MUST accept requests published at QoS 0. Neither role publishes a retained message on these topics.

The protocol uses no other topic. A Printer MAY refuse a SUBSCRIBE to any other, the topics of another device id included, and MAY drop a PUBLISH to it. [Topic and endpoint permissions](11-security.md#topic-and-endpoint-permissions) gives a Client's permissions on these two.

- `{device_id}` is the id the Printer gives in discovery, byte for byte ([Device identity](01-discovery.md#device-identity)).
- The Printer MUST grant the subscription to its own report topic, with `0x00` or `0x01`: everything a Client receives arrives on that topic.
- The Printer MUST deliver the messages of the report topic to each session in the order in which it published them.
- A Printer that delivers at QoS 1 MUST keep delivering to a session whose PUBACKs come late or never: it MUST NOT retransmit without end, close the session, or stop delivery once some number of messages is unacknowledged.

## Handshake

After the CONNACK a Client subscribes to the report topic. The **handshake** is the exchange that follows the SUBACK: three requests from the Client and the Printer's answers to them. The requests ask for the Printer's state, its firmware versions and its capability manifest:

```json
{"pushing":{"command":"pushall","sequence_id":"20002","version":1,"push_target":1}}
```

```json
{"info":{"command":"get_version","sequence_id":"20003"}}
```

```json
{"info":{"command":"get_capabilities","sequence_id":"20004"}}
```

A Client MAY send the three requests in any order, and MAY send any of them again at any time. The Printer publishes each answer once, so the answer to a request sent before the SUBACK can miss the Client that sent it.

The Printer MUST answer each of these requests on the report topic, repeats included, however closely they follow the SUBACK and one another ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)), unless the request is over one of its bounds on commands ([Rate limiting](11-security.md#rate-limiting)):

| Request | The Printer's answer | Defined in |
|---|---|---|
| `pushing.pushall` | A full snapshot, `print.push_status` with `msg: 0`, under the Printer's own `sequence_id`, not the request's | [`pushing.pushall`](04-status-reporting.md#pushingpushall) |
| `info.get_version` | The `module` list, echoing `sequence_id` | [Version reporting](04-status-reporting.md#version-reporting-infoget_version) |
| `info.get_capabilities` | The capability manifest, echoing `sequence_id` | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |

The answers to `info.get_version` and `info.get_capabilities` are replies, to which the reply time of [Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts) applies. The full snapshot is a status report, to which it does not apply.

Status reports do not depend on these requests: the Printer publishes them to every subscriber, whether or not that Client has sent a request. It need not send a full snapshot because a Client has connected, so the first report of a session can be a diff.

Example answers:

```json
{"print":{"command":"push_status","msg":0,"sequence_id":"30001","gcode_state":"IDLE","print_percent":0,"print_remain_time":0,"print_error":0,"hms":[],"nozzle_temper":24.3,"nozzle_target_temper":0,"bed_temper":23.9,"bed_target_temper":0,"device":{"extruder":{"state":1,"info":[{"id":0,"temp":24,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":0}]},"nozzle":{"info":[{"id":0,"diameter":0.4,"material":"hardened_steel","flow_class":"standard"}]}},"sdcard":true,"support_send_to_sd":true}}
```

```json
{"info":{"command":"get_version","sequence_id":"20003","module":[{"name":"ota","sw_ver":"1.4.2","product_name":"printer-host","visible":true},{"name":"mcu","sw_ver":"1.4.2","sn":"MCU0001","product_name":"stm32f446xx","visible":true}],"result":0}}
```

```json
{"info":{"command":"get_capabilities","sequence_id":"20004","result":0,"protocol_version":"1.1.0","schema_version":"1.1.0","capabilities":{"flags":{"support_filament_slots":false,"support_fms":false,"support_filament_mapping":false,"support_send_to_sd":true}}}}
```

They come from an idle single-tool Printer that claims level 2: it also takes prints, but it implements no axis commands, such as `print.home` and `print.xyz_ctrl`, which level 3 requires. The [Field registry](04-status-reporting.md#field-registry) defines the fields of the snapshot.

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: TCP connect
    Client->>Printer: GET /mqtt (Upgrade: websocket, Sec-WebSocket-Protocol: mqtt)
    Printer-->>Client: 101 Switching Protocols (Sec-WebSocket-Protocol: mqtt)
    Client->>Printer: CONNECT (user name, access code)
    Printer-->>Client: CONNACK rc=0
    Client->>Printer: SUBSCRIBE device/{device_id}/report
    Printer-->>Client: SUBACK
    Client->>Printer: request: pushing.pushall
    Client->>Printer: request: info.get_version
    Client->>Printer: request: info.get_capabilities
    Printer-->>Client: report: push_status msg=0 (full snapshot)
    Printer-->>Client: report: get_version reply
    Printer-->>Client: report: get_capabilities reply
    loop keep-alive
        Client->>Printer: PINGREQ
        Printer-->>Client: PINGRESP
    end
```

<details>
<summary>The first nine packets, byte by byte</summary>

This walkthrough uses the example device id `printer-0a1b2c3d4e` (18 bytes), the client id `client-1a2b3c4d` (15 bytes) and a 12-character access code. C is the Client and P the Printer. Bytes are the WebSocket message payloads in hex, with quoted strings standing in for their ASCII bytes.

| # | Dir | Bytes | Meaning |
|---|---|---|---|
| 1 | C→P | `GET /mqtt HTTP/1.1 …` | WebSocket upgrade request (shown above) |
| 2 | P→C | `HTTP/1.1 101 Switching Protocols …` | upgrade accepted, subprotocol `mqtt` |
| 3 | C→P | `10 34` `00 04 "MQTT"` `04` `C2` `00 3C` `00 0F "client-1a2b3c4d"` `00 09 "orcasonar"` `00 0C <access-code>` | CONNECT, 54 bytes: level 4, clean session + user name + password, keep-alive 60 |
| 4 | P→C | `20 02 00 00` | CONNACK, accepted |
| 5 | C→P | `82 25` `00 01` `00 20 "device/printer-0a1b2c3d4e/report"` `01` | SUBSCRIBE, packet id 1, requested QoS 1, 39 bytes |
| 6 | P→C | `90 03 00 01 00` | SUBACK, granted QoS 0 (`01` grants QoS 1) |
| 7 | C→P | `30 76` `00 21 "device/printer-0a1b2c3d4e/request"` `{"pushing":{"command":"pushall","sequence_id":"20002","version":1,"push_target":1}}` | PUBLISH QoS 0, 120 bytes |
| 8 | C→P | `30 5B` `00 21 "device/…/request"` `{"info":{"command":"get_version","sequence_id":"20003"}}` | PUBLISH QoS 0, 93 bytes |
| 9 | C→P | `30 60` `00 21 "device/…/request"` `{"info":{"command":"get_capabilities","sequence_id":"20004"}}` | PUBLISH QoS 0, 98 bytes |

The full snapshot that answers `pushing.pushall` follows. With the 454-byte example snapshot above and delivered at QoS 0 it is `30 E8 03 00 20 "device/printer-0a1b2c3d4e/report" {"print":{"command":"push_status","msg":0,…}}` (491 bytes). Delivered at QoS 1, it carries packet identifier 1 after the topic: `32 EA 03 00 20 "device/…/report" 00 01 {…}` (493 bytes).

</details>

## Keep-alive and liveness

The Printer MUST publish on the report topic at least every 10 s, whether or not anything changed. These messages are its **signs of life**: every message on the topic counts, except a reply in the `files` namespace and the event `client.disconnected` (below). A Printer that has nothing else to send publishes the **idle keep-alive**, a diff whose `print` object carries only `command` and `msg`, with or without `t_utc` beside `print` ([Timestamps](03-message-envelope.md#timestamps)):

```json
{"print":{"command":"push_status","msg":1}}
```

The idle keep-alive reports no state. [`sequence_id`](03-message-envelope.md#sequence_id) gives the rule for its `sequence_id`.

A Client MAY treat the Printer as offline when no sign of life has arrived for 30 s, until one arrives. This liveness is separate from the MQTT link, on which the Printer MUST answer every PINGREQ (`C0 00`) with a PINGRESP (`D0 00`), whatever else it is publishing: a report or a reply does not stand in for it.

A Printer SHOULD publish the event `client.disconnected` before an orderly shutdown. The event means that the Printer is going offline: a Client need not wait out the silence above. The Printer is online again from its next sign of life.

```json
{"event":{"event":"client.disconnected"}}
```

## Disconnect

A Client MAY end a session at any time: with an MQTT DISCONNECT, with a WebSocket close frame, or by closing the TCP connection without either. The Printer MUST treat each as a normal end of the session.

## Reconnection and backoff

- Every session starts from nothing: a client id or a `sequence_id` that an earlier session used carries no meaning into it.
- A Printer that limits connection attempts SHOULD allow each Client at least one attempt per second.

## Multiple clients and flow control

- Several Clients MAY be connected to a Printer at once, each under a client id of its own ([MQTT CONNECT](#mqtt-connect)).
- Every Client subscribed to the report topic receives every reply and every status report, whichever Client sent the request.
- Several Clients can use the same `sequence_id`. [`sequence_id`](03-message-envelope.md#sequence_id) says what a repeated value means, and [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency) what the Printer does with a repeated request.
- [Rate limiting](11-security.md#rate-limiting) gives the bounds a Printer can set on the commands of a Client.

## LAN HTTP surface

Besides `/mqtt`, a Printer serves the HTTP endpoints below: the identity page, and the byte transfers of level 4. The byte transfers use the session's host and port, and each requires the access code ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)).

| Method and path | Port | Purpose |
|---|---|---|
| `GET /` | 8280, or the port given with the Printer's address | The identity page ([Manual add by IP address](01-discovery.md#manual-add-by-ip-address)) |
| `GET /files/download` | The session's port | Download a file or its picture ([Downloading a file](07-files-and-print-jobs.md#downloading-a-file)) |
| `POST /files/uploads`, `PUT /files/uploads/{upload_id}`, `POST /files/uploads/{upload_id}/commit` | The session's port | Upload a file ([Uploading a file](07-files-and-print-jobs.md#uploading-a-file)) |
| `GET /files/project_file` | The session's port | Read a file of the current job's project, with `support_skip_objects` ([Files of the current project](07-files-and-print-jobs.md#files-of-the-current-project)) |

Free space, directory listings, file metadata and changes to files are MQTT commands in the `files` namespace, not HTTP routes.

## TLS

Version 1.1 defines no LAN TLS: the session of [Addressing](#addressing) is plain `ws://`.
