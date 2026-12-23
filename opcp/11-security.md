# Security

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter states what OPCP protects, what it leaves open, and the duties a Printer takes on to keep the gaps from widening. Read it before exposing a Printer on a network you do not fully control, before storing any credential, and before deciding what goes into logs. The transports themselves (WebSocket upgrade, MQTT CONNECT) are defined in [LAN connection and handshake](02-lan-connection.md); this chapter covers only their security properties.

## In brief

- On the LAN the only credential is one shared access code, which authenticates the MQTT session, crosses the network in clear like all other LAN traffic, and gives whoever has it full control of the Printer ([Trust model](#trust-model)).
- Every byte transfer requires the access code as `X-Api-Key`; without TLS the code and the files cross the network in clear. The identity endpoints do not require it ([Trust model](#trust-model)).
- On the LAN every reply and every status report reaches every connected client ([Trust model](#trust-model)).
- Refuse a wrong access code, and generate the code randomly ([LAN credentials](#lan-credentials)).
- Make the request topic publish-only and the report topic subscribe-only, and refuse cross-origin WebSocket upgrades ([Topic and endpoint permissions](#topic-and-endpoint-permissions)).
- Serve plain `ws://` on the LAN ([Transport security (TLS)](#transport-security-tls)).
- Never log a credential, and never publish a URL that embeds one ([Secrets in logs and reports](#secrets-in-logs-and-reports)).
- Bound the commands you queue and execute ([Rate limiting](#rate-limiting)).
- Validate every command, confine every file path to a fixed root, and never paste a string from the wire into a firmware command ([Input validation and path confinement](#input-validation-and-path-confinement)).
- [Residual risks on an untrusted LAN](#residual-risks-on-an-untrusted-lan) lists what stays exposed after all of the above.

## Trust model

| Channel | Authenticates the client with | Encrypted | Who can reach it |
|---|---|---|---|
| LAN session, `ws://{host}:8280/mqtt` | MQTT CONNECT: user name `orcasonar`, password = the Printer's access code | No. Version 1.1 defines no LAN TLS ([TLS](02-lan-connection.md#tls)) | Anyone on the LAN who knows the access code |
| LAN identity (the SSDP search response and `GET /`) | Nothing | No | Anyone on the LAN |
| LAN byte transfers (`/files/download` and `/files/uploads` on the session port: downloads and their pictures, uploads) | The nonempty access code as `X-Api-Key`, on every request ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)) | No (`http://`) unless the session uses TLS | Anyone who knows the access code |

What the protocol does **not** provide on the LAN:

- **No confidentiality by default.** The access code crosses the network in clear inside the MQTT CONNECT packet, and every command, reply and report is readable by anyone who can observe the traffic.
- **One shared credential, no per-user identity.** Every holder of the access code has full control of the Printer. There is no per-command authorisation: `print.gcode_line` runs arbitrary G-code.
- **No replay protection.** `sequence_id` is a correlation id, not a nonce. Sequence ids are not unique across clients or sessions.
- **No private replies.** Every reply is published on the report topic and reaches every subscribed client.
- **File transfers in clear.** Every byte transfer carries the access code, which crosses the network without TLS, and so do the files.

## LAN credentials

The **access code** is the only LAN secret the Slicer knows. The Slicer sends it as the MQTT password with the user name `orcasonar` ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)).

- A Printer MUST refuse a CONNECT whose password does not match its access code. It SHOULD refuse with CONNACK return code `5`; [CONNACK](02-lan-connection.md#connack) gives the Slicer's reaction to each return code.
- A Printer SHOULD generate its access code randomly on first start, SHOULD show it to the owner on a local screen or management page, and SHOULD replace it on factory reset.
- A Printer SHOULD limit failed CONNECT attempts per source address. The Slicer retries a failed attempt after 1 s at the earliest, so a limit that allows one attempt per second per client never blocks it.
- A Printer MUST reject missing, empty or incorrect access codes on every byte transfer, including from trusted addresses, and SHOULD limit failed HTTP authentication attempts. A client MUST NOT follow redirects on requests carrying the access code.

## Topic and endpoint permissions

| Resource | Clients may | Why |
|---|---|---|
| `device/{device_id}/request` | publish only | Commands enter here |
| `device/{device_id}/report` | subscribe only | Only the Printer publishes reports. A client that could publish here could forge status or another client's replies, for example a report that shows a hot nozzle as cold, or a `print.stop` reply for a print that keeps running |

A Printer SHOULD enforce this table in its broker.

The `/mqtt` WebSocket endpoint is reachable from web browsers, and a cross-origin WebSocket upgrade is not subject to CORS, so a web page a LAN user visits can open a socket to the Printer and guess access codes. The Slicer sends no `Origin` header. A Printer SHOULD therefore refuse (`403`) an upgrade that carries an `Origin` header unless the origin is same-origin with a `Host` the Printer answers to, or is explicitly allowed by the owner. A Printer SHOULD accept only `Host` values it recognises (IP literals, `localhost`, its `*.local` name, its device id) on any HTTP endpoint that changes state or returns private data, which defeats DNS rebinding.

## Transport security (TLS)

Plain `ws://` is the interoperable LAN transport: a Printer MUST offer it. A Printer that also offers `wss://` is checked as in the table below, so a certificate that does not match the address the user typed is refused.

| Leg | TLS | Verification |
|---|---|---|
| Slicer → Printer session | Not defined in 1.1 ([TLS](02-lan-connection.md#tls)) | When used: certificate chain plus host name, or IP address SAN when `{host}` is an IP literal |
| Slicer → Printer HTTP (the byte transfers) | As the session | As the session |

## Secrets in logs and reports

A Printer MUST NOT write any of the following to a log, a report, a trace or a diagnostic endpoint: the access code, API keys, passwords, private keys, the user-info part of a URL (`user:pass@`), and query parameters that carry credentials. Where a value must be identifiable in a log, replace it entirely or with a short one-way fingerprint. The rule covers the lines of status `console` too, whichever program printed them ([Console output](04-status-reporting.md#console-output)).

A Printer MUST NOT publish a URL that embeds credentials, and MUST NOT publish one with the credential masked: a client cannot use a masked URL and fails silently. It omits the URL instead. A URL whose host is a loopback or unspecified address points a remote client at its own machine: the Printer rewrites that host to its LAN address, and omits the URL while it knows none. [`streams` entries](08-camera.md#streams-entries) applies this rule to `ipcam.streams`; a usable vendor `stream_url` may be mapped to a `streams` entry only after the same checks, while `rtsp_url` remains display-only. Vendor-specific camera/file transport fields (`tutk`, `agora`, `brtc`, `relay`, `auth`, `session`) or credential-bearing fields are never published in canonical camera or file fields or anywhere else in a report; no secret appears in any report, including inside named extension entries; availability flags such as `support_remote_liveview`, `support_remote_file_transfer` and `support_model_download` carry no credentials, endpoints or new commands.

Treat every `push_status` and every reply as visible to every connected client: a client may also write every report and reply it receives to its logs.

## Rate limiting

| Party | Limit | On excess |
|---|---|---|
| Printer, LAN commands | A Printer SHOULD bound the commands it queues per client and the commands it executes per second. An emergency stop (`print.emergency_stop`, or `print.gcode_line` containing `M112`) SHOULD bypass any queue and any command rate limit; a Printer MAY bound emergency stops separately ([`print.emergency_stop`](05-commands.md#printemergency_stop)) | Implementation-defined. The Slicer cannot tell a dropped command from a lost one: it simply gets no reply |

## Input validation and path confinement

A Printer receives commands from every authenticated client. It MUST validate each command before acting on it:

- **Envelope.** Execute no malformed request. Drop a message without exactly one known namespace, a `command` or a `sequence_id` of digits, except that a `sequence_id` sent as a whole number gets an error reply; answer a command the Printer does not implement with an error reply. Never accept `print.push_status` as an inbound command ([Malformed requests](03-message-envelope.md#malformed-requests)).
- **Paths.** Interpret every file path received on the wire relative to a fixed root, and never let it leave that root: ignore a leading `/`, and reject a path whose `..` segments would leave the root or clamp it inside the root ([The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root)). Reject NUL, CR and LF. Resolve the path without following a symbolic link out of the root. Confine each entry of a `paths` list as a single `path` ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)). Look up the `file_rel_path` of `GET /files/project_file` only among the files of the current job's project archive, never in the Printer's storage.
- **G-code composition.** Never interpolate a string from the wire into a firmware command line. Reject control characters and any character the firmware treats as a separator or comment (in a file name, the characters [The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root) lets a Printer refuse), then quote and escape. A file name that contains a newline is a G-code injection.
- **Patterns.** Match the `filter` of a `files.list` or an `info.get_print_history` with an engine whose time grows linearly with the name, as RE2 syntax allows, so that no pattern can stall the Printer, and refuse a pattern longer than 256 characters ([Listing a directory](07-files-and-print-jobs.md#listing-a-directory), [`info.get_print_history`](05-commands.md#infoget_print_history)).
- **Sizes.** Cap every upload and download. Refuse a request whose list is too long: more entries than its command takes, 50 `paths` on `files.delete`, 20 on `files.metadata`, 50 `ids` on `info.delete_print_history`, more than 6 `status` entries on `info.get_print_history`, an entry longer than 512 characters in `paths` or 64 in `ids`, or `paths` whose entries, written as JSON strings the way the Printer's replies write them, come to more than 48 KiB together ([Deleting several files](07-files-and-print-jobs.md#deleting-several-files), [Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files), [`info.delete_print_history`](05-commands.md#infodelete_print_history), [`info.get_print_history`](05-commands.md#infoget_print_history)). Keep every reply and report under 64 KiB ([Size limits](03-message-envelope.md#size-limits)).
- **State and capability.** Refuse a command the hardware cannot execute in its present state or configuration. A command that did not run SHOULD get an error reply, not a success reply ([Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) gives the case of a command with nothing to act on).

## Residual risks on an untrusted LAN

A Printer that implements everything above still exposes the following on a LAN its owner does not control:

- A passive observer of a `ws://` session or an `http://` upload learns the access code, and with it full control of the Printer, including arbitrary G-code and heater targets.
- Whatever the Printer serves over HTTP without a credential is open to every host in the address ranges it trusts. Read endpoints that skip the `Host` check are also open, through DNS rebinding, to web pages that those hosts' browsers load.
- An active attacker can answer discovery for a printer that is not theirs or intercept a `ws://` session ([Discovery](01-discovery.md)).
- Any client holding the access code sees every reply and every report from every other client.
- An attacker can try access codes as fast as the Printer accepts CONNECT attempts. A short or predictable code, such as a fixed default, falls quickly; a long random code does not.

Version 1.1 defines no LAN TLS ([TLS](02-lan-connection.md#tls)). Owners who need more protection keep printers on a network segment of their own, and do not expose the Printer's ports beyond the LAN.
