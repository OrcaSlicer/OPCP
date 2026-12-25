# Security

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter states what OPCP protects on the local network, what it leaves open, and the security rules that a Printer follows. The transports themselves, the WebSocket upgrade and the MQTT CONNECT, are defined in [LAN connection and handshake](02-lan-connection.md); this chapter covers only their security properties. It applies from level 2, and what it says of byte transfers and file paths from level 4 ([What a printer has to implement](README.md#what-a-printer-has-to-implement)).

## Trust model

| Channel | Authenticates the Client with | Encrypted | Who can reach it |
|---|---|---|---|
| LAN session, `ws://{host}:8280/mqtt` | MQTT CONNECT: user name `orcasonar`, password = the Printer's access code ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)) | No | Anyone on the network who knows the access code |
| Discovery: the SSDP messages and the identity page `GET /` ([Discovery](01-discovery.md)) | Nothing | No | Anyone on the network |
| Byte transfers on the session's port ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)) | The access code as `X-Api-Key`, on every request | No (`http://`) | Anyone on the network who knows the access code |
| Camera streams and the job's picture, the URLs in `ipcam.streams` and `thumbnail_url` ([LAN playback](08-camera.md#lan-playback), [Job and progress](04-status-reporting.md#job-and-progress)) | Nothing | Only where the URL's scheme is `https` or `rtsps` | Anyone who can reach the URL |

What the protocol does **not** provide:

- **No confidentiality.** Without TLS ([TLS](02-lan-connection.md#tls)), the access code crosses the network in clear, in the MQTT CONNECT packet and in the `X-Api-Key` header of every byte transfer, and every command, reply, report and file is readable by anyone who can observe the traffic.
- **One shared credential, no per-user identity.** Every holder of the access code has full control of the Printer. There is no per-command authorisation: `print.gcode_line` runs arbitrary G-code.
- **No replay protection.** `sequence_id` is a correlation id, not a nonce ([`sequence_id`](03-message-envelope.md#sequence_id)).
- **No proof of the Printer's identity.** An active attacker can answer discovery in a Printer's place or intercept a `ws://` session ([Discovery](01-discovery.md)).
- **No private replies.** Every reply and every status report reaches every Client subscribed to the report topic ([Multiple clients and flow control](02-lan-connection.md#multiple-clients-and-flow-control)).

## LAN credentials

The **access code** is the Printer's only credential on the LAN: the MQTT password of the LAN session ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)) and the `X-Api-Key` of every byte transfer ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)). Those two sections give the form of the code and the rules for a CONNECT or a transfer that does not carry the right one. The second also rules out redirects, which could hand the code to another host.

## Topic and endpoint permissions

| Topic | Permitted to a Client | Why |
|---|---|---|
| `device/{device_id}/request` | PUBLISH | Requests are for the Printer alone |
| `device/{device_id}/report` | SUBSCRIBE | Only the Printer publishes reports. A Client that could publish here could forge status or another Client's replies, for example a report that shows a hot nozzle as cold, or a `print.stop` reply for a print that keeps running |

A Printer SHOULD enforce this table: no Client receives a message of the request topic, not through a wildcard subscription either, and what a Client publishes on the report topic is delivered to no one.

The `/mqtt` endpoint is reachable from web browsers, and a cross-origin WebSocket upgrade is not subject to CORS, so a web page that a user on the network visits can open a socket to the Printer and guess access codes. A browser sends an `Origin` header with every upgrade. A Printer SHOULD therefore refuse, with `403`, an upgrade that carries an `Origin` header, unless the origin is same-origin with a `Host` the Printer answers to, or the Printer's owner has allowed it.

A Printer SHOULD accept only a `Host` it recognises (an IP literal, `localhost`, its `*.local` name, its device id) on the byte transfers, whether or not the request carries an `Origin` header. This defeats DNS rebinding. [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) gives the status of a refused transfer.

## Transport security (TLS)

Version 1.1 defines no LAN TLS: the LAN session is plain `ws://` and the byte transfers are plain `http://` ([TLS](02-lan-connection.md#tls)).

## Secrets on the wire

A Printer MUST NOT write any of the following, whole or in part, to any message it publishes or to a diagnostic endpoint: the access code, API keys, passwords, private keys, the user-info part of a URL (`user:pass@`), and query parameters that carry credentials. The rule covers the entries of status `console` too, whichever program printed them, and the commands among them ([Console output](04-status-reporting.md#console-output)).

A Printer MUST NOT publish a URL that embeds a credential, and MUST NOT publish the same URL with the credential masked, which no Client can open. It leaves the URL out instead. [`streams` entries](08-camera.md#streams-entries) applies this rule to `ipcam.streams`.

## Rate limiting

The protocol sets no limit on the rate at which a Client sends commands. A Printer MAY bound the commands it holds pending for one Client and the commands it carries out per second. The Printer MAY answer a request over a bound with an error reply, or drop it without a reply. A Client cannot tell a dropped request from a lost one ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)).

[`print.emergency_stop`](05-commands.md#printemergency_stop) says how an emergency stop passes these bounds.

## Input validation and path confinement

Every Client that holds the access code can send any request. A Printer MUST validate each request before it acts on it. The section that defines a request gives its checks. The checks below protect the Printer itself:

- **Envelope.** A malformed request is never executed ([Malformed requests](03-message-envelope.md#malformed-requests)).
- **Paths.** Every path a Client names is confined to its root, each entry of a `paths` list included ([The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root)). The `file_rel_path` of `GET /files/project_file` names a file inside the current job's project archive, never one in the Printer's storage ([Files of the current project](07-files-and-print-jobs.md#files-of-the-current-project)).
- **Strings that reach the firmware.** A Printer MUST NOT let a string in a request, such as a file name, make the firmware run anything that the request does not ask for. The script of [`print.gcode_line`](05-commands.md#printgcode_line) is the one string that is itself G-code. [The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root) gives the file names a Printer can refuse to start.
- **Sizes.** A request whose list is longer than its command takes is refused ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers), [`info.get_print_history`](05-commands.md#infoget_print_history), [`info.delete_print_history`](05-commands.md#infodelete_print_history)), and so is an upload larger than the Printer accepts ([Uploading a file](07-files-and-print-jobs.md#uploading-a-file)). However much a request asks for, its reply stays within the limit that [Size limits](03-message-envelope.md#size-limits) gives.
- **State and capability.** A Printer MUST NOT act on a command that it knows it cannot carry out in its present state or configuration. A command that did not run SHOULD get an error reply, not a success reply ([Error model](03-message-envelope.md#error-model)); [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) gives the case of a command with nothing to act on. A command for a capability that the Printer lacks gets an error reply ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)). For a command that the firmware carries out, [Firmware commands](03-message-envelope.md#firmware-commands) says what a success reply means.
