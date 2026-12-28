# Camera

Part of the [Orca Printing Communication Protocol](README.md) specification.

A Printer with a camera lists the URLs of its streams in `ipcam.streams` of `push_status`, and a Client opens a stream at its URL, as MJPEG over HTTP, as HTTP snapshots or as RTSP. Camera settings and AI detection are set with commands on the LAN session.

This chapter defines how a Printer reports its camera in status, how it serves the streams on the LAN, the commands of the `camera` and `xcam` namespaces, and the check of the timelapse storage before a print. It applies from level 6 ([What a printer has to implement](README.md#what-a-printer-has-to-implement)), and it binds every Printer that has a camera, whatever level that Printer claims.

## Advertising the camera in status

The Printer describes its camera in the `ipcam` object of `print.push_status`, under the rules of [Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs). A Printer without a camera omits `ipcam`.

| Field | Type | Required | Description |
|---|---|---|---|
| `streams` | array of object | While the Printer has a stream | The Printer's streams, one `{mode, url}` entry each ([`streams` entries](#streams-entries)). [When `streams` is sent](#when-streams-is-sent) says which reports carry the array and how it is withdrawn. |
| `resolution` | string | No | `720p` or `1080p`: the current capture resolution. |
| `resolution_supported` | array of string | No | The resolutions the Printer accepts in `camera.ipcam_resolution_set`. The field is part of the gate of that command ([Summary](05-commands.md#summary)). |
| `ipcam_record` | string | No | `enable` / `disable`: record video while printing. |
| `recording` | boolean | No | Whether the camera is recording now. |
| `virtual_camera` | string | No | `enabled` / `disabled`: virtual camera mode. |
| `timelapse` | string | No | `enable` / `disable`: the standing timelapse setting, for the prints whose start carries no `timelapse` job option ([Camera control commands](#camera-control-commands)). |
| `ipcam_dev` | string | No | `"1"` camera present, `"0"` absent; a missing value counts as `"1"`. It is part of the gate of `camera.ipcam_record_set` ([Summary](05-commands.md#summary)). |
| `rtsp_url` | string | No | An RTSP URL. It is not a playback source: an RTSP stream is advertised in `streams`. It MUST NOT carry credentials ([Secrets on the wire](11-security.md#secrets-on-the-wire)), and its host is never a loopback or unspecified one, as in [`streams` entries](#streams-entries). |
| `flip_h` | boolean | No | [Camera orientation](#camera-orientation) |
| `flip_v` | boolean | No | [Camera orientation](#camera-orientation) |
| `rotation` | integer | No | [Camera orientation](#camera-orientation) |
| `cap_pic` | string | No | `enable` / `disable`: print snapshots ([Camera control commands](#camera-control-commands)). Its presence says that the Printer has the feature. |

A Printer MUST send each of these fields it reports with exactly the JSON type the table gives: a receiver need not read an `ipcam` past a field of the wrong type.

### `streams` entries

| Field | Type | Required | Description |
|---|---|---|---|
| `mode` | string | Yes | `rtsp`, `http` or `http_snapshot` (table below). |
| `url` | string | Yes | Absolute URL at which a Client on the LAN opens the stream without credentials. The scheme matches the mode: `http`/`https` for `http` and `http_snapshot`, `rtsp`/`rtsps` for `rtsp`. |

| `mode` | Meaning |
|---|---|
| `rtsp` | RTSP video stream |
| `http` | Continuous MJPEG stream (`multipart/x-mixed-replace`) |
| `http_snapshot` | URL that returns one still image per request |

A Printer MUST list the entries in its order of preference, best first. A Client MAY open the first entry whose `mode` it supports and try no other when that one fails, so the Printer MUST put first an entry that plays as [LAN playback](#lan-playback) requires.

A Printer MUST NOT advertise a URL that it knows cannot work, nor any of these:

- **Credentials.** A URL that carries userinfo (`http://user:pass@…`), a credential in a query parameter or in a path segment, or a query string that the Printer cannot parse and so cannot check, or such a URL with the credential masked ([Secrets on the wire](11-security.md#secrets-on-the-wire)). A query parameter counts as a credential when its key, or any segment of the key split at non-alphanumeric characters, is one of the names listed below, ignoring case.
- **Loopback and unspecified hosts.** A URL whose host is in `127.0.0.0/8`, or is `::1`, `localhost`, `0.0.0.0` or `::`: it points a Client at the Client's own machine.
- **Relative URLs.** A URL that is relative or has no host.

<details>
<summary>Credential-shaped query keys (24 names)</summary>

`token`, `apitoken`, `accesstoken`, `authtoken`, `key`, `apikey`, `authkey`, `accesskey`, `pass`, `pwd`, `password`, `passwd`, `secret`, `auth`, `code`, `accesscode`, `sid`, `sig`, `signature`, `session`, `sessionid`, `bearer`, `credential`, `credentials`.

</details>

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

### When `streams` is sent

A Printer MUST include `streams` in every full snapshot while it has a stream to advertise, and MUST send `"streams": []` in a diff to withdraw its streams.

| Report | `ipcam.streams` | Meaning |
|---|---|---|
| Full snapshot | array | The Printer's streams; none when it is empty |
| Full snapshot | absent or not an array, or `ipcam` absent | The Printer has no stream, whatever an earlier report listed |
| Diff | array | The Printer's streams from now on; none when it is empty |
| Diff | absent | No change |

### Other camera signals

`ipcam.streams` is the only signal that a Printer has a camera to watch over the LAN. Neither `ipcam_dev` nor a camera capability flag advertises a stream.

### Camera orientation

A camera mounted upside down or on its side captures a turned picture. Three fields of `ipcam` say how the frames, as the streams serve them, are turned and mirrored to show the picture upright:

| Field | Type | Default | Meaning |
|---|---|---|---|
| `flip_h` | boolean | `false` | Mirror the picture left to right |
| `flip_v` | boolean | `false` | Mirror the picture top to bottom |
| `rotation` | integer | `0` | Turn the picture clockwise by `0`, `90`, `180` or `270` degrees |

The frame is first turned clockwise by `rotation`. The turned picture is then mirrored left to right when `flip_h` is `true`, and top to bottom when `flip_v` is `true`.

- A Printer that knows its camera's orientation SHOULD send all three fields, the defaults included, in every report that carries `streams`, and in a diff when the orientation changes. It sends the defaults because a diff cannot remove a field ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)).
- A field that a full snapshot leaves out has its default, and a `rotation` other than the four values counts as `0`.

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

A Client opens a stream at its advertised URL, outside the LAN session: no command starts or stops a stream.

| `mode` | Request | Printer requirements |
|---|---|---|
| `http` | One `GET` of the URL, held open | MUST serve a continuous MJPEG stream, normally as `multipart/x-mixed-replace` with one JPEG per part, at least 320 px wide, and MUST NOT let more than 5 s pass without sending data, the time before the first frame included. |
| `http_snapshot` | One `GET` of the URL for each image | MUST answer each request with one complete, current still image (JPEG recommended), and MUST accept the added query parameter `_orca_frame`. |
| `rtsp` | An RTSP session with the media interleaved on the RTSP connection (TCP) | MUST serve the stream over that transport, with video at least 320 px wide. |

None of these requests carries credentials, so the Printer MUST serve every stream it advertises without authentication, to anything that can reach its URL.

A Client need not play a picture narrower than the table gives, or wait longer for data than it allows. To an `http_snapshot` URL it MAY append `_orca_frame=<epoch-ms>` (after `?` or `&`), so that no cache answers the request.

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
    participant Client
    participant Printer
    Printer->>Client: push_status (msg 0) with ipcam.streams [{http,url},{http_snapshot,url}]
    Client->>Printer: GET http://192.0.2.10/webcam/?action=stream
    Printer-->>Client: 200 multipart/x-mixed-replace (JPEG parts, continuous)
    Client->>Printer: closes the TCP connection
    Note over Printer: later, the camera is no longer available
    Printer->>Client: push_status (msg 1) with ipcam.streams []
```

## Camera control commands

Commands of the `camera` namespace change the camera settings. They are sent and answered like every other command ([Message envelope](03-message-envelope.md)).

| Command | Request fields | Effect | Reflected in status |
|---|---|---|---|
| `ipcam_record_set` | `control`: string, `enable` \| `disable` | Record video while printing | `ipcam.ipcam_record` |
| `ipcam_timelapse` | `control`: string, `enable` \| `disable` | The standing timelapse setting: timelapse capture of the prints whose start carries no `timelapse` job option ([Job options](07-files-and-print-jobs.md#job-options)) | `ipcam.timelapse` |
| `ipcam_resolution_set` | `resolution`: string, `720p` \| `1080p` | Capture resolution | `ipcam.resolution` |
| `ipcam_cap_pic_set` | `control`: string, `enable` \| `disable` | Print snapshots (below) | `ipcam.cap_pic` |

On success the Printer replies with `result` `0` and reports the new value in `ipcam`. It answers a missing or invalid value `-19`. A success reply MAY echo `control` or `resolution`, which is then the value in effect; a failure reply does not echo them ([Reply fields](03-message-envelope.md#reply-fields)).

A Printer with a camera SHOULD implement the command of each setting its camera has and MUST answer the others `-19` ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)). A Printer that reports `support_timelapse` `true` MUST implement `ipcam_timelapse` ([Capability flags](04-status-reporting.md#capability-flags)). The [command summary](05-commands.md#summary) gives each command's gate. The gate of `ipcam_record_set` names no recording feature, so a Printer whose camera cannot record answers it `-19` and keeps reporting `ipcam_record` `"disable"`.

A Printer SHOULD report in `ipcam` the value that each setting has in effect, which after a failed command is still the earlier one.

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"23001","control":"enable"}}
```

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"23001","result":0}}
```

```json
{"camera":{"command":"ipcam_resolution_set","sequence_id":"23003","result":-19,"reason":"resolution must be 720p or 1080p"}}
```

With print snapshots on, the Printer photographs the printed parts during a print and sends the pictures to a vendor's cloud service.

```json
{"camera":{"command":"ipcam_cap_pic_set","sequence_id":"23004","control":"enable"}}
```

```json
{"camera":{"command":"ipcam_cap_pic_set","sequence_id":"23004","result":0,"control":"enable"}}
```

### Timelapse storage

The timelapse storage is where the Printer saves its timelapse videos, those that the `timelapse` root lists ([Timelapse](07-files-and-print-jobs.md#timelapse)). A Printer that reports `support_timelapse` `true` MUST answer both `camera.ipcam_get_media_info` and `camera.ipcam_delete_oldest_timelapse`, and reports the room of the storage in status:

| Field | Type | Required | Description |
|---|---|---|---|
| `device.cam.tl_free_kb` | integer | with `support_timelapse` `true` | Free room in the timelapse storage, KiB. |
| `device.cam.tl_total_kb` | integer | with `support_timelapse` `true` | The size of the timelapse storage, KiB. |
| `device.cam.has_timelapse_kit` | boolean | optional | The Printer has the timelapse hardware kit. |

A Printer that reports `support_timelapse` `true` MUST send `device.cam.tl_free_kb` and `device.cam.tl_total_kb` in every full snapshot and in a diff when either changes.

With the two commands a Client can make room for the video of a print that records a timelapse, by its job option or by the standing setting ([Job options](07-files-and-print-jobs.md#job-options)). Neither command is a condition of the print start: a Client MAY send the start whatever the answer, and without one.

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: camera.ipcam_get_media_info {sub_command, total_layer 250}
    Printer-->>Client: result 0, is_enough false, file_count 6
    Client->>Printer: camera.ipcam_delete_oldest_timelapse {total_layer 250}
    Note over Printer: deletes the oldest videos until the video fits
    Printer-->>Client: result 0
    Printer-->>Client: push_status device.cam.tl_free_kb and device.cam.tl_total_kb
    Client->>Printer: print.project_file
```

#### `camera.ipcam_get_media_info`

Asks whether the timelapse storage has room for a print's video.\
Client → Printer · Level 6, gated

| Field | Type | Required | Description |
|---|---|---|---|
| `sub_command` | string | Yes | `"is_timelapse_storage_enough"`, its only value. |
| `total_layer` | integer | Yes | The number of layers the plate's G-code prints, which the Printer reports as `total_layer_num` while it prints the plate; `0` when the Client does not know it, and the Printer then assumes a video of a length of its own choosing. |

| Reply field | Type | Required | Description |
|---|---|---|---|
| `is_enough` | boolean | On success | `true` when the free room holds a video of `total_layer` layers. |
| `file_count` | integer | On success | The timelapse videos stored. With `0`, deleting cannot make room. |

The size of a video of `total_layer` layers is the Printer's own estimate. The answer MUST describe the storage as it is at the request. **Errors:** `-19` for another `sub_command`; `-1` when the Printer cannot read its storage.

```json
{"camera":{"command":"ipcam_get_media_info","sequence_id":"23005","sub_command":"is_timelapse_storage_enough","total_layer":250}}
```

```json
{"camera":{"command":"ipcam_get_media_info","sequence_id":"23005","result":0,"is_enough":false,"file_count":6}}
```

#### `camera.ipcam_delete_oldest_timelapse`

Deletes the oldest timelapse videos until a print's video fits.\
Client → Printer · Level 6, gated

| Field | Type | Required | Description |
|---|---|---|---|
| `total_layer` | integer | Yes | As in `camera.ipcam_get_media_info`: the layer count of the plate to print, `0` when unknown. |

The Printer MUST delete its timelapse videos oldest first, each with its picture, and only until the free room holds a video of `total_layer` layers; it then replies with `result` `0`. When the room holds the video already, it MUST delete nothing, and replies with `result` `0`. When deleting every video would still leave too little room, it MUST delete nothing and answer `-19`.

When the deletions would outlast the reply time, the Printer MAY reply with `result` `0` before they end, and then finishes them before the next print records its timelapse ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). **Errors:** `-19` as above; `-1` when the Printer cannot read its storage; `-4` when a deletion fails before the reply.

```json
{"camera":{"command":"ipcam_delete_oldest_timelapse","sequence_id":"23006","total_layer":250}}
```

```json
{"camera":{"command":"ipcam_delete_oldest_timelapse","sequence_id":"23006","result":0}}
```

The report of the room after the deletions:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31010","device":{"cam":{"tl_free_kb":2097152,"tl_total_kb":7340032}}}}
```

### Camera AI modules (`xcam`)

Sets one AI detector with `xcam.xcam_control_set`.\
Client → Printer · Level 6, gated

A Printer MUST implement the command for each detector it has and MUST report that detector's state in `xcam` under its module name. The Gate column below lists the signals that offer the command.

| Field | Type | Required | Description |
|---|---|---|---|
| `module_name` | string | Yes | The detector, by its module name (table below) |
| `control` | boolean | Yes, unless `enable` is present | The state to set |
| `enable` | boolean | No | The same as `control`, which wins when both are present |
| `print_halt` | boolean | No | Carries no setting |
| `halt_print_sensitivity` | string | No | `low`, `medium` or `high`: the sensitivity of AI print monitoring. Left out, it stays as it is |

The command is gated per detector, by a capability flag ([Capability flags](04-status-reporting.md#capability-flags)) or a status field:

| Module name | Detector | Gate |
|---|---|---|
| `printing_monitor` | AI print monitoring | `support_ai_monitoring` `true` |
| `spaghetti_detector` | Spaghetti detection | No signal offers it |
| `first_layer_inspector` | First-layer inspection | `support_first_layer_inspect` `true` |
| `buildplate_marker_detector` | Build-plate marker detection | `support_build_plate_marker_detect` `true`, or status `xcam.buildplate_marker_detector` present |
| `pileup_detector` | Purge-chute pile-up detection | No command gate is defined |
| `clump_detector` | Nozzle-clumping detection | No command gate is defined |
| `airprint_detector` | Air-printing detection | No command gate is defined |
| `plate_offset_switch` | Plate-offset switch detection | No command gate is defined |
| `fod_check` | Foreign-object debris check | No command gate is defined |
| `model_movement_check` | Model-movement check | No command gate is defined |

On success the Printer replies with `result` `0` and reports the detector's new state in `xcam`. **Errors:** `-19` for a detector the Printer does not have, and for a request with neither `control` nor `enable`.

```json
{"xcam":{"command":"xcam_control_set","sequence_id":"23002","module_name":"printing_monitor","control":true,"enable":true,"print_halt":true,"halt_print_sensitivity":"medium"}}
```

The Printer reports the detector states in the `xcam` object of `print.push_status`:

| Field | Type | Required | Description |
|---|---|---|---|
| `printing_monitor` | boolean | With the detector | AI print monitoring on or off |
| `spaghetti_detector` | boolean | No | Stands for `printing_monitor` in an `xcam` without that field |
| `print_halt` | boolean | No | Where `spaghetti_detector` stands for `printing_monitor`, `true` means the sensitivity `medium` unless `halt_print_sensitivity` gives one |
| `halt_print_sensitivity` | string | No | `low`, `medium` or `high`: the sensitivity of AI print monitoring |
| `first_layer_inspector` | boolean | With the detector | First-layer inspection on or off |
| `buildplate_marker_detector` | boolean | With the detector | Build-plate marker detection on or off. Its presence is also the detector's gate, so a Printer that has the detector MUST send it in every `xcam` it sends |

A Printer MUST send each of these fields it reports with exactly the JSON type the table gives: a receiver need not read an `xcam` past a field of the wrong type.

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31008","xcam":{"printing_monitor":true,"halt_print_sensitivity":"medium","first_layer_inspector":false}}}
```

### Additional detector names and status field shapes

The manifest's `support_xcam_*` flags describe detector capabilities ([Capability flags](04-status-reporting.md#capability-flags)). Neither these flags nor the status fields below gate `xcam.xcam_control_set`. The state of each detector the Printer has is required; its sensitivity field is optional:

| Field | Type | Required | Description |
|---|---|---|---|
| `pileup_detector` | boolean | With the detector | Purge-chute pile-up detection on or off |
| `pileup_detector_sensitivity` | string or null | No | `low`, `medium` or `high`, or `null` |
| `clump_detector` | boolean | With the detector | Nozzle-clumping detection on or off |
| `clump_detector_sensitivity` | string or null | No | `low`, `medium` or `high`, or `null` |
| `airprint_detector` | boolean | With the detector | Air-printing detection on or off |
| `airprint_detector_sensitivity` | string or null | No | `low`, `medium` or `high`, or `null` |
| `plate_offset_switch` | boolean | With the detector | Plate-offset switch detection on or off |
| `fod_check` | boolean | With the detector | Foreign-object debris check on or off |
| `model_movement_check` | boolean | With the detector | Model-movement check on or off |

## Security considerations

Anything that can reach a `streams` URL can watch the camera: the stream endpoints ask for no credentials ([LAN playback](#lan-playback)), and their URLs carry none ([`streams` entries](#streams-entries)). This protocol defines no access control for them, and limiting who can reach them is left to the network.

Print snapshots send pictures of the print off the LAN ([Camera control commands](#camera-control-commands)).
