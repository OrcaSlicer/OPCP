# Cloud relay: client side

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter is for authors of client software, such as a Slicer or a web dashboard, that reaches a Printer through the Cloud. A client signs in, lists the account's printers, opens one MQTT-over-WebSocket session to the Cloud, and exchanges on it the same request and report payloads it would exchange with the Printer on the LAN; print jobs and the camera add a few REST calls. **A printer engineer can skip this chapter.** Everything a Printer does on the Cloud leg is in [Cloud relay: printer side](09-cloud-printer.md), except the [Command deadline](#command-deadline) defined here, and the few client-side facts a Printer relies on are listed at the end of the [Implementation checklist](#implementation-checklist).

The payloads themselves are defined in [Message envelope](03-message-envelope.md), [Status reporting](04-status-reporting.md), [Files and print jobs](07-files-and-print-jobs.md) and [Camera](08-camera.md). [Cloud flows and OrcaSlicer](#cloud-flows-and-orcaslicer) says which of the flows in this chapter today's OrcaSlicer performs.

## What a client must do

1. MUST sign in at the auth host with the PKCE authorization-code flow, and MUST send `apikey` to the auth host and `Authorization: Bearer <access-token>` to the API host ([Authentication](#authentication)).
2. MUST take the token expiry from `exp` and store each rotated refresh token before using it, SHOULD refresh before the expiry, and SHOULD sign out only when a refresh is rejected with 400, 401 or 403 ([Refresh](#refresh)).
3. MUST address each printer by its Cloud printer id from `GET /api/v1/printers`, and SHOULD read presence from `relay.connector_online` ([List printers](#list-printers)).
4. MUST open the relay session at `wss://{api}/api/v1/printers/mqtt` with an MQTT 3.1.1 CONNECT with clean session and no will, and SHOULD offer the subprotocol `mqtt` ([The relay session](#the-relay-session)).
5. MUST subscribe exactly `device/{printer_id}/report` and wait for the SUBACK before publishing a command whose answer it needs ([Receiving reports](#receiving-reports)).
6. MUST publish only catalogue commands, with one namespace, a `sequence_id` of 1 to 16 digits and at most 32 KiB, within the role's rights; the Cloud drops the rest ([Publishing commands](#publishing-commands)).
7. MUST NOT send `pushing.hibernate` or `pushing.awake`, which are the Cloud's own, and SHOULD use `pushing.pushall` to obtain a full state ([Status flow](#status-flow)).
8. SHOULD reconnect after any close and after the printer list changes, and MUST then CONNECT and SUBSCRIBE again ([Close codes](#close-codes)).
9. MUST start a Cloud print with the print-job routes: get an upload URL, PUT the G-code, call `/start`, or use the single-request upload ([Printing through the Cloud](#printing-through-the-cloud)).
10. MUST, to watch a camera, mint a live token, open the signaling socket and exchange WebRTC signaling frames with the Printer through it, and MUST trickle each of its ICE candidates as an RTCIceCandidateInit object; SHOULD show the frames turned upright with the checkpoint's `camera` orientation ([Camera through the Cloud](#camera-through-the-cloud), [Signaling frames](#signaling-frames)).
11. SHOULD, on REST errors, refresh once after a 401 and wait `Retry-After` when present, and MUST NOT sign out on a 503 ([Limits and errors](#limits-and-errors)).
12. SHOULD, after a `504 CONNECTOR_TIMEOUT`, read the Printer's status before repeating the command: it may have run ([Command deadline](#command-deadline)).
13. SHOULD, to show a Printer's console over REST, pass back the last `console.cursor` as `console_after`, and SHOULD show a gap marker when `console.gap` is `true` ([Console stream](#console-stream)).

## Overview

```mermaid
sequenceDiagram
    autonumber
    participant Slicer
    participant Cloud
    participant Printer
    Note over Slicer,Cloud: Sign in (PKCE, loopback redirect)
    Slicer->>Cloud: POST /auth/v1/token?grant_type=pkce {auth_code, code_verifier}
    Cloud-->>Slicer: 200 {access_token, refresh_token, expires_in, user}
    Slicer->>Cloud: GET /api/v1/health
    Cloud-->>Slicer: 200 {"ok":true}
    Slicer->>Cloud: GET /api/v1/printers (Bearer)
    Cloud-->>Slicer: 200 {"data":[{id, name, model, access_role, relay, ...}]}
    Note over Slicer: User selects a cloud printer
    Slicer->>Cloud: GET /api/v1/printers/mqtt (Upgrade: websocket, Sec-WebSocket-Protocol: mqtt, Bearer)
    Cloud-->>Slicer: 101 Switching Protocols (Sec-WebSocket-Protocol: mqtt)
    Slicer->>Cloud: CONNECT (MQTT 3.1.1, clean session, no credentials)
    Cloud-->>Slicer: CONNACK rc=0
    Slicer->>Cloud: SUBSCRIBE device/{printer_id}/report
    Cloud-->>Slicer: SUBACK [0x00]
    Cloud->>Printer: PUBLISH device/{printer_id}/request {"pushing":{"command":"awake",...}} (first watcher)
    Printer-->>Cloud: pushing.awake ack (consumed by the Cloud)
    Cloud->>Printer: PUBLISH device/{printer_id}/request {"pushing":{"command":"pushall",...}} (a full frame for its live view)
    Printer-->>Cloud: full print.push_status (msg 0)
    Cloud-->>Slicer: PUBLISH report: print.push_status (msg 0)
    Slicer->>Cloud: PUBLISH device/{printer_id}/request pushing.pushall, info.get_version, info.get_capabilities
    Cloud->>Printer: forwards each request verbatim
    Printer-->>Cloud: acks (with result) + full push_status
    Cloud-->>Slicer: acks (to this session only) + push_status (to every subscriber)
    Slicer->>Cloud: PUBLISH request {"print":{"command":"pause","sequence_id":"20017",...}}
    Cloud->>Printer: forwarded
    Printer-->>Cloud: {"print":{"command":"pause","sequence_id":"20017","result":"success","errno":0}}
    Cloud-->>Slicer: echo (this session only)
    loop While the report topic is subscribed
        Printer-->>Cloud: print.push_status (msg 1, changed fields)
        Cloud-->>Slicer: forwarded byte-for-byte
    end
    Slicer->>Cloud: PINGREQ (every 150 s)
    Cloud-->>Slicer: PINGRESP
```

The Cloud is a relay, not a general MQTT broker. It authenticates the WebSocket upgrade, terminates the Slicer's MQTT session, checks every command against a policy, forwards accepted commands to the Printer's own session, and forwards the Printer's reports back. Payload bytes are not rewritten in either direction.

### Differences from the LAN

| Aspect | LAN | Cloud |
|---|---|---|
| Id in topics | LAN device id | Cloud printer UUID |
| Endpoint | `ws://{printer}:8280/mqtt` (or `wss://`) | `wss://` + API host + `/api/v1/printers/mqtt` (for example `wss://api.example.com/api/v1/printers/mqtt`) |
| Authentication | MQTT username and password in CONNECT | Bearer token on the WebSocket upgrade; CONNECT credentials ignored |
| Commands | Whatever the Printer accepts | Catalogue, role and field checks ([Publishing commands](#publishing-commands)); anything else dropped |
| `sequence_id` | Any length ([`sequence_id`](03-message-envelope.md#sequence_id)) | String of 1–16 digits |
| Command answers | To every subscriber ([Multiple clients](02-lan-connection.md#multiple-clients-and-flow-control)) | Only to the publishing session |
| Telemetry | Always flows ([Handshake](02-lan-connection.md#handshake)) | With `hibernate`, flows from the start of each session, then only while watched; the Cloud alone sends `pushing.hibernate` / `pushing.awake`. Without it, always flows ([Status flow](#status-flow)) |
| Packet limit | 16 MiB in the Slicer ([Multiple clients](02-lan-connection.md#multiple-clients-and-flow-control)) | 64 KiB; command payloads 32 KiB |
| Offline Printer | No connection | Commands dropped silently; REST answers `409 CONNECTOR_OFFLINE` |
| File list, metadata, delete | `files.*` over MQTT | `files.*` over the relay (gcodes and timelapse roots only) |
| Thumbnails | HTTP from the Printer | `files.thumbnails` over the relay, base64 inline: image data at most `max_bytes` (at most 40960 bytes) per reply, the whole reply under 56 KiB |
| Upload and print | HTTP upload to the Printer, then `print.gcode_file` | Print-job REST flow ([Printing through the Cloud](#printing-through-the-cloud)); the Cloud sends `print.project_file` |
| Camera | Stream URL reported by the Printer | WebRTC signalling through the Cloud ([Cloud camera](08-camera.md#cloud-camera-webrtc)) |

## Hosts

| Host | Written | Example | Serves |
|---|---|---|---|
| Auth host | `{auth}` | `https://auth.example.com` | Token grants and sign-out under `/auth/v1/` |
| API host | `{api}` | `https://api.example.com` | REST under `/api/v1/` and the relay WebSockets |
| Web host | `{web}` | `https://cloud.example.com` | The sign-in page (`/orcaslicer-login`), pairing and account pages |

There is one global set of hosts. An account's home region does not change any URL. All traffic is HTTPS or WSS on port 443. Examples in this chapter use the `example.com` hosts above; the production API host is given in [Cloud relay: printer side](09-cloud-printer.md#overview).

> **OrcaSlicer.** OrcaSlicer has the production hosts and its publishable key built in, and reads `orca_api_url`, `orca_auth_url`, `orca_cloud_url` and `orca_pub_key` from its application config, so a test deployment can be used without rebuilding. Each URL value is a full origin including the scheme (`https://…`).

## Authentication

### Headers

| Header | Where | Value |
|---|---|---|
| `apikey` | Auth host: REQUIRED on every request | The client application's publishable key (not a secret; OrcaSlicer ships one). The API host ignores it; OrcaSlicer sends it there too. |
| `Authorization` | API host: REQUIRED on every `/api/v1/` route except `GET /api/v1/health`, including WebSocket upgrades (the printer session, `/info` and `/commands` also accept a live token as `?token=` instead). Auth host: sign-out only. | `Bearer <access-token>` |
| `Content-Type` | Requests with a body | `application/json` |

### Sign-in

The Slicer signs in with the OAuth 2.0 authorization-code flow with PKCE and a loopback redirect: the user signs in at the auth host in the system browser, and the auth host redirects to the Slicer's loopback listener with an authorization code (parameters, redirect URI and sequence in the collapsed block below). The Slicer MUST reject the callback when `orca_state` (or `state`) differs from the value it generated. It then exchanges the code for a session; `grant_type` travels in the query string:

```http
POST /auth/v1/token?grant_type=pkce HTTP/1.1
Host: auth.example.com
apikey: <publishable-key>
Content-Type: application/json

{"auth_code":"<auth-code>","code_verifier":"<code-verifier>"}
```

Email-and-password sign-in happens inside the sign-in page: the page itself calls `POST {auth}/auth/v1/token?grant_type=password` with the `apikey` header and hands the resulting session to the Slicer, together with `state`, which the Slicer checks the same way.

<details>
<summary>The PKCE flow as OrcaSlicer runs it: parameters, sequence, URLs and web-view messages</summary>

| Item | Value |
|---|---|
| `code_verifier` | base64url (no padding) of 32 random bytes |
| `code_challenge` | base64url (no padding) of SHA-256 of the verifier; method `S256` |
| `state` | 32 lowercase hex characters (16 random bytes) |
| Redirect URI | `http://localhost:41172/callback` |
| Sign-in page | `{web}/orcaslicer-login?lang=<language>` (for example `lang=en-US`) |

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Slicer
    participant Browser as System browser
    participant Cloud
    Slicer->>Slicer: generate verifier, challenge and state, listen on localhost:41172
    Slicer->>Cloud: open {web}/orcaslicer-login in an embedded web view
    User->>Slicer: choose a social sign-in provider
    Slicer->>Browser: open {auth}/auth/v1/authorize?provider=...&code_challenge=...&code_challenge_method=S256&redirect_to=http://localhost:41172/callback?orca_state={state}
    Browser->>Cloud: sign in with the provider
    Cloud-->>Browser: 302 http://localhost:41172/callback?orca_state={state}&code={auth_code}
    Browser->>Slicer: GET /callback?orca_state=...&code=...
    Slicer->>Slicer: check orca_state == state
    Slicer->>Cloud: POST {auth}/auth/v1/token?grant_type=pkce
    Cloud-->>Slicer: 200 session
    Slicer-->>Browser: 200 "Authentication complete" page
```

The authorize URL the browser opens:

```text
https://auth.example.com/auth/v1/authorize?provider=google&code_challenge=<code-challenge>&code_challenge_method=S256&redirect_to=http%3A%2F%2Flocalhost%3A41172%2Fcallback%3Forca_state%3D<state>
```

The redirect the Slicer's loopback listener receives:

```http
GET /callback?orca_state=<state>&code=<auth-code> HTTP/1.1
Host: localhost:41172
```

> **OrcaSlicer.** The page and OrcaSlicer talk through the embedded web view: the page asks for `get_login_cmd`, OrcaSlicer answers `{"action":"login_config","backend_url":"<auth host>","apikey":"…","pkce":{"code_challenge","code_challenge_method":"S256","state","redirect_uri","code_verifier","loopback_port"}}`; the page answers with `user_login` (password sign-in, flat token fields) or `thirdparty_login` (a URL for the system browser). When port 41172 is busy OrcaSlicer tries 41173 and 41174.

</details>

### Session object

The token endpoint answers every grant with the same object.

| Field | Type | Required | Description |
|---|---|---|---|
| `access_token` | string | yes | JWT. Send as `Authorization: Bearer`. Its `exp` claim is the expiry. |
| `token_type` | string | yes | `bearer` |
| `expires_in` | integer | yes | Seconds until expiry (86400 in production responses) |
| `expires_at` | integer | yes | Expiry, Unix seconds |
| `refresh_token` | string | yes | Opaque, single use |
| `user.id` | string (UUID) | yes | The account id |
| `user.email` | string | no | |
| `user.user_metadata.username` | string | no | Unique handle |
| `user.user_metadata.display_name` | string | no | Display name; OrcaSlicer falls back to `nickname`, `full_name`, `name`, then `username` |
| `user.user_metadata.avatar_url` | string | no | |

```json
{
  "access_token": "<access-token>",
  "token_type": "bearer",
  "expires_in": 86400,
  "expires_at": 1794000000,
  "refresh_token": "<refresh-token>",
  "user": {
    "id": "<user-id>",
    "email": "maker@example.com",
    "user_metadata": {
      "username": "maker42",
      "display_name": "Maker",
      "avatar_url": "https://cdn.example.com/avatars/maker42.png"
    }
  }
}
```

### Refresh

Clients MUST take the expiry from `exp` (or `expires_at`), not assume a lifetime.

```http
POST /auth/v1/token?grant_type=refresh_token HTTP/1.1
Host: auth.example.com
apikey: <publishable-key>
Content-Type: application/json

{"refresh_token":"<refresh-token>"}
```

The answer is a new session object with a new `refresh_token`. Refresh tokens rotate: each one is meant to be used once and the client MUST store the new one before using it. A spent token is accepted again only within a short reuse window; after that, presenting it fails with `error_code` `refresh_token_already_used` and revokes the whole session, so every holder of that session has to sign in again.

| Refresh answer | Meaning | Client action |
|---|---|---|
| 2xx with a session | Success | Replace both tokens |
| 400, 401, 403 | Refresh token rejected | Discard the session; sign in again |
| No response, 429, 5xx, other 4xx | Transient | Keep the session; retry later |

REST routes check the access token on every request. On the relay channel the Cloud checks it only at the WebSocket upgrade: an open relay session stays open after the token expires or the session is signed out, and the next upgrade needs a valid token.

> **OrcaSlicer.** OrcaSlicer refreshes when 15 minutes or less remain, and once after any 401 from the API host before retrying that request (one more attempt after 500–750 ms on a transient failure). It serialises refreshes across OrcaSlicer processes on one machine, and stores only the refresh token, user id and names (OS keychain or an encrypted file), never the access token.

### Sign-out

```http
POST /auth/v1/logout?scope=local HTTP/1.1
Host: auth.example.com
apikey: <publishable-key>
Authorization: Bearer <access-token>
Content-Type: application/json

{"refresh_token":"<refresh-token>"}
```

`scope=local` ends only this session. The client then discards its tokens and closes its relay session.

### Access for other client applications

The printer routes accept only a first-party user session from the auth host (and, on the routes that take one, a live token minted from such a session).

| Credential | Printer routes |
|---|---|
| Session from the auth host (sign-in above) | Accepted. For an account with multi-factor authentication, a session that does not come from a social sign-in (password, for example) must have completed the second factor, else `403 MFA_REQUIRED` |
| External-app token from device-flow pairing (`oc_ext_…`) | Rejected with 401: its scopes (`external_app:connect`, `sync:read`, `sync:write`) cover profile sync only |
| Token issued to a user-registered OAuth application | Rejected with `403 OAUTH_CLIENT_API_ACCESS_DENIED` |

The Cloud accepts sign-in redirects only to allow-listed URLs; the OrcaSlicer loopback callback `http://localhost:41172/callback` is on that list.

## The printer list

All routes are under `{api}/api/v1/`, take and return JSON, and answer `Cache-Control: no-store`. A Cloud printer id is a UUID string. Clients MUST ignore unknown response fields.

### Health

`GET /api/v1/health` needs no `Authorization`. `200 {"ok":true}` means the API host is reachable.

### List printers

`GET /api/v1/printers` returns every printer the account owns or has been shared.

```json
{
  "data": [
    {
      "id": "11111111-1111-4111-8111-111111111111",
      "user_id": "<user-id>",
      "name": "Workshop Voron",
      "model": "Voron 2.4 350",
      "model_id": "voron-24-350",
      "connection_type": "remote_connector",
      "settings": { "update_channel": "stable" },
      "orphaned_time": null,
      "orphaned_reason": null,
      "created_time": 1793000000,
      "updated_time": 1793500000,
      "connectors": [
        {
          "id": "22222222-2222-4222-8222-222222222222",
          "printer_id": "11111111-1111-4111-8111-111111111111",
          "user_id": "<user-id>",
          "name": "OrcaSonar",
          "capabilities": { "camera": true, "file_thumbnails": true },
          "last_seen_time": 1793999000,
          "revoked_time": null,
          "created_time": 1793000000,
          "updated_time": 1793999000
        }
      ],
      "status_snapshot": {
        "printer_id": "11111111-1111-4111-8111-111111111111",
        "user_id": "<user-id>",
        "connector_id": "22222222-2222-4222-8222-222222222222",
        "status": {
          "schema": "orca.printer_state.v1",
          "connection": { "state": "printing", "message": "Printer is ready" },
          "job": { "state": "printing", "progress": 0.42 }
        },
        "recorded_at": 1793999900
      },
      "access_role": "owner",
      "shared_by": null,
      "relay": {
        "connector_online": true,
        "viewer_count": 1,
        "camera_connector_online": false,
        "camera_signaling": null,
        "camera_viewer_count": 0,
        "camera_relay_viewer_count": 0
      }
    }
  ]
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string (UUID) | yes | Cloud printer id: the `{printer_id}` of relay topics and REST paths |
| `user_id` | string (UUID) | yes | Owner's account id |
| `name` | string | yes | Display name |
| `model`, `model_id` | string or null | yes | Machine model chosen at pairing (name and id travel together) |
| `connection_type` | string | yes | `remote_connector` |
| `settings` | object | yes | Owner settings; `update_channel` (string) is always present |
| `orphaned_time` | integer or null | no | Set when the device re-paired elsewhere or was reset; it will not reconnect |
| `created_time`, `updated_time` | integer | yes | Unix seconds |
| `connectors` | array | yes | Connector registrations: `id`, `name`, `capabilities` (object), `last_seen_time`, `revoked_time` |
| `status_snapshot` | object or null | yes | Last stored checkpoint; `status` follows `orca.printer_state.v1`. Up to about 15 minutes old. `status.software.available_version`, when present, names a newer release of the Printer service that the owner can install with *Update now*. `status.camera`, when present, carries the camera's orientation ([Status checkpoints](09-cloud-printer.md#status-checkpoints)) |
| `access_role` | string | yes | `owner`, `operator` or `viewer` |
| `shared_by` | string or null | yes | Owner's username for a shared printer |
| `relay` | object or null | yes | Live presence; `null` means unknown (not offline) |
| `relay.connector_online` | boolean | yes | The Printer holds a relay session now. This is the presence signal. |

`status_snapshot.status.connection.state` is a job-level state (`online`, `printing`, `paused`, `error`), not presence. Clients SHOULD read presence from `relay.connector_online`.

> **OrcaSlicer.** OrcaSlicer fetches the list at sign-in and whenever one of its printer pickers or print dialogs opens, drops printers whose `access_role` is `viewer` or missing, and maps each entry to `dev_id` = `id`, `dev_name` = `name`, `dev_model_name` = `model`, `task_status` = `status_snapshot.status.job.state` and `dev_online` = (`status_snapshot.status.connection.state` == `"online"`). It does not read `relay`, so it lists a Printer whose last checkpoint says `printing`, `paused` or `error` as offline, and a disconnected Printer whose last checkpoint said `online` as online ([L-SLICER-11](appendix-c-known-limitations.md#l-slicer-11)). A Printer reports `connection.state` as [Status checkpoints](09-cloud-printer.md#status-checkpoints) defines it and does not work around this.

### One printer

`GET /api/v1/printers/{printer_id}/status` returns one list entry. With `?watch=1` the call also keeps the Printer's live status flowing for about 20 s and adds `live`, a merged view of the latest `push_status` frames (`null` until one full frame arrived). A printer the caller cannot access answers `404 NOT_FOUND`.

`GET /api/v1/printers/{printer_id}/info` returns identity, firmware modules and the capability manifest. `identity.access_code` (the Printer's LAN credential) is present only for `owner` and `operator` sessions. OrcaSlicer does not call it.

### Console stream

A Printer whose capability map sets `console_stream`, and with it `hibernate` (`connectors[].capabilities`), sends its firmware console lines to the Cloud while its status is watched ([Console stream](09-cloud-printer.md#console-stream)). A relay session subscribed to the report topic receives each [`event.console.output`](05-commands.md#eventconsoleoutput) message as telemetry ([Receiving reports](#receiving-reports)). Each backlog resends lines the session may already have; a client drops a line whose `run` and `n` it already holds, and starts afresh when `run` changes. A REST client adds `console=1` to the `?watch=1` status call of [One printer](#one-printer); `console=1` without `watch=1` is ignored.

```http
GET /api/v1/printers/11111111-1111-4111-8111-111111111111/status?watch=1&console=1&console_after=<cursor> HTTP/1.1
Host: api.example.com
Authorization: Bearer <access-token>
```

The answer is the list entry with `console` added beside `live`:

```json
{
  "console": {
    "cursor": "<cursor>",
    "lines": [
      { "n": 1042, "t": 1794816000120, "text": "// Run Current: 0.90A Hold Current: 0.90A" },
      { "n": 1043, "t": 1794816000480, "text": "!! No trigger on x after full movement", "level": "error" }
    ],
    "gap": false
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `console.cursor` | string | yes | Opaque position after the last line the Cloud holds, in the current epoch. A client passes it back unchanged as `console_after`. |
| `console.lines` | array | yes | Line objects exactly as the Printer sent them ([`event.console.output`](05-commands.md#eventconsoleoutput)), oldest first. Without `console_after`, every line the Cloud holds (at most 200); with it, only the lines after the cursor. |
| `console.gap` | boolean | yes | `true` when lines between the cursor and the first returned line are missing: dropped by the Printer, aged out of the Cloud's 200 lines, or lost on a restart of the Printer or the Cloud. Also `true` for a cursor of an earlier epoch or one the Cloud cannot read; every line held is then returned. `false` without `console_after`. |

`console` is absent when the Printer's capability map does not set `console_stream` or the caller may not read the console. Any caller that may read the printer's status may read its console. A Cloud MAY restrict it to `owner` and `operator`, as an owner's choice; it then also withholds `event.console.output` from relay sessions of other roles.

A client keeps polling as it does for `live`; each `?watch=1` call renews the watch of about 20 s. It keeps the last `cursor` and sends it as `console_after`, and shows a gap marker before the new lines when `gap` is `true`. A jump in `n` inside `lines` is a gap too. The first poll after nobody watched may hold no new line: the stream starts with the Cloud's `pushing.awake`, which the first `?watch=1` poll causes, and the backlog arrives after that poll. The stream does not replace the `output` of a [`print.gcode_line`](05-commands.md#printgcode_line) reply.

### LAN and Cloud entries

A Cloud printer UUID never equals a LAN device id, so a paired Printer that a client also reaches on the LAN has two ids. The Cloud list carries no LAN access code; `GET /printers/{id}/info` returns it to owners and operators.

> **OrcaSlicer.** OrcaSlicer keeps two lists and shows them together in one printer picker, keyed by id:
>
> | List | Source | Key | Tag |
> |---|---|---|---|
> | Cloud printers | `GET /api/v1/printers` | Cloud printer UUID | `cloud` |
> | LAN printers | Discovery or a typed IP address, once the user has entered the access code | The Printer's LAN device id (OrcaSonar: `orcasonar-` + 10 hex digits) | `lan` |
>
> Selecting a `lan` entry opens the LAN connection ([LAN connection and handshake](02-lan-connection.md)); selecting a `cloud` entry selects it on the relay channel. A LAN entry is hidden only when a Cloud entry has the same key, which does not happen. A paired Printer seen on both paths therefore appears twice, under two ids, and OrcaSlicer does not fall back from one path to the other.

### Pairing a printer

Pairing ties a Printer to the account. The client mints a short-lived code, the user enters it on the Printer, the Printer registers with it, and the client polls the code.

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Slicer
    participant Cloud
    participant Printer
    Slicer->>Cloud: POST /api/v1/printers/pairing-codes {printer_name, model_name, model_id}
    Cloud-->>Slicer: 201 {code, expires_at}
    Slicer->>User: show code
    User->>Printer: enter code
    Printer->>Cloud: POST /api/v1/printer-connectors/register {pairing_code, ...}
    Cloud-->>Printer: 201 {printer, connector, connector_token}
    loop until claimed or expired
        Slicer->>Cloud: POST /api/v1/printers/pairing-codes/status {code}
        Cloud-->>Slicer: 200 {status: pending|claimed|expired, printer_id}
    end
    Slicer->>Cloud: GET /api/v1/printers
```

| Request | Body | Success |
|---|---|---|
| `POST /api/v1/printers/pairing-codes` | `printer_name` (string, 1–120, required); `model_name`, `model_id` (strings, 1–120, both or neither); `expires_in_seconds` (integer 60–1800, default 600); `replaces_code` (string, optional: a previous unclaimed code to delete) | `201 {"code","expires_at"}` |
| `PATCH /api/v1/printers/pairing-codes` | `code`, `printer_name`, optional `model_name` + `model_id` | `200 {"code","expires_at"}` (expiry unchanged) |
| `POST /api/v1/printers/pairing-codes/status` | `code` | `200 {"status","printer_id","expires_at","device_model_name","device_model_id"}` |

```json
{ "printer_name": "Workshop Voron", "model_name": "Voron 2.4 350", "model_id": "voron-24-350" }
```

```json
{ "code": "3F9A-0C21-7B4E-D850", "expires_at": 1793000600 }
```

```json
{
  "status": "claimed",
  "printer_id": "11111111-1111-4111-8111-111111111111",
  "expires_at": 1793000600,
  "device_model_name": null,
  "device_model_id": null
}
```

Codes are 64 bits shown as four groups of four hex digits; case and separators are ignored. Clients decide expiry from `status`, not from their clock (a claim in progress reads `pending` for up to 120 s past `expires_at`). Errors: `409 PRINTER_LIMIT_REACHED` (100 printers per owner), `429 PAIRING_CODE_LIMIT_REACHED` (20 live codes), `404 PAIRING_CODE_NOT_FOUND` (PATCH on a claimed or expired code), `404 NOT_FOUND` (status of an unknown code).

### Rename, remove, share

| Request | Who | Body | Success | Effect |
|---|---|---|---|---|
| `PATCH /api/v1/printers/{printer_id}` | owner | `name` (1–120) and/or `model` + `model_id` (both strings, or both `null`) | `200 {"printer":{…}}` | Cloud record only; nothing is sent to the Printer |
| `DELETE /api/v1/printers/{printer_id}` | owner | none | `200 {"ok":true}` | Removes the printer and its pairing; closes the Printer's and clients' relay sessions for it |
| `POST /api/v1/printers/{printer_id}/members` | owner | `username`, `role` (`viewer` or `operator`) | `201 {"member":{…}}` | Shares the printer (12 members at most) |
| `GET /api/v1/printers/{printer_id}/members` | owner | none | `200 {"members":[…]}` | |
| `DELETE /api/v1/printers/{printer_id}/members/{user_id}` | owner, or the member | none | `200 {"ok":true}` | Closes the member's open sessions for that printer |

Member routes are not enabled on the production Cloud (they answer 404, [L-CLOUD-04](appendix-c-known-limitations.md#l-cloud-04)). `viewer` may read state and send read commands; `operator` may also control the printer and start prints.

> **OrcaSlicer.** OrcaSlicer does not call the pairing, rename, remove or member routes; its rename and unbind actions change only local state.

## The relay session

### Endpoints

| Session | Route | Authentication | Covers | Allowed |
|---|---|---|---|---|
| Account session | `GET /api/v1/printers/mqtt` | `Authorization: Bearer <access-token>` | Every printer the account can access at upgrade time | Subscribe to report topics; publish commands |
| Printer session | `GET /api/v1/printers/{printer_id}/mqtt` | Bearer, or `?token=<live-token>` | That printer | Subscribe to its report topic only; any PUBLISH closes the session with 4403 |

A live token comes from `POST /api/v1/printers/{printer_id}/live-token` (`200 {"token","expires_at"}`, plus `ice_servers` for the camera; valid 12 h; viewer-class whatever the caller's role; [Live token](#live-token) gives the full call). It exists for clients, such as browsers, that cannot set headers on a WebSocket upgrade.

> **OrcaSlicer.** OrcaSlicer uses the account session, one per signed-in account. It opens it when the user first selects a cloud printer and keeps it open across later selections. It builds the URL from its configured API base URL with the scheme removed, always as `wss://` over TLS, whatever that scheme was: the built-in base URL `https://api.orcaslicer.com` gives `wss://api.orcaslicer.com/api/v1/printers/mqtt`.

### Upgrade

```http
GET /api/v1/printers/mqtt HTTP/1.1
Host: api.example.com
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Version: 13
Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==
Sec-WebSocket-Protocol: mqtt
Authorization: Bearer <access-token>
User-Agent: OrcaSlicer
```

```http
HTTP/1.1 101 Switching Protocols
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=
Sec-WebSocket-Protocol: mqtt
```

The client SHOULD offer the `mqtt` subprotocol; the Cloud echoes it when offered and upgrades without the header when it is not (OrcaSlicer rejects a `101` that does not echo `mqtt`). MQTT packets travel in binary WebSocket frames; a text frame closes the session with 1002. A packet may span frames and a frame may hold several packets, so both sides reassemble the byte stream; a frame that completes more than 64 packets closes the session with 1002. Answers before the upgrade: `426 WEBSOCKET_REQUIRED`, `401`, `403` (`MFA_REQUIRED`, `OAUTH_CLIENT_API_ACCESS_DENIED`), `404` (printer session, printer not accessible), `429` (`RATE_LIMITED`; on the printer session also `VIEWER_LIMIT` or `PRINTER_VIEWER_LIMIT`), `503` with `Retry-After`.

### MQTT session rules

| Rule | Value |
|---|---|
| Protocol | MQTT 3.1.1 (protocol level 4). Any other level: CONNACK `0x01`, then close 1002 |
| First packet | CONNECT; anything else closes 1002. A second CONNECT closes 1002 |
| Clean session | Required; otherwise CONNACK `0x02` and close. CONNACK always has session-present 0 |
| Client identifier | Accepted and not used for routing |
| Username, password | Ignored (authentication happened at the upgrade) |
| Will | Not allowed on the account session (close 4403); dropped on the printer session |
| Keepalive | Any value; the Cloud answers PINGREQ with PINGRESP |
| QoS | PUBLISH at QoS 0 or 1 (QoS 1 is acknowledged on receipt, not on delivery); QoS 2 closes 1002. Subscriptions are granted at QoS 0; everything is delivered at QoS 0 |
| Retained messages | None |
| Packet size | MQTT remaining length at most 64 KiB in either direction (larger closes 1002); topic names at most 256 bytes; command payloads at most 32 KiB |
| Topic filters | Exactly `device/{printer_id}/report`, at most 96 characters; wildcards and other topics get SUBACK `0x80` |
| Subscriptions | One per covered printer (its report topic); subscribing again to a granted filter is accepted |
| Inbound budget | Account session: 600 + 20 × covered printers (at most 512 counted) packets per 10 s. Printer session: 620 packets per 10 s. Above it the session closes with 4429 |
| Concurrent connections | Watching connections (relay sessions and camera signaling sockets) are limited to 16 per account and 32 per printer. Past either limit a printer-session upgrade answers `429` (`VIEWER_LIMIT`, `PRINTER_VIEWER_LIMIT`), and an account session closes with 1011 at its first SUBSCRIBE or PUBLISH |

CONNECT as OrcaSlicer sends it (clean session, keepalive 300 s, client id `OrcaSlicer`, no credentials):

```text
10 16 00 04 4D 51 54 54 04 02 01 2C 00 0A 4F 72 63 61 53 6C 69 63 65 72
```

### Topics

| Topic | Direction | Content |
|---|---|---|
| `device/{printer_id}/report` | Cloud to client (SUBSCRIBE) | The Printer's reports: `print.push_status` telemetry, `pushing.pushall` replies, `event.console.output` from the Cloud's `pushing.awake` that starts the stream until its `pushing.hibernate` ([Console stream](#console-stream)), and the answers to this session's own commands |
| `device/{printer_id}/request` | Client to Cloud (PUBLISH) | Commands for the Printer |

`{printer_id}` is the Cloud printer UUID from `GET /api/v1/printers`, never the Printer's LAN device id.

```text
C->S SUBSCRIBE  packet_id=1  [device/11111111-1111-4111-8111-111111111111/report  qos=1]
S->C SUBACK     packet_id=1  [0x00]
C->S PUBLISH    qos=0  topic=device/11111111-1111-4111-8111-111111111111/request
                payload={"pushing":{"command":"pushall","sequence_id":"20002","version":1,"push_target":1}}
```

### Close codes

| Code | Meaning |
|---|---|
| 1000 | Normal close or client DISCONNECT |
| 1002 | Protocol error: malformed packet, text frame, first packet not CONNECT, duplicate CONNECT, QoS 2, wrong protocol level, no clean session |
| 1011 | Account session: the Cloud lost its connection to a covered printer's relay (for example the printer was removed, a share was revoked or the Cloud restarted), a connection limit was reached, or a SUBSCRIBE or UNSUBSCRIBE was not completed within 10 s |
| 4009 | Account session: more than 32 SUBSCRIBE, UNSUBSCRIBE or PUBLISH packets sent in a burst before the Cloud finished setting the session up for those printers |
| 4403 | Will on the account session, 8 policy strikes in 60 s, or any PUBLISH on a printer session |
| 4408 | Printer session deadline missed: CONNECT within 10 s, no packet left incomplete for 30 s |
| 4410 | Printer session: printer removed |
| 4429 | Inbound packet budget exceeded (see [MQTT session rules](#mqtt-session-rules)) |

Clients reconnect after any close. Nothing survives a session: reconnect, CONNECT, SUBSCRIBE again. The set of covered printers is fixed when the session is upgraded, so a printer paired later needs a new session.

> **OrcaSlicer.** OrcaSlicer gives each attempt 10 s from the TCP connect to the CONNACK. It waits 1 s before its first retry and doubles the wait after every attempt that does not reach CONNACK, up to 30 s; after a session that reached CONNACK it starts over at 1 s. It stops retrying on CONNACK 4 or 5. Its keepalive is 300 s with a PINGREQ every 150 s, and it closes and reopens a session whose PINGREQ goes 150 s without a PINGRESP. It probes `GET /api/v1/health` every 5 s while a printer is selected and the user is signed in, and treats the Cloud as reachable on any answer below 400.

## Status and commands

### Publishing commands

The Cloud runs every PUBLISH on a request topic through the same policy as [`POST /commands`](#commands-over-rest):

| Check | Rule |
|---|---|
| Topic | `device/{printer_id}/request` for a printer the session covers |
| Size | Payload at most 32 KiB |
| Envelope | A JSON object with exactly one key, the namespace: `pushing`, `print`, `system`, `info`, `upgrade`, `camera`, `xcam` or `files` |
| `command` | String, 1–80 characters, on the catalogue below |
| `sequence_id` | Optional; when present a string of 1 to 16 decimal digits (an empty string fails). The relay does not add one |
| Role | Read commands (`pushing.pushall`, `info.get_version`, `info.get_capabilities`, `files.list`, `files.metadata`, `files.thumbnails`) need any role; all others need `operator` or `owner` |
| `print.project_file` | `url` must be the Cloud's own print-job download URL for this printer, in canonical form (`{api}/api/v1/printers/{printer_id}/print-jobs/{job_id}/download`, optional `?token=`) |
| `upgrade.start` | Only `{"command":"start","module":"orcasonar"}` plus an optional `sequence_id` |
| `files.*` roots | `list`, `metadata`: `gcodes` or `timelapse`; `delete`, `move`, `mkdir`: `gcodes`; an absent or empty root means `gcodes` |
| `files.thumbnails` | Root `gcodes`; `paths` 1–40 strings of at most 512 characters (16 KiB in total); `max_width` integer 16–512; `max_bytes` integer 1–40960; about 2 requests per second per printer (burst 4), the excess dropped without a strike |

| Namespace | Commands on the catalogue |
|---|---|
| `pushing` | `pushall` |
| `info` | `get_version`, `get_capabilities` |
| `print` | `pause`, `resume`, `stop`, `gcode_line`, `gcode_file`, `set_bed_temp`, `set_nozzle_temp`, `select_extruder`, `set_ctt`, `xyz_ctrl`, `back_to_center`, `skip_objects`, `print_speed`, `print_option`, `set_extrusion_length`, `ams_change_filament`, `ams_control`, `ams_user_setting`, `ams_filament_setting`, `ams_get_rfid`, `auto_stop_ams_dry`, `extrusion_cali`, `extrusion_cali_set`, `extrusion_cali_del`, `extrusion_cali_get`, `extrusion_cali_get_result`, `flowrate_cali`, `flowrate_get_result`, `calibration`, `clean_print_error`, `idle_ignore`, `ignore`, `refresh_nozzle`, `buzzer_ctrl`, `project_prepare`, `project_file` |
| `system` | `get_access_code`, `ledctrl`, `set_door_stat`, `print_cache_set`, `uiop`, `set_update_policy` |
| `files` | `list`, `metadata`, `thumbnails`, `delete`, `move`, `mkdir` |
| `camera` | `ipcam_record_set`, `ipcam_timelapse`, `ipcam_resolution_set` |
| `xcam` | `xcam_control_set` |
| `upgrade` | `consistency_confirm`, `start`, `upgrade_confirm` |

`pushing.hibernate` and `pushing.awake` are not on the catalogue: they are the Cloud's own ([Status flow](#status-flow)).

A PUBLISH that fails a check is dropped (a QoS 1 PUBLISH is still acknowledged) and counts as a strike; 8 strikes within 60 s close the session with 4403. A PUBLISH for a printer that the account could access when the session was upgraded, but that the session does not cover, is dropped without a strike; one for a printer paired or shared later fails the topic check and counts as a strike. Accepted commands are forwarded at QoS 0, unchanged except for the `deadline_ms` that the Cloud adds for a Printer that asked for it ([Command deadline](#command-deadline)). There is no negative acknowledgement: a command for a Printer without a session is dropped silently, and the client learns of it only from the missing answer. Commands for one printer from one session keep their order. A client SHOULD put a `sequence_id` on every command: without one the answer cannot be routed back to it (see [Receiving reports](#receiving-reports)), and the reference Printer ignores a command that has none.

Producers keep their `sequence_id` values in separate bands, so a Printer can tell the Cloud's own commands from relayed ones; a client takes its ids from its own band ([`sequence_id`](03-message-envelope.md#sequence_id)).

> **OrcaSlicer.** OrcaSlicer's `print.gcode_file` and file-browser commands (`files.*`) carry a 19-digit clock-derived `sequence_id`, which the Cloud drops as invalid, so on the relay the file list of a cloud printer never loads ([L-SLICER-05](appendix-c-known-limitations.md#l-slicer-05)). The Cloud counts each dropped publish as a policy strike, and eight in a minute close the whole account session with 4403, which OrcaSlicer reopens a second later. Its other commands carry 5-digit ids, the connect requests their fixed ones and the rest, pause, resume, stop and temperatures among them, ids from its device-layer counter. They pass, except its silence probe's `pushing.start`, which the Cloud refuses from clients ([L-SLICER-23](appendix-c-known-limitations.md#l-slicer-23)). For cloud printers OrcaSlicer requests thumbnails one path at a time with `max_width` 64 and `max_bytes` 40960, and gives up on any `files.*` answer after 10 s.

### Receiving reports

The `result`-based classification below describes the legacy representation. [Error identifiers](14-error-identifiers.md#reporting) specifies the replacement routing rules.

The Cloud sorts each Printer report by its namespace body:

- A body without `result` is telemetry (for example `print.push_status`, including the msg 0 reply to `pushing.pushall`). It is sent to every session subscribed to the printer's report topic, byte for byte.
- A body with `result` and a non-empty string `sequence_id` is a command answer. It is sent only to the session that most recently published a command with the same namespace and `sequence_id` for that printer within the last 60 s, and only if that session is subscribed to the report topic; otherwise it is dropped. Each published command is answered at most once this way. Answers to the Cloud's own commands never reach clients. A body with `result` but no `sequence_id` cannot be matched and is sent to every subscriber like telemetry.

A client therefore MUST subscribe to the report topic and wait for the SUBACK before publishing a command whose answer it needs.

```json
{"print":{"command":"push_status","msg":0,"sequence_id":"30412","gcode_state":"RUNNING","mc_percent":42,"nozzle_temper":219.8,"bed_temper":60.1}}
```

```json
{"print":{"command":"pause","sequence_id":"20017","result":"success","errno":0}}
```

### Status flow

A Printer whose capability map sets `hibernate` sends live telemetry to the Cloud from the start of each session and then only while someone watches; a Printer without `hibernate` sends it whenever its session is up. A session subscribed to the report topic counts as watching, as does a `?watch=1` status poll. When watching starts, the Cloud publishes `pushing.awake` (sequence id 90000–99999) to a Printer whose capability map sets `hibernate`; when the last watcher leaves, it publishes `pushing.hibernate`. Besides those two moments, it sends whichever of the two is current right after the SUBACK of each of the Printer's sessions, and when the Printer's first `hibernate: true` arrives during a session, whether or not the number of watchers changed. `awake` brings no full frame: the Cloud sends `pushing.pushall` when it needs one for a status poll, and a client sends its own ([Hibernation](09-cloud-printer.md#hibernation)).

`pushing.hibernate` and `pushing.awake` are the Cloud's own. A client MUST NOT send either of them, and SHOULD use `pushing.pushall` to obtain a full state: subscribing to the report topic is what starts a client's watch, and unsubscribing or closing the session is what ends it. The Cloud refuses both commands from clients and passes none on to the Printer. [`POST /commands`](#commands-over-rest) answers `400 VALIDATION_ERROR`, as for any command that is not on the catalogue, and a PUBLISH on a relay session is dropped and counts as a strike, as every refused publish does ([Publishing commands](#publishing-commands)). The refusal is the only guard: a Printer applies every `pushing.hibernate` and `pushing.awake` that reaches it on its Cloud session, whatever band the `sequence_id` is in ([Hibernation](09-cloud-printer.md#hibernation)).

> **OrcaSlicer.** When a printer is selected (and after each reconnect) OrcaSlicer subscribes its report topic and, once the SUBACK arrives, publishes the three connect requests of [Handshake](02-lan-connection.md#handshake) with the same fixed `sequence_id`s as on the LAN. On deselect it UNSUBSCRIBEs and publishes nothing. While a printer is selected and the user is signed in, it also sends the keep-alive `pushing.pushall` of [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness), numbered from its device-layer counter. Its silence probe runs through the Cloud too: to a Printer that has not reported `support_mqtt_alive: true` it publishes `pushing.start`, which the Cloud drops ([L-SLICER-23](appendix-c-known-limitations.md#l-slicer-23)). It subscribes only the selected printer.

### Presence

The Cloud itself publishes no online or offline messages on the relay channel; clients read presence from `relay.connector_online` (REST). A Printer may register an MQTT last will on its own Cloud session ([MQTT session rules](09-cloud-printer.md#mqtt-session-rules)). When that session ends abnormally, the Cloud delivers the will message to the sessions subscribed to the will's topic, so only a will on `device/{printer_id}/report` reaches account sessions. A Printer without a will simply stops reporting when it disconnects. When a watched Printer reconnects, the Cloud sends it its state and a `pushing.pushall`, so a full `push_status` follows ([Hibernation](09-cloud-printer.md#hibernation)).

> **Reference implementation.** OrcaSonar registers no last will on its Cloud session.

### Commands over REST

`POST /api/v1/printers/{printer_id}/commands` sends one command and waits up to 20 s for the Printer's answer. The request body is exactly the payload that would be published on `device/{printer_id}/request`; the 200 body is exactly the report echo. The same policy as on the relay channel applies (see [Publishing commands](#publishing-commands)): a body that fails it answers `400 VALIDATION_ERROR`, and a command the caller's role does not allow answers `403 FORBIDDEN`. A missing `sequence_id` is minted by the Cloud and injected into the forwarded command. The route also accepts a live token (`?token=`) in place of the bearer token; such a caller may send only the read commands.

```http
POST /api/v1/printers/11111111-1111-4111-8111-111111111111/commands HTTP/1.1
Host: api.example.com
Authorization: Bearer <access-token>
Content-Type: application/json

{"print":{"command":"pause","param":"","sequence_id":"20017"}}
```

```json
{"print":{"command":"pause","sequence_id":"20017","result":"success","errno":0}}
```

The HTTP status describes the transport only: a `result:"fail"` echo is still `200`. `409 CONNECTOR_OFFLINE` means no Printer session; `504 CONNECTOR_TIMEOUT` means no echo within 20 s: a Printer that sends the clock request does not start a command after its deadline (10 s), but any Printer may still have run one it received in time, so read the status before retrying ([Command deadline](#command-deadline)). The Cloud MUST NOT take a `print.push_status` as the answer to a sequence-keyed request; a full `msg` 0 report may still answer `pushing.pushall`. So a status report that carries the `sequence_id` a command was sent with does not answer that command. A `pushing.pushall` is answered by the next full `print.push_status` (msg 0) from the Printer within the 20 s wait, whatever triggered it (this request, another client's, or the Cloud's own), and that report carries the Printer's own `sequence_id`. A Printer answers `pushall` awake or hibernating ([Hibernation](09-cloud-printer.md#hibernation)).

### Command deadline

A command the Cloud has stopped waiting for must not start long afterwards, for example when a link that froze delivers it minutes later. The Cloud therefore puts a deadline, in its own clock, on every command it delivers to a Printer that asks for one, and that Printer refuses a command that arrives after it.

Two text frames on the Printer's `/mqtt` socket ([Frames on the socket](09-cloud-printer.md#frames-on-the-socket)) carry the Cloud's clock:

| Frame | Direction | Rule |
|---|---|---|
| `{"type":"clock"}` | Printer to Cloud | Clock request, exactly this text. A Printer that implements deadlines sends it right after each CONNACK and then once per ping interval, as a frame of its own: the ping stays exactly `{"type":"ping"}`. It counts against the inbound budget like a ping. |
| `{"type":"clock","server_ms":<ms>}` | Cloud to Printer | The Cloud's time in Unix epoch milliseconds when it sent the reply, sent at once to the requesting socket only. |

A clock request makes the socket deadline-capable until it closes; a new socket starts without. On a deadline-capable socket the Cloud adds a top-level `deadline_ms` (Unix epoch milliseconds, Cloud time) to every command it delivers on `device/{printer_id}/request` whose payload is a JSON object, except the state syncs below, and replaces a `deadline_ms` that is already there. Any other payload, and every command on a socket that never sent the request, is delivered unchanged, so a Printer that does not implement deadlines receives exactly what it received before.

| Command | `deadline_ms` |
|---|---|
| A Cloud round trip that waits `w` for the answer (`POST /commands` waits 20 s) | Send time + `w` − 2 s, at least 1 s and at most 10 s |
| Every other command: a print start from `/start`, a settings change, a command published on a relay session | Send time + 10 s |

The Cloud's own hibernation state (`pushing.hibernate`, `pushing.awake`) and the settings changes it held while the Printer was offline, sent right after its SUBSCRIBE, carry no `deadline_ms`: they bring the Printer to the Cloud's current state, so they still apply when they arrive late.

```json
{"print":{"command":"pause","param":"","sequence_id":"20017"},"deadline_ms":1795491374123}
```

A Printer that sends the clock request:

- MUST keep an estimate of the Cloud's time that never runs ahead of the Cloud's clock, taken from the clock replies and a monotonic local clock, never from its wall clock. Before its first reply it has no estimate and checks no deadline.
- MUST NOT run a command whose `deadline_ms` is earlier than its estimate when the command arrives, whatever the command, `print.project_file`, `print.gcode_file`, `files.upload` and `pushing.*` included. It answers it with the command's failure reply: `result` `"fail"`, `errno` `-19` (rejected without acting, [Error model](03-message-envelope.md#error-model)) and `reason` `"command expired: received <N> ms after its deadline"`. The Cloud has usually stopped routing that answer by then.
- MUST NOT check `deadline_ms` on the LAN, and MUST NOT pass a Cloud command's `deadline_ms` on to another device.

An error in the estimate makes a command look younger than it is, so it can let a late command run but never refuses a timely one. For a client this means: after a `504 CONNECTOR_TIMEOUT` the command did not start after its deadline, but if the Printer received it in time it may still have run, so the client reads the status before it retries.

> **Reference implementation.** OrcaSonar takes each reply as a sample `server_ms` minus its monotonic clock at receipt, and estimates the Cloud's time as its monotonic clock plus the largest sample, each sample lowered by 500 ppm of the time since it was taken. It keeps the samples across reconnects of one process. It logs a refused command as `cloud command expired`, with the namespace, command, `sequence_id` and how late it arrived.

## Printing through the Cloud

The Printer never accepts an upload from the client through the Cloud. The client stores the G-code in the Cloud and the Cloud tells the Printer to download it. What the Printer does with that command is defined in [`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer).

```mermaid
sequenceDiagram
    autonumber
    participant Slicer
    participant Cloud
    participant Printer
    Slicer->>Cloud: POST /api/v1/printers/{id}/print-jobs/uploads
    Cloud-->>Slicer: 200 {job_id, upload_url, expires_at, max_bytes}
    Slicer->>Cloud: PUT {upload_url} (raw G-code, no Authorization)
    Cloud-->>Slicer: 200
    Slicer->>Cloud: POST /api/v1/printers/{id}/print-jobs/{job_id}/start {filename, start: true}
    Cloud->>Printer: {"print":{"command":"project_file","url":".../download?token=...","start":true,...}}
    Cloud-->>Slicer: 200 {accepted: true, job_id, sequence_id, filename, size, audit}
    Printer->>Cloud: GET .../print-jobs/{job_id}/download
    Printer-->>Cloud: project_file answer (result success or fail)
    Slicer->>Cloud: GET /api/v1/printers/{id}/events (command.acknowledged / command.failed with command_id = sequence_id)
```

| Step | Request | Answer |
|---|---|---|
| 1 | `POST /api/v1/printers/{printer_id}/print-jobs/uploads` (operator or owner; body `{}`) | `200 {"job_id","upload_url","expires_at","max_bytes"}`; the URL is a pre-signed HTTPS PUT valid 30 minutes; `max_bytes` is 209715200. `503 PRINT_JOB_UPLOAD_NOT_CONFIGURED` where pre-signed uploads are unavailable (use the [single-request route](#single-request-upload)) |
| 2 | `PUT {upload_url}` with the raw G-code; no `Authorization` | 2xx from the storage host |
| 3 | `POST /api/v1/printers/{printer_id}/print-jobs/{job_id}/start` with `filename` (optional, up to 160 characters, made safe and given a `.gcode` suffix), `start` (boolean, default `true`), `preflight` (`warn`, `gate`, `acknowledge`; default `warn`), optional `filament_mapping` and `additional_param` | `200 {"accepted":true,"job_id","sequence_id","filename","size","audit"}`; errors `404` (nothing uploaded), `409 PRINTER_BUSY`, `409 CONNECTOR_OFFLINE`, `409 AUDIT_WARNINGS`, `413` |

All requests go to the Cloud API host with `Authorization: Bearer <access-token>`. The user needs operator access to the printer.

### Upload URL and upload

```http
POST /api/v1/printers/11111111-1111-4111-8111-111111111111/print-jobs/uploads HTTP/1.1
Host: api.example.com
Authorization: Bearer <access-token>
Content-Type: application/json

{}
```

```json
{"job_id":"5d0c7e2a-0000-4000-8000-000000000001","upload_url":"https://uploads.example.com/print-jobs/5d0c7e2a?signature=<opaque>","expires_at":1763014145,"max_bytes":209715200}
```

`upload_url` is an opaque, presigned HTTPS URL for this one job that is valid for 30 minutes (until `expires_at`) and carries its own authorization. The upload host does not check `Content-Type` or the length; the 200 MiB limit (`max_bytes`) is enforced at `/start`.

```http
PUT /print-jobs/5d0c7e2a?signature=<opaque> HTTP/1.1
Host: uploads.example.com
Content-Type: text/x.gcode
Content-Length: 1834512

; generated by OrcaSlicer
G28
…
```

> **OrcaSlicer.** OrcaSlicer PUTs to the upload URL without the Cloud bearer token, with `Content-Type: text/x.gcode`, a 5 s connect timeout and a 300 s total timeout, and treats any `2xx` as success. It reports upload percent from bytes sent.

After a step 2 upload the Cloud MAY already send the Printer `print.project_file` with `start:false` and the file name `orca-cloud-{first 8 characters of job_id}.gcode`; step 3 then starts it ([Automatic staging](07-files-and-print-jobs.md#automatic-staging)).

### Starting the job

```http
POST /api/v1/printers/11111111-1111-4111-8111-111111111111/print-jobs/5d0c7e2a-0000-4000-8000-000000000001/start HTTP/1.1
Host: api.example.com
Authorization: Bearer <access-token>
Content-Type: application/json

{"filename":"Cube.gcode","start":true,"filament_mapping":[{"filament_index":0,"ams_id":0,"slot_id":2}]}
```

| Start body field | Type | Required | Description |
|---|---|---|---|
| `filename` | string | no | 1–160 characters. Sanitized into the on-printer name ([`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer)). |
| `start` | boolean | no | Default `true`. `false` only stores the file on the Printer. |
| `preflight` | string | no | `"warn"` (default), `"gate"` or `"acknowledge"`. The Cloud checks the G-code and returns its verdict in `audit`. With `gate`, a finding of severity `warning`, or an audit that could not run (`status: "error"`), answers `409 AUDIT_WARNINGS` and nothing is sent to the Printer. |
| `filament_mapping` | array | no | 1–16 entries of exactly `{filament_index, ams_id, slot_id}`, each an integer 0–255, `filament_index` unique; `[]` is refused. Forwarded into `print.project_file` as given: a client MUST NOT send it for a Printer whose capability manifest does not carry `supported_features.project_file_mapping` `true` ([Capability advertisement](06-filament.md#capability-advertisement)). |
| `additional_param` | object | no | Forwarded verbatim into `print.project_file`. |

The body is limited to 16 KiB; a missing or empty body counts as `{}`.

```json
{"accepted":true,"job_id":"5d0c7e2a-0000-4000-8000-000000000001","sequence_id":"2004211337","filename":"Cube.gcode","size":1834512,"audit":{"schema":"orca.print_audit.v1","status":"ok","etag":"\"a1b2c3\"","generated_at":1763012400,"findings":[],"summary":{"slicer":null,"flavor":null,"printer_model":null,"nozzle_temp_c":220,"bed_temp_c":60,"max_z_height_mm":20,"printable_height_mm":null,"estimated_time_seconds":3725,"filament_used_mm":10500.5}}}
```

`accepted` means the command reached the Printer, not that printing started. The Printer answers once, after the download (and the start); that answer is recorded in `GET /api/v1/printers/{printer_id}/events` as `command.acknowledged` or `command.failed` with `payload.command_id` equal to the returned `sequence_id`, and is not delivered on the relay channel.

Error bodies are `{"error":{"code":"…","message":"…"}}`.

| Status | `error.code` | Meaning |
|---|---|---|
| 400 | `VALIDATION_ERROR` | Bad body, or the uploaded object is empty |
| 403 / 404 | `FORBIDDEN` / `NOT_FOUND` | No operator access, unknown printer, or nothing uploaded for this `job_id` |
| 409 | `PRINTER_BUSY` | `start: true` while the printer's last status is printing or paused and it is online |
| 409 | `AUDIT_WARNINGS` | `preflight: "gate"` blocked the start; the body also carries `audit`. Repeat with `"acknowledge"` |
| 409 | `CONNECTOR_OFFLINE` | The Printer has no Cloud session; nothing was sent |
| 413 | `PAYLOAD_TOO_LARGE` | The uploaded G-code is over 200 MiB (it is deleted), or the request body is over 16 KiB |
| 429 | `RATE_LIMITED` | With `Retry-After: 60` |
| 503 | `PRINT_JOB_UPLOAD_NOT_CONFIGURED`, `PRINTER_RELAY_NOT_CONFIGURED` or `TEMPORARILY_UNAVAILABLE` | The last one with `Retry-After` |

### Single-request upload

The Cloud also accepts a single request, `POST /api/v1/printers/{printer_id}/print-jobs?filename=…&start=true|false&stage=true|false`, with the raw G-code as the body (a non-zero `Content-Length` of at most 200 MiB; both query flags default to `true`). It does steps 1–3 in one request: it stores the file, sends the same `print.project_file` immediately, always auditing in `warn` mode, and answers like step 3. With `stage=false` it only stores the file and answers `{"job_id","filename","size","audit"}`, and a later `/start` dispatches it. The route refuses bodies over 209715200 bytes with `413 PAYLOAD_TOO_LARGE`, and a body over 100 MiB can be refused with `413` before it reaches the route, so larger files use the three steps ([L-CLOUD-06](appendix-c-known-limitations.md#l-cloud-06)).

> **OrcaSlicer.** OrcaSlicer's cloud *Print* performs steps 1 and 2 (with `Content-Type: text/x.gcode`) and then, instead of calling `/start`, publishes `print.gcode_file` with `param` set to its upload name (for example `Cube.gcode`) on its account session ([L-SLICER-10](appendix-c-known-limitations.md#l-slicer-10)). Four things follow:
>
> - The Cloud drops the command because its 19-digit `sequence_id` is outside the 1–16 digits it accepts, so the command does not reach the Printer ([L-SLICER-05](appendix-c-known-limitations.md#l-slicer-05)).
> - Where automatic staging is active, the Printer receives the upload as `orca-cloud-<first 8 characters of job_id>.gcode` with `start: false`; nothing starts it.
> - If the `print.gcode_file` did reach a Printer, its `param` would name a file the Cloud never delivered under that name: the Printer would answer `errno -19`, or print an older file of the same name if one is in storage.
> - The Slicer reports success as soon as the command is published.
>
> A Printer implementer needs no special handling: implement `print.project_file`, and answer `print.gcode_file` for a missing file with an error.

## Camera through the Cloud

A camera viewer, the Slicer or a browser, never connects to the Printer. It mints a live token, opens a signaling socket on the API host, and exchanges WebRTC signaling with the Printer through it; the video then flows peer to peer. The Printer's side of the signaling and of the WebRTC session is in [Cloud camera (WebRTC)](08-camera.md#cloud-camera-webrtc), and [End-to-end sequence](08-camera.md#end-to-end-sequence) shows both sides together.

The frames arrive as the camera captures them. A viewer SHOULD turn them upright with the orientation in the printer's `status_snapshot.status.camera` (`flip_horizontal`, `flip_vertical`, `rotation`), on screen and in every image it saves, as [Camera orientation](08-camera.md#camera-orientation) defines. A printer whose checkpoint carries no orientation is shown as sent.

### Live token

The viewer mints a live token, authenticated with its user access token ([Authentication](#authentication)).

```http
POST /api/v1/printers/{printer_id}/live-token HTTP/1.1
Host: api.example.com
Authorization: Bearer <access-token>
Content-Type: application/json
Content-Length: 2

{}
```

An optional query `purpose=camera|timelapse` defaults to `camera`.

| Response field | Type | Required | Description |
|---|---|---|---|
| `token` | string | Yes | Live token for the signaling socket, valid for 12 h |
| `expires_at` | integer | Yes | Expiry, Unix seconds |
| `ice_servers` | array of object | No | `{urls: array of string, username?: string, credential?: string}`, with only `stun:`, `stuns:`, `turn:` and `turns:` URLs. Present only when the Cloud minted TURN credentials, and only for printers whose connector advertises `camera` or `timelapse`, or that hold a live camera signaling path. The production Cloud mints none ([L-CLOUD-08](appendix-c-known-limitations.md#l-cloud-08)). |
| `ice_servers_ttl_seconds` | integer | With `ice_servers` | Credential lifetime: 600 s for `camera`, clamped to 300–86400 s and to the token's remaining life. Renew before it lapses. |

```http
HTTP/1.1 200 OK
Content-Type: application/json
Cache-Control: no-store

{"token":"<live-token>","expires_at":1763074800,"ice_servers":[{"urls":["stun:stun.example.com:3478","turn:turn.example.com:3478?transport=udp","turns:turn.example.com:443?transport=tcp"],"username":"<turn-username>","credential":"<turn-credential>"}],"ice_servers_ttl_seconds":600}
```

Errors use the body `{"error":{"code","message"}}`. They are: `400` (invalid `purpose`), `401` (not signed in), `404 NOT_FOUND` (no access to the printer, so its existence is not revealed), `429 RATE_LIMITED` (per user, with `Retry-After: 60`) and `500 PRINTER_LIVE_TOKEN_CONFIG_ERROR`.

### Signaling socket

The viewer opens the signaling socket on the same host, port 443:

```http
GET /api/v1/printers/{printer_id}/camera/live?token=<live-token> HTTP/1.1
Host: api.example.com
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Version: 13
Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==
```

| Upgrade answer | Meaning |
|---|---|
| `101` | Accepted. The viewer now counts toward demand. |
| `426 WEBSOCKET_REQUIRED` | Not a WebSocket upgrade |
| `401 UNAUTHORIZED` | Live token invalid or expired |
| `404 NOT_FOUND` | No access to the printer |
| `429` (`VIEWER_LIMIT`, `PRINTER_VIEWER_LIMIT`, `RATE_LIMITED`) | Too many open viewer sockets for this user (`VIEWER_LIMIT`) or for this printer (`PRINTER_VIEWER_LIMIT`, 32 by default). Every kind of viewer socket counts, not only camera ones. `RATE_LIMITED` means too many upgrades, with `Retry-After: 60`. |
| `503` (`VIEWER_CAPACITY`, `TEMPORARILY_UNAVAILABLE`, `PRINTER_RELAY_NOT_CONFIGURED`) | Try again later. `VIEWER_CAPACITY` and `TEMPORARILY_UNAVAILABLE` carry `Retry-After`. |
| `500 PRINTER_LIVE_TOKEN_CONFIG_ERROR` | Cloud misconfiguration |

### Signaling frames

All frames are JSON text of at most 32768 characters. Larger frames and unknown types are dropped. The Cloud closes a viewer socket that sends nothing for 180 s (`4408`), or more than 200 frames in 10 s (`4429`).

| Viewer → Cloud | Fields | Purpose |
|---|---|---|
| `ping` | — | Keepalive: exactly the text `{"type":"ping"}`, answered `{"type":"pong"}`. Browsers send it every 30 s. |
| `camera.mode` | `transport`: string `webrtc` \| `relay`; `viewer_id`: string, optional | Declares the viewer's transport (a new socket starts as `relay`). When a socket in `webrtc` mode closes, the Cloud leaves its peer running. When any other socket closes, the Cloud sends `webrtc.closed` for it. On a reconnected socket, `viewer_id` names that user's existing peer so the Cloud ties it to the new socket. Each change of mode makes the Cloud resend the current demand to the Printer. `relay` only names a viewer that has not declared WebRTC: the Cloud relays no video, drains binary frames a Printer sends, and always reports `relay_viewer_count` 0, so a Printer implements nothing for it. |
| `webrtc.offer` | `sdp`: string | SDP offer, forwarded to the Printer with this socket's `viewer_id` |
| `webrtc.ice` | `candidate`: object (RTCIceCandidateInit) | Trickled viewer candidate, the object a browser's `RTCIceCandidate.toJSON()` returns. Only `candidate` is forwarded, unchanged, whatever its JSON type, and the Printer ignores one that is not an object ([Printer side: frames](08-camera.md#printer-side-frames)). |
| `webrtc.closed` | — | The viewer ended its peer. If this socket's offer reached the Printer, the Cloud forwards `webrtc.closed` to the Printer. |

A `webrtc.offer` frame as OrcaSlicer sends it:

```json
{"type":"webrtc.offer","sdp":"v=0\r\no=rtc 2915320453 0 IN IP4 127.0.0.1\r\ns=-\r\nt=0 0\r\na=group:BUNDLE 0\r\na=msid-semantic:WMS *\r\na=ice-options:ice2,trickle\r\na=fingerprint:sha-256 4A:1F:9C:22:7B:3E:D0:85:6C:11:AF:93:5D:E2:08:B7:31:C4:6E:9A:F0:2D:17:58:BB:46:0C:E9:73:A5:12:DF\r\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\nc=IN IP4 0.0.0.0\r\na=mid:0\r\na=sendrecv\r\na=sctp-port:5000\r\na=max-message-size:1048576\r\na=setup:actpass\r\na=ice-ufrag:pX3k\r\na=ice-pwd:Vt9QeL0Ww5yFhR2nC8sJm1aZ\r\n"}
```

| Cloud → viewer | Fields | Purpose |
|---|---|---|
| `webrtc.answer` | `viewer_id`, `sdp` | Printer's answer |
| `webrtc.ice` | `viewer_id`, `candidate`: object | Printer candidate |
| `webrtc.unavailable` | `reason`: string; `viewer_id` when the Printer sent it | `busy`, `disabled` or `error` from the Printer. The Cloud itself answers `offline` when the Printer has no signaling path, and `error` when it could not deliver the offer. |
| `camera.started` | — | The Printer's camera source started (sent to every viewer of the printer) |
| `camera.error` | `error`: `{message: string}` | The Printer's camera source failed (sent to every viewer) |
| `pong` | — | Keepalive reply |

### Viewer timeouts and limits

| Item | Value |
|---|---|
| Viewer socket idle limit | 180 s with no inbound frame (`4408`) |
| Viewer rate limit | 200 frames per 10 s (`4429` close) |
| Live token lifetime | 12 h |
| TURN credential lifetime | 600 s for camera (300 s to 86400 s range) |
| Slicer first-frame deadline | ~16 s from starting, then the attempt fails |

> **OrcaSlicer.** For a cloud printer OrcaSlicer's camera is always WebRTC through the Cloud. It builds the token and socket URLs from its API base URL, with `wss://` for an `https://` base and `ws://` for an `http://` one. It mints the token without `purpose` and opens the socket before it creates its PeerConnection, with the `ice_servers` it received or, when they are absent, the public STUN servers the Cloud's web client uses. Right after the upgrade it sends its offer, and it trickles candidates as `{"type":"webrtc.ice","candidate":{"candidate":"candidate:…","sdpMid":"0"}}`. The Slicer holds Printer candidates that arrive before the answer, and accepts them as objects or strings. It sends `{"type":"ping"}` every 30 s and ignores `camera.started`, `camera.error` and `pong`.
>
> When its DataChannel opens, the Slicer sends `{"type":"camera.mode","transport":"webrtc"}`, so from then on the Cloud leaves its peer running when the socket closes. If the socket closes after that, the view keeps playing and the Slicer opens a new socket with a new token, first after 2 s, then after twice the previous wait up to 30 s, until one opens; the wait starts over after a socket that stayed open 30 s. When the Cloud refuses the new token with 401, the Slicer refreshes its session, as after any 401 from the API host, and tries again after the next wait; a 404, or a refresh the auth host rejects, is a failure as described below. Its first frame on the new socket is `camera.mode` with `transport` `webrtc` and the `viewer_id` of the Printer's answer, which ties the socket to the running peer. When the user stops the view, the Slicer sends `{"type":"webrtc.closed"}` if it sent an offer, then closes the socket.
>
> OrcaSlicer treats a socket close before its DataChannel opens, `webrtc.unavailable`, an answer it cannot apply, ICE failure or disconnection, or a binary message that is not a decodable JPEG as a failure, and it gives up when no frame arrives within about 16 s of starting. A failure tears down both the peer and the socket. The Slicer then starts the view again by itself, with a new token, socket and offer, 5 s after the first failure and 5 s later after each further one, unless the reason was `busy` or `disabled`.

## Limits and errors

The relay session's own limits are in [MQTT session rules](#mqtt-session-rules) and [Close codes](#close-codes), and those of the camera socket in [Viewer timeouts and limits](#viewer-timeouts-and-limits). This section covers the REST routes.

### Errors

Two body shapes exist:

```json
{ "error": "invalid_token" }
```

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Invalid request body.",
    "details": [ { "field": "printer_name", "issue": "Required" } ]
  }
}
```

| Status | Codes | Client action |
|---|---|---|
| 400 | `VALIDATION_ERROR` (optional `details[]` of `{field, issue}`) | Fix the request |
| 401 | `missing_authorization`, `invalid_token`, `invalid_token_claims`, `invalid_token_stale`, `invalid_token_revoked`, `user_banned` (string form); `UNAUTHORIZED` (structured) | Refresh once and retry; sign out only if the refresh is rejected |
| 403 | `FORBIDDEN` (role too low), `MFA_REQUIRED` (step up; do not sign out), `OAUTH_CLIENT_API_ACCESS_DENIED` | |
| 404 | `NOT_FOUND` (also for a printer the caller cannot see), `PAIRING_CODE_NOT_FOUND`, `USER_NOT_FOUND` | |
| 409 | `CONNECTOR_OFFLINE`, `PRINTER_BUSY`, `PRINTER_LIMIT_REACHED`, `MEMBER_LIMIT_REACHED`, `AUDIT_WARNINGS` | |
| 413 | `PAYLOAD_TOO_LARGE` | |
| 426 | `WEBSOCKET_REQUIRED` (a relay route called without `Upgrade: websocket`) | |
| 429 | `RATE_LIMITED`, `PAIRING_CODE_LIMIT_REACHED`; `VIEWER_LIMIT`, `PRINTER_VIEWER_LIMIT` (printer-session upgrade, see [MQTT session rules](#mqtt-session-rules)) | Wait `Retry-After` (60 s) when present; for the connection limits, close another session first |
| 502 | `RELAY_ERROR` | Retry |
| 503 | `TEMPORARILY_UNAVAILABLE` (`Retry-After: 30`), `MAINTENANCE_MODE` (`Retry-After: 60`), `VIEWER_CAPACITY`, `PRINTER_RELAY_NOT_CONFIGURED`, `PRINT_JOB_UPLOAD_NOT_CONFIGURED` | Retry after the delay; never sign out |
| 504 | `CONNECTOR_TIMEOUT` | No echo within the wait. A Printer that sends the clock request does not start a command after its deadline (10 s), but any Printer may still have run one it received in time: read the status before retrying ([Command deadline](#command-deadline)) |

### Rate limits

Limits are counted over 60 s windows per account (per account and printer for commands). Over the limit the Cloud answers `429 RATE_LIMITED` with `Retry-After: 60`.

| Route | Limit |
|---|---|
| Relay WebSocket upgrades (`/printers/mqtt`, `/printers/{id}/mqtt`, camera, timelapse) | 120 |
| `POST /printers/{id}/commands` | 120 per printer |
| `POST /printers/{id}/live-token` | 60 |
| `POST /printers/pairing-codes` | 20 |
| `POST /printers/pairing-codes/status`, `PATCH /printers/pairing-codes` | 120 |
| Print-job uploads; print-job starts | 120 each |
| `GET /printers/overview` | 60 |

## Cloud flows and OrcaSlicer

Every chapter describes what the protocol defines, and a Printer implements that. The table says, per Cloud flow, whether today's OrcaSlicer performs it. A Printer needs no workaround for any "no": it implements the protocol column and is then ready for a client that does.

| Flow | Defined by the protocol | Performed by today's OrcaSlicer |
|---|---|---|
| Printer list and presence | Yes: [List printers](#list-printers) | Yes, but presence is taken from the last checkpoint instead of `relay.connector_online` ([L-SLICER-11](appendix-c-known-limitations.md#l-slicer-11)) |
| Live status | Yes: [Status flow](#status-flow), [Hibernation](09-cloud-printer.md#hibernation) | Yes, on its account session. Its dropped file-browser and print requests and its silence probe's `pushing.start` count as strikes, and eight within 60 s close the session, which the Slicer reopens a second later ([L-SLICER-05](appendix-c-known-limitations.md#l-slicer-05), [L-SLICER-23](appendix-c-known-limitations.md#l-slicer-23)) |
| Control (pause, resume, stop, temperatures, other commands) | Yes: [Publishing commands](#publishing-commands) | Yes, on its account session, with the same interruption ([Publishing commands](#publishing-commands)) |
| Print | Yes: [Printing through the Cloud](#printing-through-the-cloud), [`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer) | No: it uploads but never calls `/start`, and its `print.gcode_file` is dropped by the Cloud ([L-SLICER-10](appendix-c-known-limitations.md#l-slicer-10), [L-SLICER-05](appendix-c-known-limitations.md#l-slicer-05)) |
| File browser (`files.list`, `files.metadata`, `files.delete`) | Yes: [File browser](07-files-and-print-jobs.md#file-browser-the-files-namespace) | No: the Cloud drops its requests, whose `sequence_id`s have 19 digits ([L-SLICER-05](appendix-c-known-limitations.md#l-slicer-05)) |
| Thumbnails (`files.thumbnails`) | Yes: [`files.thumbnails`](07-files-and-print-jobs.md#filesthumbnails-cloud) | No, for the same reason ([L-SLICER-05](appendix-c-known-limitations.md#l-slicer-05)) |
| Camera (WebRTC) | Yes: [Camera through the Cloud](#camera-through-the-cloud), [Cloud camera](08-camera.md#cloud-camera-webrtc) | Yes: [Camera through the Cloud](#camera-through-the-cloud) |

The Cloud's web dashboard drives every flow in the table, through the Cloud's REST routes; from the Printer's side the commands are the same, so it is the client a Printer can test its Cloud leg against.

## Implementation checklist

For a client:

- [ ] Sign in with PKCE through the auth host; send `apikey` there and `Authorization: Bearer` on the API host.
- [ ] Refresh before `exp`; store the rotated refresh token before using it; sign out only when a refresh is rejected with 400, 401 or 403.
- [ ] Take printer ids from `GET /api/v1/printers` and ignore unknown response fields.
- [ ] Open `wss://` + API host + `/api/v1/printers/mqtt` with subprotocol `mqtt`; send CONNECT with clean session and no will.
- [ ] Subscribe exactly `device/{printer_id}/report` and wait for SUBACK `0x00` before publishing.
- [ ] Publish only catalogue commands with one namespace, a 1–16 digit `sequence_id` and at most 32 KiB.
- [ ] Do not send `pushing.hibernate` or `pushing.awake`: they are the Cloud's own. Use `pushing.pushall` for a full state.
- [ ] Read presence from `relay.connector_online`; reconnect after any close and after the printer list changes.
- [ ] Start cloud prints with the print-job routes.
- [ ] Watch a camera with a live token and the signaling socket, trickling candidates as RTCIceCandidateInit objects; the Cloud closes a socket that sends nothing for 180 s.
- [ ] Turn the camera's frames upright, on screen and in saved images, with `status_snapshot.status.camera` (`flip_horizontal`, `flip_vertical`, `rotation`).
- [ ] On REST errors, refresh once after a 401, wait `Retry-After` when present, and never sign out on a 503; after a 504, read the status before retrying.
- [ ] To show a console, poll `?watch=1&console=1`, pass the last cursor back as `console_after`, and mark a gap when `gap` is `true` or `n` jumps.

For a Printer that is reached through the Cloud (each item is specified in [Cloud relay: printer side](09-cloud-printer.md) or in the chapter it links to):

- [ ] Accept commands from the Cloud with exactly the payloads a LAN Slicer sends; do not depend on any field the Cloud could add, because it adds none except a minted `sequence_id` on a REST command that had none and, for a Printer that sends the clock request, a top-level `deadline_ms`.
- [ ] If you send the clock request, refuse a command that arrives after its `deadline_ms` by an estimate of the Cloud's time that never runs ahead of it, with `errno` `-19`, and never check `deadline_ms` on the LAN ([Command deadline](#command-deadline)).
- [ ] Put `result` and the request's `sequence_id` in the namespace body of every command answer, and never `result` in telemetry, so the Cloud routes answers to the requester and fans telemetry out.
- [ ] Answer `pushing.pushall` with a full `print.push_status` (`msg` 0) and no `result`.
- [ ] With the `hibernate` capability, honour every `pushing.hibernate` / `pushing.awake` on the Cloud session, whatever band its `sequence_id` is in, and send no snapshot on `awake` ([Hibernation](09-cloud-printer.md#hibernation)).
- [ ] Accept `sequence_id` strings of up to 16 digits, and suppress no repeated request on the Cloud leg ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).
- [ ] Keep every report small enough that its MQTT packet (topic, packet id and payload) stays within 64 KiB (OrcaSonar caps report payloads at 60 KiB); keep the image data of a `files.thumbnails` answer within `max_bytes` (at most 40960) and the whole answer under 56 KiB.
- [ ] Download and start `print.project_file` from the Cloud URL; a print started through the Cloud arrives this way, not as an upload followed by `print.gcode_file`.
- [ ] Use the Cloud printer UUID in Cloud topics and the LAN device id on the LAN; expect a Slicer to list the two separately.
- [ ] Do not rely on clients seeing any online or offline message on the relay channel; keep the Cloud session alive so `relay.connector_online` stays accurate.
