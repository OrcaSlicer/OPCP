# Files and print jobs

Part of the [Orca Printing Communication Protocol](README.md) specification.

This part of the protocol gets a sliced job onto the Printer and runs it: uploading G-code, starting a print, pausing, resuming and stopping it, browsing, downloading and managing the files already in the Printer's storage, and handling timelapse videos. An implementer needs it as soon as the Printer should accept work from the Slicer. Every file operation is an HTTP route of the file API, which a client reaches on the LAN at the Printer's session address and through the Cloud at the Cloud's ([One file API at two addresses](#one-file-api-at-two-addresses)). Every command travels over the MQTT session at `ws://<host>:8280/mqtt` ([Addressing](02-lan-connection.md#addressing)), with the topics of [Topics and QoS](02-lan-connection.md#topics-and-qos) and the envelope and reply fields of [Message envelope](03-message-envelope.md#reply-fields). File bytes never ride MQTT: to print through the Cloud, the Slicer uploads to the Cloud, and the Printer downloads from a signed URL that the Cloud hands it inside a command.

## What a Printer must do

1. MUST serve the file API on the LAN session's scheme, host and port, and require the access code on every route ([One file API at two addresses](#one-file-api-at-two-addresses)).
2. MUST report `sdcard` in every full snapshot, without which the Slicer refuses to print or send, and `support_send_to_sd: true` ([Storage state](#storage-state-in-printpush_status)).
3. MUST confine every client path to its root, write only in the `gcodes` root, and refuse names the firmware cannot quote safely ([The `gcodes` root](#the-gcodes-root)).
4. MUST answer the free-space route with available bytes in `free_bytes` ([Free space](#free-space)).
5. MUST store each upload atomically at its commit under the path it names, replacing an existing file, and answer `201` only once the file is in place, `verify_job.gcode` included ([Uploading a file](#uploading-a-file), [Connectivity check upload](#connectivity-check-upload)).
6. MUST, on `print.gcode_file`, start the named stored file (plate 1 of a `.gcode.3mf`, with any `filament_mapping` applied), then reply ([Starting a print](#starting-a-print-printgcode_file)).
7. MUST reflect the started job in `print.push_status` promptly, through to `FINISH` or `FAILED`, and SHOULD give in `gcode_file` the path of the file the job started from ([Job status](#job-status-in-printpush_status)).
8. MUST pause, resume and stop the job, and MUST change nothing when a command has nothing to act on ([Job control](#job-control-pause-resume-stop)).
9. MUST answer the list, metadata, download and delete routes, the download with ranges and with `part=thumbnail` ([Listing a directory](#listing-a-directory), [File metadata](#file-metadata), [Downloading a file](#downloading-a-file), [Deleting and moving files](#deleting-and-moving-files)).
10. MAY implement the move, mkdir and rmdir routes, and MUST answer one it does not implement `501` ([Deleting and moving files](#deleting-and-moving-files)).
11. MUST, for Cloud printing, download, store and start the file of a `print.project_file` and reply once ([`print.project_file`](#printproject_file-cloud--printer)).
12. MAY carry the file API through the Cloud and on WebRTC `files` channels, and MAY record timelapse videos into the `timelapse` root ([Through the Cloud](#through-the-cloud), [Timelapse](#timelapse)).

## Endpoints and ports

Every file route uses the same host, port and transport security as the LAN session, normally port 8280.

| Endpoint | Port | Used for | Required |
|---|---|---|---|
| `GET /files/space` | LAN session port | Free-space check | MUST |
| `GET /files/list`, `GET /files/metadata` | LAN session port | File browser | MUST |
| `GET /files/download` | LAN session port | A file's bytes, or its picture with `part=thumbnail` | MUST |
| `POST /files/uploads`, `PUT /files/uploads/{upload_id}`, `POST /files/uploads/{upload_id}/commit` | LAN session port | Upload | MUST |
| `POST /files/delete` | LAN session port | Delete a file | MUST |
| `POST /files/move`, `POST /files/mkdir`, `POST /files/rmdir` | LAN session port | Rename, move, directories | MAY |
| MQTT `print.*` | 8280 (the MQTT session) | Print start, job control | MUST |

## A LAN print job

The Slicer prints or sends over the LAN only while the Printer reports usable storage ([Storage state](#storage-state-in-printpush_status)). A LAN print then runs:

1. **Connectivity check.** An upload of `verify_job.gcode`: the same HTTP requests as steps 2 and 3 ([Connectivity check upload](#connectivity-check-upload)).
2. **Free-space check.** `GET /files/space` on the LAN session port ([Free space](#free-space)).
3. **Upload.** `POST /files/uploads`, a `PUT` of the bytes to its `upload_url`, and the commit, on the same port ([Uploading a file](#uploading-a-file)).
4. **Start.** MQTT `print.gcode_file` naming the uploaded file ([Starting a print](#starting-a-print-printgcode_file)).
5. **Report.** `print.push_status` shows the job until it ends ([Job status](#job-status-in-printpush_status)).

Sending a job to storage without printing it is the same sequence without `print.gcode_file`: the connectivity check, the free-space check and the upload. Printing a stored file is the `print.gcode_file` half alone, with `param` set to the path from the file list.

### LAN print sequence

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    participant Firmware
    Note over Slicer,Printer: Connectivity check
    Slicer->>Printer: GET /files/space (session port, access code)
    Printer-->>Slicer: 200 {"free_bytes":…}
    Slicer->>Printer: POST /files/uploads {root, path: verify_job.gcode, size: 16}
    Printer-->>Slicer: 200 {upload_id, upload_url, expires_at}
    Slicer->>Printer: PUT upload_url (16 bytes), then POST …/commit
    Printer-->>Slicer: 201 {path, size}
    Note over Slicer,Printer: Job upload
    Slicer->>Printer: GET /files/space (access code)
    Printer-->>Slicer: 200 free_bytes ≥ file size
    Slicer->>Printer: POST /files/uploads {root, path: Cube.gcode, size}
    Printer-->>Slicer: 200 {upload_id, upload_url, expires_at}
    Slicer->>Printer: PUT upload_url (the G-code), then POST …/commit
    Printer-->>Slicer: 201 {path, size}
    Slicer->>Printer: MQTT device/{device_id}/request print.gcode_file param=Cube.gcode
    Printer->>Printer: resolve, refuse if busy, extract .gcode.3mf, apply mapping
    Printer->>Firmware: start file
    Firmware-->>Printer: accepted
    Printer-->>Slicer: MQTT report {"print":{"command":"gcode_file","result":"success"}}
    Printer-->>Slicer: print.push_status gcode_state=RUNNING, subtask_name, mc_percent…
    Printer-->>Slicer: print.push_status gcode_state=FINISH
```

### Upload name

A Printer stores whatever path an upload names. The Slicer's upload paths are bare names ending in `.gcode`, with no whitespace, `;`, `#`, `*`, `/` or `\`, and `print.gcode_file` then names exactly that file.

### Connectivity check upload

Before a LAN print or store-only send, and when a Printer is added by address, the Slicer verifies the LAN path by uploading a 16-byte text file named `verify_job.gcode`, with the same requests and headers as a real upload. A Printer MUST accept the upload, and MAY hide or remove `verify_job.gcode`; the Slicer leaves it in storage.

## Printer storage

### The `gcodes` root

The Printer exposes one print storage area, the `gcodes` root. Every path in this chapter is relative to it: the `param` of `print.gcode_file`, and the `path` of every file route whose `root` is `gcodes`, the default. A Printer that records timelapse videos also exposes a `timelapse` root, which clients read with the same routes and never write ([Timelapse](#timelapse)). A leading `/` is ignored.

A Printer MUST confine every client path to its root:

- never resolve a path outside the root: a path whose `..` segments would leave the root, or that is still absolute after the leading `/` is removed, is rejected or clamped inside the root, and symbolic links that point outside the root are not followed;
- reject `.` and a path that contains NUL, CR or LF, and reject an empty path on every route but the list, where an omitted or empty `path` names the root ([Listing a directory](#listing-a-directory));
- reject a file whose base name starts with `.` when starting a print (dotfiles are the Printer's own temporary and staging files);
- keep in-flight upload temporaries out of listings.

Names reach the firmware's start command, so the Printer MUST also refuse names that its G-code parser cannot quote safely.

### File types

| Type | Stored | Printable from the Slicer |
|---|---|---|
| `.gcode` | yes | yes |
| `.gcode.3mf` (sliced project) | yes | yes |
| `.3mf` (unsliced project) | yes | no |
| anything else | yes (the upload API stores what it is given) | no |

When asked to print a `.gcode.3mf`, the Printer MUST open the archive and print the sliced G-code inside it, `Metadata/plate_<N>.gcode`. `print.gcode_file` carries no plate number, so the Printer MUST print `Metadata/plate_1.gcode`. What it does when that entry is missing (refuse with `errno -19`, or fall back to another plate) is its own choice.

The Slicer uploads plain G-code under a `.gcode` name. A `.gcode.3mf` reaches the Printer only from other tools, but a Slicer can start one that is stored.

### Storage state in `print.push_status`

The Slicer refuses to print or send over the LAN unless the Printer reports usable storage. Two `push_status` fields gate it. **Required** uses the values of the [field registry](04-status-reporting.md#field-registry): *print* means the Slicer needs the field before it lets the user print or send.

| Field | Type | Required | Description |
|---|---|---|---|
| `sdcard` | boolean | print | `true` when the `gcodes` root can accept a job. A Slicer reads a full snapshot (`msg: 0`, or no `msg`) **without** this field as "no storage", so it MUST be present in every full snapshot. A diff carries it when it changes. |
| `support_send_to_sd` | boolean | print | `true` when the Printer accepts files sent to its storage. It is also read from the `flags` of the `info.get_capabilities` reply; the last value seen wins. |

There is no MQTT command for disk usage. Free space is read with the file API, as part of the upload ([Free space](#free-space)).

## The file API

### One file API at two addresses

Every file operation is a route with the same path, parameters and answers at two addresses. The Cloud adds a few answers of its own, such as `202` on a commit while the Printer fetches the file ([Through the Cloud](#through-the-cloud)). A client changes only the base URL and the credential.

| Address | Base URL | Credential |
|---|---|---|
| LAN | The LAN session's scheme, host and port: `http://<printer>:8280`, or `https` when the session uses TLS | The Printer's access code as `X-Api-Key` |
| Cloud | `https://<cloud-api>/api/v1/printers/{printer_id}` | `Authorization: Bearer <access-token>`, with the role each route needs ([File routes](10-cloud-client.md#file-routes)) |

| Route | Answer | Level 4 |
|---|---|---|
| `GET /files/space` | `{"free_bytes"}` ([Free space](#free-space)) | MUST |
| `GET /files/list?root&path` | `{root, path, entries[], truncated}` ([Listing a directory](#listing-a-directory)) | MUST |
| `GET /files/metadata?root&path` | `{path, size, modified, estimated_time, filament_total, filament_weight_total, bed_temp, nozzle_temp}` ([File metadata](#file-metadata)) | MUST |
| `GET /files/download?root&path`, optionally `&part=thumbnail` | The file's bytes, or its picture ([Downloading a file](#downloading-a-file)) | MUST |
| `POST /files/uploads`, then a `PUT` to its `upload_url` and `POST /files/uploads/{upload_id}/commit` | `{upload_id, upload_url, expires_at}`, then `201 {path, size}` at the commit ([Uploading a file](#uploading-a-file)) | MUST |
| `POST /files/delete` | `204` ([Deleting and moving files](#deleting-and-moving-files)) | MUST |
| `POST /files/move`, `POST /files/mkdir`, `POST /files/rmdir` | `204` | MAY; a Printer without one answers `501` |

A client with a direct WebRTC connection to the Printer may also send a route on a `files` channel of that connection: the reads, which are free space, list, metadata, download and picture, and the delete, move, mkdir and rmdir writes. An upload always goes through the routes, at the LAN address or the Cloud's ([Through the Cloud](#through-the-cloud), [File channels](08-camera.md#file-channels)).

MQTT carries no file operation. The session's only file commands start a print: `print.gcode_file` for a stored file, and `print.project_file` for a file the Printer downloads from the Cloud ([Cloud print jobs](#cloud-print-jobs)).

On the LAN, the routes use the same host and port as the intended Printer's LAN session: `http` for `ws`, `https` for `wss`. Before a session exists, the Slicer uses the address being verified, not another Printer's active connection.

Every request on the LAN MUST carry `X-Api-Key` containing the Printer's nonempty LAN access code, for a whole file and a picture alike. The Printer MUST reject a missing, empty or incorrect code, including from trusted networks. The Printer MUST NOT redirect a request; the client MUST NOT follow redirects with the credential. HTTP without TLS exposes the access code and the files to the network; use TLS or a trusted network.

Errors are an HTTP status with the envelope of [Errors](10-cloud-client.md#errors), `{"error":{"code","message"}}`. Like every `reason` of a command reply, a `message` MUST NOT contain absolute host paths ([Reply fields](03-message-envelope.md#reply-fields)).

| Status | Meaning |
|---|---|
| `400` | A bad root or path, a malformed body, or a write outside the `gcodes` root |
| `401` | The credential is missing or wrong |
| `403` | The caller's role does not allow the route; on the LAN, a disallowed host or origin |
| `404` | No such file |
| `409` | A write the Printer refuses while a job is loaded |
| `410` | At a commit: the upload failed or expired |
| `413` | A file larger than the Printer accepts |
| `416` | A range outside the file |
| `429` | On the LAN, too many failed authentication attempts; a Printer MAY limit them |
| `501` | An optional route the Printer does not implement |
| `503` | The Printer is busy with another transfer; `Retry-After` says when to try again |
| `507` | Storage full |

### Free space

`GET /files/space` returns `200` and JSON `{"free_bytes": <integer>}` with the nonnegative number of bytes available to the service in the `gcodes` root, representable as an unsigned 64-bit integer. The value is advisory and MUST NOT be truncated to 32 bits. The Printer MUST fail the request if it cannot determine available space. The Slicer MUST fail closed if the request fails, the response is malformed, or the available space is smaller than the file.

### Listing a directory

```http
GET /files/list?root=gcodes&path= HTTP/1.1
Host: 192.0.2.10:8280
X-Api-Key: <access-code>
```

| Parameter | Required | Description |
|---|---|---|
| `root` | no | `gcodes` (default) or `timelapse` |
| `path` | no | Directory relative to the root. Omitted or empty: the root itself. |

```json
{
  "root": "gcodes",
  "path": "",
  "entries": [
    { "name": "archive", "path": "archive", "is_dir": true, "size": 4096, "modified": 1762900000 },
    { "name": "Cube.gcode", "path": "Cube.gcode", "is_dir": false, "size": 1834512, "modified": 1763012345 },
    { "name": "Vase.gcode.3mf", "path": "Vase.gcode.3mf", "is_dir": false, "size": 2241907, "modified": 1762998000 }
  ],
  "truncated": false
}
```

| Answer field | Type | Required | Description |
|---|---|---|---|
| `root`, `path` | string | yes | Echo of the listed directory |
| `entries` | array | yes | One directory level, never recursive. Directories first, then files, each sorted by name. |
| `entries[].name` | string | yes | Base name |
| `entries[].path` | string | yes | Path relative to the root, used in later requests |
| `entries[].is_dir` | boolean | yes | `true` for a directory |
| `entries[].size` | integer | yes | Bytes |
| `entries[].modified` | number | yes | Unix seconds; a fraction is allowed |
| `truncated` | boolean | yes | `true` when entries were left out to fit the answer. |

The whole serialized answer MUST stay within 56 KiB, so that it also fits the Cloud's 64 KiB frame ([File API frames](09-cloud-printer.md#file-api-frames)). A Printer drops entries from the end of `entries`, and sets `truncated: true`, until the whole answer fits. Version 1.1 defines no paging.

### File metadata

```http
GET /files/metadata?root=gcodes&path=Cube.gcode HTTP/1.1
Host: 192.0.2.10:8280
X-Api-Key: <access-code>
```

`path` is required; `root` defaults to `gcodes`.

```json
{"path":"Cube.gcode","size":1834512,"modified":1763012345,"estimated_time":3725,"filament_total":10500.5,"filament_weight_total":31.6,"bed_temp":60,"nozzle_temp":220}
```

| Answer field | Type | Required | Description |
|---|---|---|---|
| `path`, `size`, `modified` | string, integer, number | yes | As in the list |
| `estimated_time` | integer | no | Seconds |
| `filament_total` | number | no | Millimetres of filament |
| `filament_weight_total` | number | no | Grams |
| `bed_temp`, `nozzle_temp` | integer | no | First-layer temperatures, °C |

The Printer derives these values from the file. Missing or non-numeric values count as 0. The Slicer writes them into the G-code as comments: the estimated printing time, `filament used [mm]`, `filament used [g]` and the first-layer temperatures.

### Downloading a file

`GET /files/download` returns a file's bytes, from the `gcodes` or the `timelapse` root, on the session's scheme, host and port beside `/files/space`:

```http
GET /files/download?root=timelapse&path=2026-12-10_cube.mp4 HTTP/1.1
Host: 192.0.2.10:8280
X-Api-Key: <access-code>
Range: bytes=0-
```

```http
HTTP/1.1 206 Partial Content
Content-Type: video/mp4
Content-Length: 48211337
Content-Range: bytes 0-48211336/48211337
Content-Disposition: attachment; filename="2026-12-10_cube.mp4"
X-Content-Type-Options: nosniff
ETag: "<etag>"

<MP4 bytes>
```

| Parameter | Required | Description |
|---|---|---|
| `root` | no | `gcodes` (default) or `timelapse` |
| `path` | yes | A file's path, as the list gives it: relative to the root and never outside it |
| `part` | no | `thumbnail` returns the file's picture instead of the file (below) |

| Response | Meaning |
|---|---|
| `200`, or `206` for a range | The bytes, with `Content-Length`; `Content-Type` by extension (`video/mp4` for a timelapse, `application/octet-stream` when unknown); `Content-Disposition: attachment` with the file's name; `X-Content-Type-Options: nosniff`; an `ETag` that changes whenever the file does. A `206` carries `Content-Range`. |
| `204` | With `part=thumbnail`: the file has no picture |
| `400` | A malformed path, or a root other than `gcodes` or `timelapse` |
| `401` | The access code is missing or wrong |
| `404` | No such file |
| `416` | A range outside the file |

A Printer honours `Range` and `If-Range`: a player seeks and a client resumes an interrupted download with a range, and a range whose `If-Range` no longer matches the file's `ETag` gets the whole file with `200`.

With `part=thumbnail` the answer is the file's picture, `image/png` or `image/jpeg`:

- a `.3mf`'s image of plate 1, the plate `print.gcode_file` prints ([File types](#file-types));
- a G-code file's largest embedded image: the comment blocks that open with `; thumbnail begin WxH len` (PNG), `; thumbnail_JPG begin WxH len` (JPEG) or `; thumbnail_QOI begin WxH len` (QOI) and close with the matching `; thumbnail end`, `; thumbnail_JPG end` or `; thumbnail_QOI end`, with the base64 image on the comment lines between. PNG and JPEG are served as they are. The Slicer cannot decode QOI, so a QOI image MUST be converted to PNG;
- a video's picture, stored beside it: `<name>.jpg` beside `<name>.mp4`.

A Printer answers `204` when the file has none. A client fetches pictures for the tiles on screen and caches them by printer, root, path and `ETag`.

### Uploading a file

An upload takes three requests: the client creates it, `PUT`s the bytes to the `upload_url` it is given, and commits it.

```http
POST /files/uploads HTTP/1.1
Host: 192.0.2.10:8280
X-Api-Key: <access-code>
Content-Type: application/json

{"root":"gcodes","path":"Cube.gcode","size":1834512}
```

```json
{"upload_id":"7f3a9c21","upload_url":"http://192.0.2.10:8280/files/uploads/7f3a9c21","expires_at":1763013245}
```

```http
PUT /files/uploads/7f3a9c21 HTTP/1.1
Host: 192.0.2.10:8280
X-Api-Key: <access-code>
Content-Length: 1834512

<G-code bytes>
```

```http
POST /files/uploads/7f3a9c21/commit HTTP/1.1
Host: 192.0.2.10:8280
X-Api-Key: <access-code>
```

```http
HTTP/1.1 201 Created
Content-Type: application/json

{"path":"Cube.gcode","size":1834512}
```

| Create field | Type | Required | Description |
|---|---|---|---|
| `root` | string | yes | `gcodes`, the only root a client writes |
| `path` | string | yes | The destination, relative to the root ([The `gcodes` root](#the-gcodes-root)) |
| `size` | integer | yes | The number of bytes the client will send |

| Answer field | Type | Description |
|---|---|---|
| `upload_id` | string | Names the upload in its commit |
| `upload_url` | string | Where the client `PUT`s the bytes. A Printer's is its own `/files/uploads/{upload_id}`, with the same credential as every route; a Cloud's names its storage ([Through the Cloud](#through-the-cloud)) |
| `expires_at` | integer | Unix seconds after which an upload not committed expires |

- The Printer MUST accept files up to and including 1 GiB, and answers `413` to a `size` larger than it accepts.
- The `PUT` carries exactly `size` bytes. The Printer answers it with a `2xx` once it holds them all, and `400` to another length. It keeps the bytes in a temporary file, out of listings, until the commit.
- At the commit the Printer atomically replaces the destination, then answers `201 {path, size}`. It MUST NOT answer `201` before the file is in place. An upload that fails before its commit MUST leave any existing destination intact.
- The commit is idempotent. Repeated after a lost answer, or after a `202` at the Cloud, it returns the upload's outcome: `201` once the file is in place, `202` while the Cloud still delivers it, `410` when it failed or expired. A client that loses the answer repeats the commit to learn the outcome, and never resends the bytes for it.
- At the Printer the commit is idempotent by upload id. A `503` or `504` for the Cloud's delivery request leaves the outcome unknown: the Printer may have stored the file. When the client repeats the commit and the Printer is reachable, the Cloud MUST send the delivery request again with the same upload id, and a Printer that already stored the file for that upload id answers `201` again for the same file without storing it twice ([File API frames](09-cloud-printer.md#file-api-frames)). A repeated commit at the Cloud therefore reports the real outcome.
- An upload does not start a print. The Slicer starts it separately with `print.gcode_file`, and only after a `201`.

### Deleting and moving files

```http
POST /files/delete HTTP/1.1
Host: 192.0.2.10:8280
X-Api-Key: <access-code>
Content-Type: application/json

{"root":"gcodes","path":"Cube.gcode"}
```

```http
HTTP/1.1 204 No Content
```

| Route | Body | Required | Description |
|---|---|---|---|
| `POST /files/delete` | `root`, `path` | MUST | Delete one regular file. A directory fails. |
| `POST /files/move` | `root`, `path`, `to` | MAY | Rename or move inside the root. The destination MUST NOT already exist, and its parent directory must. |
| `POST /files/mkdir` | `root`, `path` | MAY | Create a directory, with any missing parents. An existing directory is a success. |
| `POST /files/rmdir` | `root`, `path` | MAY | Remove one empty directory. A regular file, a directory that is not empty, and the root itself fail. |

Writes are allowed in `gcodes` only: any other `root` answers `400`, as does a request that breaks a rule of the table. A Printer that does not implement `move`, `mkdir` or `rmdir` answers it `501`.

### Through the Cloud

Through the Cloud, a client calls the same routes at the Cloud's address, and the Cloud carries each one to the Printer. [File routes](10-cloud-client.md#file-routes) gives the client's side: the roles, and the answers that come from the Cloud itself. Both roots, `gcodes` and `timelapse`, go through the Cloud alike.

- **What the Cloud keeps.** A download answers as at the Printer: the bytes stream from the Printer into the response as they arrive, `Range` honoured, and the Cloud stores nothing. An upload goes by URL: the Cloud's `upload_url` names its own storage, with its own authorization, and the Printer fetches the bytes from it at the commit. The Cloud answers the commit `201` once the Printer has stored the file, or `202 {"state":"delivering","progress":0.4}` with `Retry-After` meanwhile, and keeps delivering when the client leaves.
- **How the Cloud reaches the Printer.** The Printer's Cloud socket carries each route as a pair of text frames beside MQTT, `api.request` and `api.response`, and the bytes of a download or an upload go over HTTPS to a `body_url` the Cloud names. A Printer offers this with the connector capability `file_api` ([File API frames](09-cloud-printer.md#file-api-frames)).
- **Over WebRTC.** A client whose WebRTC connection to the Printer is direct may send any route but an upload on a `files` data channel of that connection instead, so the bytes skip the Cloud ([File channels](08-camera.md#file-channels)).
- **One handler.** An `api.request` frame and a channel's first message carry the route's own method, path, query, headers and body, so a Printer answers the LAN, the Cloud and a channel with one handler.

Printing through the Cloud keeps its own routes and `print.project_file` ([Cloud print jobs](#cloud-print-jobs)).

### File API sequence

```mermaid
sequenceDiagram
    participant Client
    participant Cloud
    participant Printer
    alt LAN
        Client->>Printer: GET /files/list?root=gcodes&path= (X-Api-Key)
        Printer-->>Client: 200 {root, path, entries, truncated}
        Client->>Printer: GET /files/download?root=gcodes&path=Cube.gcode&part=thumbnail
        Printer-->>Client: 200 image/png | 204
        Client->>Printer: POST /files/delete {root, path}
        Printer-->>Client: 204
    else Cloud
        Client->>Cloud: GET /api/v1/printers/{printer_id}/files/list?root=gcodes&path= (Bearer)
        Cloud->>Printer: text api.request {id, method: GET, path: /files/list, query}
        Printer-->>Cloud: text api.response {id, status: 200, body}
        Cloud-->>Client: 200 {root, path, entries, truncated}
        Client->>Cloud: GET …/files/download?root=gcodes&path=Cube.gcode&part=thumbnail
        Cloud->>Printer: text api.request {id, path: /files/download, query, body_url, max_part_bytes}
        Printer-->>Cloud: text api.response {id, status: 200, headers}
        Printer->>Cloud: PUT body_url (the image, with Content-Range)
        Cloud-->>Client: 200 image/png, streamed as it arrives
    end
```

## Starting a print: `print.gcode_file`

`print.gcode_file` starts a file that is already in the `gcodes` root. The Slicer sends it after a LAN upload, and to start a file already stored.

### What the Printer does

1. Resolve `param` inside `gcodes` under the [confinement rules](#the-gcodes-root). If the file does not exist, answer an error. The Printer MUST NOT fall back to whatever file the firmware might find under that name.
2. Refuse the start while a job is loaded: `gcode_state` `PREPARE`, `RUNNING`, `PAUSE` or `SLICING`. The Slicer itself counts these states as printing and sends no print in them, but other clients may.
3. If the file is a `.gcode.3mf`, extract plate 1's G-code ([File types](#file-types)).
4. Apply `filament_mapping`, if present, before the start ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)).
5. Start the print, then answer.

### Request

```json
{
  "print": {
    "command": "gcode_file",
    "sequence_id": "1763012345678901234",
    "param": "Cube.gcode",
    "filament_mapping": [
      { "filament_index": 0, "ams_id": 0, "slot_id": 2, "extruder_id": 0 },
      { "filament_index": 2, "ams_id": 255, "slot_id": 0, "extruder_id": 0 }
    ]
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"gcode_file"` |
| `sequence_id` | string | yes | Decimal digits. |
| `param` | string | yes | Path of the file relative to `gcodes`; subdirectories are allowed. The Slicer strips a leading `/`. |
| `filament_mapping` | array of objects | no | Per-print filament-to-slot assignment ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)). Omitted when nothing is mapped. |
| `filament_mapping[].filament_index` | integer | yes | Position of the filament in the job's filament list (the `T<n>` number). Unused filaments are left out, never re-numbered. |
| `filament_mapping[].ams_id` | integer | yes | A unit id, 0–239, or tool n's spool holder, `255` − n, with `slot_id` `0` ([Slot identity](06-filament.md#slot-identity)). |
| `filament_mapping[].slot_id` | integer | yes | 0–63 |
| `filament_mapping[].extruder_id` | integer | when the slot reaches more than one tool | The tool that prints this filament, 0 to n − 1. Optional for a slot that reaches one tool, which then decides. Whenever it is present, the Printer refuses the start with `-19` if the slot cannot reach that tool. |

`print.gcode_file` carries only these fields: version 1.1 defines no job options (bed levelling, flow calibration, timelapse recording, plate choice). A Printer that needs such behaviour takes it from the G-code.

### Reply

The success reply means the firmware accepted the start:

```json
{"print":{"command":"gcode_file","sequence_id":"1763012345678901234","result":"success","errno":0}}
```

```json
{"print":{"command":"gcode_file","sequence_id":"1763012345678901234","result":"fail","errno":-19,"reason":"cannot start a print while the printer is printing"}}
```

| Condition | `errno` | Retry |
|---|---|---|
| `param` missing or empty | -19 | no |
| Name escapes the root, is a dotfile, or contains control or reserved characters | -19 | no |
| File not in the `gcodes` root, or staging/extraction failed | -19 | no |
| A job is preparing, running or paused | -19 | no |
| Mapping invalid, or not supported by the Printer | -19 | no |
| Print state unknown, firmware refusal or error, or start outcome ambiguous | -4 | yes |
| Command not supported | -19 (`reason: "unsupported command"`) | no |

The Slicer does not wait for this reply. Progress after the start is visible only through `print.push_status` ([Job status](#job-status-in-printpush_status)), so a Printer MUST reflect a started print in its status promptly.

## Job status in `print.push_status`

The status chapter owns the full [field registry](04-status-reporting.md#field-registry). These fields are the ones that show a job's life:

| Field | Type | Description |
|---|---|---|
| `gcode_state` | string | `IDLE`, `PREPARE`, `RUNNING`, `PAUSE`, `FINISH`, `FAILED` |
| `mc_percent` | integer | 0–100 |
| `mc_remaining_time` | integer | Minutes |
| `subtask_name` | string | Name of the printing file, shown verbatim as the task name |
| `gcode_file` | string | Path of the printing file |
| `layer_num`, `total_layer_num` | integer | Current and total layer |
| `print_error` | integer | The fault's positive code on a print fault, and the cancel code `0x0300400C` after a cancel ([Print state machine](04-status-reporting.md#print-state-machine)) |
| `gcode_file_prepare_percent` | string | Optional download/prepare progress. The Slicer reads it only as a string (`"42"`); a JSON number makes it throw while parsing the report, so it MUST NOT be sent as a number. Read while `gcode_state` is `PREPARE`. |

`gcode_file` SHOULD be the path, relative to the `gcodes` root, of the file the job was started from, not a private staging copy, and MUST resolve in the [download](#downloading-a-file) and [metadata](#file-metadata) routes while the job is loaded: a client fetches the job's picture by it. `subtask_name` SHOULD be that file's name.

| Event | `gcode_state` sequence |
|---|---|
| Print accepted | `IDLE`, `FINISH` or `FAILED` → (`PREPARE`) → `RUNNING` |
| Completed | `RUNNING` → `FINISH` |
| Paused / resumed | `RUNNING` → `PAUSE` → `RUNNING` |
| Stopped or failed | `RUNNING`/`PAUSE` → `FAILED` |

## Job control: pause, resume, stop

`print.pause`, `print.resume` and `print.stop` act on the current job:

| Command | Printer action | Reply | Status effect |
|---|---|---|---|
| `pause` | Pause the running job | `success` once the firmware paused | `gcode_state` → `PAUSE` |
| `resume` | Resume a paused job | `success` once resumed | `gcode_state` → `RUNNING` |
| `stop` | Cancel the running or paused job | `success` once cancelled | `gcode_state` → `FAILED` |

Which command acts in which `gcode_state`, and what the Printer replies:

| `gcode_state` | `pause` | `resume` | `stop` |
|---|---|---|---|
| `RUNNING` | Pauses: `success`, then `PAUSE` | Nothing to act on | Cancels: `success`, then `FAILED` |
| `PAUSE` | Nothing to act on | Resumes: `success`, then `RUNNING` | Cancels: `success`, then `FAILED` |
| `IDLE`, `FINISH`, `FAILED` | Nothing to act on | Nothing to act on | Nothing to act on |

The reply comes before the status change: send the reply, then the status report with the new `gcode_state`. When the firmware has not finished the action within the reply time, the reply is an ack with `"running": true`, and the status change follows when the firmware finishes ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). Where the command acts and the firmware refuses it, the reply is `result: "fail"`, `errno: -4` and the firmware's reason. These are action commands: the Printer MUST NOT repeat them on its own, and the Slicer does not retry them. The rule for repeated requests is in [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency).

*Nothing to act on* (pause outside `RUNNING`, resume outside `PAUSE`, stop with no job running or paused): the command MUST leave the job and the state unchanged, and MUST NOT change what a later command does. It SHOULD be answered `fail` with `errno -19` and a `reason`, since nothing ran ([Input validation](11-security.md#input-validation-and-path-confinement)). The Slicer never reads the reply, so a Printer that answers `success` still interoperates.

```json
{"print":{"command":"pause","param":"","sequence_id":"20017"}}
```

```json
{"print":{"command":"resume","param":"","sequence_id":"20018"}}
```

```json
{"print":{"command":"stop","param":"","sequence_id":"20019"}}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `pause`, `resume` or `stop` |
| `param` | string | no | Always `""`; ignore it. |
| `sequence_id` | string | yes | Decimal digits |
| `job_id` | string | no | Sent with `resume` and `stop` after a device error, as status `job_id` or `""` ([Error dialog](05-commands.md#error-dialog)); ignore it. |

```json
{"print":{"command":"pause","sequence_id":"20017","result":"success","errno":0}}
```

Clients send these commands on the LAN session and through the Cloud alike, and can send them in any state.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    participant Firmware
    Slicer->>Printer: print.pause {param:"", sequence_id:"20017"}
    Printer->>Firmware: pause
    Printer-->>Slicer: pause success
    Printer-->>Slicer: push_status gcode_state=PAUSE
    Slicer->>Printer: print.resume {sequence_id:"20018"}
    Printer->>Firmware: resume
    Printer-->>Slicer: resume success
    Printer-->>Slicer: push_status gcode_state=RUNNING
    Slicer->>Printer: print.stop {sequence_id:"20019"}
    Printer->>Firmware: cancel
    Printer-->>Slicer: stop success
    Printer-->>Slicer: push_status gcode_state=FAILED
```

## Cloud print jobs

Through the Cloud, a client uploads the G-code to the Cloud over HTTPS, and the Cloud tells the Printer where to download it with `print.project_file`. The Printer needs nothing but its Cloud MQTT session and outbound HTTPS. The client's side, three REST calls (get an upload URL, upload, start) or one single-request upload, is specified in [Printing through the Cloud](10-cloud-client.md#printing-through-the-cloud).

### `print.project_file` (Cloud → Printer)

The Printer downloads the file from the URL in the command, stores it in `gcodes`, starts it unless `start` is `false`, and replies once.

```json
{
  "print": {
    "command": "project_file",
    "sequence_id": "2004211337",
    "param": "Cube.gcode",
    "subtask_name": "Cube",
    "url": "https://api.example.com/api/v1/printers/11111111-1111-4111-8111-111111111111/print-jobs/5d0c7e2a-0000-4000-8000-000000000001/download?token=<download-token>",
    "size": 1834512,
    "start": true,
    "expires_at": 1763013245,
    "filament_mapping": [{ "filament_index": 0, "ams_id": 0, "slot_id": 2 }]
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `sequence_id` | string | yes | Minted by the Cloud. |
| `param` | string | yes | On-printer file name, already sanitized and ending in `.gcode`. The Printer uses only the base name and MUST refuse an empty name, `.`, `..` or a dotfile. |
| `subtask_name` | string | yes | `param` without its extension: the display name. |
| `url` | string | yes | HTTPS download URL: `{cloud}/api/v1/printers/{printer_id}/print-jobs/{job_id}/download?token=<download-token>`. |
| `size` | integer | yes | Byte size of the stored G-code. Used to recognize a file that is already downloaded. |
| `start` | boolean | no | Default `true`. `false` means download and store only. |
| `expires_at` | integer | yes | Unix seconds when the download token expires. |
| `filament_mapping` | array | no | As in `print.gcode_file`. On a command with `start: false` the map has no effect: it belongs to the start. A Printer that honours it here advertises `project_file_mapping`, and a mapping MUST NOT be sent to one that does not ([Capability advertisement](06-filament.md#capability-advertisement)). |
| `additional_param` | object | no | Opaque per-print data from the Cloud API caller. |
| `report_progress` | boolean | no | `true` asks for progress frames before the reply (below). |

On-printer names come from the `filename` of the client's [`/start`](10-cloud-client.md#starting-the-job) call: strip a trailing `.gcode`, `.gco` or `.g`, replace each run of characters outside `A–Z a–z 0–9 . _ -` with `_`, trim leading and trailing `.`, `_` and `-`, cut to 80 characters, then append `.gcode`. An empty result becomes `orca-cloud-<first 8 characters of job_id>.gcode`.

The Printer handles the command in the background, because a download can take minutes. It MUST keep its MQTT session serviced meanwhile:

1. **Download.** Strip `token` from the URL and send it as a bearer header:

   ```http
   GET /api/v1/printers/11111111-1111-4111-8111-111111111111/print-jobs/5d0c7e2a-0000-4000-8000-000000000001/download HTTP/1.1
   Host: api.example.com
   Authorization: Bearer <download-token>
   ```

   ```http
   HTTP/1.1 200 OK
   Content-Type: text/x.gcode
   Content-Length: 1834512
   Cache-Control: no-store
   ```

   The Cloud also accepts the token as the `?token=` query parameter. A Printer MAY retry once with the URL exactly as received, but only when the header attempt answers `401` with a body containing `missing print job token`. Any other `401` (`{"error":{"code":"UNAUTHORIZED","message":"Invalid or expired print job token."}}`) or a `404` (`NOT_FOUND`, `Print job not found.`) is final. Anything but `200` fails the job.
2. **Store** the body under `param`'s base name in `gcodes`, atomically, replacing a file of the same name. The Printer MUST refuse an empty body and SHOULD cap the size; 512 MiB (above the Cloud's 200 MiB job limit) and a 10-minute download timeout are suitable.
3. **Start** it when `start` is true, exactly as `print.gcode_file` would.
4. **Reply once**, after the download and the start (or after the store when `start` is false):

```json
{"print":{"command":"project_file","sequence_id":"2004211337","result":"success","errno":0,"filename":"Cube.gcode","size":1834512}}
```

```json
{"print":{"command":"project_file","sequence_id":"2004211337","result":"fail","errno":-1,"reason":"download gcode: unexpected status 401"}}
```

A failure answers `errno` `-1`. The exception is a start that the Printer refuses in step 3: it answers with the `errno` that `print.gcode_file` gives for the same refusal, for example `-19` for a job already running or `-4` for an unknown print state ([Reply](#reply)).

A start the firmware has not answered yet MAY be acknowledged as running once the Printer sees it started ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)); the success reply then carries `"running": true` and a `reason`:

```json
{"print":{"command":"project_file","sequence_id":"2004211337","result":"success","errno":0,"filename":"Cube.gcode","size":1834512,"running":true,"reason":"accepted; the printer is still starting the print"}}
```

**Progress**. When the command carries `"report_progress": true`, the Printer SHOULD publish progress frames on the report topic before the reply, and MUST NOT publish them otherwise:

```json
{"print":{"command":"project_file","sequence_id":"2004211337","stage":"downloading","percent":42}}
```

A frame carries `command`, `sequence_id`, `stage` and, on `downloading` only, `percent` (an integer 0–100, when the size is known). It never carries `result` or `errno`, so a reader waiting for the reply cannot mistake it for one. Stages come in this order, and one may be skipped: `downloading`, `storing` (handing the file to the printer's file store, which may scan it), `starting` (the start was issued; the firmware may heat before it answers). A Printer SHOULD pace repeated `downloading` frames.

The Cloud sets no deadline for the reply and treats a late reply like an early one. It forwards the progress frames and the reply, rebuilt with only `command`, `sequence_id` and their progress or outcome fields, to every client session watching the printer, and replays none of them later ([Print progress](10-cloud-client.md#print-progress)). The job's further progress is visible through `print.push_status`. A Printer MAY report `gcode_state: "PREPARE"` and `gcode_file_prepare_percent` while it downloads; clients show both.

**Idempotency.** `print.project_file` is not idempotent. The Cloud does not resend a command it has delivered, but an automatic-staging command can arrive again with a new `sequence_id` and token, and a `/start` for the same job carries the same download path. A Printer SHOULD treat the `job_id` in the URL path (`/print-jobs/{job_id}/download`) as the key for one upload: it serializes commands for the same `job_id`, and when `orca-cloud-<job_id[0:8]>.gcode` already exists with exactly `size` bytes, it skips the download and starts that file if `start` is true. In that case the reply's `filename` names the staged file, not `param`.

**LAN.** `print.project_file` is a Cloud-to-Printer command. The Slicer never sends it on the LAN.

### Automatic staging

When an upload to a Cloud upload URL completes ([Upload URL and upload](10-cloud-client.md#upload-url-and-upload)), the Cloud MAY send `print.project_file` with `start: false` at once, before any `/start`, so the Printer can download the file early. Because the upload carries no file name, this command names the file `orca-cloud-<first 8 characters of job_id>.gcode`. A later `/start` for the same job carries the same download path with a new token, and the Printer recognizes the job by the `job_id` inside it (**Idempotency** in [`print.project_file`](#printproject_file-cloud--printer)).

### Cloud print sequence

```mermaid
sequenceDiagram
    participant Slicer
    participant Cloud
    participant Printer
    participant Firmware
    Slicer->>Cloud: POST /api/v1/printers/{printer_id}/print-jobs/uploads {}
    Cloud-->>Slicer: 200 {job_id, upload_url, expires_at, max_bytes}
    Slicer->>Cloud: PUT upload_url (text/x.gcode body)
    Cloud-->>Slicer: 200
    opt Automatic staging
        Cloud->>Printer: MQTT print.project_file start=false param=orca-cloud-JOB8.gcode
        Printer->>Cloud: GET …/print-jobs/{job_id}/download (Bearer token)
        Cloud-->>Printer: 200 G-code
        Printer-->>Cloud: project_file success {filename, size}
    end
    Slicer->>Cloud: POST …/print-jobs/{job_id}/start {filename, start:true}
    Cloud->>Cloud: busy check, size check, pre-flight audit
    Cloud->>Printer: MQTT device/{printer_id}/request print.project_file {param, url, size, start:true}
    Cloud-->>Slicer: 200 {accepted, job_id, sequence_id, audit}
    alt file already staged for this job_id with matching size
        Printer->>Printer: skip download
    else
        Printer->>Cloud: GET …/download (Authorization: Bearer download-token)
        Cloud-->>Printer: 200 text/x.gcode
        Printer->>Printer: store in gcodes, atomically
    end
    Printer->>Firmware: start file
    Printer-->>Cloud: MQTT report project_file success {filename, size}
    Printer-->>Cloud: print.push_status gcode_state=RUNNING
    Cloud-->>Slicer: push_status relayed on the Slicer's Cloud MQTT session
```

## Timelapse

Timelapse is a Printer-side feature. `print.gcode_file` carries no timelapse flag. A Printer keeps the videos it records in the `timelapse` root, which a client reads with the file API at either address, on the LAN as through the Cloud ([One file API at two addresses](#one-file-api-at-two-addresses)).

| Interaction | Wire | Notes |
|---|---|---|
| Enable or disable recording | `{"camera":{"command":"ipcam_timelapse","sequence_id":"20021","control":"enable"}}` | `control` is `enable` or `disable`. The Printer replies `success` and reports the setting as `ipcam.timelapse` (`"enable"`/`"disable"`) in `push_status`. The reply MAY echo `control` ([Reply fields](03-message-envelope.md#reply-fields)). |
| List videos | `GET /files/list?root=timelapse&path=` | Videos are files in the `timelapse` root. A video there SHOULD be an MP4 file with H.264 video: clients play a fetched video as `video/mp4`. |
| Fetch a video | `GET /files/download?root=timelapse&path=…` | Served as `video/mp4`. With ranges, a player streams the video while it downloads ([Downloading a file](#downloading-a-file)). Through the Cloud, a client with a direct WebRTC connection may fetch it on a `files` channel instead ([Through the Cloud](#through-the-cloud)). |
| A video's picture | `GET /files/download?root=timelapse&path=…&part=thumbnail` | The `<name>.jpg` stored beside `<name>.mp4`; `204` when there is none. |

## Implementation checklist

- [ ] Serve the file API on the LAN session port, every route behind the access code as `X-Api-Key`: free space, list, metadata, download, uploads with their commit, and delete.
- [ ] Report `sdcard: true` in every full `print.push_status` snapshot (and in a diff when it changes) while storage is usable, and `support_send_to_sd: true` in `push_status` or the capability flags.
- [ ] Return `free_bytes` as a nonnegative integer from the free-space route.
- [ ] Take an upload in three requests: create, a `PUT` of exactly `size` bytes, commit. Accept at least 1 GiB, store the file atomically at the commit, replacing an existing file, answer `201` only once it is in place, and answer a repeated commit with the upload's outcome.
- [ ] Accept and keep or quietly clean up `verify_job.gcode`.
- [ ] Implement `print.gcode_file`: confine `param` to `gcodes` (no escape, no dotfile, no control or reserved characters), answer `errno -19` for a missing file, refuse while printing or paused, print plate 1 of a `.gcode.3mf`, apply an optional `filament_mapping`, start, then reply.
- [ ] Reflect the started job in `push_status` (`gcode_state`, `subtask_name`, `mc_percent`, `mc_remaining_time`, layers) and move to `FINISH`/`FAILED` at the end. Report as `gcode_file` the path, relative to the `gcodes` root, of the file the job started from, and as `subtask_name` that file's name.
- [ ] Implement `print.pause`, `print.resume` and `print.stop` with `PAUSE`, `RUNNING` and `FAILED` status effects; answer a command that has nothing to act on `errno -19` and let it affect nothing, and never replay cached replies across sessions.
- [ ] List one directory level within 56 KiB for the whole answer, with `truncated` when entries were left out, answer metadata, and delete only in the `gcodes` root, with no host path in an error `message`.
- [ ] Serve downloads from the `gcodes` and `timelapse` roots with `Range`, `ETag` and `If-Range`; with `part=thumbnail`, serve the file's picture (a QOI image converted to PNG), and `204` when it has none.
- [ ] For Cloud printers, implement `print.project_file`: download with `Authorization: Bearer` (the `?token=` form only on the documented `401`), store under the base name of `param`, honour `start`, recognize repeats by the `job_id` in the URL and `size`, and reply once with `filename` and `size` or a failure with `reason`.
- [ ] Keep every reply under 64 KiB, and keep the MQTT session serviced during long downloads and uploads.
- [ ] Optional: the move, mkdir and rmdir routes (`501` without them), `file_api` through the Cloud ([File API frames](09-cloud-printer.md#file-api-frames)) and `files` channels ([File channels](08-camera.md#file-channels)), `camera.ipcam_timelapse` with videos in the `timelapse` root, and `gcode_file_prepare_percent` with `PREPARE` while downloading.
