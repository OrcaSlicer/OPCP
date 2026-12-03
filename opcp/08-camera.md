# Camera

Part of the [Orca Printing Communication Protocol](README.md) specification.

This part of the protocol lets the Slicer show a printer's live camera and change its camera settings. A Printer needs it as soon as it has a camera. It has two independent halves, and the Slicer picks one from how it is connected to the Printer. On the LAN, the Printer advertises plain stream URLs in its status, and the Slicer opens them directly. Through the Cloud, the Slicer and the Printer set up a peer-to-peer WebRTC DataChannel that carries JPEG frames, and the Cloud relays only the signaling. Camera settings (recording, timelapse, resolution) are ordinary commands in the `camera` namespace and work over either connection.

| Slicer connected via | Playback path | What the Printer provides |
|---|---|---|
| LAN | Slicer pulls the stream itself: MJPEG over HTTP, HTTP snapshots or RTSP | `ipcam.stream_mode` in `push_status`, plus HTTP/RTSP endpoints reachable from the LAN |
| Cloud | WebRTC DataChannel, Printer to viewer, peer to peer. The Cloud carries signaling only, never frames. | A WebRTC answerer that streams whole JPEG frames on a `camera` DataChannel, reached through the Cloud signaling frames |

The two paths are independent. A Printer MAY implement only the LAN path, which is everything up to [Cloud camera (WebRTC)](#cloud-camera-webrtc).

## What a Printer must do

On the LAN (level 6):

1. MUST advertise your streams in `ipcam.stream_mode`, best first with a playable entry at the top, in every full snapshot while a stream is available, and withdraw them with `"stream_mode": []` in a diff ([`stream_mode` entries](#stream_mode-entries), [How the Slicer reads it](#how-the-slicer-reads-it)).
2. MUST NOT advertise a URL that carries credentials, points at a loopback or unspecified host, or is relative ([`stream_mode` entries](#stream_mode-entries)).
3. SHOULD probe a URL you only inferred before advertising it ([`stream_mode` entries](#stream_mode-entries)).
4. MUST serve every advertised stream without authentication: MJPEG at least 320 px wide with no stall over 5 s, and snapshots as one fresh image per request ([LAN playback](#lan-playback)).
5. SHOULD implement the `camera.*` command of each setting your camera has (`camera.ipcam_record_set`, `camera.ipcam_timelapse`, `camera.ipcam_resolution_set`), and MUST answer the others `-19` ([Camera control commands](#camera-control-commands)).
6. SHOULD keep reporting the actual camera settings in `ipcam` ([Camera control commands](#camera-control-commands)).
7. SHOULD report the camera's orientation in `ipcam`, and send the frames as the camera captures them ([Camera orientation](#camera-orientation)).
8. MUST, with AI detection, implement `xcam.xcam_control_set` and report the module states under their canonical names in `xcam` ([Camera AI modules](#camera-ai-modules-xcam)).

Through the Cloud (level 7, optional):

9. MAY send `camera.hello` after the SUBACK of every Cloud MQTT session; a Printer that sends it MUST switch to in-band signaling on a version 1 ack and MUST otherwise use the `/camera` socket after 10 s ([Printer side: signaling transports](#printer-side-signaling-transports)).
10. MUST implement the `/camera` socket, also when it sends `camera.hello`, keep it alive with exactly `{"type":"ping"}` at least every 30 s, and send nothing on it but camera frames ([Dedicated `/camera` socket](#dedicated-camera-socket-fallback)).
11. MUST run the camera source while `viewer_count` > 0 or any peer is open, report it with `camera.started` and `camera.error`, and keep peers when signaling is lost ([Demand](#demand)).
12. MUST answer every `webrtc.offer` with `webrtc.answer` and trickled candidates or refuse it with `webrtc.unavailable` ([Printer side: frames](#printer-side-frames)).
13. MUST add each remote candidate, an RTCIceCandidateInit object, to that viewer's peer ([Printer side: frames](#printer-side-frames)).
14. MUST accept only the `camera` DataChannel and send whole JPEG frames in both the `orca-jpeg` and the chunked framing ([WebRTC session](#webrtc-session)).
15. MUST skip frames under congestion, cap concurrent peers, reap peers whose channel never opens, and close a peer on `webrtc.closed` ([WebRTC session](#webrtc-session), [Security considerations](#security-considerations)).
16. MAY serve timelapse downloads; a Printer that does MUST dial the `/timelapse` socket on `timelapse.wake` ([The timelapse socket](#the-timelapse-socket)).

## Advertising the camera in status

The Printer describes its camera in the `ipcam` object of the `print` body of `push_status` ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs) gives the `msg` full/diff semantics). All `ipcam` fields are optional. A Printer without a camera omits `ipcam`.

| Field | Type | Required | Description |
|---|---|---|---|
| `stream_mode` | array of object | Required for LAN playback | Reachable stream URLs, best first. Each entry is `{mode, url}` ([`stream_mode` entries](#stream_mode-entries)). Absent when no usable stream exists. |
| `resolution` | string | Optional | `720p` or `1080p`: the current capture resolution. |
| `resolution_supported` | array of string | Optional | Resolutions the Printer accepts in `ipcam_resolution_set`. The Slicer offers a resolution switch only when this lists more than one value and the flag `support_1080dpi` is `true`, and offers only the listed values. |
| `ipcam_record` | string | Optional | `enable` / `disable`: record video while printing. |
| `timelapse` | string | Optional | `enable` / `disable`: timelapse capture. |
| `ipcam_dev` | string | Optional | `"1"` camera present, `"0"` absent. The Slicer assumes `"1"` when it is missing. It decides whether the Slicer offers the recording switch and the resolution choice. It does not gate playback. |
| `rtsp_url` | string | Optional | An RTSP URL that the Orca agent does not play from: put an RTSP stream in `stream_mode` instead. It is mirrored to the Cloud like the rest of `push_status`, so it MUST NOT carry credentials either. |
| `flip_horizontal` | boolean | Optional | Mirror the picture left to right ([Camera orientation](#camera-orientation)). |
| `flip_vertical` | boolean | Optional | Mirror the picture top to bottom ([Camera orientation](#camera-orientation)). |
| `rotation` | integer | Optional | Turn the picture clockwise by `0`, `90`, `180` or `270` degrees ([Camera orientation](#camera-orientation)). |

The Slicer reads the settings fields in one pass and stops at the first field whose JSON type is wrong, so one mistyped field (for example `"ipcam_dev": 1`) hides the fields read after it. `stream_mode` is read separately and is not affected, and the Slicer does not read the orientation fields ([L-SLICER-22](appendix-c-known-limitations.md#l-slicer-22)).

### `stream_mode` entries

| Field | Type | Required | Description |
|---|---|---|---|
| `mode` | string | Yes | `rtsp`, `http` or `http_snapshot` (table below). The Slicer skips entries with any other value. |
| `url` | string | Yes | Absolute URL that a LAN client can open without credentials. The scheme matches the mode: `http`/`https` for `http` and `http_snapshot`, `rtsp`/`rtsps` for `rtsp`. |

| `mode` | Meaning | Preference |
|---|---|---|
| `rtsp` | RTSP video stream | 1 (best) |
| `http` | Continuous MJPEG stream (`multipart/x-mixed-replace`) | 2 |
| `http_snapshot` | URL that returns one still image per request | 3 |

Entries are ordered best first, normally `rtsp` before `http` before `http_snapshot`. The Slicer plays the **first** entry whose `mode` it recognizes. If that entry fails to play, it does not try the later ones, so the Printer MUST put first an entry that actually plays.

A Printer MUST omit an entry rather than publish a URL it knows cannot work:

- **Credentials.** Omit any URL that carries userinfo (`http://user:pass@…`), a credential-shaped query parameter, or a query string the Printer cannot parse. Do not redact the URL and publish it anyway: a masked URL can never authenticate. The reference treats a query key as credential-shaped when it, or any segment of it split on non-alphanumeric characters, matches one of the names listed below, ignoring case. A secret in a path segment is not detected, so never put one there.
- **Loopback and unspecified hosts.** `127.0.0.0/8`, `::1`, `localhost`, `0.0.0.0` and `::` point a remote client at itself. Rewrite such a host to the Printer's routable LAN address and keep the port. If no LAN address is known yet, omit the entry.
- **Unverified guesses.** A URL the Printer only infers, for example from a webcam list or a default appliance layout, SHOULD be probed first. Advertise it only if a GET answers 2xx with a camera-shaped `Content-Type`: `multipart/x-mixed-replace`, `image/*` or `video/*` for streams, `image/*` for snapshots. This stops an SPA fallback page (`200 text/html`) from validating a dead path. URLs the operator configured explicitly MAY be published unprobed.
- **Relative or hostless URLs** are never published.

<details>
<summary>Query keys the reference treats as credential-shaped (24 names)</summary>

`token`, `apitoken`, `accesstoken`, `authtoken`, `key`, `apikey`, `authkey`, `accesskey`, `pass`, `pwd`, `password`, `passwd`, `secret`, `auth`, `code`, `accesscode`, `sid`, `sig`, `signature`, `session`, `sessionid`, `bearer`, `credential`, `credentials`.

</details>

`stream_mode` holds LAN addresses only. Because the same `push_status` is mirrored to the Cloud, it MUST NOT contain secrets. A Slicer connected through the Cloud ignores it.

```json
{
  "print": {
    "command": "push_status",
    "sequence_id": "33001",
    "msg": 1,
    "ipcam": {
      "resolution": "1080p",
      "ipcam_record": "disable",
      "timelapse": "enable",
      "stream_mode": [
        { "mode": "http", "url": "http://192.0.2.10/webcam/?action=stream" },
        { "mode": "http_snapshot", "url": "http://192.0.2.10/webcam/?action=snapshot" }
      ]
    }
  }
}
```

### How the Slicer reads it

A Printer MUST include `stream_mode` in every full report while a stream is available. To withdraw a stream in a diff, send `"stream_mode": []`. The Slicer applies the table below only while it is connected to that Printer over the LAN.

| Message | `ipcam.stream_mode` | Slicer camera state |
|---|---|---|
| Full report (`msg` absent or the integer 0) | array | First recognized entry; none if no entry is recognized |
| Full report | `ipcam` absent, or `stream_mode` absent or not an array | No camera |
| Diff report (`msg` ≠ 0) | array (an empty array is allowed) | Replaced as above |
| Diff report | absent | Unchanged |

> **Reference implementation.** OrcaSonar never advertises `rtsp`, and sends `resolution`, `ipcam_record` and `timelapse` only after a `camera` command has set them. It never sends `"stream_mode": []` ([L-SONAR-18](appendix-c-known-limitations.md#l-sonar-18)).

### Other camera signals

A Printer advertises a LAN camera only through `ipcam.stream_mode`. Cloud viewing has no advertisement that the Slicer reads: it works when the Printer answers on its camera signaling path ([Cloud camera (WebRTC)](#cloud-camera-webrtc)). Other camera signals are informational, and the Slicer does not use them to gate playback:

- `supported_features.camera` in the capability manifest, and its copy in `capabilities.protocol.features`. The Slicer ignores both. They do not mean "a viewable camera exists".
- The Cloud connector capabilities `camera` (boolean) and `camera_signaling_versions` (array of integer, `[1]`), in the map of [Capabilities](09-cloud-printer.md#capabilities). The Cloud uses `camera: true` to decide whether a viewer's live token carries TURN credentials.

> **Reference implementation.** A reference printer on stock Klipper reports `camera: false` and lists no `camera.*` commands while it advertises a stream in `stream_mode`, and still executes the `camera.*` commands ([L-SONAR-14](appendix-c-known-limitations.md#l-sonar-14)).

### Camera orientation

A camera mounted upside down or on its side captures a turned picture. The Printer sends every frame as the camera captures it, over the LAN and through the Cloud, and reports in `ipcam` how a viewer turns the picture upright. It does not turn the frames itself: that would mean decoding and encoding every JPEG on the Printer's CPU.

| Field | Type | Default | Meaning |
|---|---|---|---|
| `flip_horizontal` | boolean | `false` | Mirror the picture left to right |
| `flip_vertical` | boolean | `false` | Mirror the picture top to bottom |
| `rotation` | integer | `0` | Turn the picture clockwise by `0`, `90`, `180` or `270` degrees |

The fields have the names and the meaning of the same three settings of a Moonraker webcam, which Mainsail and Fluidd edit. A viewer first turns the frame clockwise by `rotation`, then mirrors the turned picture left to right when `flip_horizontal` is `true` and top to bottom when `flip_vertical` is `true`. In CSS this is the transform `scaleX(-1) scaleY(-1) rotate(<rotation>deg)`, each function present only when it applies, which is how Mainsail shows the picture. At `90` and `270` the picture's width and height swap. Mirroring both ways shows the same picture as turning by `180`.

- A Printer that knows its camera's orientation SHOULD send all three fields, the defaults included, in every report that carries `ipcam` while its camera is enabled. It sends them also when it advertises no `stream_mode`, because a Cloud viewer does not read `stream_mode`, and it sends the defaults because a diff cannot remove a field ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)).
- A viewer SHOULD apply the orientation wherever it shows the camera and to every image it saves from it. It reads a missing field as its default, and a `rotation` other than the four values as `0`.
- A paired Printer copies the three fields into the `camera` object of its status checkpoints, where a Cloud client reads them ([Status checkpoints](09-cloud-printer.md#status-checkpoints)).

```json
{
  "print": {
    "command": "push_status",
    "sequence_id": "33002",
    "msg": 1,
    "ipcam": {
      "flip_horizontal": false,
      "flip_vertical": false,
      "rotation": 180,
      "stream_mode": [
        { "mode": "http", "url": "http://192.0.2.10/webcam/?action=stream" }
      ]
    }
  }
}
```

> **Reference implementation.** OrcaSonar reads the orientation from the webcam list that Mainsail edits, and mirrors it once more with the flips set on its own admin page ([Camera orientation](appendix-d-reference-implementation.md#camera-orientation) in Appendix D).

## LAN playback

The Slicer opens the advertised URL directly from its own host. No Printer-side session or command is involved. The `mode` picks the player: FFmpeg for `http` and `rtsp`, an embedded web view for `http_snapshot`. FFmpeg's options then follow the URL scheme: the `http` options for `http://` and `https://`, the RTSP options for `rtsp://` and `rtsps://`.

| `mode` | Slicer player | Request | Printer requirements |
|---|---|---|---|
| `http` | FFmpeg | One `GET url`, held open | Serve a continuous MJPEG stream, normally `multipart/x-mixed-replace` with one JPEG per part. The Slicer opens it with `fflags=nobuffer`, `probesize` 5000000 bytes, `analyzeduration` 1 s, and connect and read timeouts of 5 s, so a stall longer than 5 s, including before the first frame, ends playback. The video MUST be at least 320 px wide: the Slicer treats a narrower first frame as a failure. `https://` URLs are opened over TLS. |
| `http_snapshot` | Embedded web view (`<img>`) | `GET url` with `_orca_frame=<epoch-ms>` appended (`?` or `&`), every 200 ms, at most one request in flight | Return one complete still image (JPEG recommended) per request. Tolerate the extra query parameter, and do not serve a cached image. A request that fails is skipped without an error, the last image stays on screen, and polling continues. |
| `rtsp` | FFmpeg | RTSP session, interleaved over TCP (`rtsp_transport=tcp`). No timeouts are set. | Serve an RTSP stream FFmpeg can decode, at `rtsp://` or `rtsps://`, at least 320 px wide. |

None of these requests carries credentials, so LAN camera endpoints MUST be readable without authentication by anything that can reach them. When and how the Slicer starts, stops and gives up on playback is in [How OrcaSlicer behaves](#how-orcaslicer-behaves-informative).

```http
GET /webcam/?action=stream HTTP/1.1
Host: 192.0.2.10

HTTP/1.1 200 OK
Content-Type: multipart/x-mixed-replace; boundary=frame
Cache-Control: no-cache

--frame
Content-Type: image/jpeg
Content-Length: 48213

<JPEG bytes>
--frame
Content-Type: image/jpeg
Content-Length: 48577

<JPEG bytes>
```

```http
GET /webcam/?action=snapshot&_orca_frame=1763031000123 HTTP/1.1
Host: 192.0.2.10

HTTP/1.1 200 OK
Content-Type: image/jpeg
Content-Length: 51022
Cache-Control: no-cache

<JPEG bytes>
```

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Printer->>Slicer: push_status (msg 0) with ipcam.stream_mode [{http,url},{http_snapshot,url}]
    Note over Slicer: picks the first recognized entry (http)
    Note over Slicer: user presses play in the camera view
    Slicer->>Printer: GET http://192.0.2.10/webcam/?action=stream
    Printer-->>Slicer: 200 multipart/x-mixed-replace (JPEG parts, continuous)
    Note over Slicer: user hides the camera view
    Slicer->>Printer: closes the TCP connection
    Printer->>Slicer: push_status (msg 1) with ipcam.stream_mode []
    Note over Slicer: camera marked unavailable
```

## Camera control commands

Camera settings use the `camera` namespace, wrapped in the standard request/ack envelope ([Message envelope](03-message-envelope.md)). They travel on the same request/report channel as every other command, over the LAN or the Cloud. There is no start or stop command. LAN streams start when the Slicer opens the URL, and Cloud streams start on the demand frames described in [Demand](#demand).

| Command | Request fields | Effect | Reflected in status |
|---|---|---|---|
| `ipcam_record_set` | `control`: string, `enable` \| `disable` | Record video while printing | `ipcam.ipcam_record` |
| `ipcam_timelapse` | `control`: string, `enable` \| `disable` | Timelapse capture | `ipcam.timelapse` |
| `ipcam_resolution_set` | `resolution`: string, `720p` \| `1080p` | Capture resolution | `ipcam.resolution` |

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | Yes | Command name from the table |
| `sequence_id` | string | Yes | Decimal string, echoed in the reply |
| `control` | string | For `ipcam_record_set`, `ipcam_timelapse` | `enable` or `disable` |
| `resolution` | string | For `ipcam_resolution_set` | `720p` or `1080p` |

On success the Printer replies with `result: "success"` and `errno: 0`, and publishes the new value in `ipcam`. An invalid value is answered `result: "fail"` with a non-zero `errno` and a `reason`. The reply MAY echo `control` or `resolution` ([Reply fields](03-message-envelope.md#reply-fields)); the Slicer then takes the displayed value from it.

A Printer with a camera SHOULD implement the command of each setting its camera has and MUST answer the others `-19` `"unsupported command"` ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)). The Slicer offers the recording switch unless `ipcam.ipcam_dev` is a value other than `"1"`, so a Printer whose camera cannot record answers `ipcam_record_set` `-19` and keeps reporting `ipcam_record` `"disable"`. The Slicer sends `ipcam_record_set` and `ipcam_resolution_set`, never `ipcam_timelapse`, which other clients may send. For the commands it sends, it shows the requested value as soon as it sends the command and then follows `ipcam` in `push_status`, ignoring `resolution` in the next 6 reports that carry it and `ipcam_record` for 3 s. A Printer therefore SHOULD keep reporting the actual value in `ipcam`, also after a failed command, so the display corrects itself.

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"23001","control":"enable"}}
```

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"23001","result":"success","errno":0}}
```

```json
{"camera":{"command":"ipcam_resolution_set","sequence_id":"23003","result":"fail","errno":2248163331,"reason":"resolution must be 720p or 1080p"}}
```

The Slicer also sends two camera commands outside the protocol, `ipcam_get_media_info` (`sub_command: "is_timelapse_storage_enough"`) and `ipcam_delete_oldest_timelapse`. It does so only for printers that set `fun` bit 28 (timelapse to internal storage), which it reads only in the bit-field status form. Other Printers MAY reply `unsupported command`.

> **Reference implementation.** OrcaSonar can publish the status report before the ack, and uses `errno: -19` for validation failures and for unsupported commands. On Klipper it runs these commands and `xcam.xcam_control_set` as G-code macros, and answers `success` also when the macro is not defined ([L-SONAR-14](appendix-c-known-limitations.md#l-sonar-14)).

### Camera AI modules (`xcam`)

AI detection settings use `xcam.xcam_control_set`.

| Field | Type | Required | Description |
|---|---|---|---|
| `module_name` | string | Yes | Module name, canonical or alias (table below) |
| `control` | boolean | Yes (or `enable`) | Desired state |
| `enable` | boolean | No | Legacy duplicate of `control`, which wins when both are present |
| `print_halt` | boolean | No | Halt the print on detection |
| `halt_print_sensitivity` | string | No | `low`, `medium` or `high` |

The Printer MAY accept aliases but MUST report canonical names in status.

| Canonical | Accepted alias |
|---|---|
| `printing_monitor` | — (when only `spaghetti_detector` is reported, its value is also reported as `printing_monitor`) |
| `spaghetti_detector`, `first_layer_inspector`, `buildplate_marker_detector` | — |
| `purgechutepileup_detector` | `pileup_detector` |
| `nozzleclumping_detector` | `clump_detector` |
| `airprinting_detector` | `airprint_detector` |

```json
{"xcam":{"command":"xcam_control_set","sequence_id":"23002","module_name":"spaghetti_detector","control":true,"enable":true,"print_halt":true,"halt_print_sensitivity":"medium"}}
```

The Printer reports the module states in the `xcam` object of `push_status`. All fields are optional; the Slicer reads these:

| Field | Type | Required | Description |
|---|---|---|---|
| `printing_monitor` | boolean | No | AI print monitoring on or off |
| `spaghetti_detector` | boolean | No | Legacy form of `printing_monitor`, read only when `printing_monitor` is absent |
| `print_halt` | boolean | No | Legacy: with `spaghetti_detector`, `true` shows the sensitivity as `medium` |
| `halt_print_sensitivity` | string | No | `low`, `medium` or `high` |
| `first_layer_inspector` | boolean | No | First-layer inspection on or off |
| `buildplate_marker_detector` | boolean | No | Build-plate marker detection on or off. Its presence also tells the Slicer the Printer has this detector |
| `cfg` | integer | No | A bit field of detector states. When present the Slicer decodes it instead of the fields above and hides its AI-detection display, so a Printer SHOULD omit it |

The Slicer ignores the `xcam` fields for 3 s after it sent a matching `xcam_control_set`. A field of the wrong JSON type stops it from reading the rest of the object.

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31008","xcam":{"printing_monitor":true,"halt_print_sensitivity":"medium","first_layer_inspector":false}}}
```

## Cloud camera (WebRTC)

When the Slicer reaches the Printer through the Cloud, the video flows peer to peer over WebRTC. The Cloud carries only demand and signaling, as JSON text frames. This half of the chapter applies only to a paired Printer ([Cloud relay: printer side](09-cloud-printer.md)).

- **The viewer always offers.** The viewer is the Slicer or a browser. The Printer only answers and never renegotiates.
- **The Cloud names each viewer.** It assigns an opaque `viewer_id` (a UUID) per viewer socket, adds it to every frame it forwards to the Printer, and routes the Printer's replies by it. Viewers never send `viewer_id`, except as described for `camera.mode` ([Camera through the Cloud](10-cloud-client.md#camera-through-the-cloud)). They see it in the `webrtc.answer`, `webrtc.ice` and `webrtc.unavailable` frames routed back to them.
- **Media.** One SCTP DataChannel labelled `camera` carries JPEG frames. There are no RTP audio or video tracks.
- **NAT traversal.** The Cloud issues TURN credentials to viewers only, never to the Printer, and gives the Printer no ICE server at all: an offer carries only `viewer_id` and `sdp`. A Printer gathers host and server-reflexive candidates with STUN servers of its own choosing, SHOULD configure at least one, and SHOULD let the owner change them (the reference implementation's defaults are in [Appendix D](appendix-d-reference-implementation.md)). The production Cloud issues no TURN credentials to viewers either ([L-CLOUD-08](appendix-c-known-limitations.md#l-cloud-08)).

A viewer (the Slicer or a browser) mints a live token with its user access token, opens a signaling socket at `/api/v1/printers/{printer_id}/camera/live` on the Cloud API host, and sends its offer and candidates there; the Cloud adds the socket's `viewer_id` and forwards them to the Printer. The viewer's REST call, socket, frames, errors and limits are client-side and are specified in [Camera through the Cloud](10-cloud-client.md#camera-through-the-cloud). The Printer sees only the frames in [Printer side: frames](#printer-side-frames).

### Printer side: signaling transports

The Printer receives the viewers' frames over one of two transports. Both use the connector credentials from pairing ([Connector authentication](09-cloud-printer.md#connector-authentication)).

#### In-band on the MQTT socket (preferred)

After the SUBACK for `device/{printer_id}/request`, a Printer with its camera enabled MAY send one text frame on the `/mqtt` WebSocket to ask for in-band signaling ([Versioned session handshakes](12-versioning.md#versioned-session-handshakes) states the same rule):

```json
{"type":"camera.hello","versions":[1]}
```

A Cloud that supports version 1, and holds this session as the printer's current MQTT connector, answers:

```json
{"type":"camera.hello_ack","version":1}
```

Then it sends, in order, any owed `webrtc.closed` frames and the current demand (`camera.start`, or `camera.stop` with `viewer_count: 0`). From then on all camera frames for this session travel as JSON text frames on `/mqtt`. MQTT stays in binary frames, and camera frames never enter the MQTT stream or its topics.

- The Printer MUST ignore an ack whose `version` is not 1.
- With no ack within 10 s, the Printer MUST use the `/camera` socket. A Cloud that does not support in-band signaling, or declines it, simply does not answer; the production Cloud does not answer ([L-CLOUD-02](appendix-c-known-limitations.md#l-cloud-02)).
- A late ack still switches the session in-band, and the Printer closes `/camera`.
- Every new MQTT session starts un-negotiated and sends `camera.hello` again.
- Camera frames are at most 32768 UTF-8 bytes in either direction: the Printer MUST NOT send a larger one and MUST drop a larger inbound one. Text frames other than `ping`/`pong` and camera frames MUST be ignored.
- The Cloud charges in-band camera frames to a separate budget of 200 per 10 s and drops the excess. The MQTT session is never closed for it.
- While the camera depends on an MQTT session, the Printer SHOULD NOT dial `/camera` before the first negotiation outcome (an ack, or the 10 s timeout). The Cloud sends nothing on a `/camera` socket while an acked in-band session exists.

> **Reference implementation.** OrcaSonar does not fall back to `/camera` while MQTT cannot connect or subscribe.

#### Dedicated `/camera` socket (fallback)

Every Printer that supports Cloud viewing MUST implement this socket, because a Cloud may decline in-band signaling on every session.

```http
GET /api/v1/printer-connectors/{connector_id}/camera HTTP/1.1
Host: api.example.com
Authorization: Bearer <connector-token>
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Version: 13
Sec-WebSocket-Key: x3JJHMbDL1EzLkh9GBhXDw==
```

- The upgrade answers and close codes are the connector ones of [Connector authentication](09-cloud-printer.md#connector-authentication) and [Close codes](09-cloud-printer.md#close-codes).
- The Printer sends `{"type":"ping"}` at least every 30 s, and the Cloud closes a `/camera` socket that is silent for 180 s (`4408`). The keepalive MUST be exactly that text, with no whitespace: the Cloud answers only that string with `{"type":"pong"}`.
- Any other text frame on `/camera` whose type does not start with `webrtc.` is relayed verbatim to every camera viewer of the printer, so the Printer MUST NOT send anything there except `webrtc.*` frames, `camera.started`, `camera.error` and the ping. The Printer never sends binary frames on it.
- On accept, the Cloud sends owed `webrtc.closed` frames, then `camera.start` if viewers are already present.
- A newer `/camera` socket for the same printer replaces the older one.
- The Cloud closes a socket that sends more than 600 frames in 10 s (`4429`).

```mermaid
sequenceDiagram
    participant Printer
    participant Cloud
    Printer->>Cloud: WS GET /api/v1/printer-connectors/{connector_id}/mqtt (Bearer connector token)
    Printer->>Cloud: MQTT CONNECT, SUBSCRIBE device/{printer_id}/request
    Cloud-->>Printer: CONNACK, SUBACK
    Printer->>Cloud: text {"type":"camera.hello","versions":[1]}
    alt Cloud supports in-band v1
        Cloud-->>Printer: text {"type":"camera.hello_ack","version":1}
        Cloud-->>Printer: text webrtc.closed (owed, if any)
        Cloud-->>Printer: text camera.stop {viewer_count:0} or camera.start {viewer_count:n}
        Note over Printer,Cloud: camera frames ride /mqtt as text, no /camera socket
    else no ack within 10 s
        Printer->>Cloud: WS GET /api/v1/printer-connectors/{connector_id}/camera
        Cloud-->>Printer: owed webrtc.closed, then camera.start {viewer_count:n} (only if viewers present)
        loop every 30 s
            Printer->>Cloud: {"type":"ping"}
            Cloud-->>Printer: {"type":"pong"}
        end
    end
    Note over Printer,Cloud: MQTT session ends: viewer_count resets to 0, peers keep streaming, next session sends camera.hello again
```

#### The timelapse socket

The `/timelapse` socket carries the signaling of a timelapse file transfer ([Timelapse](07-files-and-print-jobs.md#timelapse)). It is opened on demand, not held.

1. A browser offers on its own viewer socket. When the Printer has no `/timelapse` socket, the Cloud sends `{"timelapse":{"command":"wake","sequence_id":"90000"}}` on the command session, at most once per 3 s per printer, and tells the browser to retry. The Printer answers the command and dials the socket.
2. The Printer dials `GET /api/v1/printer-connectors/{connector_id}/timelapse` with the same upgrade, credentials, answers and close codes as `/camera`, and sends `{"type":"ping"}` at least every 30 s while the socket is open. The Cloud closes it after 180 s of silence (`4408`). A newer `/timelapse` socket replaces an older one.
3. The Cloud sends `webrtc.offer` (`viewer_id`, `sdp`), `webrtc.ice` (`viewer_id`, `candidate`) and, when a browser leaves, `webrtc.closed` (`viewer_id`), with the meanings of the [frame table](#printer-side-frames). There are no demand frames (`camera.start`, `camera.stop`).
4. Besides its `{"type":"ping"}` keepalive, the Printer sends only `webrtc.answer` (`viewer_id`, `sdp`), `webrtc.ice` (`viewer_id`, `candidate`) and `webrtc.unavailable` (`viewer_id`, `reason`); the Cloud drops every other frame.
5. The Printer MAY close the socket once no peer and no offer has been active for a while.

> **Reference implementation.** OrcaSonar dials `/timelapse` on `timelapse.wake` only, closes it after 30 s without a peer or an offer, and does not count pongs as activity.

### Printer side: frames

| Cloud → Printer | Fields | Printer action |
|---|---|---|
| `camera.hello_ack` | `version`: integer | Switch this session in-band (version 1 only) |
| `camera.start` | `viewer_count`: integer > 0; `relay_viewer_count`: integer (always 0, ignore) | Set demand to `viewer_count` |
| `camera.stop` | `viewer_count`: 0; `relay_viewer_count`: 0 | Set demand to 0 |
| `webrtc.offer` | `viewer_id`: string; `sdp`: string | Answer, or refuse with `webrtc.unavailable` |
| `webrtc.ice` | `viewer_id`: string; `candidate`: object | Add the remote candidate to that peer. Ignore it if the peer is unknown or `candidate` is not an object. |
| `webrtc.closed` | `viewer_id`: string | Close that peer. Ignore it if the peer is unknown. |
| `pong` | — | Keepalive reply |

| Printer → Cloud | Fields | When |
|---|---|---|
| `camera.hello` | `versions`: array of integer | Once per MQTT session, after the SUBACK |
| `webrtc.answer` | `viewer_id`; `sdp` | After applying an offer |
| `webrtc.ice` | `viewer_id`; `candidate`: object | For each local candidate gathered |
| `webrtc.unavailable` | `viewer_id`; `reason`: `busy` \| `disabled` \| `error`; unsigned OPCP `code` | The offer cannot be served |
| `camera.started` | — | The camera source started |
| `camera.error` | `error`: `{code: uint32, message?: string}` | The camera source failed to start or stopped with an error |
| `ping` | — | Keepalive (`/camera` socket, and `/mqtt` per [Keepalive and liveness](09-cloud-printer.md#keepalive-and-liveness)) |

The Printer never sends `webrtc.closed` and ignores unknown types.

`candidate` is an RTCIceCandidateInit object in both directions:

| Field | Type | Required | Description |
|---|---|---|---|
| `candidate` | string | Yes | SDP candidate attribute value without the `a=` prefix, `candidate:…` |
| `sdpMid` | string | No | Media section id (`"0"` for the DataChannel) |
| `sdpMLineIndex` | integer | No | Media section index |
| `usernameFragment` | string or null | No | ICE ufrag |

Every viewer, the Slicer included, trickles its candidates in this form, which is what a browser's `RTCIceCandidate.toJSON()` returns, and the Cloud forwards the object unchanged ([Signaling frames](10-cloud-client.md#signaling-frames)). A bare string is not a candidate. The Printer needs the viewer's candidates to send its connectivity checks toward the viewer. Without them it learns the viewer's address only from the viewer's own checks, and a NAT in front of the Printer usually blocks those, so the camera then rarely connects unless the two share a network.

> **Reference implementation.** OrcaSonar applies a viewer's offer before it handles the next signaling frame, so the candidates a viewer trickles right behind its offer are added. It logs a warning with the `viewer_id` when it drops a remote candidate that is not an object or that its WebRTC stack fails to add. Around a late `camera.hello_ack` it can still lose a viewer's frames ([L-SONAR-26](appendix-c-known-limitations.md#l-sonar-26)).

```json
{"type":"camera.start","viewer_count":1,"relay_viewer_count":0}
```

```json
{"type":"webrtc.offer","viewer_id":"8d3e1c52-7a4b-4f0e-9c1d-2b6a5f4e3d21","sdp":"v=0\r\no=rtc 2915320453 0 IN IP4 127.0.0.1\r\ns=-\r\nt=0 0\r\na=group:BUNDLE 0\r\na=msid-semantic:WMS *\r\na=ice-options:ice2,trickle\r\na=fingerprint:sha-256 4A:1F:9C:22:7B:3E:D0:85:6C:11:AF:93:5D:E2:08:B7:31:C4:6E:9A:F0:2D:17:58:BB:46:0C:E9:73:A5:12:DF\r\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\nc=IN IP4 0.0.0.0\r\na=mid:0\r\na=sendrecv\r\na=sctp-port:5000\r\na=max-message-size:1048576\r\na=setup:actpass\r\na=ice-ufrag:pX3k\r\na=ice-pwd:Vt9QeL0Ww5yFhR2nC8sJm1aZ\r\n"}
```

```json
{"type":"webrtc.answer","viewer_id":"8d3e1c52-7a4b-4f0e-9c1d-2b6a5f4e3d21","sdp":"v=0\r\no=- 7310496281452386714 1763031000 IN IP4 0.0.0.0\r\ns=-\r\nt=0 0\r\na=msid-semantic:WMS *\r\na=fingerprint:sha-256 9E:04:B1:6D:52:C8:1A:F7:3B:20:E5:8C:44:D9:07:6A:C2:5F:91:38:AE:0B:D6:73:19:E4:85:2C:F0:6B:A1:57\r\na=extmap-allow-mixed\r\na=group:BUNDLE 0\r\nm=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\nc=IN IP4 0.0.0.0\r\na=setup:active\r\na=mid:0\r\na=sendrecv\r\na=sctp-port:5000\r\na=ice-ufrag:QmVzTkRpYXZr\r\na=ice-pwd:aW5wdXRzdHJpbmdmb3JleGFtcGxl\r\n"}
```

```json
{"type":"webrtc.ice","viewer_id":"8d3e1c52-7a4b-4f0e-9c1d-2b6a5f4e3d21","candidate":{"candidate":"candidate:1966762134 1 udp 2130706431 192.0.2.10 51234 typ host","sdpMid":"0","sdpMLineIndex":0,"usernameFragment":null}}
```

```json
{"type":"webrtc.unavailable","viewer_id":"8d3e1c52-7a4b-4f0e-9c1d-2b6a5f4e3d21","reason":"busy","code":2248163333}
```

```json
{"type":"camera.started"}
```

```json
{"type":"camera.error","error":{"code":2281717760,"message":"mjpeg source returned 503"}}
```

### Demand

`viewer_count` is the number of camera viewer sockets the Cloud holds for the printer, counted from the moment a viewer socket is accepted.

- The Printer SHOULD therefore start its camera source on `camera.start`, before an offer arrives, so the first frame is ready when the channel opens.
- The Printer MUST keep the source running while `viewer_count > 0` **or** any WebRTC peer is open. A `camera.stop` therefore never stops frames that are feeding a live DataChannel.
- When the signaling transport is lost (the acked MQTT session ends, or the `/camera` socket closes), the Printer MUST reset `viewer_count` to 0, keep its peers, and wait for the Cloud to announce the demand again. Switching between `/camera` and in-band signaling MUST NOT drop peers.
- If the source fails, the Printer sends `camera.error` and retries while demand persists.

### WebRTC session

**Answering.** For each `webrtc.offer` the Printer:

1. Closes any existing peer with the same `viewer_id`, because a repeat offer replaces it.
2. Refuses with `webrtc.unavailable {reason:"busy"}` when it already holds its maximum number of peers.
3. Refuses with `webrtc.unavailable {reason:"disabled"}` when WebRTC is turned off, and with `{reason:"error"}` when the offer cannot be applied or answered.
4. Otherwise creates a PeerConnection with its STUN servers, applies the offer, creates and sets the answer, sends `webrtc.answer`, and trickles its candidates as `webrtc.ice`. No end-of-candidates frame is sent. A Printer SHOULD send the answer before its first candidate. The Slicer and browsers hold candidates that arrive before the answer until they have applied it.

**DataChannel.** The viewer creates the channel. The Printer accepts the label `camera` and closes channels with any other label. (`timelapse` is a separate file-transfer channel, specified in [Timelapse](07-files-and-print-jobs.md#timelapse).) The channel's `protocol` property selects the framing:

| DataChannel `protocol` | Framing | Used by |
|---|---|---|
| `orca-jpeg` | One complete JPEG per binary message | Slicer |
| `orca-jpeg-chunked-v1`, or empty | Each JPEG split into chunks with a 10-byte header | Browser viewers |
| anything else | Channel closed | — |

A Printer MUST support both framings. Chunk header, big-endian:

| Offset | Type | Field | Value |
|---|---|---|---|
| 0 | u8 | version | `1` |
| 1 | u8 | flags | `0` (reserved) |
| 2 | u16 | chunk index | 0-based |
| 4 | u16 | chunk count | Chunks in this frame |
| 6 | u32 | frame id | Increases by one per frame and never restarts while the Printer runs, across viewers and re-offers |

Each chunk carries at most 16000 payload bytes. Receivers keep one frame in flight and discard an older partial frame when a newer frame id arrives. For example, the first chunk of frame 42, split into 3 chunks, starts `01 00 00 00 00 03 00 00 00 2A`.

**Frames and flow control.** Frames are complete JPEG images at the source rate.

- Under congestion the Printer MUST skip whole frames rather than queue stale ones. A chunked frame is either sent whole or skipped whole.
- In `orca-jpeg` mode, a frame larger than the peer's SCTP `max-message-size` is dropped, never split. The Slicer advertises 1048576 bytes.
- Every binary message on the Slicer's channel MUST be one complete JPEG: a message that does not decode as JPEG ends the Slicer's session. The Slicer creates its channel unordered but reliable, and ignores text messages.
- Browsers create their channel unordered with `maxPacketLifeTime` 350 ms.

**Media sections.** There are no RTP tracks. A Printer MUST answer an offer containing only `m=application … webrtc-datachannel`. It SHOULD answer any extra audio or video sections as inactive rather than fail.

**Teardown.** A peer ends on `webrtc.closed`, on ICE failure, or when its DataChannel closes. The Printer MUST reap a peer whose channel never opens, and SHOULD do so within 30 s. Losing the signaling path does not end a peer: media flows directly, and the Cloud later sends `webrtc.closed` for it when needed. On revocation the Cloud owes the close until the Printer's next signaling session.

> **Reference implementation.** OrcaSonar uses STUN only, sends `camera.started` once the source opens (before its first frame), and retries a failed source after 5 s. It allows 2 peers by default (configurable 1–8), defaults to 5 fps and 1 MiB per frame, and skips a frame while more than 1 MiB is buffered on the channel. It gathers candidates in the background and can send a host candidate before the answer.

### End-to-end sequence

```mermaid
sequenceDiagram
    participant Slicer
    participant Cloud
    participant Printer
    Note over Printer,Cloud: Printer holds an acked in-band session (or /camera)
    Slicer->>Cloud: POST /api/v1/printers/{printer_id}/live-token (Bearer access token)
    Cloud-->>Slicer: 200 {token, expires_at, ice_servers?, ice_servers_ttl_seconds?}
    Slicer->>Cloud: WS GET /api/v1/printers/{printer_id}/camera/live?token=...
    Cloud-->>Slicer: 101 (viewer_id assigned)
    Cloud->>Printer: camera.start {viewer_count:1, relay_viewer_count:0}
    Printer->>Printer: start camera source
    Slicer->>Cloud: webrtc.offer {sdp}
    Cloud->>Printer: webrtc.offer {viewer_id, sdp}
    Printer->>Cloud: camera.started
    Cloud->>Slicer: camera.started (ignored by the Slicer)
    Printer->>Cloud: webrtc.answer {viewer_id, sdp}
    Cloud->>Slicer: webrtc.answer {viewer_id, sdp}
    Printer->>Cloud: webrtc.ice {viewer_id, candidate:{...}}
    Cloud->>Slicer: webrtc.ice {viewer_id, candidate:{...}}
    Slicer->>Cloud: webrtc.ice {candidate:{candidate:"candidate:...", sdpMid:"0"}}
    Cloud->>Printer: webrtc.ice {viewer_id, candidate:{candidate:"candidate:...", sdpMid:"0"}}
    Slicer-->>Printer: ICE checks, DTLS, SCTP (peer to peer, or via viewer TURN)
    Slicer-->>Printer: DataChannel "camera", protocol "orca-jpeg" opens
    Slicer->>Cloud: camera.mode {transport:"webrtc"}
    loop at source rate
        Printer-->>Slicer: binary message = one complete JPEG
    end
    Note over Slicer: user hides the camera view
    Slicer->>Cloud: webrtc.closed
    Cloud->>Printer: webrtc.closed {viewer_id}
    Slicer->>Cloud: closes the signaling socket
    Cloud->>Printer: camera.stop {viewer_count:0, relay_viewer_count:0}
    Printer->>Printer: close peer, stop source (no demand, no peers)
```

### Timeouts and limits

| Item | Value |
|---|---|
| `camera.hello_ack` wait | 10 s, then `/camera` |
| Camera signaling frame size | ≤ 32768 bytes (Printer side counts UTF-8 bytes) |
| Printer `/camera` keepalive | `{"type":"ping"}` at least every 30 s. The Cloud idle limit is 180 s. |
| Rate limits | `/camera` 600 per 10 s (`4429` close). In-band 200 per 10 s (dropped). |
| DataChannel open deadline (Printer) | 30 s (reference) |
| Concurrent peers per Printer | 2 by default, 1–8 (reference) |

The viewer's limits (socket idle limit, frame rate, live token and TURN credential lifetimes, the Slicer's first-frame deadline) are in [Camera through the Cloud](10-cloud-client.md#camera-through-the-cloud).

## Security considerations

- **LAN endpoints are open.** Anything that can reach a `stream_mode` URL can watch the camera, and the Slicer sends no credentials. A Printer that needs access control must enforce it at the network level. It MUST NOT embed secrets in advertised URLs, because `push_status` is mirrored to the Cloud.
- **Cloud authorization.** Only the Cloud decides who may watch. It checks the user's access to the printer when it mints the live token and again at the socket upgrade, and returns `404` to anyone without access. The Printer never sees user identities, only opaque `viewer_id`s minted by the Cloud, and it MUST NOT trust any other source of viewer identity.
- **Revocation.** When a user's access is revoked, or the printer is removed, the Cloud sends `webrtc.closed` for that user's peers, queued until the Printer's next signaling session if needed. The Printer MUST honour it, because the media path does not cross the Cloud.
- **Exposure.** `camera.error` text is broadcast to every viewer of the printer, so it MUST NOT contain source URLs or credentials. SDP and ICE candidates reveal LAN and public addresses to the other peer. Media is encrypted end to end by DTLS. TURN relays carry only encrypted packets, and TURN credentials are short-lived and never sent to the Printer.
- **Resource protection.** The Printer MUST cap concurrent peers, reap peers whose channel never opens, bound frame size, and drop frames under congestion. A Printer is often a constrained device that also runs the motion controller.

## How OrcaSlicer behaves (informative)

What a tester sees in OrcaSlicer that does not change what a Printer must do:

- **LAN playback** starts when the user presses play in the camera view (or opens the live view from the device list), not when the view is shown. It stops when the view is hidden, when the user presses stop, and when the advertised URL or the connection changes.
- **LAN playback failures.** When `http` or `rtsp` playback fails (connection error, stall, end of stream, undecodable or too narrow video), the Slicer stops and shows the failure. It does not reopen the stream by itself: playback resumes when the user presses play again.
- **Cloud viewing.** On a Cloud connection the Slicer always tries WebRTC and shows the failure if the Printer cannot answer. Its viewer is described in [Camera through the Cloud](10-cloud-client.md#camera-through-the-cloud), and whether today's OrcaSlicer opens a Cloud camera session at all is in [Cloud flows and OrcaSlicer](10-cloud-client.md#cloud-flows-and-orcaslicer).
- **Cloud frames.** The Slicer keeps at most 4 undecoded frames (dropping the oldest) and skips a frame that arrives less than 33 ms after the last one it showed.
- **Orientation.** The Slicer shows the frames as the Printer sends them and ignores the `ipcam` orientation, over the LAN and through the Cloud ([L-SLICER-22](appendix-c-known-limitations.md#l-slicer-22)).

## Implementation checklist

**LAN**

- [ ] Publish `ipcam.stream_mode` in every full `push_status` while a stream is available, best first (`rtsp` > `http` > `http_snapshot`). Send `[]` in a diff to withdraw it.
- [ ] Never advertise a URL with credentials or a loopback or unspecified host, and never a relative URL. Rewrite loopback hosts to the LAN address, and probe inferred URLs before advertising them.
- [ ] Serve MJPEG as `multipart/x-mixed-replace` without authentication, at least 320 px wide, with the first frame within 5 s and no stall over 5 s.
- [ ] Serve snapshots as one fresh image per request, tolerating an extra `_orca_frame` query parameter, at up to 5 requests per second.
- [ ] Implement `camera.ipcam_record_set`, `camera.ipcam_timelapse` and `camera.ipcam_resolution_set` with standard acks and errors, and reflect the values in `ipcam`. Publish `ipcam.resolution_supported` if resolution can change.
- [ ] Accept `xcam.xcam_control_set` aliases and report canonical module names.
- [ ] Report the camera's orientation as `ipcam.flip_horizontal`, `ipcam.flip_vertical` and `ipcam.rotation`, defaults included, in every report that carries `ipcam` while the camera is enabled, and send the frames unturned.

**Cloud**

- [ ] For Cloud viewing: send `camera.hello` after the SUBACK, switch in-band on `camera.hello_ack` version 1, and fall back to `/camera` after 10 s. Renegotiate on every MQTT session.
- [ ] Implement `/camera` even when you implement in-band signaling. On it, send exactly `{"type":"ping"}` every 30 s or less, send no text other than camera frames, and never send binary frames.
- [ ] Keep camera frames at 32768 bytes or less, and ignore unknown types and oversized frames.
- [ ] Track `viewer_count` from `camera.start`/`camera.stop`. Run the source while demand > 0 or peers exist, and reset demand (not peers) when signaling is lost.
- [ ] Answer every `webrtc.offer` (replacing a peer with the same `viewer_id`) or reply `webrtc.unavailable` `busy`/`disabled`/`error`. Trickle candidates as RTCIceCandidateInit objects.
- [ ] Add each remote candidate, an RTCIceCandidateInit object, to its peer, and ignore a `candidate` that is not an object. Close peers on `webrtc.closed`.
- [ ] Accept only the `camera` DataChannel. Support both `orca-jpeg` (one whole, valid JPEG per binary message) and chunked or empty-protocol framing (10-byte header, monotonic frame id).
- [ ] Drop frames under congestion and frames above the peer's `max-message-size`. Reap peers whose channel does not open within 30 s, and cap concurrent peers.
- [ ] Send `camera.started` when the source starts and `camera.error` when it fails, and retry while demand persists.
- [ ] To serve timelapse downloads, dial `/timelapse` on `timelapse.wake`, keep it alive with `{"type":"ping"}` at least every 30 s, and answer offers on it with `webrtc.answer`, `webrtc.ice` or `webrtc.unavailable` only.
