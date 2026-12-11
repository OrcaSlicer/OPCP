# Cloud relay: printer side

Part of the [Orca Printing Communication Protocol](README.md) specification.

The Cloud lets a Slicer reach a Printer that is not on its LAN. The Printer accepts no inbound connection for this: it makes outbound HTTPS calls and holds one outbound WebSocket to the Cloud, over which it speaks the same namespace-wrapped command and report frames as on the LAN, carried as MQTT 3.1.1. The frames themselves ([envelope](03-message-envelope.md), [command catalogue](05-commands.md), [`push_status`](04-status-reporting.md)) are byte-identical on both legs. This chapter covers the Printer ↔ Cloud leg, which a Printer needs for level 7 of [What a printer has to implement](README.md#what-a-printer-has-to-implement): pairing, the credential it ends up with, the command session, status checkpoints, failure handling and the end of a pairing. The Slicer ↔ Cloud leg is in [Cloud relay: client side](10-cloud-client.md).

## What a Printer must do

1. MUST redeem the owner's pairing code with one `POST /register`, then persist `api_url`, `connector_id`, `connector_token` and `printer_id` together before the first connect, and MUST NOT log the token ([Pairing](#pairing), [Identities and credentials](#identities-and-credentials)).
2. SHOULD, when already paired, `verify` the old pairing before redeeming a new code, and refuse the new code unless the old pairing is gone or the owner forces the re-pair ([Re-pairing an already paired Printer](#re-pairing-an-already-paired-printer)).
3. MUST send the connector token as a Bearer credential on every connector route except `register`, and MUST treat only `401 CONNECTOR_UNKNOWN` and `403 CONNECTOR_REVOKED` as evidence that the pairing is gone ([Connector authentication](#connector-authentication)).
4. MUST hold one MQTT 3.1.1 session over the `/mqtt` WebSocket: CONNECT with clean session within 30 s, subscribe to `device/{printer_id}/request` right after CONNACK, and publish only to `device/{printer_id}/report` ([The command session](#the-command-session)).
5. MUST execute every command, except one a deadline-capable Printer receives after its `deadline_ms`, which it refuses with errno `-19` ([Command deadline](10-cloud-client.md#command-deadline)), and echo it with its namespace and `sequence_id` unchanged, with no duplicate suppression, and keep `result` and Cloud-minted `sequence_id`s out of `push_status` reports ([Commands the Printer receives](#commands-the-printer-receives)).
6. MUST, when it sets `hibernate` in its capability map, start every session awake, honour every `pushing.hibernate` and `pushing.awake` that arrives on a session, whatever band its `sequence_id` is in, publish no snapshot of its own on `pushing.awake`, and answer every `pushing.pushall`, awake or hibernating ([Hibernation](#hibernation)).
7. SHOULD, while awake, publish on the report topic at least every 10 s, an empty diff with no `sequence_id` when nothing else went out, and SHOULD publish no other `push_status` reports while hibernating ([Hibernation](#hibernation)).
8. MAY stream its firmware console as `event.console.output`; one that advertises `console_stream` MUST also set `hibernate`, MUST stream only from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`, MUST start with a backlog, and MUST keep to the batch and rate limits ([Console stream](#console-stream)).
9. MUST keep every MQTT packet's remaining length under 64 KiB ([Report size](#report-size)).
10. MUST send something at least every 420 s, and SHOULD send `{"type":"ping"}` every 120 s ([Keepalive and liveness](#keepalive-and-liveness)).
11. SHOULD reconnect after any close with jittered exponential backoff, and MUST NOT redial before a `Retry-After` ([Reconnection](#reconnection)).
12. SHOULD route both the HTTPS calls and the WebSocket dials through the configured proxy, when there is one ([Proxies](#proxies)).
13. SHOULD post an `orca.printer_state.v1` status checkpoint on every change of `job.state`, and otherwise at least every 15 min; MUST post transitions in order and unmerged ([Status checkpoints](#status-checkpoints)).
14. MAY post the connector capability map when it changes; it decides which Cloud features are offered ([Capabilities](#capabilities)).
15. SHOULD clear the pairing by itself only after 24 h of watched definitive rejections confirmed by `verify`, and SHOULD call `unpair` after a factory reset ([Ending a pairing](#ending-a-pairing)).
16. MAY carry the file API through the Cloud; one that lists `file_api` MUST answer each `api.request` with one `api.response`, and send the bytes of a download or an upload over `body_url` under the part rules ([File API frames](#file-api-frames)).

## Overview

All Printer calls go to the Cloud's API base URL, written `{api_url}` below (for example `https://api.example.com`). Every connector route lives under `{api_url}/api/v1/printer-connectors`. The production Cloud's API base URL is `https://api.orcaslicer.com`; a Printer SHOULD use it as its default `api_url` and let the owner change it.

| Route | Method | Credential | Purpose | Printer support |
|---|---|---|---|---|
| `/register` | POST | Pairing code (in the body) | Redeem a pairing code; obtain printer id, connector id and token | Required |
| `/{connector_id}/mqtt` | GET, WebSocket upgrade | Connector token | Command session: MQTT 3.1.1 over WebSocket | Required |
| `/{connector_id}/status` | POST | Connector token | Durable status checkpoint (`orca.printer_state.v1`) | Required for the Cloud's printer list, events and notifications |
| `/{connector_id}/capabilities` | POST | Connector token | Replace the advertised capability map | Optional |
| `/{connector_id}/verify` | GET | Connector token | Read-only check that the stored pairing is live | Recommended |
| `/{connector_id}/unpair` | POST | Connector token | The Printer drops its pairing (factory reset) | Recommended |
| `/{connector_id}/camera` | GET, WebSocket upgrade | Connector token | Camera WebRTC signaling | Optional ([Printer side: signaling transports](08-camera.md#printer-side-signaling-transports)) |
| The `body_url` of an `api.request` | PUT, GET | Its own, carried in the URL | The bytes of a file route the Cloud carries | With `file_api` ([File API frames](#file-api-frames)) |

Every route answers errors with the same JSON envelope. A validation failure may add `"details": [{"field": "...", "issue": "..."}]` inside `error`.

```json
{ "error": { "code": "CONNECTOR_UNKNOWN", "message": "Printer connector no longer exists; re-pair to reconnect." } }
```

A Printer is usable from a Cloud client once it implements `register`, the `/mqtt` session (subscribe, echo every command, ping, backoff, credential classification) and the command catalogue of the other chapters. The Cloud's printer list and events also need status checkpoints in `orca.printer_state.v1` with at least `job.state` ([Status checkpoints](#status-checkpoints)). The print history lives on the Printer, and clients read it with [`info.get_print_history`](05-commands.md#infoget_print_history).

The Cloud is a hosted service; its limits (rate budgets, deadlines, `Retry-After` ranges) are operational values that can change. A Printer SHOULD follow `Retry-After` and the close codes it receives rather than hard-code them, and keep its own cadences (ping, redial) well inside the documented deadlines.

## Connector lifecycle

A Printer's pairing goes through the states below. The transitions are defined in [Pairing](#pairing), [Re-pairing an already paired Printer](#re-pairing-an-already-paired-printer), [Reconnection](#reconnection), [Connector authentication](#connector-authentication), [Self-deauth](#self-deauth) and [Unpair (factory reset)](#unpair-factory-reset).

```mermaid
stateDiagram-v2
    [*] --> Unpaired
    state "Pairing (register in flight)" as Pairing
    state "Re-pair check (verify the old pairing)" as RePair
    state "Self-deauthorised (credentials cleared, Cloud access off)" as SelfDeauth
    state Paired {
        state "Connected (session up, or redialing with backoff)" as Connected
        state "Rejected (definitive credential failures, slow retry)" as Rejected
        [*] --> Connected
        Connected --> Connected: close, network error, 410 or 5xx
        Connected --> Rejected: upgrade answered 401 CONNECTOR_UNKNOWN or 403 CONNECTOR_REVOKED
        Rejected --> Connected: session established, checkpoint accepted or verify 200
    }
    Unpaired --> Pairing: owner enters a pairing code, POST /register
    Pairing --> Pairing: 429 or 503, retry the same code after Retry-After
    Pairing --> Unpaired: 400, 403, 409 or 413, stop and show the message
    Pairing --> Paired: 201, credentials persisted
    Paired --> SelfDeauth: Rejected for 24 h of watched time, confirmed by verify
    Paired --> RePair: owner enters a new pairing code
    RePair --> Paired: verify 200 or inconclusive, re-pair refused
    RePair --> Pairing: verify answers CONNECTOR_UNKNOWN or CONNECTOR_REVOKED, or the owner forces the re-pair
    Paired --> Unpaired: factory reset, then POST /unpair
    SelfDeauth --> Pairing: owner enters a pairing code
```

## Identities and credentials

| Identifier | Format | Issued by | Used for |
|---|---|---|---|
| Pairing code | 16 hex digits shown as `XXXX-XXXX-XXXX-XXXX`; case and any non-alphanumeric characters are ignored | Cloud, to the signed-in owner | One-time proof that the owner wants this Printer in their account |
| `printer_id` | UUID | Cloud, at registration | The id segment of the Cloud MQTT topics (`device/{printer_id}/...`); the id Slicers use for this Printer on the Cloud leg |
| `connector_id` | UUID | Cloud, at registration | Path segment of every connector route |
| Connector token | `oconn_` followed by 64 lowercase hex characters | Cloud, at registration (returned once) | `Authorization: Bearer` credential on every connector route |
| LAN device id | Printer-defined | Printer | LAN discovery and LAN topics only; plays no part in pairing or Cloud topics, is unrelated to `printer_id` and survives every pairing change |

A Printer MUST persist `api_url`, `connector_id`, `connector_token` and `printer_id` together and durably before it first connects, MUST NOT log the token, and SHOULD keep it readable only by the service that uses it.

The Cloud does not identify a Printer by hardware (serial number, MAC). A printer exists in the Cloud only as the record a pairing created, and the connector token is the sole proof that a device holds that pairing. The token has no expiry and no refresh: it is valid until the pairing ends (the printer is removed, the connector is revoked, or the Printer unpairs). It is returned once and can never be read back, so a lost token means a new pairing.

## Pairing

The owner obtains a pairing code from a Cloud client ([Pairing a printer](10-cloud-client.md#pairing-a-printer)); the Printer finishes pairing with one unauthenticated HTTP call.

1. A client mints a pairing code for the signed-in owner (`POST /api/v1/printers/pairing-codes`) and shows it.
2. The owner enters the code on the Printer, through whatever the Printer offers (its own screen, a local web page).
3. The Printer calls `register` with the code. The Cloud claims the code atomically, creates the printer record in the owner's account, creates a connector for it and returns the credentials.
4. The client polls the code's status until it reads `claimed`.

```mermaid
sequenceDiagram
    participant User
    participant Cloud
    participant Printer
    User->>Cloud: request a pairing code (through a client)
    Cloud-->>User: pairing code A1B2-C3D4-E5F6-0718, expires_at
    User->>Printer: enter the code
    Printer->>Cloud: POST /api/v1/printer-connectors/register {pairing_code, ...}
    Cloud-->>Printer: 201 {printer, connector, connector_token}
    Printer->>Printer: persist api_url, connector_id, token, printer_id
    loop until claimed or expired
        User->>Cloud: pairing code status
        Cloud-->>User: pending / claimed (printer_id) / expired
    end
    Printer->>Cloud: GET /api/v1/printer-connectors/{connector_id}/mqtt (WebSocket)
```

### Pairing codes

A code is valid for 600 s by default (a client may ask for 60 to 1800 s, [Pairing a printer](10-cloud-client.md#pairing-a-printer)) and redeems into exactly one printer, even when several registrations race on it. A registration that is still in flight when the code expires is honoured. The Cloud enforces, per owner account: at most 100 printers, and at most 20 live (unclaimed, unexpired) codes. The Printer treats the code as an opaque string and sends it as typed.

### Register request

```http
POST /api/v1/printer-connectors/register HTTP/1.1
Host: api.example.com
Content-Type: application/json
Accept: application/json

{
  "pairing_code": "A1B2-C3D4-E5F6-0718",
  "device_name": "Voron 2.4",
  "model_id": "voron-24",
  "connector_name": "Example Connector",
  "capabilities": { "status": true, "commands": true, "camera": false, "status_snapshot": true, "normalized_state_schema": "orca.printer_state.v1" }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `pairing_code` | string | yes | The code as entered; 7 to 32 characters after trimming. |
| `device_name` | string | no | The Printer's own model name (1 to 120 chars), for example `Voron 2.4`. Becomes the printer's model when the pairing code carries none, and its name when the code carries no name. It is shown to the owner to resolve a mismatch. A Printer SHOULD send the model name it shows to its owner. It is not the LAN `device_name` of [Device identity](01-discovery.md#device-identity), which is the owner's display name for the printer: the two fields share a name and carry different things. |
| `model_id` | string | no | The Printer's own model id (1 to 120 chars), paired with `device_name`. A Printer SHOULD send the same `model_id` it reports in discovery ([Device identity](01-discovery.md#device-identity)). |
| `capabilities` | object | no | Initial capability map (see [Capabilities](#capabilities)); no key is required. |
| `previous_connector_id` | string (UUID) | no | On a forced re-pair: the connector id of the pairing being replaced. |
| `previous_connector_token` | string | no | On a forced re-pair: that pairing's token (8 to 200 chars). |
| `connector_name` | string | no | Name of the connector (1 to 120 chars), stored and returned as `connector.name` and shown in the owner's printer list. When absent the Cloud gives the connector a default name of its own, so a Printer SHOULD send the name of its own firmware or connector. It is the only field the Cloud shows that names the implementation. |

The body is limited to 16 KiB. Unknown keys are ignored.

### Register response

`201 Created`. The example shows the fields a Printer can use; both objects carry further owner and account fields.

```json
{
  "printer": {
    "id": "11111111-1111-4111-8111-111111111111",
    "name": "Workshop Voron",
    "model": "Voron 2.4",
    "model_id": "voron-24",
    "connection_type": "remote_connector",
    "created_time": 1800000000,
    "updated_time": 1800000000
  },
  "connector": {
    "id": "22222222-2222-4222-8222-222222222222",
    "printer_id": "11111111-1111-4111-8111-111111111111",
    "name": "Example Connector",
    "capabilities": { "status": true, "commands": true, "camera": false, "status_snapshot": true, "normalized_state_schema": "orca.printer_state.v1" },
    "last_seen_time": null,
    "revoked_time": null,
    "created_time": 1800000000,
    "updated_time": 1800000000
  },
  "connector_token": "<connector-token>"
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `printer.id` | string (UUID) | yes | The `printer_id`. A Printer MUST fail pairing if it is missing. |
| `printer.name` | string | yes | The name the Cloud gave the printer record: the name the pairing code carries, else the Printer's `device_name`, else a placeholder. A Printer that has a name of its own keeps it. |
| `printer.model`, `printer.model_id` | string or null | yes | Model resolved at claim: the model the pairing code carries, else the Printer's `device_name`/`model_id`, else null. A Printer MAY adopt them as its display model. |
| `connector.id` | string (UUID) | yes | The `connector_id`. |
| `connector_token` | string | yes | The connector token. Returned only in this response. |
| other fields | various | — | Owner and account fields; a Printer MUST ignore fields it does not use. |

### Register errors and retries

A registration can take tens of seconds on a slow backend, and giving up early can burn the code (the claim may land after the client stopped waiting), so a Printer SHOULD wait at least 45 s for the response. Errors:

| Status | `error.code` | Meaning | Printer action |
|---|---|---|---|
| 400 | `PAIRING_CODE_INVALID` | Unknown, expired or already claimed code | Stop; ask for a new code |
| 400 | `VALIDATION_ERROR` | Malformed body | Stop |
| 403 | `PRINTERS_BETA_REQUIRED` | The owner's account may not pair printers; nothing was created and the code was handed back, so it stays usable until it expires | Stop and show the message |
| 409 | `PRINTER_LIMIT_REACHED` | The owner already has 100 printers; the code stays usable until it expires | Stop and show the message |
| 413 | `PAYLOAD_TOO_LARGE` | Body over 16 KiB | Stop |
| 429 | `RATE_LIMITED` | More than 30 registrations per minute from this client network (IPv4 address, or IPv6 /48); `Retry-After: 60` | Retry with the same code after `Retry-After` |
| 503 | `PRINTER_SHARD_UNAVAILABLE` | Nothing was created and the code was handed back | Retry with the same code after `Retry-After` |
| 503 | `TEMPORARILY_UNAVAILABLE`, `MAINTENANCE_MODE` | Backend unreachable | Retry with the same code after `Retry-After` |

Connector-route 503 answers carry `Retry-After` as a random whole number of seconds from 15 to 45. A 429 and a `MAINTENANCE_MODE` 503 are answered before the code is looked at, and `PRINTER_SHARD_UNAVAILABLE` always hands the code back. Because the claim is atomic, a retry can never create a second printer; after a `TEMPORARILY_UNAVAILABLE` 503 or a 500 the code may stay claimed, and the retry then answers `PAIRING_CODE_INVALID`.

### Re-pairing an already paired Printer

The Cloud does not stop a device that is already paired from being paired into another account: one account per Printer is the Printer's responsibility. A Printer that already holds a pairing SHOULD, before redeeming a new code:

1. Call [`verify`](#verify) at the `api_url` it is paired with (not the `api_url` of the new pairing: another Cloud environment does not know the connector and always answers `CONNECTOR_UNKNOWN`).
2. On `401 CONNECTOR_UNKNOWN` or `403 CONNECTOR_REVOKED`, clear the old pairing and pair normally.
3. On `200`, or on any inconclusive answer (network error, 5xx, bare `401 UNAUTHORIZED`), refuse unless the user explicitly forces the re-pair.

A forced re-pair SHOULD send the old credentials as `previous_connector_id` and `previous_connector_token`. The Cloud checks them against the old pairing; when they match a live (unrevoked) connector of another printer, it marks the old printer record as re-paired elsewhere (`orphaned_reason: "repaired"`), revokes the old connector and closes its live sockets with `4410`. Unverifiable values are ignored, so the fields cannot orphan someone else's printer.

## Connector authentication

Every connector route except `register` authenticates with the connector token:

```http
Authorization: Bearer <connector-token>
```

The Cloud checks the token's shape first, then checks the token against the pairing on every request (nothing is cached), so a removal or revocation takes effect on the very next request.

A Printer MUST only treat `CONNECTOR_UNKNOWN` and `CONNECTOR_REVOKED` as evidence that its pairing is gone, and SHOULD NOT clear a pairing on a single such answer (see [Self-deauth](#self-deauth)). While its token is rejected, a Printer SHOULD hold its status checkpoints until the next slow retry instead of sending requests that are certain to fail.

The answers below apply to every token-authenticated route, HTTP call and WebSocket upgrade alike. The waits they lead to are in [Reconnection](#reconnection).

<details>
<summary>Every answer to a token-authenticated request (10 statuses)</summary>

| Status | `error.code` | Meaning | Classification | Printer action |
|---|---|---|---|---|
| 2xx / 101 | — | Accepted | Success | Reset backoff after a healthy session; ends any rejection window |
| 401 | `UNAUTHORIZED` | Token missing or not shaped `oconn_` + 64 lowercase hex; also any 401 without the Cloud's envelope (a proxy) | Credential failure, ambiguous | Slow retry; never clear the pairing |
| 401 | `CONNECTOR_UNKNOWN` | No connector matches this id and token: the printer was removed, or the device re-paired elsewhere | Credential failure, definitive | Slow retry; counts toward self-deauth |
| 403 | `CONNECTOR_REVOKED` | The connector was revoked (forced re-pair elsewhere, or `unpair`) | Credential failure, definitive | Slow retry; counts toward self-deauth |
| 403 | anything else, or no JSON envelope | A route-specific refusal or a CDN or firewall page | Transient | Normal backoff; never a credential failure |
| 404 | `NOT_FOUND` | The connector id in the path is not a UUID | Configuration error | Normal backoff |
| 410 | `PRINTER_GONE` | WebSocket upgrades only: the printer was removed or the connector revoked within the last 60 s and this upgrade raced the close | Transient | Redial with normal backoff; the next answer is authoritative |
| 426 | `WEBSOCKET_REQUIRED` | A plain GET reached a WebSocket route | — | Fix the request |
| 429 | `RATE_LIMITED` | More than 30 upgrades per minute for this connector and socket type; `Retry-After: 60` | Slow-down | Wait at least `Retry-After` |
| 503 | `TEMPORARILY_UNAVAILABLE`, `SHARD_FULL`, `CONNECTOR_SESSIONS_CLOSING`, `PRINTER_RELAY_NOT_CONFIGURED`, `MAINTENANCE_MODE` | Busy or degraded; `Retry-After` is 15 to 45 s | Slow-down | Wait at least `Retry-After` |

</details>

## The command session

The command session is one WebSocket per Printer that carries MQTT 3.1.1 packets in binary frames and a few JSON control messages in text frames.

### Endpoint and upgrade

The URL is `{api_url}` with `http` replaced by `ws` and `https` by `wss`, followed by `/api/v1/printer-connectors/{connector_id}/mqtt`; any query string or fragment of `{api_url}` is dropped.

The Cloud echoes `Sec-WebSocket-Protocol: mqtt` when it is offered; a Printer SHOULD offer it. Authentication happens here, at the upgrade: MQTT username and password are ignored. A refused upgrade answers with an HTTP status and the error envelope from [Connector authentication](#connector-authentication).

```http
GET /api/v1/printer-connectors/22222222-2222-4222-8222-222222222222/mqtt HTTP/1.1
Host: api.example.com
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Version: 13
Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==
Sec-WebSocket-Protocol: mqtt
Authorization: Bearer <connector-token>
```

```http
HTTP/1.1 101 Switching Protocols
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=
Sec-WebSocket-Protocol: mqtt
```

### Frames on the socket

| Frame type | Content | Direction |
|---|---|---|
| Binary | MQTT 3.1.1 bytes. A packet may span frames, but the Printer SHOULD write one whole packet per frame. | both |
| Text | One JSON object with a `type` field: `{"type":"ping"}`, `{"type":"pong"}`, the clock request `{"type":"clock"}` and its reply `{"type":"clock","server_ms":…}` ([Command deadline](10-cloud-client.md#command-deadline)), camera signaling (`camera.hello`, `camera.hello_ack` and the frames of the camera chapter), or the file API frames `api.request`, `api.response` and `api.cancel` ([File API frames](#file-api-frames)) | both |

Text frames never enter the MQTT byte stream. A peer MUST ignore a text frame whose `type` it does not understand. Before in-band camera signaling is negotiated, the Cloud drops every text frame from the Printer except `ping`, `pong`, `clock`, `camera.hello` and, from a Printer whose capability map lists `file_api`, `api.response`. Where the Cloud does not offer in-band camera signaling it leaves `camera.hello` unanswered, and the Printer uses the separate `/camera` socket.

### MQTT session rules

The Cloud terminates the MQTT session itself; it is a minimal broker for exactly one printer namespace.

| Item | Rule |
|---|---|
| Protocol | MQTT 3.1.1 (protocol name `MQTT`, level 4). Another name or level: CONNACK `0x01`, then close `1002`. A CONNECT that does not decode as 3.1.1 (for example MQTT 5 with properties) closes `1002` without a CONNACK. |
| First packet | MUST be CONNECT, at most 16 KiB, sent within 30 s of the upgrade. Otherwise close `4408` (late) or `1002` (not CONNECT, too large). A second CONNECT closes `1002`. |
| Clean session | MUST be 1. Otherwise CONNACK `0x02`, then close `1002`. CONNACK always reports session-present 0. |
| Client id | Not checked. |
| Username / password | Ignored. |
| Keep alive | Not enforced; liveness is the idle deadline below. |
| Last will | Optional. Topic MUST be inside `device/{printer_id}/` and payload at most 256 bytes, else close `4009`. Fires only on an abnormal close, never on DISCONNECT or replacement. |
| Packet size | Remaining length at most 64 KiB (65,536 bytes) after CONNECT. Larger: close `1002`. |
| Packets per frame | At most 64 decoded packets per WebSocket frame, else close `1002`. |
| Partial packet | A packet split across frames MUST complete within 30 s, else close `4408`. |
| Supported packets | CONNECT, PUBLISH (QoS 0 and 1), PUBACK, SUBSCRIBE, UNSUBSCRIBE, PINGREQ, DISCONNECT. QoS 2 closes `1002`; any other client packet closes `1002`. |
| Subscriptions | At most 4 filters, each at most 96 characters and inside `device/{printer_id}/` (wildcards allowed there). Others get SUBACK `0x80`. Granted QoS is always 0. |
| Publishing | Only to `device/{printer_id}/report`, else close `4403`. QoS 1 is answered with PUBACK. The retain flag is ignored; the Cloud keeps no retained messages. |
| Inbound rate | At most 600 units per 10 s window, where each frame (text or binary, pings included) costs 1 and each extra packet (or extra SUBSCRIBE/UNSUBSCRIBE filter) in it costs 1 more. Over budget: close `4429`. In-band camera frames have a separate budget of 200 per 10 s, and `api.response` frames one of 100 per 10 s; over either, frames are dropped and the session stays up. |
| Sessions per printer | One. A newly accepted `/mqtt` upgrade for the same printer (before its CONNECT) closes the previous socket with `4000`; the replaced session's will does not fire and no offline event is recorded. |

### Topics

| Topic | Direction | QoS | Content |
|---|---|---|---|
| `device/{printer_id}/request` | Cloud → Printer | 0 | Namespace-wrapped commands, exactly as on the LAN request topic |
| `device/{printer_id}/report` | Printer → Cloud | 0 or 1 | Command echoes and `print.push_status` reports, exactly as on the LAN report topic |

`{printer_id}` is the Cloud printer UUID, not the LAN device id. A Printer need not publish `event` messages on this leg: the Cloud relays them to watching clients like any status and derives nothing from them, since presence comes from the session itself. The Cloud sends commands as QoS 0 with no redelivery: a command sent while the Printer's session is down or not yet subscribed never reaches it (see [What the Cloud derives from the Printer](#what-the-cloud-derives-from-the-printer) for what the sending client sees).

### Connecting

A Printer MUST subscribe to its request topic immediately after CONNACK. The Cloud counts a Printer as online from CONNACK, but cannot deliver to it until the subscription exists: client commands sent in between are lost (a Cloud round trip fails at once with `504 CONNECTOR_TIMEOUT`). Right after the SUBACK of the first SUBSCRIBE that covers the request topic, the Cloud publishes, in this order, the owner's update policy (`system.set_update_policy` without `channel`, which keeps the Printer's own channel, plus any settings change left undelivered by a session that dropped moments earlier) and, to a Printer whose capability map sets `hibernate`, the hibernation state (`pushing.hibernate` or `pushing.awake`, [Hibernation](#hibernation)). A later SUBSCRIBE in the same session triggers neither again. A Printer that does not implement `set_update_policy` answers it with the standard unsupported-command fail echo, as every command it does not implement ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)).

```mermaid
sequenceDiagram
    participant Printer
    participant Cloud
    Printer->>Cloud: GET .../{connector_id}/mqtt (Upgrade, Bearer token, subprotocol mqtt)
    Cloud-->>Printer: 101 Switching Protocols (Sec-WebSocket-Protocol: mqtt)
    Printer->>Cloud: CONNECT (MQTT 3.1.1, clean session)
    Cloud-->>Printer: CONNACK 0x00
    Note over Cloud: printer is online
    Printer->>Cloud: SUBSCRIBE device/{printer_id}/request
    Cloud-->>Printer: SUBACK 0x00
    Cloud->>Printer: PUBLISH request: system.set_update_policy
    Cloud->>Printer: PUBLISH request: pushing.hibernate or pushing.awake
    Printer->>Cloud: PUBLISH report: echoes
    opt someone watches
        Cloud->>Printer: PUBLISH request: pushing.pushall
        Printer->>Cloud: PUBLISH report: full push_status (msg 0)
    end
    opt camera enabled, or file_api listed
        Printer->>Cloud: text {"type":"camera.hello","versions":[1]}
        Cloud-->>Printer: text {"type":"camera.hello_ack","version":1} (only where in-band signaling is offered)
    end
    opt capability map changed
        Printer->>Cloud: POST .../{connector_id}/capabilities
        Cloud-->>Printer: 200 {"ok":true}
    end
    loop every 120 s
        Printer->>Cloud: text {"type":"ping"}
        Cloud-->>Printer: text {"type":"pong"}
    end
```

The same exchange at MQTT level:

```text
C->S  CONNECT   protocol "MQTT" level 4, flags 0x02 (clean session), keep alive 0,
                client id "22222222-2222-4222-8222-222222222222", no will, no username/password
S->C  CONNACK   session present 0, return code 0x00
C->S  SUBSCRIBE packet id 1, filter "device/11111111-1111-4111-8111-111111111111/request" QoS 0
S->C  SUBACK    packet id 1, [0x00]
S->C  PUBLISH   QoS 0 "device/11111111-1111-4111-8111-111111111111/request"
                {"system":{"command":"set_update_policy","sequence_id":"2000000417","enabled":false}}
S->C  PUBLISH   QoS 0 "device/11111111-1111-4111-8111-111111111111/request"
                {"pushing":{"command":"hibernate","sequence_id":"90001"}}
C->S  PUBLISH   QoS 1 packet id 2 "device/11111111-1111-4111-8111-111111111111/report"
                {"system":{"command":"set_update_policy","sequence_id":"2000000417","result":"success","errno":0}}
S->C  PUBACK    packet id 2
```

### Commands the Printer receives

The request topic carries the same command frames as the LAN, relayed verbatim from Slicers and other Cloud clients (payload up to 32 KiB), plus commands the Cloud itself originates. The Cloud adds a Cloud-minted `sequence_id` only to a REST command that lacks one; a command published by an MQTT client is relayed as sent, except for the top-level `deadline_ms` the Cloud adds on a socket that sent the clock request ([Command deadline](10-cloud-client.md#command-deadline)), so a frame without `sequence_id` can arrive. The Printer drops it without a reply, as on the LAN ([Malformed requests](03-message-envelope.md#malformed-requests)). It handles every other command as defined in the [envelope](03-message-envelope.md) and [command](05-commands.md) chapters and MUST publish each echo on the report topic.

| Command | Origin | Printer obligation |
|---|---|---|
| Any catalogue command (`print.pause`, `print.gcode_line`, `pushing.pushall`, `info.get_version`, `info.get_capabilities`, `system.get_access_code`, ...) | Slicers and Cloud clients, relayed verbatim | As on the LAN |
| `pushing.hibernate`, `pushing.awake` | Cloud only, from viewer demand, to a Printer whose capability map sets `hibernate`; the Cloud refuses them from clients | Required with the `hibernate` capability: see [Hibernation](#hibernation) |
| `system.set_update_policy` `{enabled: false, channel}` | Cloud: once per session after the request-topic SUBSCRIBE, without `channel`; with `channel` only when the owner changes the channel through the Cloud | Optional; else unsupported fail echo |
| `system.get_settings` | Cloud, on the owner's request | Optional; see [`system.get_settings`](05-commands.md#systemget_settings) |
| `upgrade.start` `{"module":"orcasonar"}` | Cloud, when the owner asks for an update | Optional; the Cloud relays `upgrade.start` only in exactly this shape |
| `print.project_file` with a signed download `url` | Cloud print jobs | [`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer) |
| `info.get_macros` | Cloud, to list the Printer's macros for its clients | Required with the capability `macros`: [`info.get_macros`](05-commands.md#infoget_macros) |
| `info.get_print_history` | Cloud clients, relayed verbatim, while a view shows the history | Required with the capability `print_history`: [`info.get_print_history`](05-commands.md#infoget_print_history) |

The Cloud correlates an echo with the request by namespace and `sequence_id`, so an echo MUST carry the request's namespace and its `sequence_id` string unchanged. `pushing.pushall` is the exception: the Cloud accepts any full `print.push_status` (`msg` 0) as its answer. Cloud round-trips wait 8 s by default and never more than 20 s for the echo (the REST `/commands` route waits the full 20 s, [Commands over REST](10-cloud-client.md#commands-over-rest)); an echo to a command an MQTT client published is delivered to that client only if it arrives within 60 s. An echo over the packet limit closes the session instead (see [Report size](#report-size)).

The Cloud classifies every report before fanning it out. A report that answers one of the Cloud's own pending round trips (same namespace and `sequence_id`) is consumed by it, unless it is a `print.push_status`. The Cloud MUST NOT take a `print.push_status` as the answer to a sequence-keyed request; a full `msg` 0 report may still answer `pushing.pushall`. A status report that answers a `pushall` still fans out. A report whose namespace body has a `result` field is a command echo; so is a report whose text contains `"result"` anywhere (as a key or a string value) and whose namespace body carries a `sequence_id` in the Cloud-minted band (2000000000–2899999999). An echo goes only to the client that sent that command and is never broadcast. Everything else is status and reaches every watching client. The exception is a `print.project_file` progress frame or reply for a print job the Cloud sent: the Cloud sends every watching client a frame of its own with only the command, the `sequence_id` and the progress or outcome fields, never the Printer's frame ([Print progress](10-cloud-client.md#print-progress)). A Printer therefore MUST NOT put a `result` field in `push_status` reports and MUST NOT stamp them with a `sequence_id` from the Cloud-minted band.

Commands reach the Printer with `sequence_id`s from the separate producer bands of [`sequence_id`](03-message-envelope.md#sequence_id): the Slicer's 20000–29999, the Cloud's own `pushing.hibernate`, `pushing.awake` and `pushing.pushall` in 90000–99999, the web dashboard's 1000000000–1899999999 and the Cloud-minted 2000000000–2899999999.

A Printer SHOULD number its own reports of state in the Printer band `30000`–`999999999` from one counter for both legs, leave `sequence_id` off its idle keep-alives, and MUST NOT use the Cloud-minted one ([`sequence_id`](03-message-envelope.md#sequence_id)). An idle keep-alive without a `sequence_id` matches no sequence-keyed pending request. Ids repeat within every band (the Cloud's own commands cycle through `90000`–`99999`, a Slicer wraps within its band and may reuse ids on every connection), and all Cloud clients share the Printer's one session, so a Printer suppresses no repeated request on the Cloud leg ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).

### Hibernation

`push_status` reports on the Cloud leg are demand-gated: the Cloud tells a Printer whose capability map sets `hibernate` ([Capabilities](#capabilities)) when nobody watches it and when someone does again. A Printer:

- MUST start every session awake;
- MUST honour every `pushing.hibernate` and `pushing.awake` that arrives on the session, whatever band its `sequence_id` is in, answering each with a success echo;
- MUST NOT publish a snapshot of its own on `pushing.awake`: it answers with the echo and goes on with its normal reports. Whoever needs a full frame sends `pushing.pushall`;
- SHOULD, while awake, publish on the report topic at least every 10 s whether or not anything changed, as on the LAN ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)); when nothing else has gone out, a diff that carries only `command`, `msg` and, optionally, `t_utc`, with no `sequence_id`, is enough. Only what the Cloud passes to every watcher counts toward the 10 s: status reports and events. A command echo reaches only the client that sent the command, or the Cloud itself ([Commands the Printer receives](#commands-the-printer-receives)), so it does not. A client treats a Printer as gone after 30 s without a message, on this leg as on the LAN;
- MUST answer every `pushing.pushall` with a full `print.push_status`, awake or hibernating: a REST `pushall` waits up to 20 s for any full report ([Commands over REST](10-cloud-client.md#commands-over-rest));
- SHOULD, while hibernating, publish no other `push_status` reports and no idle reports. A report the Printer was already publishing when `pushing.hibernate` arrived may follow its echo;
- MUST always publish command echoes, awake or hibernating;
- SHOULD apply the Cloud's commands in arrival order (a `hibernate` followed at once by an `awake` must end awake).

```json
{ "pushing": { "command": "hibernate", "sequence_id": "90003" } }
```

| Field | Type | Required | Description |
|---|---|---|---|
| `pushing.command` | string | yes | `hibernate` (nobody watches) or `awake` (someone does) |
| `pushing.sequence_id` | string | yes | Numeric string; 90000–99999 when the Cloud sends it |

The echo:

```json
{ "pushing": { "command": "hibernate", "sequence_id": "90003", "result": "success", "errno": 0 } }
```

The Cloud sends its current state, `pushing.hibernate` or `pushing.awake`, right after the SUBACK of every session whose SUBSCRIBE covers the request topic, and again whenever demand switches between none and some (demand: MQTT viewers subscribed to the report topic). It reads a capability map that the Printer posts during a session for that session: when a Printer's first `hibernate: true` arrives after the SUBACK, the Cloud sends the state then, even if demand has not changed. When the Cloud needs a full frame, for its live status view, after a watched Printer reconnects, or for a viewer on a subscribe-only session, it sends `pushing.pushall` and sends it again when no full frame arrives. Its own commands carry a `sequence_id` in `90000`–`99999`. A Printer that does not set `hibernate` receives neither command and publishes its reports whenever its session is up.

The two commands are the Cloud's. A client MUST NOT send `pushing.hibernate` or `pushing.awake`. The Cloud refuses them from clients and passes none on to the Printer: the REST command endpoint answers `400 VALIDATION_ERROR`, and a publish on a client's Cloud MQTT session is dropped and counts as a strike, as every refused publish does ([Status flow](10-cloud-client.md#status-flow)). That refusal is the only guard. The Printer checks only that the `sequence_id` is well formed, as for every command, and not which band it is in, because the band does not tell who sent a command: the Slicer's counter, for one, starts at 20000 and does not wrap, so a long session reaches the Cloud's band ([`sequence_id`](03-message-envelope.md#sequence_id)).

### Console stream

A `print.gcode_line` reply carries only the console lines of its own script, and only within the reply time ([`print.gcode_line`](05-commands.md#printgcode_line)). The optional console stream sends the Printer's whole firmware console to the Cloud while someone watches, as [`event.console.output`](05-commands.md#eventconsoleoutput) messages on the report topic. That section defines the message, its line objects and which lines it carries. A Printer that streams sets `console_stream` in its capability map ([Capabilities](#capabilities)) and in its manifest's `supported_features` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)). It also sets `hibernate`, without which the Cloud never sends the `pushing.awake` that starts the stream.

The stream follows [hibernation](#hibernation), but starts only on an explicit command: it starts with the Cloud's `pushing.awake` and stops with its `pushing.hibernate`, and the awake state a session starts in does not start it. A Printer that advertises `console_stream`:

- MUST NOT send `console.output` on this leg before the first Cloud `pushing.awake` of the session, or after a Cloud `pushing.hibernate` until the next Cloud `pushing.awake`;
- MUST, on a Cloud `pushing.awake` that starts the stream, after its echo, send a backlog of the most recent lines it holds, up to 100 and oldest first, then new lines as they arrive. A `pushing.awake` that repeats while the stream runs sends no backlog. The Printer SHOULD hold at least 100 lines;
- MUST keep to the batch, size and rate limits of [`event.console.output`](05-commands.md#eventconsoleoutput); those limits are the only reason it drops a line.

A `console.output` message carries no `sequence_id` and no `result`, so the Cloud treats it as status and relays it to every session subscribed to the report topic ([Commands the Printer receives](#commands-the-printer-receives)). At 8 KiB it stays far under the [report size](#report-size) limit, and at the rate above it costs at most 10 of the 600 units per 10 s of the session's inbound rate ([MQTT session rules](#mqtt-session-rules)).

The Cloud relays the messages and keeps no lines: a client that subscribes later sees only what the Printer sends from then on ([Console stream](10-cloud-client.md#console-stream)). The Cloud SHOULD NOT write console lines to durable storage.

### File API frames

The command socket carries the routes of the file API ([One file API at two addresses](07-files-and-print-jobs.md#one-file-api-at-two-addresses)) to a Printer whose capability map lists `file_api` ([Capabilities](#capabilities)). For each route a client calls at the Cloud's address, the Cloud sends one `api.request` text frame, and the Printer answers with one `api.response` text frame. Like every text frame, they never enter the MQTT byte stream. The Printer answers them with the handler that serves its LAN routes: the fields of a request are those of a `files` channel's first message ([File channels](08-camera.md#file-channels)), plus `type` and `id`.

A listing, answered inline:

```json
{"type":"api.request","id":"r7","method":"GET","path":"/files/list","query":{"root":"gcodes","path":""},"deadline_ms":1763031000000}
```

```json
{"type":"api.response","id":"r7","status":200,"body":{"root":"gcodes","path":"","entries":[],"truncated":false}}
```

A download, whose bytes the Printer then `PUT`s to `body_url`:

```json
{"type":"api.request","id":"r9","method":"GET","path":"/files/download","query":{"root":"timelapse","path":"2026-12-10_cube.mp4"},"body_url":"https://api.example.com/<transfer-path>?sig=<signature>","max_part_bytes":67108864}
```

```json
{"type":"api.response","id":"r9","status":200,"headers":{"content-type":"video/mp4","content-length":"48211337","etag":"\"<etag>\""}}
```

| `api.request` field | Type | Required | Description |
|---|---|---|---|
| `type` | string | yes | `api.request` |
| `id` | string | yes | The Cloud's id for the request. The answer and a cancel carry it. |
| `method` | string | yes | The route's method, `GET` or `POST` |
| `path` | string | yes | The route's path at the Printer's LAN address, such as `/files/list` |
| `query` | object | no | The route's query parameters, each a string |
| `headers` | object | no | The request headers the route reads, by lower-case name: `range`, `if-range` |
| `body` | object | no | The JSON body of a `POST` route |
| `body_url` | string | for a download or an upload | HTTPS URL for the bytes: the Printer `PUT`s a download there, or `GET`s an upload from it. It carries its own authorization, and the Printer uses it as given. |
| `max_part_bytes` | integer | with a download | The largest part the Printer may `PUT` |
| `deadline_ms` | integer | no | As on a command ([Command deadline](10-cloud-client.md#command-deadline)): the Printer does not act on a request that arrives after it |

| `api.response` field | Type | Required | Description |
|---|---|---|---|
| `type` | string | yes | `api.response` |
| `id` | string | yes | The request's `id` |
| `status` | integer | yes | The route's HTTP status |
| `headers` | object | no | Response headers, by lower-case name, such as `content-type`, `content-length`, `content-range`, `etag` and `retry-after` |
| `body` | object | no | A JSON answer |

- **Inline answers.** A JSON answer comes inline in `body`, and its frame is at most 64 KiB. No image or file ever does: the Cloud names a `body_url` for every download, a picture included, and for every upload.
- **Downloads.** The `api.response` comes first, and its headers give the total, `content-length` or the `content-range` of a range, so the Cloud knows the last byte. The Printer then `PUT`s the bytes to `body_url` in parts no larger than `max_part_bytes`, in order. Each part carries `Content-Range` in the file's own byte offsets, for the range the client asked or for the whole file, and a body exactly as long as that range. The Cloud refuses a part out of order or overlapping with `409`, and a part of another length with `400`, and the Printer then sends no more. When a part fails, or the file changes (its `ETag`), the Printer sends no more either.
- **Uploads.** The Cloud answers the client's `POST /files/uploads` itself, with a URL on its own storage, and sends the Printer one delivery request, at the commit: `POST /files/uploads/{upload_id}/commit` with `body` `{root, path, size}` and a `body_url` to `GET` the bytes from. The Printer stores them atomically, as for a LAN upload ([Uploading a file](07-files-and-print-jobs.md#uploading-a-file)), then answers `201`. The delivery request is idempotent by upload id: a `503` or `504` for it leaves the outcome unknown, so when the client repeats the commit and the Printer is reachable, the Cloud MUST send it again with the same upload id, and a Printer that already stored the file for that upload id answers `201` again for the same file and does not store it twice ([Uploading a file](07-files-and-print-jobs.md#uploading-a-file)). A commit the client repeats therefore reports the real outcome.
- **Cancel.** `{"type":"api.cancel","id":"r9"}` from the Cloud stops a running transfer: the Printer sends no more parts.
- **Busy.** A Printer busy with another transfer answers `503` with a `retry-after` header.

| Limit | Value |
|---|---|
| `api.response` frames | At most 100 per 10 s, outside the session's 600 units ([MQTT session rules](#mqtt-session-rules)). Over it they are dropped and the session stays up, as in-band camera frames are. |
| Requests the Cloud starts | At most 96 in any 10 s, and at most 4 in flight per Printer. The answers in any 10 s, to the requests started in it and the at most 4 already in flight, then never pass 100 when the Printer answers each request once. The Cloud keeps no queue: it answers a client request over either limit `429` with `Retry-After`, the seconds until a request may start, at least 1 ([File routes](10-cloud-client.md#file-routes)). |
| A request without an answer | The Cloud fails it, answering its client `504`, when 60 s pass with neither its `api.response` nor any traffic on its `body_url`, so an answer dropped over the budget ends there too. A request still unanswered when the session ends fails, and the Cloud answers its client `503`. |
| A stalled download | When a part is refused, when no bytes arrive for 30 s after the `api.response` or between parts, or when the Printer's session ends, the Cloud ends the client's response short, since a `200` or `206` already begun cannot change its status, and drops the request. The client resumes with `Range` and `If-Range` ([File routes](10-cloud-client.md#file-routes)). |

### Report size

The Cloud closes the socket with `1002` on any packet whose MQTT remaining length (topic, packet id and payload) exceeds 64 KiB, which takes the Printer offline until it reconnects. A Printer MUST keep every report under that limit. [Size limits](03-message-envelope.md#size-limits) says what it sends instead of a reply that would not fit.

### Keepalive and liveness

A Printer MUST send something at least every 420 s and SHOULD send a ping every 120 s. The Cloud answers every ping at once, but sends an unwatched Printer nothing else, so a pong is the Printer's only sign of a live link: it SHOULD treat the link as dead and reconnect when no frame, a pong included, has arrived for 360 s (three ping intervals), and SHOULD bound every socket read and write so a half-open connection cannot stall it. The 10 s report rule of the LAN applies on this leg only while the Printer is awake ([Hibernation](#hibernation)); while it hibernates, the ping alone keeps the link alive.

| Item | Value |
|---|---|
| Ping | Text frame, exactly `{"type":"ping"}` |
| Pong | Text frame, exactly `{"type":"pong"}`, answered by the Cloud |
| MQTT PINGREQ | Also answered (PINGRESP); either keeps the session alive |
| Idle deadline | A `/mqtt` socket that sends nothing for 420 s is closed `4408` (checked every 30 s). Any inbound frame counts as activity. |

### Close codes

A Printer SHOULD reconnect after any close, including an abnormal one (1006), using the backoff of [Reconnection](#reconnection). After `4410` the next upgrade answer is authoritative: `401 CONNECTOR_UNKNOWN` or `403 CONNECTOR_REVOKED` means the pairing is gone.

<details>
<summary>Close codes the Cloud sends (8 codes)</summary>

| Code | Meaning |
|---|---|
| 1000 | The Printer sent DISCONNECT |
| 1002 | MQTT protocol error (malformed or oversized packet, wrong first packet, QoS 2, unsupported packet) |
| 4000 | Replaced by a newer session of the same printer |
| 4009 | Session state over relay limits (last will too large or outside the namespace, or more than 16 MiB of incomplete MQTT packets held for the printer, the relay buffer budget) |
| 4403 | Publish to a topic the session may not use |
| 4408 | Deadline missed: CONNECT, partial packet, or idle |
| 4410 | Printer removed or connector revoked |
| 4429 | Inbound message rate limit exceeded |

</details>

### Reconnection

A Printer MUST NOT redial sooner than a server `Retry-After` and MUST add jitter to every wait: a Cloud deployment drops every connected Printer at once, and synchronized redials are refused. The Cloud refuses more than 30 upgrades per minute per connector and socket type.

| Last outcome | Wait before the next dial |
|---|---|
| Dial, handshake or CONNECT failed, or the session lasted under 60 s | Exponential: 1, 2, 4, 8, 16, 32 s, then 32 s; each wait drawn uniformly from [d/2, d) |
| Session lasted 60 s or more, then dropped | Backoff resets; first wait uniform in [1 s, 45 s) |
| Credential failure (any 401, or 403 `CONNECTOR_REVOKED`) | Uniform in [150 s, 300 s); the exponential backoff is left unchanged |
| 429 or 503 with `Retry-After` R | Never less than R; uniform in [R, 1.5 R), the extra capped at 5 min. R is clamped to [1 s, 10 min]; a 429 without `Retry-After` counts as 60 s |
| 410 `PRINTER_GONE`, other 4xx, 5xx without `Retry-After`, network error | The exponential backoff |

```mermaid
sequenceDiagram
    participant Printer
    participant Cloud
    Printer->>Cloud: GET .../mqtt (upgrade)
    alt 101 and session lives >= 60 s, then drops
        Printer->>Printer: wait uniform [1 s, 45 s), reset backoff
    else 401 / 403 CONNECTOR_REVOKED
        Cloud-->>Printer: 401 {"error":{"code":"CONNECTOR_UNKNOWN"}}
        Printer->>Printer: wait uniform [150 s, 300 s), record definitive rejection
    else 429 / 503 with Retry-After R
        Cloud-->>Printer: 503 TEMPORARILY_UNAVAILABLE, Retry-After: 27
        Printer->>Printer: wait uniform [R, 1.5 R)
    else network error, 410, other failure
        Printer->>Printer: wait jittered 1, 2, 4 ... 32 s
    end
    Printer->>Cloud: GET .../mqtt (redial)
```

### Proxies

A Printer whose only egress is an HTTP proxy SHOULD route both its HTTPS calls and its WebSocket dials through the proxy given by `HTTPS_PROXY`, `HTTP_PROXY` and `NO_PROXY`. A Printer that routes only its HTTP calls pairs and posts status successfully but never connects its session.

## Status checkpoints

For a Printer that sets `hibernate`, the command session carries live status from the start of each session and then only while someone watches ([Hibernation](#hibernation)); for one that does not, whenever the session is up. The Cloud's durable view of the printer (printer list, events, notifications) comes from status checkpoints the Printer posts over HTTP. The Cloud keeps no print history: the Printer keeps it, and clients read it with [`info.get_print_history`](05-commands.md#infoget_print_history).

```http
POST /api/v1/printer-connectors/22222222-2222-4222-8222-222222222222/status HTTP/1.1
Host: api.example.com
Authorization: Bearer <connector-token>
Content-Type: application/json
Accept: application/json
```

```json
{
  "status": {
    "schema": "orca.printer_state.v1",
    "sequence": 30412,
    "observed_at": 1800000005,
    "connection": { "state": "printing", "message": "Printer is ready" },
    "temperatures": {
      "extruder": { "actual": 218.4, "target": 220 },
      "heater_bed": { "actual": 59.8, "target": 60 }
    },
    "job": {
      "state": "printing",
      "file_name": "benchy.gcode",
      "progress": 0.42,
      "elapsed_seconds": 1260,
      "remaining_seconds": 1740,
      "total_seconds": 3000
    },
    "file": { "name": "benchy.gcode", "path": "benchy.gcode" },
    "progress": 0.42,
    "fans": { "part_cooling": 1, "heatbreak": 1, "big_fan_1": 0, "big_fan_2": 0 },
    "motion": { "speed_factor": 1 },
    "health": { "issues": [] },
    "software": { "version": "1.4.2", "available_version": "1.4.3" }
  },
  "recorded_at": 1800000006
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `status` | object | yes | The normalized printer state. |
| `status.schema` | string | yes | Exactly `orca.printer_state.v1`; anything else is `400 VALIDATION_ERROR`. |
| `status.sequence` | integer ≥ 0 | no | Printer-side sequence of the state. |
| `status.observed_at` | integer ≥ 0 | no | Unix seconds when the state was observed. |
| `status.job.state` | string | yes, for events | `printing`, `paused`, `complete`, `cancelled`, `error` or `standby`. The Cloud derives job events from changes of this value. |
| `status.job.file_name` | string | no | Current or last job file; carried into events. |
| `status.job.progress` | number | no | 0.0 to 1.0. |
| `status.job.elapsed_seconds` | integer | no | Print time so far. |
| `status.job.remaining_seconds`, `status.job.total_seconds` | integer | no | Omit when unknown. |
| `status.errors` | array of `{code, message}` | no | Printer-reported errors; each new non-empty set raises a `printer.error` event. The Cloud reads no `print_error` or `hms`, so a Printer derives the list from its own error state, for example one entry with `code` set to `print_error` while that is a fault's code: positive and not the cancel code `0x0300400C` ([Print state machine](04-status-reporting.md#print-state-machine)). A cancel adds no entry. The Cloud checks no element shape. |
| `status.connection` | object `{state, message}` | no | `state`: `online`, `printing`, `paused` or `error` (a job-level state, not presence; see [Job and connection state](#job-and-connection-state)). `message`: short text for the owner. |
| `status.temperatures` | object | no | `extruder` (tool 0), `heater_bed` and optionally `chamber`, each `{actual, target}` in °C. Version 1.1 defines no key for further tools; a Printer MAY add them as `extruder1`, `extruder2`, …, which the Cloud stores as sent. |
| `status.camera` | object | no | The camera's orientation as the Printer reports it in `ipcam`: `flip_horizontal` (boolean), `flip_vertical` (boolean) and `rotation` (integer, `0`, `90`, `180` or `270`). A Printer with its camera enabled sends all three, the defaults included; a camera viewer applies them ([Camera orientation](08-camera.md#camera-orientation)). Other keys of the object are stored as sent. |
| `status.software` | object `{version, available_version}` | no | The Printer service's own update state. `version`: the running version. `available_version`: a newer release the owner can install with [`upgrade.start`](05-commands.md#upgradestart), present only while one is offered. The Cloud passes it to clients in the printer's `status_snapshot` ([List printers](10-cloud-client.md#list-printers)). A Printer that cannot update itself leaves the object out. A change of it alone need not post a checkpoint; it travels with the next one. |
| `status.health` | object `{issues}` | no | The Printer's own diagnostics. `issues` is an array of `{component, code, detail, hint, since}`: `component` (string, the part at fault), `code` (string, machine-readable), `detail` (string, a sentence for the owner), `hint` (string, optional, what the owner can do about it) and `since` (integer, Unix seconds when the issue began). It holds at most one issue per component, and `[]` when there is none. The Cloud shows each issue to the owner. |
| `status.system` | object | no | Host readings, for display only: `host_temp_c` (number, °C), `host_load` (number, 1-minute load average) and `mcu_load` (number, percent). |
| `status.device` | object | no | `{"extruder": …}`: the Printer's `device.extruder` as its status reports it ([Tool status](04-status-reporting.md#tool-status)). |
| `status.home_state` | string | no | The `home_state` its status reports ([`print.home`](05-commands.md#printhome)). |
| `status.ams`, `status.vir_slot`, `status.structure_hash`, `status.filament_state` | object, array, string, object | no | The slot group, as its status holds it. A checkpoint from a level-5 Printer carries the group whole under the rule of [The slot group](06-filament.md#the-slot-group): one that carries any of these keys carries all of them, `filament_state` from a Printer that reports inventory, and a reader replaces each key whole. Below level 5 a checkpoint may carry `structure_hash` alone. |
| other keys | any | no | Stored and shown as sent (for example `fans`, `motion`). |
| `recorded_at` | integer ≥ 0 | no | Unix seconds on the Printer's clock. Clamped by the Cloud to [now − 1 day, now + 5 min]; server time when absent. |

The body is limited to 64 KiB (`413 PAYLOAD_TOO_LARGE`). `200 OK` answers `{"status_snapshot": {...}}`, the stored record; a Printer needs nothing from it. After a `503` the Printer MUST re-send the snapshot after `Retry-After`. A snapshot and the events derived from it are stored together or not at all, so a re-send never duplicates or loses an event, also when the first attempt was stored after all. A `400` or `413` is permanent for that body: re-sending it unchanged fails again. The Printer SHOULD drop that body and post its current state instead, without holding back the checkpoints queued behind it.

### Job and connection state

A Printer derives `job.state` and `connection.state` from its `push_status` state:

| `gcode_state` | `job.state` | `connection.state` |
|---|---|---|
| `IDLE`, `PREPARE`, `SLICING` | `standby` | `online` |
| `RUNNING` | `printing` | `printing` |
| `PAUSE` | `paused` | `paused` |
| `FINISH` | `complete` | `online` |
| `FAILED` with `print_error` `0x0300400C` (50348044), the cancel code (cancelled by the user) | `cancelled` | `online` |
| `FAILED` with any other `print_error` (fault) | `error` | `error` |

`connection.state` is `error` whenever `print_error` is a fault's code, positive and not the cancel code, whatever the `gcode_state`.

A Printer SHOULD NOT bend `connection.state` to suit a client: presence is `relay.connector_online` ([List printers](10-cloud-client.md#list-printers)).

### Cadence and queueing

A Printer SHOULD post a checkpoint at once on every change of `job.state`, of `home_state`, of its health issues (`health.issues`), of a slot's contents in `ams` or `vir_slot`, of `structure_hash`, of its filament inventory (`filament_state.revision_hash`) and of its camera orientation (`camera`), and otherwise at least every 15 min (clients treat a stored checkpoint as up to about 15 minutes old). It MUST post transitions in order and MUST NOT merge them ([Derived events](#derived-events)); routine snapshots MAY collapse to the newest. On failure it SHOULD back off exponentially rather than retry on every state update.

### Derived events

The Cloud compares each snapshot with the previous one (the first snapshot of a printer derives nothing). `job.state` is compared after trimming and lower-casing:

| Previous `job.state` | Next `job.state` | Event |
|---|---|---|
| anything but `paused` | `printing` | `job.started` |
| `printing` with file A | `printing` with file B | `job.started` |
| `paused` | `printing` | `job.resumed` |
| `printing` | `paused` | `job.paused` |
| `printing` or `paused` | `complete` | `job.completed` |
| `printing` or `paused` | `cancelled` | `job.cancelled` |
| `printing` or `paused` | `error` | `job.failed` |
| anything else | `error` | `printer.error` |

Merging two transitions into one snapshot loses an event, and a cancelled print reported as `error` is recorded as a failure.

## Capabilities

A Printer MAY advertise a capability map at registration and replace it later. The Printer SHOULD post only when the map differs from the last one the Cloud accepted, so a mass reconnect costs one request per Printer instead of two.

```http
POST /api/v1/printer-connectors/22222222-2222-4222-8222-222222222222/capabilities HTTP/1.1
Host: api.example.com
Authorization: Bearer <connector-token>
Content-Type: application/json

{
  "capabilities": {
    "status": true,
    "commands": true,
    "camera": true,
    "status_snapshot": true,
    "normalized_state_schema": "orca.printer_state.v1",
    "file_api": true,
    "macros": true,
    "print_history": true,
    "hibernate": true,
    "camera_signaling_versions": [1]
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `capabilities` | object | yes | The whole map; it replaces the stored one. |
| `capabilities.file_api` | boolean | no | The Printer answers the file API through the Cloud, in [File API frames](#file-api-frames), and on the `files` channels of its WebRTC connections ([File channels](08-camera.md#file-channels)). The Cloud carries file routes, and a client offers its files, only when it is `true`. |
| `capabilities.camera` | boolean | no | With `camera` true, the Cloud hands camera viewers TURN relay credentials for the WebRTC path. |
| `capabilities.console_stream` | boolean | no | The Printer streams its console as [Console stream](#console-stream) defines, and sets `hibernate` too; the Cloud relays the lines to the relay sessions that watch the Printer ([Console stream](10-cloud-client.md#console-stream)). |
| `capabilities.macros` | boolean | no | The Printer answers [`info.get_macros`](05-commands.md#infoget_macros); the Cloud sends it only when it is `true`. |
| `capabilities.print_history` | boolean | no | The Printer answers [`info.get_print_history`](05-commands.md#infoget_print_history); a client reads the print history through the Cloud only when it is `true`. |
| `capabilities.hibernate` | boolean | no | The Printer implements [Hibernation](#hibernation). The Cloud sends `pushing.hibernate` and `pushing.awake` only to a Printer that sets it, and applies a map posted during a session to that session. |
| other keys | any | no | Stored as sent and not read. `status`, `commands`, `status_snapshot`, `normalized_state_schema` and `camera_signaling_versions` in the examples are such keys. |

No key is required. The Cloud checks only that `capabilities` is an object, and skips a post equal to the stored map. The body is limited to 16 KiB; `200 OK` answers `{"ok": true}`.

## Ending a pairing

A pairing ends in one of four ways. Only the Printer's own unpair tells the Cloud first; in every other case the Printer learns it from the answers to its requests.

| Trigger | Cloud action | What the Printer sees |
|---|---|---|
| Owner removes the printer (or deletes the account) | Printer record and connector deleted; live connector sockets closed `4410` | `401 CONNECTOR_UNKNOWN` on the next request (an upgrade that authenticated just before the removal may get `410 PRINTER_GONE` within the first 60 s) |
| Forced re-pair of the same device into a new pairing | Old connector revoked, old record marked `orphaned_reason: "repaired"`, sockets closed `4410` | `403 CONNECTOR_REVOKED` on the old credentials |
| Printer factory reset (`unpair`) | Record marked `orphaned_reason: "reset"`, connector revoked, sockets closed `4410` | The Printer has already dropped the credentials |
| Printer self-deauth | Nothing (the pairing is already gone) | — |

### Verify

`verify` is read-only and has no side effect beyond refreshing the connector's last-seen time. `200` means the pairing is live; `401 CONNECTOR_UNKNOWN` and `403 CONNECTOR_REVOKED` mean it is gone; anything else (network error, 5xx, bare `401 UNAUTHORIZED`) is inconclusive.

```http
GET /api/v1/printer-connectors/22222222-2222-4222-8222-222222222222/verify HTTP/1.1
Host: api.example.com
Authorization: Bearer <connector-token>
Accept: application/json
```

```json
{ "data": { "connector_id": "22222222-2222-4222-8222-222222222222", "printer_id": "11111111-1111-4111-8111-111111111111" } }
```

### Self-deauth

A Printer whose pairing was removed on the Cloud while it was powered on otherwise redials a dead token forever. A Printer SHOULD clear its pairing by itself, and SHOULD do so only when all of these hold (the long window keeps a Cloud fault that answers these codes by mistake from unpairing a fleet):

1. Its session upgrades have been answered with `401 CONNECTOR_UNKNOWN` or `403 CONNECTOR_REVOKED` over a run at least 24 hours long, both in wall-clock span and in watched time. Watched time adds, for each such rejection, the time since the previous one, capped at 10 min, so a clock jump or a printer powered off for days does not count as a day of redials.
2. Nothing succeeded during the run: an established session, an accepted status checkpoint or a `200` from `verify` ends it.
3. A fresh `verify` call, made after condition 1 is met, also answers `CONNECTOR_UNKNOWN` or `CONNECTOR_REVOKED`.

A bare `401 UNAUTHORIZED`, a non-envelope `403`, a `410`, a 5xx or a network error neither starts, extends nor ends the run. The run SHOULD be persisted across restarts, keyed by connector id so it never carries over to a new pairing, and a run that starts in the future (the clock went back) starts over. On clearing, the Printer stops all Cloud traffic and keeps Cloud access off after restarts until it is paired again.

```mermaid
sequenceDiagram
    participant User
    participant Cloud
    participant Printer
    User->>Cloud: remove printer
    Cloud-->>Printer: close 4410 (Printer removed.)
    opt an upgrade authenticated just before the removal
        Printer->>Cloud: GET .../mqtt (redial)
        Cloud-->>Printer: 410 PRINTER_GONE (within 60 s)
    end
    Printer->>Cloud: GET .../mqtt (redial with backoff)
    Cloud-->>Printer: 401 CONNECTOR_UNKNOWN
    loop every 150-300 s for 24 h of watched redials
        Printer->>Cloud: GET .../mqtt
        Cloud-->>Printer: 401 CONNECTOR_UNKNOWN
    end
    Printer->>Cloud: GET .../verify
    Cloud-->>Printer: 401 CONNECTOR_UNKNOWN
    Printer->>Printer: clear cloud credentials, stop dialing
```

### Unpair (factory reset)

A Printer that erases its pairing on a factory reset SHOULD call `unpair` with the old credentials once the reset is safely persisted, so the Cloud marks the printer as reset (`orphaned_reason: "reset"`) instead of leaving it offline forever. The call is best-effort: a failure SHOULD NOT undo the reset.

```http
POST /api/v1/printer-connectors/22222222-2222-4222-8222-222222222222/unpair HTTP/1.1
Host: api.example.com
Authorization: Bearer <connector-token>
Accept: application/json
```

| Status | Meaning |
|---|---|
| 204 | Unpaired: the record is marked reset, the connector revoked, its sockets closed `4410` |
| 401 `CONNECTOR_UNKNOWN`, 403 `CONNECTOR_REVOKED` | The Cloud already holds no live pairing for this connector (a repeated unpair answers 403) |
| 503, 500 | The unpair may be half done; repeating it is safe until 204 or 403 |

```mermaid
sequenceDiagram
    participant User
    participant Printer
    participant Cloud
    User->>Printer: factory reset
    Printer->>Printer: clear cloud credentials, persist
    Printer->>Cloud: POST .../{connector_id}/unpair (old token)
    Cloud->>Cloud: mark printer orphaned (reset), revoke connector
    Cloud-->>Printer: 204 No Content
    Cloud-->>Printer: close live sockets 4410
    Printer->>Printer: restart without cloud pairing
```

### What the Printer clears

| Item | Self-deauth | Factory reset |
|---|---|---|
| `connector_id`, `connector_token`, `printer_id` | cleared | cleared |
| Cloud access enabled | off | off |
| `api_url` | kept | kept |
| The model the Printer adopted from the register response (`printer.model`, `printer.model_id`), if it adopted one | kept | cleared |
| LAN device id, LAN credentials | kept | device id kept; credentials are the reset's own concern |

## What the Cloud derives from the Printer

| Signal | Derived from | Visible to Cloud clients as |
|---|---|---|
| Online / offline | A CONNECT-completed `/mqtt` session; it ends on close, idle reap (420 s) or replacement | `connector_online` in printer presence; `connector.online` (recorded when the upgrade is accepted) and `connector.offline` (when that socket closes) timeline events, none for a replacement |
| Last seen | Any authenticated connector request | `last_seen_time` on the connector, within about 60 s |
| Durable state | Status checkpoints | The printer's status snapshot in lists and detail views |
| Job and error events | Consecutive checkpoints | `job.*` and `printer.error` events and the notifications raised from them; no print history, which clients read from the Printer with [`info.get_print_history`](05-commands.md#infoget_print_history) |
| Live state | `push_status` frames while a client watches | The frames themselves, on each relay session subscribed to the report topic; the Cloud keeps none |
| Console | `event.console.output` messages while a client watches | The messages themselves, on each relay session subscribed to the report topic ([Console stream](10-cloud-client.md#console-stream)) |
| Command outcome | Echoes on the report topic | Command responses; for a Cloud print job, its `print.project_file` progress frames and reply, rebuilt with only `command`, `sequence_id` and the progress or outcome fields and sent to every relay session watching the printer, with no replay ([Print progress](10-cloud-client.md#print-progress)) |
| Feature availability | The capability map | Which optional commands the Cloud sends and which features it offers its clients |
| Orphaned | Re-pair handoff or `unpair` | `orphaned_reason`: `repaired` or `reset` |

A REST client sending a command while no session has completed CONNECT gets `409 CONNECTOR_OFFLINE`; one sent while the Printer is connected but not subscribed, or that gets no echo in time, gets `504 CONNECTOR_TIMEOUT`. A command published by an MQTT client in those cases is dropped silently, and the client gets no echo. A client session that asked for [relay replies](10-cloud-client.md#relay-replies) is the exception: the Cloud answers it in the first case.

## Implementation checklist

- [ ] Accept a pairing code from the owner and `POST /register` with it; wait at least 45 s; retry 429/503 with the same code after `Retry-After`; stop on 400, 403, 409 or 413.
- [ ] Fail pairing when the response lacks `printer.id`, `connector.id` or `connector_token`; persist `api_url`, `connector_id`, `connector_token` and `printer_id` atomically; never log the token.
- [ ] Before re-pairing, `verify` the old pairing at its own `api_url`; clear only on `CONNECTOR_UNKNOWN`/`CONNECTOR_REVOKED`; send `previous_connector_*` on a forced re-pair.
- [ ] Send `Authorization: Bearer <connector-token>` on every connector route.
- [ ] Open `wss://…/api/v1/printer-connectors/{connector_id}/mqtt` with subprotocol `mqtt`; send CONNECT (MQTT 3.1.1, clean session) within 30 s.
- [ ] Subscribe to `device/{printer_id}/request` immediately after CONNACK; publish only to `device/{printer_id}/report`; never use QoS 2.
- [ ] Execute and echo every command with its namespace and `sequence_id` unchanged, never from a duplicate cache, except one a deadline-capable Printer receives after its `deadline_ms`, which it refuses with errno `-19` ([Command deadline](10-cloud-client.md#command-deadline)); answer unknown commands with the unsupported fail echo.
- [ ] Keep `result` out of `push_status` reports and never stamp them with a Cloud-minted `sequence_id`.
- [ ] To be hibernated, set `hibernate` in the capability map, start every session awake, and honour every `pushing.hibernate` / `pushing.awake` on the Cloud session, whatever band its `sequence_id` is in, in arrival order; send no snapshot on `awake`. Always publish echoes, and answer every `pushing.pushall` with a full report, awake or hibernating.
- [ ] While awake, publish on the report topic at least every 10 s, an empty diff when nothing else went out; while hibernating, publish no status reports.
- [ ] Optionally stream the console as `event.console.output` and advertise `console_stream`, with `hibernate`: only from a Cloud `pushing.awake` that starts it until the next `pushing.hibernate`, a backlog of up to 100 lines first, batches of at most 50 lines and 8 KiB, at most 10 messages in any 10 s, dropping the oldest unsent lines when over.
- [ ] Keep every MQTT packet's remaining length under 64 KiB.
- [ ] Send `{"type":"ping"}` every 120 s (never silent for 420 s); reconnect when nothing, a pong included, has arrived for 360 s.
- [ ] Reconnect after any close with jittered exponential backoff (1 s to 32 s), a spread first retry after a healthy session, `Retry-After` as a floor, and a uniform [150 s, 300 s) wait after a credential failure.
- [ ] On token-authenticated routes, treat only `401 CONNECTOR_UNKNOWN` and `403 CONNECTOR_REVOKED` as definitive; treat `410`, other `403`s and 5xx as transient.
- [ ] Post `orca.printer_state.v1` checkpoints on every job-state change, in order, unmerged, and at least every 15 min, and on a change of `home_state`, of a slot or of `structure_hash`, carrying the slot group whole at level 5 and `structure_hash` alone below it; map `gcode_state` to `job.state` and `connection.state` as in the table; back off on failure, re-send after a `503`, and do not re-send a body answered `400` or `413` unchanged.
- [ ] Optionally post the capability map when it changes.
- [ ] To carry the file API through the Cloud, list `file_api`; answer each `api.request` with one `api.response`, a JSON answer inline and under 64 KiB; `PUT` a download to `body_url` in ordered parts of at most `max_part_bytes`, each with `Content-Range`; `GET` an upload from `body_url` at its commit; stop on `api.cancel`; and keep to 100 `api.response` frames per 10 s.
- [ ] Self-deauth only after 24 h of watched definitive rejections plus a confirming `verify`; persist the run per connector id.
- [ ] On factory reset, persist the local reset first, then `POST /unpair` best-effort.
- [ ] Route HTTPS calls and WebSocket dials through the configured proxy.
