# Security

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter states what OPCP protects, what it leaves open, and the duties a Printer takes on to keep the gaps from widening. Read it before exposing a Printer on a network you do not fully control, before storing any credential, and before deciding what goes into logs. The transports themselves (WebSocket upgrade, MQTT CONNECT, the Cloud connector routes) are defined in [LAN connection and handshake](02-lan-connection.md) and [Cloud relay: printer side](09-cloud-printer.md); this chapter covers only their security properties.

## In brief

- On the LAN the only credential is one shared access code, which authenticates the MQTT session, crosses the network in clear like all other LAN traffic, and gives whoever has it full control of the Printer ([Trust model](#trust-model)).
- The native free-space check and upload require the access code as `X-Api-Key`; without TLS it crosses the network in clear. Identity and thumbnail endpoints do not require that code ([Trust model](#trust-model)).
- On the LAN every reply and every status report reaches every connected client ([Trust model](#trust-model)).
- Refuse a wrong access code, generate the code randomly, and publish it only in the `system.get_access_code` reply ([LAN credentials](#lan-credentials)).
- Make the request topic publish-only and the report topic subscribe-only, and refuse cross-origin WebSocket upgrades ([Topic and endpoint permissions](#topic-and-endpoint-permissions)).
- Serve plain `ws://` on the LAN, and verify the Cloud's certificate on every Cloud connection ([Transport security (TLS)](#transport-security-tls)).
- Store the connector token durably and privately, never log it, and fail closed when the Cloud rejects it ([Cloud credentials](#cloud-credentials)).
- Put `result` in every reply and never in a status report, so that the Cloud delivers replies only to their sender ([Reply confidentiality on the Cloud](#reply-confidentiality-on-the-cloud)).
- Never log a credential, and never publish a URL that embeds one ([Secrets in logs and reports](#secrets-in-logs-and-reports)).
- Bound the commands you queue and execute, and back off with jitter when reconnecting to the Cloud ([Rate limiting and storm protection](#rate-limiting-and-storm-protection)).
- Validate every command, confine every file path to a fixed root, and never paste a string from the wire into a firmware command ([Input validation and path confinement](#input-validation-and-path-confinement)).
- [Residual risks on an untrusted LAN](#residual-risks-on-an-untrusted-lan) lists what stays exposed after all of the above.

## Trust model

| Channel | Authenticates the client with | Encrypted | Who can reach it |
|---|---|---|---|
| LAN session, `ws://{host}:8280/mqtt` | MQTT CONNECT: user name `orcasonar`, password = the Printer's access code | No. The Slicer's TLS path is not interoperable in 1.1 ([TLS](02-lan-connection.md#tls)) | Anyone on the LAN who knows the access code |
| LAN identity endpoints (`GET /`, `GET /upnp/device.xml`) | Nothing | No | Anyone on the LAN |
| LAN thumbnails (`GET /files/thumbnail`, on the session port) | Nothing | No (`http://`) unless the address is `https://` | Whoever the Printer serves without a credential |
| Native LAN free-space check and G-code upload (`GET /files/space`, `POST /files/upload`, on the session port) | The nonempty access code as `X-Api-Key`, on both requests | No (`http://`) unless the session uses TLS | Anyone who knows the access code |
| Legacy LAN free-space check and G-code upload (`GET /server/files/directory`, `POST /server/files/upload`, on port 80, or 443 with `https://`) | Free-space check: nothing. Upload: optionally the access code as `X-Api-Key` | No (`http://`) unless the address is `https://` | Whoever the Printer serves; retained for older clients |
| Printer → Cloud (HTTPS calls, `wss://` session) | `Authorization: Bearer <connector-token>` | TLS | The Cloud |
| Slicer → Cloud (`wss://{api}/api/v1/printers/mqtt`) | `Authorization: Bearer <access-token>` of the signed-in user | TLS, certificate and host name verified | The Cloud |

What the protocol does **not** provide on the LAN:

- **No confidentiality by default.** The access code crosses the network in clear inside the MQTT CONNECT packet, and every command, reply and report is readable by anyone who can observe the traffic.
- **One shared credential, no per-user identity.** Every holder of the access code has full control of the Printer. There is no per-command authorisation: `print.gcode_line` runs arbitrary G-code, and `system.get_access_code` returns the credential itself.
- **No replay protection.** `sequence_id` is a correlation id, not a nonce. Sequence ids are not unique across clients or sessions.
- **No private replies.** Every reply is published on the report topic and reaches every subscribed client.
- **Legacy HTTP exposure.** Older clients use a free-space request without credentials. A Printer retaining that endpoint serves at least its `gcodes` listing to whoever it accepts without a credential. Native file requests require the access code but expose it without TLS.

> **Reference implementation.** OrcaSonar also accepts the MQTT session as plain TCP on port 2026, with the same credentials and topic permissions, and implements no TLS on any LAN listener. Its native file endpoints require the access code. Beside OPCP it serves a Moonraker-compatible HTTP API that, by default, needs no credential from loopback, private and link-local addresses and gives those clients full control of files, G-code and prints ([L-SONAR-15](appendix-c-known-limitations.md#l-sonar-15)).

## LAN credentials

The **access code** is the only LAN secret the Slicer knows. The Slicer sends it as the MQTT password with the user name `orcasonar` ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)).

- A Printer MUST refuse a CONNECT whose password does not match its access code. It SHOULD refuse with CONNACK return code `5`; [CONNACK](02-lan-connection.md#connack) gives the Slicer's reaction to each return code.
- A Printer SHOULD generate its access code randomly on first start, SHOULD show it to the owner on a local screen or management page, and SHOULD replace it on factory reset.
- A Printer SHOULD limit failed CONNECT attempts per source address. The Slicer retries a failed attempt after 1 s at the earliest, so a limit that allows one attempt per second per client never blocks it.
- A Printer MUST reject missing, empty or incorrect access codes on both native file endpoints, including from trusted addresses, and SHOULD limit failed HTTP authentication attempts. A client MUST NOT follow redirects on requests carrying the access code.
- `system.get_access_code` returns the code to any authenticated LAN client. A Printer that offers it MUST put the code only in that reply, never in `push_status`. On the LAN the reply reaches every subscribed client, all of which already hold the code.

```json
{"system":{"command":"get_access_code","sequence_id":"2000004710"}}
```

```json
{"system":{"command":"get_access_code","sequence_id":"2000004710","access_code":"<access-code>","result":"success","errno":0,"reason":""}}
```

> **Reference implementation.** OrcaSonar generates a 12-character access code on first run from the 32-symbol alphabet `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (60 bits of entropy); its simulator uses a fixed, published code. It answers a wrong access code, a wrong user name and a CONNECT without credentials with return code `5`, and a CONNECT that sets the password flag with an empty password with `130`, which is not an MQTT 3.1.1 return code (the Slicer never sends such a CONNECT, because it omits the password when it has no access code). After three failed CONNECTs in a row from one client address, it refuses any attempt from that address that comes less than 0.9 s after its previous one, with return code `5` and without comparing the code; a budget shared by all addresses allows 20 failures at once and then 2 a second, and while it is empty every CONNECT is refused the same way. Wrong codes on the native file endpoints and on its admin UI's writes count in the same limits, which answer them `429` ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)).

## Topic and endpoint permissions

| Resource | Clients may | Why |
|---|---|---|
| `device/{device_id}/request` | publish only | Commands enter here |
| `device/{device_id}/report` | subscribe only | Only the Printer publishes reports. A client that could publish here could forge status, or forge a `system.get_access_code` reply, which the Slicer stores as the printer's access code |
| `device/{device_id}/capability` | subscribe only | Retained capability manifest, if the Printer publishes one. Not part of the protocol: OrcaSonar publishes it and no client reads it |

A Printer SHOULD enforce this table in its broker.

> **Reference implementation.** OrcaSonar's broker enforces the table for the `orcasonar` user and also lets clients read `$SYS/#`. It refuses a subscription to the request topic itself (`0x80`) but grants wildcard filters such as `#` and `device/+/request` (`0`), through which it delivers only report, capability and `$SYS` messages.

The `/mqtt` WebSocket endpoint is reachable from web browsers, and a cross-origin WebSocket upgrade is not subject to CORS, so a web page a LAN user visits can open a socket to the Printer and guess access codes. The Slicer sends no `Origin` header. A Printer SHOULD therefore refuse (`403`) an upgrade that carries an `Origin` header unless the origin is same-origin with a `Host` the Printer answers to, or is explicitly allowed by the owner. A Printer SHOULD accept only `Host` values it recognises (IP literals, `localhost`, its `*.local` name, its device id) on any HTTP endpoint that changes state or returns private data, which defeats DNS rebinding.

> **Reference implementation.** OrcaSonar refuses a `/mqtt` upgrade with `403` when its `Origin` is neither same-origin with a recognised `Host` nor allowed by the owner. It applies the `Host` rule to every request only on `/files/thumbnail` (`403`) and its admin pages; on `/mqtt` and its Moonraker-compatible API it checks `Host` only inside the same-origin test, so a request without an `Origin` header is served whatever its `Host`. Browsers send no `Origin` on a same-origin `GET`, which leaves that API's read endpoints, `GET /access/api_key` included, open to DNS rebinding from a browser in the trusted ranges.

## Transport security (TLS)

Plain `ws://` is the interoperable LAN transport: a Printer MUST offer it. A Printer that also offers `wss://` is checked as in the table below, so a certificate that does not match the address the user typed is refused.

| Leg | TLS | Verification |
|---|---|---|
| Slicer → Printer session | Not interoperable in 1.1. The Slicer dials `wss://{host}:8280/mqtt` only when the stored address begins with `https://`, which almost no configuration keeps ([TLS](02-lan-connection.md#tls), [L-SLICER-08](appendix-c-known-limitations.md#l-slicer-08)) | When used: certificate chain plus host name, or IP address SAN when `{host}` is an IP literal. Trust anchors: the CA file set in the printer preset, if any, otherwise the system store; platform roots are added in both cases. A self-signed certificate works only through that CA file |
| Slicer → Printer HTTP (thumbnails, free-space check, upload) | Follows the same `https://` flag | Same trust anchors |
| Printer → Cloud | HTTPS and `wss://` | A Printer MUST verify the Cloud's certificate and host name: the connector token is a long-lived bearer credential |
| Slicer → Cloud | Always HTTPS and `wss://` | Always verified |

> **Reference implementation.** OrcaSonar uses the operating system's root store for the Cloud and never disables verification. It also accepts an `http://` Cloud URL, which sends the connector token in clear; that form exists for local development only.

## Cloud credentials

| Credential | Holder | Shape | Lifetime | Rules |
|---|---|---|---|---|
| Connector token | Printer | `oconn_` followed by 64 lowercase hex characters | No expiry, no refresh; valid until the pairing ends | Returned once at registration and cannot be recovered. A Printer MUST store it durably, readable only by the service that uses it, and MUST NOT log it |
| User access token | Slicer | Opaque bearer token | Expires; the Slicer refreshes it before opening the Cloud session | Never reaches the Printer |
| User refresh token | Slicer | Opaque | Long-lived | The Slicer keeps it in the operating system's secret store, or in an encrypted file when the user selects that option |
| Print download token | Printer, per job | `token` query parameter of a Cloud download URL | 15 minutes; valid only for that printer and job | A Printer SHOULD send it as `Authorization: Bearer` instead of in the query string, and MUST NOT log the URL with the token |

A Printer MUST fail closed when the Cloud rejects its token: it runs no Cloud commands while rejected, and it clears its pairing only under the definitive-rejection rules of [Self-deauth](09-cloud-printer.md#self-deauth).

## Reply confidentiality on the Cloud

The Cloud relays each Printer report to every Slicer watching that printer, but it routes **replies** only to the client that sent the command. It tells them apart by structure: a message whose namespace object contains a `result` field is a reply ([Commands the Printer receives](09-cloud-printer.md#commands-the-printer-receives)). Therefore:

- Every reply MUST carry `result` in its namespace object. A reply without `result` is treated as status and broadcast to every viewer, which for `system.get_access_code` would disclose the LAN credential to people who may only view the printer.
- A `push_status` report MUST NOT carry `result`, nor a `sequence_id` from the band the Cloud mints for its own requests ([`sequence_id`](03-message-envelope.md#sequence_id)). It would be treated as a reply and never reach the viewers.

The Cloud also filters commands before they reach a Printer ([Publishing commands](10-cloud-client.md#publishing-commands)): a command body must be a JSON object with exactly one key naming a known namespace, a `command` of at most 80 characters on the Cloud's allowlist, an optional numeric-string `sequence_id` of 1–16 digits, and at most 32 KiB in total. Read commands (`pushing.pushall`, `info.get_version`, `info.get_capabilities`, `files.list`, `files.metadata`, `files.thumbnails`) are open to anyone the printer is shared with; every other command, `system.get_access_code` included, needs the operator role. Commands that would make a Printer fetch or overwrite something are narrowed further: a `print.project_file` must point at the Cloud's own download URL for that printer, `upgrade.start` passes only as `{"command":"start","module":"orcasonar"}` with no URL, `files.list` and `files.metadata` may read only the `gcodes` and `timelapse` roots, `files.thumbnails` only `gcodes`, and `files.delete`, `files.move`, `files.mkdir` and `files.rmdir` may write only `gcodes`. A Printer that accepts download URLs or file operations from any other source performs these checks itself.

```mermaid
sequenceDiagram
    participant Slicer
    participant Cloud
    participant Printer
    Slicer->>Cloud: PUBLISH device/ID/request system.get_access_code
    Note over Cloud: one namespace, allowlisted, 32 KiB max, operator role
    Cloud->>Printer: PUBLISH device/ID/request (unchanged)
    Printer-->>Cloud: reply with result field
    Note over Cloud: has result, so it is a reply
    Cloud-->>Slicer: reply to the requesting client only
    Printer-->>Cloud: push_status without result
    Cloud-->>Slicer: report to every viewer of the printer
```

## Secrets in logs and reports

A Printer MUST NOT write any of the following to a log, a report, a trace or a diagnostic endpoint: the access code, the connector token, API keys, pairing codes, print download tokens, passwords, private keys, the user-info part of a URL (`user:pass@`), and query parameters that carry credentials. Where a value must be identifiable in a log, replace it entirely or with a short one-way fingerprint.

A Printer MUST NOT publish a URL that embeds credentials, and MUST NOT publish one with the credential masked: a client cannot use a masked URL and fails silently. It omits the URL instead. A URL whose host is a loopback or unspecified address points a remote client at its own machine: the Printer rewrites that host to its LAN address, and omits the URL while it knows none. [`stream_mode` entries](08-camera.md#stream_mode-entries) applies this rule to `ipcam.stream_mode`.

Treat every `push_status` as visible to every connected client and every Cloud viewer, and every reply as visible to every LAN client: OrcaSlicer writes each report and reply it receives, `system.get_access_code` replies included, to its application log. OrcaSlicer's protocol capture log redacts values by key and header name, but records the `X-Api-Key` header, which carries the access code on an upload, in clear ([Redaction](appendix-b-capturing-traffic.md#redaction)).

> **Reference implementation.** OrcaSonar masks secrets in its logs by keeping the first two and last two characters (`AB****YZ`; one at each end for five or six characters; four characters or fewer become `****`) and strips user-info and credential-shaped query parameters from URLs. The mask leaves part of a secret readable ([L-SONAR-23](appendix-c-known-limitations.md#l-sonar-23)).

## Rate limiting and storm protection

| Party | Limit | On excess |
|---|---|---|
| Slicer, LAN reconnect | Waits 1, 2, 4, 8, 16 s, then 30 s between attempts, without jitter, and starts over at 1 s after a session that reached the CONNACK ([Reconnection and backoff](02-lan-connection.md#reconnection-and-backoff)). Stops on return code 4 or 5 | — |
| Slicer, `pushing.pushall` | At most one every 3 s, except the requests sent at connect ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)) | Request not sent |
| Slicer, `info.get_version` | Re-sent after each reply with incomplete module data, at most 11 times ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)) | — |
| Printer, LAN commands | A Printer SHOULD bound the commands it queues per client and the commands it executes per second | Implementation-defined. The Slicer cannot tell a dropped command from a lost one: it simply gets no reply |
| Printer → Cloud reconnect | MUST back off exponentially with jitter between failed attempts: 1, 2, 4 … 32 s, then 32 s ([Reconnection](09-cloud-printer.md#reconnection)). MUST NOT redial sooner than a `Retry-After` the Cloud sent. SHOULD retry a token rejection only every few minutes | — |
| Cloud, connector session | 600 inbound units per 10 s, where each WebSocket frame, pings included, costs one unit and each further MQTT packet or SUBSCRIBE or UNSUBSCRIBE filter in the same frame one more ([MQTT session rules](09-cloud-printer.md#mqtt-session-rules)) | Socket closed with code `4429` |
| Cloud, connector upgrades | 30 per minute per connector and socket type | `429` with `{"error":{"code":"RATE_LIMITED",...}}` and `Retry-After: 60` |
| Cloud, any MQTT packet | 64 KiB per packet; 64 packets per WebSocket message | Connection closed (`1002` protocol error) |
| Cloud, Slicer session | 600 + 20 × (printers covered) inbound units per 10 s; 8 refused publishes within 60 s | `4429`; `4403` after the eighth refused publish |

> **Reference implementation.** OrcaSonar accepts at most 20 LAN commands per one-second window across all LAN clients together and queues at most 64 waiting commands per client; commands over either limit are dropped without a reply. Its Cloud reconnect uses the waits of [Reconnection](09-cloud-printer.md#reconnection).

## Input validation and path confinement

A Printer receives commands from every authenticated client and, through the Cloud, from every operator the owner shares the printer with. It MUST validate each command before acting on it:

- **Envelope.** Drop a message without exactly one known namespace, a `command` or a `sequence_id`; answer a `sequence_id` that is not a digit string, and a command the Printer does not implement, with an error reply. Never accept `print.push_status` as an inbound command ([Malformed requests](03-message-envelope.md#malformed-requests)).
- **Paths.** Interpret every file path received on the wire relative to a fixed root, and never let it leave that root: ignore a leading `/`, and reject a path whose `..` segments would leave the root or clamp it inside the root ([The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root)). Reject NUL, CR and LF. Resolve the path without following a symbolic link out of the root.
- **G-code composition.** Never interpolate a string from the wire into a firmware command line. Reject control characters and any character the firmware treats as a separator or comment, then quote and escape. A file name that contains a newline is a G-code injection.
- **Sizes.** Cap every upload and download. The Slicer refuses to upload a file larger than 1 GiB. Keep every reply and report under 64 KiB when the Printer uses the Cloud.
- **State and capability.** Refuse a command the hardware cannot execute in its present state or configuration. A command that did not run SHOULD get an error reply, not `success` ([Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) gives the case of a command with nothing to act on).

> **Reference implementation.** For a print start OrcaSonar strips a leading `/`, rejects `..`, control characters and file names that begin with `.`, and rejects `;`, `#` and `*` in the name it passes to Klipper. It caps a staged print file at 512 MiB, and drops a streamed `push_status` that fails its own schema check ([L-SONAR-11](appendix-c-known-limitations.md#l-sonar-11)).

## Residual risks on an untrusted LAN

A Printer that implements everything above still exposes the following on a LAN its owner does not control:

- A passive observer of a `ws://` session or an `http://` upload learns the access code, and with it full control of the Printer, including arbitrary G-code and heater targets.
- Whatever the Printer serves over HTTP without a credential is open to every host in the address ranges it trusts. Read endpoints that skip the `Host` check are also open, through DNS rebinding, to web pages that those hosts' browsers load. On the reference implementation a trusted host has full control without the access code.
- An active attacker can answer discovery for a printer that is not theirs or intercept a `ws://` session ([Discovery](01-discovery.md)).
- Any client holding the access code sees every reply and every report from every other client.
- An attacker can try access codes as fast as the Printer accepts CONNECT attempts. A short or predictable code, such as a fixed default, falls quickly; a long random code does not.

LAN TLS is not interoperable in 1.1 ([TLS](02-lan-connection.md#tls)). Owners who need more protection keep printers on a network segment of their own, and use the Cloud relay instead of exposing the Printer's ports beyond the LAN.
