# Camera

Part of the [Orca Printing Communication Protocol](README.md) specification.

This part of the protocol lets the Slicer show a printer's live camera and change its camera settings. A Printer needs it as soon as it has a camera. The Printer advertises plain stream URLs in its status, and the Slicer opens them directly: it pulls the stream itself, as MJPEG over HTTP, HTTP snapshots or RTSP, from the HTTP and RTSP endpoints, reachable from the LAN, that the Printer lists in `ipcam.streams` of `push_status`. Camera settings (recording, timelapse, resolution, print snapshots) and the check of the timelapse storage before a print are ordinary commands in the `camera` namespace.

## What a Printer must do

1. MUST advertise your streams in `ipcam.streams`, best first with a playable entry at the top, in every full snapshot while a stream is available, and withdraw them with `"streams": []` in a diff ([`streams` entries](#streams-entries), [How the Slicer reads it](#how-the-slicer-reads-it)).
2. MUST send every `ipcam` and `xcam` field you report with exactly the JSON type its table gives ([Advertising the camera in status](#advertising-the-camera-in-status), [Camera AI modules](#camera-ai-modules-xcam)).
3. MUST NOT advertise a URL that carries credentials, points at a loopback or unspecified host, or is relative ([`streams` entries](#streams-entries)).
4. SHOULD probe a URL you only inferred before advertising it ([`streams` entries](#streams-entries)).
5. MUST serve every advertised stream without authentication: MJPEG at least 320 px wide with no stall over 5 s, and snapshots as one fresh image per request ([LAN playback](#lan-playback)).
6. SHOULD implement the `camera.*` command of each setting your camera has (`camera.ipcam_record_set`, `camera.ipcam_resolution_set`, `camera.ipcam_cap_pic_set`), and MUST answer the others `-19` ([Camera control commands](#camera-control-commands)).
7. SHOULD keep reporting the actual camera settings in `ipcam`, with `recording` as active recording state distinct from the configured `ipcam_record` policy ([Camera control commands](#camera-control-commands)).
8. SHOULD report the camera's orientation in `ipcam` beside its stream entries, and send the frames as the camera captures them ([Camera orientation](#camera-orientation)).
9. MUST, with AI detection, implement `xcam.xcam_control_set` for the detectors you report and report each module's state in `xcam` under the documented state field; a manifest flag you report `true` for a module means you accept that module and report its state, and its sensitivity where defined. With the build-plate marker detector, send `buildplate_marker_detector` in every `xcam` ([Camera AI modules](#camera-ai-modules-xcam)).
10. MUST, when you report `support_timelapse` `true`, implement `camera.ipcam_timelapse` and the `timelapse` job option ([Job options](07-files-and-print-jobs.md#job-options)), answer `camera.ipcam_get_media_info` and `camera.ipcam_delete_oldest_timelapse`, and report the room of your timelapse storage in `device.cam`, keeping any reported free/total pair consistent with free no greater than total ([Timelapse storage](#timelapse-storage)).

## Advertising the camera in status

The Printer describes its camera in the `ipcam` object of the `print` body of `push_status` ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs) gives the `msg` full/diff semantics). All `ipcam` fields are optional. A Printer without a camera omits `ipcam`.

| Field | Type | Required | Description |
|---|---|---|---|
| `streams` | array of object | Required for LAN playback | Reachable stream URLs, best first. Each entry is `{mode, url}` ([`streams` entries](#streams-entries)). Absent when no usable stream exists. |
| `resolution` | string | Optional | `720p` or `1080p`: the current capture resolution. |
| `resolution_supported` | array of string | Optional | Resolutions the Printer accepts in `ipcam_resolution_set`. |
| `ipcam_record` | string | Optional | `enable` / `disable`: the configured policy for recording video while printing. |
| `recording` | boolean | Optional | Whether the camera is recording now. This is active state, distinct from the `ipcam_record` policy: it may be `true` while `ipcam_record` is `disable`. |
| `virtual_camera` | string | Optional | `enabled` / `disabled`: whether the Printer's virtual camera mode is enabled. It does not replace `streams` as the playback advertisement. |
| `timelapse` | string | Optional | `enable` / `disable`: timelapse capture. |
| `ipcam_dev` | string | Optional | `"1"` camera present, `"0"` absent; a missing value counts as `"1"`. It does not gate playback. |
| `rtsp_url` | string | Optional | An RTSP URL that a Slicer does not play from: put an RTSP stream in `streams` instead. Like the rest of `push_status`, every client reads it and may log and share it, so it MUST NOT carry credentials either ([Secrets in logs and reports](11-security.md#secrets-in-logs-and-reports)). |
| `flip_h` | boolean | Optional | Mirror the picture left to right ([Camera orientation](#camera-orientation)). |
| `flip_v` | boolean | Optional | Mirror the picture top to bottom ([Camera orientation](#camera-orientation)). |
| `rotation` | integer | Optional | Turn the picture clockwise by `0`, `90`, `180` or `270` degrees ([Camera orientation](#camera-orientation)). |
| `cap_pic` | string | Optional | `enable` / `disable`: print snapshots, which the Printer takes of the printed parts during a print and sends to a vendor's cloud service ([Camera control commands](#camera-control-commands)). A Printer without the feature leaves it out. |

A Printer MUST send each of these fields it reports with exactly the JSON type the table gives. A Slicer stops reading the fields above at the first one of the wrong JSON type, so one mistyped field (for example `"ipcam_dev": 1`) can hide others; it reads `streams` and the orientation fields separately. `recording` reports recording active now, while `ipcam_record` reports the configured policy; `virtual_camera` reports the named mode and does not advertise a stream. `streams` remains the only playback advertisement and the URL security rules below still govern it.

### `streams` entries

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

- **Credentials.** Omit any URL that carries userinfo (`http://user:pass@…`), a credential-shaped query parameter, or a query string the Printer cannot parse. Do not redact the URL and publish it anyway: a masked URL can never authenticate. A query key is credential-shaped when it, or any segment of it split on non-alphanumeric characters, matches one of the names listed below, ignoring case. A secret in a path segment is not detected, so never put one there.
- **Loopback and unspecified hosts.** `127.0.0.0/8`, `::1`, `localhost`, `0.0.0.0` and `::` point a remote client at itself. Rewrite such a host to the Printer's routable LAN address and keep the port. If no LAN address is known yet, omit the entry.
- **Unverified guesses.** A URL the Printer only infers, for example from a webcam list or a default appliance layout, SHOULD be probed first. Advertise it only if a GET answers 2xx with a camera-shaped `Content-Type`: `multipart/x-mixed-replace`, `image/*` or `video/*` for streams, `image/*` for snapshots. This stops an SPA fallback page (`200 text/html`) from validating a dead path. URLs the operator configured explicitly MAY be published unprobed.
- **Relative or hostless URLs** are never published.

<details>
<summary>Credential-shaped query keys (24 names)</summary>

`token`, `apitoken`, `accesstoken`, `authtoken`, `key`, `apikey`, `authkey`, `accesskey`, `pass`, `pwd`, `password`, `passwd`, `secret`, `auth`, `code`, `accesscode`, `sid`, `sig`, `signature`, `session`, `sessionid`, `bearer`, `credential`, `credentials`.

</details>

`streams` holds LAN addresses only. Every client of the Printer reads `push_status`, and clients log and share the reports they receive, so it MUST NOT contain secrets ([Secrets in logs and reports](11-security.md#secrets-in-logs-and-reports)).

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
      "streams": [
        { "mode": "http", "url": "http://192.0.2.10/webcam/?action=stream" },
        { "mode": "http_snapshot", "url": "http://192.0.2.10/webcam/?action=snapshot" }
      ]
    }
  }
}
```

### Mapping `stream_url` to `ipcam.streams`

Some firmware exposes one vendor `stream_url` string rather than a stream list. Only a usable LAN URL may be translated into an `ipcam.streams` entry; opaque tokens, relay/session handles, unsupported schemes and credentials are omitted entirely. Do not publish the raw vendor field.

| Source URL that is verified usable | `ipcam.streams` entry |
|---|---|
| RTSP or RTSPS URL reachable on the LAN | `{ "mode": "rtsp", "url": … }` |
| HTTP or HTTPS continuous MJPEG URL | `{ "mode": "http", "url": … }` |
| HTTP or HTTPS still-image URL | `{ "mode": "http_snapshot", "url": … }` |
| Unknown, opaque, relay/session, credential-bearing or unsupported | omit the entry |

Keep the mapping rules of [`streams` entries](#streams-entries): entries are ordered best first (`rtsp` before `http` before `http_snapshot`), the complete array is sent in every full report while a stream is available and replaced whole in diffs, and `"streams": []` withdraws it. Apply the same credential, loopback/unspecified-host, unverified-guess and relative/hostless checks before publishing; never copy a credential into an entry or mask one and publish it. `rtsp_url` remains display-only and never substitutes for `streams`.

### How the Slicer reads it

A Printer MUST include `streams` in every full report while a stream is available. To withdraw a stream in a diff, send `"streams": []`.

| Message | `ipcam.streams` | Slicer camera state |
|---|---|---|
| Full report (`msg` absent or the integer 0) | array | First recognized entry; none if no entry is recognized |
| Full report | `ipcam` absent, or `streams` absent or not an array | No camera |
| Diff report (`msg` ≠ 0) | array (an empty array is allowed) | Replaced as above |
| Diff report | absent | Unchanged |

### Other camera signals

A Printer advertises its camera only through `ipcam.streams`. The capability flags about the camera, such as `support_timelapse` and `support_1080dpi`, gate camera commands, not playback, and do not mean "a viewable camera exists". The availability-only flags `support_remote_liveview`, `support_remote_file_transfer` and `support_model_download` carry no credentials, endpoints or new commands and do not gate or replace `streams`; the file-transfer and model-download flags apply in their areas. The named camera fields `recording`, `virtual_camera`, `device.cam.has_timelapse_kit` and the single `device.cam.tl_free_kb`/`tl_total_kb` room pair are telemetry only, while the manifest-only `support_internal_timelapse` flag reports internal timelapse recording capability only; none replaces or weakens the `streams` advertisement and credential rules.

Vendor-specific camera transport fields such as `ipcam.liveview`, `ipcam.file`, `ipcam.tutk_server` and `ipcam.stream_url`, and vendor `tutk`, `agora`, `brtc`, `relay`, `auth`, `session` or credential-bearing fields, are not standardized and MUST NOT be published in canonical `ipcam` or anywhere else in status. Do not substitute them for `ipcam.streams` or spread their credentials into reports, and secrets never appear in reports, including inside `extensions` ([Secrets in logs and reports](11-security.md#secrets-in-logs-and-reports)). Existing canonical homes stay `ipcam.streams`, the optional `ipcam.rtsp_url` display field (never playback), `ipcam.virtual_camera`, `ipcam.recording`, the orientation fields and `device.cam` storage. `xcam.cfg` remains a packed field the Slicer does not read and a Printer SHOULD omit, while the named `xcam` fields and the existing `spaghetti_detector` alias stay canonical ([Canonical status fields](04-status-reporting.md#canonical-status-fields)).

### Camera orientation

A camera mounted upside down or on its side captures a turned picture. The Printer sends every frame as the camera captures it, and reports in `ipcam` how a viewer turns the picture upright. It does not turn the frames itself: that would mean decoding and encoding every JPEG on the Printer's CPU.

| Field | Type | Default | Meaning |
|---|---|---|---|
| `flip_h` | boolean | `false` | Mirror the picture left to right |
| `flip_v` | boolean | `false` | Mirror the picture top to bottom |
| `rotation` | integer | `0` | Turn the picture clockwise by `0`, `90`, `180` or `270` degrees |

A viewer first turns the frame clockwise by `rotation`, then mirrors the turned picture left to right when `flip_h` is `true` and top to bottom when `flip_v` is `true`. In CSS this is the transform `scaleX(-1) scaleY(-1) rotate(<rotation>deg)`, each function present only when it applies. At `90` and `270` the picture's width and height swap. Mirroring both ways shows the same picture as turning by `180`.

- A Printer that knows its camera's orientation SHOULD send all three fields, the defaults included, beside `streams` in every report that carries it, and in a diff when the orientation changes. It sends the defaults because a diff cannot remove a field ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)).
- A viewer SHOULD apply the orientation wherever it shows the camera and to every image it saves from it. It reads a missing field as its default, and a `rotation` other than the four values as `0`.

```json
{
  "print": {
    "command": "push_status",
    "sequence_id": "33002",
    "msg": 1,
    "ipcam": {
      "flip_h": false,
      "flip_v": false,
      "rotation": 180,
      "streams": [
        { "mode": "http", "url": "http://192.0.2.10/webcam/?action=stream" }
      ]
    }
  }
}
```

## LAN playback

The Slicer opens the advertised URL directly from its own host. No Printer-side session or command is involved.

| `mode` | Request | Printer requirements |
|---|---|---|
| `http` | One `GET url`, held open | Serve a continuous MJPEG stream, normally `multipart/x-mixed-replace` with one JPEG per part. A Slicer ends playback after 5 s without data, including before the first frame. The video MUST be at least 320 px wide: a Slicer treats a narrower first frame as a failure. `https://` URLs are opened over TLS. |
| `http_snapshot` | `GET url` with `_orca_frame=<epoch-ms>` appended (`?` or `&`), every 200 ms, at most one request in flight | Return one complete still image (JPEG recommended) per request. Tolerate the extra query parameter, and do not serve a cached image. |
| `rtsp` | RTSP session, interleaved over TCP | Serve an RTSP stream FFmpeg can decode, at `rtsp://` or `rtsps://`, at least 320 px wide. |

None of these requests carries credentials, so LAN camera endpoints MUST be readable without authentication by anything that can reach them.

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
    Printer->>Slicer: push_status (msg 0) with ipcam.streams [{http,url},{http_snapshot,url}]
    Note over Slicer: picks the first recognized entry (http)
    Note over Slicer: opens the stream
    Slicer->>Printer: GET http://192.0.2.10/webcam/?action=stream
    Printer-->>Slicer: 200 multipart/x-mixed-replace (JPEG parts, continuous)
    Note over Slicer: closes the stream
    Slicer->>Printer: closes the TCP connection
    Printer->>Slicer: push_status (msg 1) with ipcam.streams []
    Note over Slicer: no camera
```

## Camera control commands

Camera settings use the `camera` namespace, wrapped in the standard request/ack envelope ([Message envelope](03-message-envelope.md)). They travel on the same request/report channel as every other command. There is no start or stop command: a stream starts when the Slicer opens its URL ([LAN playback](#lan-playback)). The two commands of the timelapse storage check use the same namespace ([Timelapse storage](#timelapse-storage)).

| Command | Request fields | Effect | Reflected in status |
|---|---|---|---|
| `ipcam_record_set` | `control`: string, `enable` \| `disable` | Record video while printing | `ipcam.ipcam_record` |
| `ipcam_timelapse` | `control`: string, `enable` \| `disable` | Timelapse capture of the prints whose start carries no `timelapse` job option | `ipcam.timelapse` |
| `ipcam_resolution_set` | `resolution`: string, `720p` \| `1080p` | Capture resolution | `ipcam.resolution` |
| `ipcam_cap_pic_set` | `control`: string, `enable` \| `disable` | Print snapshots sent to a vendor's cloud service | `ipcam.cap_pic` |

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | Yes | Command name from the table |
| `sequence_id` | string | Yes | Decimal string, echoed in the reply |
| `control` | string | For `ipcam_record_set`, `ipcam_timelapse`, `ipcam_cap_pic_set` | `enable` or `disable` |
| `resolution` | string | For `ipcam_resolution_set` | `720p` or `1080p` |

On success the Printer replies with `result` `0` and publishes the new value in `ipcam`. An invalid value is answered with a negative `result` and an optional `reason`. A success reply MAY echo `control` or `resolution` ([Reply fields](03-message-envelope.md#reply-fields)), and a client then takes the value from it; a failure reply does not echo them, and a client takes no value from one.

A Printer with a camera SHOULD implement the command of each setting its camera has and MUST answer the others `-19` ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)). A Slicer may send `ipcam_record_set` whenever `ipcam.ipcam_dev` is `"1"` or absent and `sdcard` is `true` ([Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status)), so a Printer whose camera cannot record answers it `-19` and keeps reporting `ipcam_record` `"disable"`. `ipcam_record` is the configured policy this command changes; `ipcam.recording` reports whether recording is active now and may change with the print without changing the policy. A Slicer sends `ipcam_timelapse` only while `support_timelapse` is `true` (manifest or status), and a Printer that reports it `true` MUST implement it ([Capability flags](04-status-reporting.md#capability-flags)). A client may show a requested value until later reports carry the actual one, so a Printer SHOULD keep reporting the actual value in `ipcam`, also after a failed command.

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"23001","control":"enable"}}
```

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"23001","result":0}}
```

```json
{"camera":{"command":"ipcam_resolution_set","sequence_id":"23003","result":-19,"reason":"resolution must be 720p or 1080p"}}
```

With print snapshots on, the Printer photographs the printed parts during a print and sends the pictures to a vendor's cloud service. A client shows the switch only while status carries `ipcam.cap_pic`, and SHOULD tell its user, before it sends `enable`, that the pictures leave the LAN.

```json
{"camera":{"command":"ipcam_cap_pic_set","sequence_id":"23004","control":"enable"}}
```

```json
{"camera":{"command":"ipcam_cap_pic_set","sequence_id":"23004","result":0,"control":"enable"}}
```

### Timelapse storage

Before a print that records a timelapse, a client may check that the Printer's timelapse storage has room for the print's video and, when it has not, have the Printer delete its oldest videos. The storage is the one the Printer saves its timelapse videos to, the videos the `timelapse` root lists ([Timelapse](07-files-and-print-jobs.md#timelapse)). Every Printer that records timelapses, with `support_timelapse` `true`, answers both `camera.ipcam_get_media_info` and `camera.ipcam_delete_oldest_timelapse`, and reports the room in status:

| Field | Type | Required | Description |
|---|---|---|---|
| `device.cam.tl_free_kb` | integer | with `support_timelapse` `true` | Free room in the timelapse storage, KiB. |
| `device.cam.tl_total_kb` | integer | with `support_timelapse` `true` | The size of the timelapse storage, KiB. |
| `device.cam.has_timelapse_kit` | boolean | optional | The Printer has the timelapse hardware kit. |

A Printer sends `device.cam.tl_free_kb` and `device.cam.tl_total_kb` in every full snapshot and in a diff when either changes. It MAY also send `device.cam.has_timelapse_kit`; when reported, it follows the same full snapshot and diff rule. When both `tl_free_kb` and `tl_total_kb` are present, `tl_free_kb` is no greater than `tl_total_kb`. It MAY hold back a change of less than 1024 KiB until the next diff it sends, so that a timelapse being recorded does not fill the report stream.

A client that offers the check:

1. Before it sends a print that records a timelapse, one with the `timelapse` job option `true`, or without it while status `ipcam.timelapse` is `"enable"` ([Job options](07-files-and-print-jobs.md#job-options)), sends `camera.ipcam_get_media_info` with the layer count of the plate.
2. With `is_enough` `true`, sends the print.
3. With `is_enough` `false`, MAY ask its user whether to delete the oldest videos, which helps only while `file_count` is above `0`. On the user's yes, it sends `camera.ipcam_delete_oldest_timelapse` with the same `total_layer`, and sends the print after that reply.
4. With no reply within a few seconds, or a negative `result`, sends the print.

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: camera.ipcam_get_media_info {sub_command, total_layer 250}
    Printer-->>Client: result 0, is_enough false, file_count 6
    Note over Client: the user agrees to delete the oldest videos
    Client->>Printer: camera.ipcam_delete_oldest_timelapse {total_layer 250}
    Note over Printer: deletes the oldest videos until the video fits
    Printer-->>Client: result 0
    Printer-->>Client: push_status device.cam.tl_free_kb
    Client->>Printer: print.project_file
```

#### `camera.ipcam_get_media_info`

Asks whether the timelapse storage has room for a print's video.\
Slicer → Printer · Level 6, gated

| Field | Type | Required | Description |
|---|---|---|---|
| `sub_command` | string | Yes | `"is_timelapse_storage_enough"`, its only value. |
| `total_layer` | integer | Yes | The number of layers the plate's G-code prints, which the Printer reports as `total_layer_num` while it prints the plate; `0` when the client does not know it, and the Printer then assumes a video of a length of its own choosing. |

| Reply field | Type | Required | Description |
|---|---|---|---|
| `is_enough` | boolean | On success | `true` when the free room holds a video of `total_layer` layers. |
| `file_count` | integer | On success | The timelapse videos stored. With `0`, deleting cannot make room. |

The Printer estimates the video's size from `total_layer` and its own recording settings, and answers from its storage as it is now. The reply uses the shared envelope; a failure MAY omit `is_enough` and `file_count`. It need not echo `sub_command`: a client matches it by `command` and `sequence_id`. A Printer that reports `device.cam.has_timelapse_kit` or the single `device.cam.tl_free_kb`/`tl_total_kb` room pair reports them as read-only telemetry; they do not change this command's gating or its success fields. **Errors:** `-19` for another `sub_command`; `-1` when the Printer cannot read its storage.

```json
{"camera":{"command":"ipcam_get_media_info","sequence_id":"23005","sub_command":"is_timelapse_storage_enough","total_layer":250}}
```

```json
{"camera":{"command":"ipcam_get_media_info","sequence_id":"23005","result":0,"is_enough":false,"file_count":6}}
```

#### `camera.ipcam_delete_oldest_timelapse`

Deletes the oldest timelapse videos until a print's video fits.\
Slicer → Printer · Level 6, gated

| Field | Type | Required | Description |
|---|---|---|---|
| `total_layer` | integer | Yes | As in `camera.ipcam_get_media_info`: the layer count of the plate to print, `0` when unknown. |

The Printer deletes its timelapse videos oldest first, each with its picture, until the free room holds a video of `total_layer` layers, and deletes none when the room holds it already or when deleting every video would still leave too little. It replies once the room is free; when the deletions would outlast the reply time, it MAY reply with `result` `0` earlier, and then finishes them before the next print records its timelapse ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). `device.cam.tl_free_kb` then reports the room. **Errors:** `-19` when not even the storage without its videos would hold the video; `-4` when a deletion fails before the reply.

```json
{"camera":{"command":"ipcam_delete_oldest_timelapse","sequence_id":"23006","total_layer":250}}
```

```json
{"camera":{"command":"ipcam_delete_oldest_timelapse","sequence_id":"23006","result":0}}
```

The room after the deletions:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31010","device":{"cam":{"tl_free_kb":2097152,"tl_total_kb":7340032}}}}
```

### Camera AI modules (`xcam`)

AI detection settings use `xcam.xcam_control_set`.

| Field | Type | Required | Description |
|---|---|---|---|
| `module_name` | string | Yes | The detector, by its module name (table below) |
| `control` | boolean | Yes (or `enable`) | Desired state |
| `enable` | boolean | No | Duplicate of `control`, which wins when both are present. The Slicer sends both, with the same value |
| `print_halt` | boolean | No | The Slicer sends `true`; it carries no choice of the user's, and a Printer MAY ignore it |
| `halt_print_sensitivity` | string | No | `low`, `medium` or `high`; there is no `never_halt` value |

`module_name` is an open string; the module names in this section are the canonical names. A Printer reports each supported module's state in `xcam` under the state field in the table below. For a `support_xcam_*` flag, `true` means the Printer accepts `xcam.xcam_control_set` with that module name and reports the named state and sensitivity; `false` means it does not support the module; absent or `null` means unknown. Those `support_xcam_*` flags are manifest-only and are not repeated as status fields.

| Module name | Detector |
|---|---|
| `printing_monitor` | AI print monitoring |
| `spaghetti_detector` | Spaghetti detection (alias of `printing_monitor`) |
| `first_layer_inspector` | First-layer inspection |
| `buildplate_marker_detector` | Build-plate marker detection |
| `pileup_detector` | Purge-chute pile-up detection |
| `clump_detector` | Camera nozzle-clumping detection |
| `airprint_detector` | Camera air-printing detection |
| `plate_offset_switch` | Plate-offset switch detection |
| `fod_check` | Foreign-object debris check |
| `model_movement_check` | Model-movement check |

| Module name | Capability flag | Status state field | Sensitivity field |
|---|---|---|---|
| `printing_monitor` | `support_ai_monitoring` (manifest or status) | `printing_monitor` (alias `spaghetti_detector`) | `halt_print_sensitivity` |
| `first_layer_inspector` | `support_first_layer_inspect` (manifest or status) | `first_layer_inspector` | — |
| `buildplate_marker_detector` | `support_build_plate_marker_detect` (manifest or status), or status `xcam.buildplate_marker_detector` | `buildplate_marker_detector` | — |
| `pileup_detector` | `support_xcam_pileup_detector` (manifest-only) | `pileup_detector` | `pileup_detector_sensitivity` |
| `clump_detector` | `support_xcam_clump_detector` (manifest-only) | `clump_detector` | `clump_detector_sensitivity` |
| `airprint_detector` | `support_xcam_airprint_detector` (manifest-only) | `airprint_detector` | `airprint_detector_sensitivity` |
| `plate_offset_switch` | `support_xcam_plate_offset_switch` (manifest-only) | `plate_offset_switch` | — |
| `fod_check` | `support_xcam_fod_check` (manifest-only) | `fod_check` | — |
| `model_movement_check` | `support_xcam_model_movement_check` (manifest-only) | `model_movement_check` | — |

The Slicer sends `printing_monitor`, `first_layer_inspector` and `buildplate_marker_detector` to a Printer whose flags or status offer them ([Summary](05-commands.md#summary)); it sends a `support_xcam_*` module only when its manifest flag is `true`. `spaghetti_detector` is an alias for `printing_monitor`, not a separate detector. The camera `clump_detector` and `airprint_detector` modules are distinct from the firmware `print_options.nozzle_blob_detect` and `print_options.air_print_detect` settings and their manifest flags; a Printer can report each independently.

```json
{"xcam":{"command":"xcam_control_set","sequence_id":"23002","module_name":"printing_monitor","control":true,"enable":true,"print_halt":true,"halt_print_sensitivity":"medium"}}
```

The Printer reports the module states in the `xcam` object of `push_status`. All fields are optional; the Slicer reads these:

| Field | Type | Required | Description |
|---|---|---|---|
| `printing_monitor` | boolean | No | AI print monitoring on or off |
| `spaghetti_detector` | boolean | No | Alias of `printing_monitor`, read only when `printing_monitor` is absent |
| `print_halt` | boolean | No | With `spaghetti_detector`, `true` shows the sensitivity as `medium` |
| `halt_print_sensitivity` | string | No | `low`, `medium` or `high`; no `never_halt` value |
| `first_layer_inspector` | boolean | No | First-layer inspection on or off |
| `buildplate_marker_detector` | boolean | No | Build-plate marker detection on or off. Its presence also tells the Slicer the Printer has this detector: an `xcam` without it hides the option, so a Printer with the detector MUST send it in every `xcam` it sends |
| `pileup_detector` | boolean | No | Purge-chute pile-up detection on or off |
| `pileup_detector_sensitivity` | string or null | No | `low`, `medium` or `high`; `null` explicitly clears an unavailable sensitivity, omission retains in diffs |
| `clump_detector` | boolean | No | Camera nozzle-clumping detection on or off; distinct from `print_options.nozzle_blob_detect` |
| `clump_detector_sensitivity` | string or null | No | `low`, `medium` or `high`; `null` explicitly clears an unavailable sensitivity, omission retains in diffs |
| `airprint_detector` | boolean | No | Camera air-printing detection on or off; distinct from `print_options.air_print_detect` |
| `airprint_detector_sensitivity` | string or null | No | `low`, `medium` or `high`; `null` explicitly clears an unavailable sensitivity, omission retains in diffs |
| `plate_offset_switch` | boolean | No | Plate-offset switch detection on or off |
| `fod_check` | boolean | No | Foreign-object debris check on or off |
| `model_movement_check` | boolean | No | Model-movement check on or off |
| `cfg` | integer | No | Bambu's bit field of detector states. The Slicer does not read it, and reads the fields above whatever it says; a client built on Bambu Studio's parser takes AI print monitoring from it instead of `printing_monitor`, so a Printer SHOULD omit it |

`halt_print_sensitivity` stays an enum of `low`, `medium` and `high` and has no `never_halt` value.

For the three sensitivity fields (`pileup_detector_sensitivity`, `clump_detector_sensitivity` and `airprint_detector_sensitivity`), `null` explicitly clears an unavailable sensitivity while omitting the field in a diff keeps the stored sensitivity. `printing_monitor` remains AI print monitoring, and the `spaghetti_detector` alias remains a form of `printing_monitor`, read only when `printing_monitor` is absent. A Printer MUST send each of these fields it reports with exactly the JSON type the table gives: a field of the wrong JSON type can stop a Slicer from reading the others.

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31008","xcam":{"printing_monitor":true,"halt_print_sensitivity":"medium","first_layer_inspector":false}}}
```

## Security considerations

LAN endpoints are open. Anything that can reach a `streams` URL can watch the camera, and the Slicer sends no credentials. A Printer that needs access control must enforce it at the network level. It MUST NOT embed secrets in advertised URLs, because every client of the Printer reads `push_status`, and clients log and share the reports they receive ([Secrets in logs and reports](11-security.md#secrets-in-logs-and-reports)).

## Implementation checklist

- [ ] Publish `ipcam.streams` in every full `push_status` while a stream is available, best first (`rtsp` > `http` > `http_snapshot`). Send `[]` in a diff to withdraw it.
- [ ] Never advertise a URL with credentials or a loopback or unspecified host, and never a relative URL. Rewrite loopback hosts to the LAN address, and probe inferred URLs before advertising them.
- [ ] Serve MJPEG as `multipart/x-mixed-replace` without authentication, at least 320 px wide, with the first frame within 5 s and no stall over 5 s.
- [ ] Serve snapshots as one fresh image per request, tolerating an extra `_orca_frame` query parameter, at up to 5 requests per second.
- [ ] Implement `camera.ipcam_record_set`, `camera.ipcam_resolution_set` and `camera.ipcam_cap_pic_set` for the settings your camera has, with standard acks and errors, and reflect the values in `ipcam`. Publish `ipcam.resolution_supported` if resolution can change, and `ipcam.cap_pic` only if you take print snapshots.
- [ ] If you record timelapses (`support_timelapse` `true`): implement `camera.ipcam_timelapse`, answer the storage check from the storage as it is now with `is_enough` and `file_count`, delete the oldest videos only until the print's video fits, and report `device.cam.tl_free_kb` and `tl_total_kb`.
- [ ] Implement `xcam.xcam_control_set` for each detector whose manifest capability flag is `true`, report its state in the corresponding `xcam` field and its sensitivity where defined, and keep the manifest-only detector flags out of `push_status`. Keep camera `clump_detector` and `airprint_detector` distinct from the firmware `print_options.nozzle_blob_detect` and `air_print_detect`; keep `halt_print_sensitivity` to `low`, `medium` and `high` with no `never_halt` value, and keep `spaghetti_detector` as the alias of `printing_monitor`. Use `null` to clear an unavailable new sensitivity and omit it to retain the stored value. With the build-plate marker detector, send `buildplate_marker_detector` in every `xcam`, and leave out `cfg`.
- [ ] Send every `ipcam` and `xcam` field with exactly the JSON type its table gives, for example `ipcam_dev` as the string `"1"`, never the number.
- [ ] Report the camera's orientation as `ipcam.flip_h`, `ipcam.flip_v` and `ipcam.rotation`, defaults included, beside `streams` in every report that carries it and in a diff when it changes, and send the frames unturned.
- [ ] Advertise playback only through `ipcam.streams`; do not use vendor-private transport fields (`ipcam.liveview`, `ipcam.file`, `ipcam.tutk_server`, `ipcam.stream_url`) or packed `xcam.cfg` as status representations. Map a usable vendor `stream_url` only to a `streams` entry whose mode matches RTSP/RTSPS, continuous MJPEG or still image, ordering best first and omitting opaque, relay/session, credential-bearing or unsupported URLs; keep full-report/`[]` withdrawal and URL security rules. Never publish vendor `tutk`, `agora`, `brtc`, `relay`, `auth`, `session` or credential fields in canonical `ipcam` or anywhere else in reports, and keep secrets out of reports, including named extension entries ([Secrets in logs and reports](11-security.md#secrets-in-logs-and-reports)); `rtsp_url` is display-only, and live-view availability flags carry no credentials/endpoints/new commands.
