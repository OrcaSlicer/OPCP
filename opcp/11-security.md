# Security

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter states what OPCP protects, what it leaves open, and the duties a Printer takes on to keep the gaps from widening. Read it before exposing a Printer on a network you do not fully control, before storing any credential, and before deciding what goes into logs. The transports themselves (WebSocket upgrade, MQTT CONNECT, the Cloud connector routes) are defined in [LAN connection and handshake](02-lan-connection.md) and [Cloud relay: printer side](09-cloud-printer.md); this chapter covers only their security properties.

## In brief

- On the LAN the only credential is one shared access code, which authenticates the MQTT session, crosses the network in clear like all other LAN traffic, and gives whoever has it full control of the Printer ([Trust model](#trust-model)).
- Every file route requires the access code as `X-Api-Key`; without TLS the code and the files cross the network in clear. The identity endpoints do not require it ([Trust model](#trust-model)).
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
| LAN session, `ws://{host}:8280/mqtt` | MQTT CONNECT: user name `orcasonar`, password = the Printer's access code | No. Version 1.1 defines no LAN TLS ([TLS](02-lan-connection.md#tls)) | Anyone on the LAN who knows the access code |
| LAN identity endpoints (`GET /`, `GET /upnp/device.xml`) | Nothing | No | Anyone on the LAN |
| LAN file routes (`/files/…` on the session port: space, list, metadata, downloads and their pictures, uploads, delete, move, mkdir, rmdir) | The nonempty access code as `X-Api-Key`, on every request ([One file API at two addresses](07-files-and-print-jobs.md#one-file-api-at-two-addresses)) | No (`http://`) unless the session uses TLS | Anyone who knows the access code |
| Printer → Cloud (HTTPS calls, `wss://` session) | `Authorization: Bearer <connector-token>` | TLS | The Cloud |
| Slicer → Cloud (`wss://{api}/api/v1/printers/mqtt`, and the file routes under `https://{api}/api/v1/printers/{printer_id}`) | `Authorization: Bearer <access-token>` of the signed-in user | TLS, certificate and host name verified | The Cloud |

What the protocol does **not** provide on the LAN:

- **No confidentiality by default.** The access code crosses the network in clear inside the MQTT CONNECT packet, and every command, reply and report is readable by anyone who can observe the traffic.
- **One shared credential, no per-user identity.** Every holder of the access code has full control of the Printer. There is no per-command authorisation: `print.gcode_line` runs arbitrary G-code, and `system.get_access_code` returns the credential itself.
- **No replay protection.** `sequence_id` is a correlation id, not a nonce. Sequence ids are not unique across clients or sessions.
- **No private replies.** Every reply is published on the report topic and reaches every subscribed client.
- **File requests in clear.** Every file route carries the access code, which crosses the network without TLS, and so do the files.

## LAN credentials

The **access code** is the only LAN secret the Slicer knows. The Slicer sends it as the MQTT password with the user name `orcasonar` ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)).

- A Printer MUST refuse a CONNECT whose password does not match its access code. It SHOULD refuse with CONNACK return code `5`; [CONNACK](02-lan-connection.md#connack) gives the Slicer's reaction to each return code.
- A Printer SHOULD generate its access code randomly on first start, SHOULD show it to the owner on a local screen or management page, and SHOULD replace it on factory reset.
- A Printer SHOULD limit failed CONNECT attempts per source address. The Slicer retries a failed attempt after 1 s at the earliest, so a limit that allows one attempt per second per client never blocks it.
- A Printer MUST reject missing, empty or incorrect access codes on every file route, including from trusted addresses, and SHOULD limit failed HTTP authentication attempts. A client MUST NOT follow redirects on requests carrying the access code.
- `system.get_access_code` returns the code to any authenticated LAN client. A Printer that offers it MUST put the code only in that reply, never in `push_status`. On the LAN the reply reaches every subscribed client, all of which already hold the code.

```json
{"system":{"command":"get_access_code","sequence_id":"2000004710"}}
```

```json
{"system":{"command":"get_access_code","sequence_id":"2000004710","access_code":"<access-code>","result":"success","errno":0,"reason":""}}
```

## Topic and endpoint permissions

| Resource | Clients may | Why |
|---|---|---|
| `device/{device_id}/request` | publish only | Commands enter here |
| `device/{device_id}/report` | subscribe only | Only the Printer publishes reports. A client that could publish here could forge status, or forge a `system.get_access_code` reply, which the Slicer stores as the printer's access code |
| `device/{device_id}/capability` | subscribe only | Retained capability manifest, if the Printer publishes one. Not part of the protocol; no client reads it |

A Printer SHOULD enforce this table in its broker.

The `/mqtt` WebSocket endpoint is reachable from web browsers, and a cross-origin WebSocket upgrade is not subject to CORS, so a web page a LAN user visits can open a socket to the Printer and guess access codes. The Slicer sends no `Origin` header. A Printer SHOULD therefore refuse (`403`) an upgrade that carries an `Origin` header unless the origin is same-origin with a `Host` the Printer answers to, or is explicitly allowed by the owner. A Printer SHOULD accept only `Host` values it recognises (IP literals, `localhost`, its `*.local` name, its device id) on any HTTP endpoint that changes state or returns private data, which defeats DNS rebinding.

## Transport security (TLS)

Plain `ws://` is the interoperable LAN transport: a Printer MUST offer it. A Printer that also offers `wss://` is checked as in the table below, so a certificate that does not match the address the user typed is refused.

| Leg | TLS | Verification |
|---|---|---|
| Slicer → Printer session | Not defined in 1.1 ([TLS](02-lan-connection.md#tls)) | When used: certificate chain plus host name, or IP address SAN when `{host}` is an IP literal |
| Slicer → Printer HTTP (the file routes) | As the session | As the session |
| Printer → Cloud | HTTPS and `wss://` | A Printer MUST verify the Cloud's certificate and host name: the connector token is a long-lived bearer credential |
| Slicer → Cloud | Always HTTPS and `wss://` | Always verified |

## Cloud credentials

| Credential | Holder | Shape | Lifetime | Rules |
|---|---|---|---|---|
| Connector token | Printer | `oconn_` followed by 64 lowercase hex characters | No expiry, no refresh; valid until the pairing ends | Returned once at registration and cannot be recovered. A Printer MUST store it durably, readable only by the service that uses it, and MUST NOT log it |
| User access token | Client | JWT ([Session object](10-cloud-client.md#session-object)) | Expires at its `exp`; the client refreshes it ([Refresh](10-cloud-client.md#refresh)) | Never reaches the Printer |
| User refresh token | Client | Opaque | Single use; rotated by every refresh ([Refresh](10-cloud-client.md#refresh)) | Never reaches the Printer |
| Print download token | Printer, per job | `token` query parameter of a Cloud download URL | 15 minutes; valid only for that printer and job | A Printer SHOULD send it as `Authorization: Bearer` instead of in the query string, and MUST NOT log the URL with the token |
| Relay ticket | Client | `token` query parameter of the account-session upgrade ([Relay ticket](10-cloud-client.md#relay-ticket)) | 60 seconds | Names the account only. A client requests one for each upgrade and MUST NOT store it or log the URL with it. Never reaches the Printer |

A Printer MUST fail closed when the Cloud rejects its token: it runs no Cloud commands while rejected, and it clears its pairing only under the definitive-rejection rules of [Self-deauth](09-cloud-printer.md#self-deauth).

## Reply confidentiality on the Cloud

The Cloud relays each Printer report to every Slicer watching that printer, but it routes **replies** only to the client that sent the command. It tells them apart by structure: a message whose namespace object contains a `result` field is a reply ([Commands the Printer receives](09-cloud-printer.md#commands-the-printer-receives)). Therefore:

- Every reply MUST carry `result` in its namespace object. A reply without `result` is treated as status and broadcast to every viewer, which for `system.get_access_code` would disclose the LAN credential to people who may only view the printer.
- A `push_status` report MUST NOT carry `result`, nor a `sequence_id` from the band the Cloud mints for its own requests ([`sequence_id`](03-message-envelope.md#sequence_id)). It would be treated as a reply and never reach the viewers.

The Cloud also filters commands before they reach a Printer ([Publishing commands](10-cloud-client.md#publishing-commands)): a command body must be a JSON object with exactly one key naming a known namespace, a `command` of at most 80 characters on the Cloud's allowlist, an optional numeric-string `sequence_id` of 1–16 digits, and at most 32 KiB in total. Read commands (`pushing.pushall`, `info.get_version`, `info.get_capabilities`, `info.get_print_history`) are open to anyone the printer is shared with; every other command, `system.get_access_code` included, needs the operator role, and the update commands (`upgrade.start`, `upgrade.upgrade_confirm`, `upgrade.consistency_confirm`, `system.set_update_policy`) need the owner. Commands that would make a Printer fetch or overwrite something are narrowed further: a `print.project_file` must point at the Cloud's own download URL for that printer, and `upgrade.start` passes only as `{"command":"start","module":"orcasonar"}` with no URL. The Cloud's file routes check the caller's role too ([One file API at two addresses](07-files-and-print-jobs.md#one-file-api-at-two-addresses)): free space, a listing, metadata, a picture and a download from the `timelapse` root are open to anyone the printer is shared with, while a download from `gcodes` and every write need the operator role, and writes stay in the `gcodes` root. A Printer that accepts download URLs or file operations from any other source performs these checks itself.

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

Treat every `push_status` as visible to every connected client and every Cloud viewer, and every reply as visible to every LAN client: a client may also write every report and reply it receives, `system.get_access_code` replies included, to its logs.

## Rate limiting and storm protection

| Party | Limit | On excess |
|---|---|---|
| Printer, LAN commands | A Printer SHOULD bound the commands it queues per client and the commands it executes per second. An emergency stop (`print.emergency_stop`, or `print.gcode_line` containing `M112`) SHOULD bypass any queue and any command rate limit; a Printer MAY bound emergency stops separately | Implementation-defined. The Slicer cannot tell a dropped command from a lost one: it simply gets no reply |
| Printer → Cloud reconnect | MUST back off exponentially with jitter between failed attempts: 1, 2, 4 … 32 s, then 32 s ([Reconnection](09-cloud-printer.md#reconnection)). MUST NOT redial sooner than a `Retry-After` the Cloud sent. SHOULD retry a token rejection only every few minutes | — |
| Cloud, connector session | 600 inbound units per 10 s, where each WebSocket frame, pings included, costs one unit and each further MQTT packet or SUBSCRIBE or UNSUBSCRIBE filter in the same frame one more ([MQTT session rules](09-cloud-printer.md#mqtt-session-rules)) | Socket closed with code `4429` |
| Cloud, connector upgrades | 30 per minute per connector and socket type | `429` with `{"error":{"code":"RATE_LIMITED",...}}` and `Retry-After: 60` |
| Cloud, any MQTT packet | 64 KiB per packet; 64 packets per WebSocket message | Connection closed (`1002` protocol error) |
| Cloud, client relay session | 600 + 20 × (printers covered) inbound units per 10 s; 8 refused publishes within 60 s | `4429`; `4403` after the eighth refused publish |

An emergency stop, `print.emergency_stop` or `print.gcode_line` containing `M112`, SHOULD pass every command queue and command rate limit, the Cloud relay's included: the Printer's own, and the Cloud's command limits ([Rate limits](10-cloud-client.md#rate-limits)). The Printer and the Cloud MAY bound emergency stops separately. The transports' frame and packet budgets above still apply ([`print.emergency_stop`](05-commands.md#printemergency_stop)).

## Input validation and path confinement

A Printer receives commands from every authenticated client and, through the Cloud, from every operator the owner shares the printer with. It MUST validate each command before acting on it:

- **Envelope.** Drop a message without exactly one known namespace, a `command` or a `sequence_id`; answer a `sequence_id` that is not a digit string, and a command the Printer does not implement, with an error reply. Never accept `print.push_status` as an inbound command ([Malformed requests](03-message-envelope.md#malformed-requests)).
- **Paths.** Interpret every file path received on the wire relative to a fixed root, and never let it leave that root: ignore a leading `/`, and reject a path whose `..` segments would leave the root or clamp it inside the root ([The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root)). Reject NUL, CR and LF. Resolve the path without following a symbolic link out of the root.
- **G-code composition.** Never interpolate a string from the wire into a firmware command line. Reject control characters and any character the firmware treats as a separator or comment (`;` and `#` on Klipper-style firmware), then quote and escape. A file name that contains a newline is a G-code injection.
- **Sizes.** Cap every upload and download. Keep every reply and report under 64 KiB when the Printer uses the Cloud.
- **State and capability.** Refuse a command the hardware cannot execute in its present state or configuration. A command that did not run SHOULD get an error reply, not `success` ([Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) gives the case of a command with nothing to act on).

## Residual risks on an untrusted LAN

A Printer that implements everything above still exposes the following on a LAN its owner does not control:

- A passive observer of a `ws://` session or an `http://` upload learns the access code, and with it full control of the Printer, including arbitrary G-code and heater targets.
- Whatever the Printer serves over HTTP without a credential is open to every host in the address ranges it trusts. Read endpoints that skip the `Host` check are also open, through DNS rebinding, to web pages that those hosts' browsers load.
- An active attacker can answer discovery for a printer that is not theirs or intercept a `ws://` session ([Discovery](01-discovery.md)).
- Any client holding the access code sees every reply and every report from every other client.
- An attacker can try access codes as fast as the Printer accepts CONNECT attempts. A short or predictable code, such as a fixed default, falls quickly; a long random code does not.

Version 1.1 defines no LAN TLS ([TLS](02-lan-connection.md#tls)). Owners who need more protection keep printers on a network segment of their own, and use the Cloud relay instead of exposing the Printer's ports beyond the LAN.
