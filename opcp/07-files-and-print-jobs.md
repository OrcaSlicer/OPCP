# Files and print jobs

Part of the [Orca Printing Communication Protocol](README.md) specification.

This part of the protocol gets a sliced job onto the Printer and runs it: uploading G-code, starting a print, pausing, resuming and stopping it, browsing, downloading and managing the files already in the Printer's storage, and handling timelapse videos. An implementer needs it as soon as the Printer should accept work from the Slicer. Every command, the file commands of the `files` namespace included, travels over the MQTT session at `ws://<host>:8280/mqtt` ([Addressing](02-lan-connection.md#addressing)), with the topics of [Topics and QoS](02-lan-connection.md#topics-and-qos) and the envelope and reply fields of [Message envelope](03-message-envelope.md#reply-fields). File bytes never ride MQTT: a download and an upload are HTTP requests on the session's host and port ([File commands and transfers](#file-commands-and-transfers)).

## What a Printer must do

1. MUST serve the byte transfers, the download and the upload, on the LAN session's scheme, host and port, and require the access code on each ([File commands and transfers](#file-commands-and-transfers)).
2. MUST report `sdcard` in every full snapshot, without which the Slicer refuses to print or send, and `support_send_to_sd: true` ([Storage state](#storage-state-in-printpush_status)).
3. MUST confine every client path to its root, write only in the `gcodes` root, and start every name the Slicer uploads ([The `gcodes` root](#the-gcodes-root)).
4. MUST answer `files.space` with available bytes in `free_bytes` ([Free space](#free-space)).
5. MUST store each upload atomically at its commit under the path it names, replacing an existing file, and answer `201` only once the file is in place, `verify_job.gcode` included ([Uploading a file](#uploading-a-file), [Connectivity check upload](#connectivity-check-upload)).
6. MUST, on `print.project_file`, start the plate it names from the stored `.gcode.3mf`, and on `print.gcode_file`, the legacy form, the named stored `.gcode`, each with any `filament_mapping` applied, and reply once the start was successfully sent to the firmware; MUST refuse a start with `result -19` while status `upgrade_state.consistency_request` is `true`, while `upgrade_state.force_upgrade` is `true`, or while an update is in progress (`dis_state` `2` or an in-progress `status`), even when `consistency_request` is absent or `false` ([Starting a print](#starting-a-print), [Firmware update state](04-status-reporting.md#firmware-update-state)).
7. MUST reflect the started job in `print.push_status` promptly, through to `FINISH` or `FAILED`, and SHOULD give in `gcode_file` the path of the file the job started from ([Job status](#job-status-in-printpush_status)).
8. MUST pause, resume and stop the job, and MUST change nothing when a command has nothing to act on ([Job control](#job-control-pause-resume-stop)).
9. MUST answer `files.list`, `files.metadata` and `files.delete`, and serve the download with ranges and with `part=thumbnail` ([Listing a directory](#listing-a-directory), [File metadata](#file-metadata), [Deleting and moving files](#deleting-and-moving-files), [Downloading a file](#downloading-a-file)).
10. MAY implement `files.move`, `files.mkdir` and `files.rmdir`, and MUST answer one it does not implement `-19` ([Deleting and moving files](#deleting-and-moving-files)).
11. MAY report `support_files_batch` `true`, and MUST then take several files in one `files.metadata` or `files.delete`, named in `paths` ([Metadata of several files](#metadata-of-several-files), [Deleting several files](#deleting-several-files)).
12. MAY record timelapse videos into the `timelapse` root, where a client lists, fetches and deletes them ([Timelapse](#timelapse)).
13. MUST, when you report `support_skip_objects` `true`, serve the files of the current job's project at `GET /files/project_file` ([Files of the current project](#files-of-the-current-project)).
14. MUST carry out each job option a print start carries whose flag you report, and refuse a start that carries one you do not offer ([Job options](#job-options)).

## Endpoints and ports

The byte transfers use the same host, port and transport security as the LAN session, normally port 8280. The file commands travel on the MQTT session.

| Endpoint | Port | Used for | Required |
|---|---|---|---|
| `GET /files/download` | LAN session port | A file's bytes, or its picture with `part=thumbnail` | MUST |
| `GET /files/project_file` | LAN session port | A file of the current job's project | MUST with `support_skip_objects` |
| `POST /files/uploads`, `PUT /files/uploads/{upload_id}`, `POST /files/uploads/{upload_id}/commit` | LAN session port | Upload | MUST |
| MQTT `files.space`, `files.list`, `files.metadata`, `files.delete` | 8280 (the MQTT session) | Free-space check, file browser, delete a file | MUST |
| MQTT `files.move`, `files.mkdir`, `files.rmdir` | 8280 (the MQTT session) | Rename, move, directories | MAY |
| MQTT `print.*` | 8280 (the MQTT session) | Print start, job control | MUST |

## A LAN print job

The Slicer prints or sends over the LAN only while the Printer reports usable storage ([Storage state](#storage-state-in-printpush_status)). A LAN print then runs:

1. **Connectivity check.** An upload of `verify_job.gcode`: the same HTTP requests as step 3 ([Connectivity check upload](#connectivity-check-upload)).
2. **Free-space check.** `files.space` on the MQTT session ([Free space](#free-space)).
3. **Upload.** `POST /files/uploads`, a `PUT` of the bytes to its `upload_url`, and the commit, on the LAN session port ([Uploading a file](#uploading-a-file)).
4. **Start.** MQTT `print.project_file` naming the uploaded `.gcode.3mf` and its plate, or `print.gcode_file` naming a legacy `.gcode` ([Starting a print](#starting-a-print)).
5. **Report.** `print.push_status` shows the job until it ends ([Job status](#job-status-in-printpush_status)).

Sending a job to storage without printing it is the same sequence without the start: the connectivity check, the free-space check and the upload. Printing a stored file is the start alone, naming the path from the file list.

### LAN print sequence

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    participant Firmware
    Note over Slicer,Printer: Connectivity check
    Slicer->>Printer: POST /files/uploads {root, path: verify_job.gcode, size: 16} (session port, access code)
    Printer-->>Slicer: 200 {upload_id, upload_url, expires_at}
    Slicer->>Printer: PUT upload_url (16 bytes), then POST …/commit
    Printer-->>Slicer: 201 {path, size}
    Note over Slicer,Printer: Job upload
    Slicer->>Printer: MQTT files.space
    Printer-->>Slicer: files.space success, free_bytes ≥ file size
    Slicer->>Printer: POST /files/uploads {root, path: Cube.gcode.3mf, size} (access code)
    Printer-->>Slicer: 200 {upload_id, upload_url, expires_at}
    Slicer->>Printer: PUT upload_url (the sliced project), then POST …/commit
    Printer-->>Slicer: 201 {path, size}
    Slicer->>Printer: MQTT device/{device_id}/request print.project_file file=Cube.gcode.3mf param=Metadata/plate_1.gcode
    Printer->>Printer: resolve, refuse if busy, extract the plate's G-code, apply mapping
    Printer->>Firmware: start file
    Firmware-->>Printer: accepted
    Printer-->>Slicer: MQTT report {"print":{"command":"project_file","result":0}}
    Printer-->>Slicer: print.push_status gcode_state=RUNNING, subtask_name, print_percent…
    Printer-->>Slicer: print.push_status gcode_state=FINISH
```

### Upload name

A Printer stores whatever path an upload names. The Slicer's upload paths are bare names ending in `.gcode.3mf`, or in `.gcode` for the legacy form, with no whitespace, `;`, `#`, `*`, `/` or `\`, and the start then names exactly that file.

### Connectivity check upload

Before a LAN print or store-only send, and when the user re-enters a Printer's address after a failed send, the Slicer verifies the LAN path by uploading a 16-byte text file named `verify_job.gcode`, with the same requests and headers as a real upload. This upload is the whole check: the Slicer reads free space separately, with `files.space`, before the job's own upload ([Free space](#free-space)). A Printer MUST accept the upload, and MAY hide or remove `verify_job.gcode`; the Slicer leaves it in storage.

## Printer storage

### The `gcodes` root

The Printer exposes one print storage area, the `gcodes` root. Every path in this chapter is relative to it: the `file` of `print.project_file`, the `param` of `print.gcode_file`, and the `path` of every file command and transfer whose `root` is `gcodes`, the default. A Printer that records timelapse videos also exposes a `timelapse` root, which clients read with `files.list`, `files.metadata` and the download, and change only by deleting a video with `files.delete` ([Timelapse](#timelapse)). A leading `/` is ignored.

A Printer MUST confine every client path to its root:

- never resolve a path outside the root: a path whose `..` segments would leave the root, or that is still absolute after the leading `/` is removed, is rejected or clamped inside the root, and symbolic links that point outside the root are not followed;
- reject `.` and a path that contains NUL, CR or LF, and reject an empty path everywhere but on `files.list`, where an omitted or empty `path` names the root ([Listing a directory](#listing-a-directory));
- reject a file whose base name starts with `.` when starting a print (dotfiles are the Printer's own temporary and staging files);
- keep in-flight upload temporaries out of listings.

Names reach the firmware's start command. A Printer MAY refuse to start a name that contains a control character, whitespace, `;`, `#`, `*` or `\`, which a G-code parser may not take even quoted; the Slicer's upload names contain none ([Upload name](#upload-name)). It MUST start every other name the confinement rules accept, quoting and escaping it, or staging the file under a name its firmware takes.

### File types

| Type | Stored | A client offers to print it |
|---|---|---|
| `.gcode.3mf` (sliced project) | yes | yes, with [`print.project_file`](#printproject_file) |
| `.gcode` (legacy) | yes | yes, with [`print.gcode_file`](#printgcode_file) |
| `.3mf` (unsliced project) | yes | no |
| anything else | yes (an upload stores what it is given) | no |

A `.gcode.3mf` is the job a Slicer sends. It holds the G-code of each sliced plate as `Metadata/plate_<N>.gcode`, `N` counting the project's plates from 1, beside the plate's picture `Metadata/plate_<N>.png` and the project's `Metadata/slice_info.config`. A project sent for one plate keeps that plate's number, so a job sliced from plate 3 holds `Metadata/plate_3.gcode`. The Printer prints the plate that [`print.project_file`](#printproject_file) names. A plain `.gcode` is the legacy form, which [`print.gcode_file`](#printgcode_file) starts, for a file from another tool or an older client.

The Slicer uploads its jobs as `.gcode.3mf`. A client offers to print only a `.gcode.3mf` or a `.gcode` file. An unsliced `.3mf` holds no plate's G-code, and a Printer asked to start one answers `-19`.

### Objects of a job

A `.gcode.3mf` lists the objects of each plate in `Metadata/slice_info.config`. Each `plate` element names its plate in the `index` metadata entry, the `N` of `Metadata/plate_<N>.gcode`, and holds one `object` element for each object copy on the plate:

```xml
<plate>
  <metadata key="index" value="2"/>
  <metadata key="label_object_enabled" value="true"/>
  <object identify_id="148" name="Cube_id_0_copy_0" skipped="false"/>
  <object identify_id="151" name="Vase_id_1_copy_0" skipped="false"/>
</plate>
```

- `identify_id` is the object's id on the wire: [`print.skip_objects`](05-commands.md#printskip_objects) names the objects to skip by it, and status `s_obj` reports the skipped ones by it ([Fields defined in other chapters](04-status-reporting.md#fields-defined-in-other-chapters)).
- `label_object_enabled` `true` says that the plate's G-code labels each object, so that its moves can be skipped. A client offers to skip objects only on such a plate.
- `name` is the label the plate's G-code gives the object; G-code written for Bambu printers labels it with its `identify_id` instead. A Printer finds an object's moves by that label. Some G-code names each object only once, where it defines the objects, and marks the moves with a number that the definition gives the name; a Printer then reads the definitions to find the number of the object a `name` gives.

The project also holds `Metadata/pick_<N>.png`, a picture of plate `N` from above in which each object copy is one flat colour whose red, green and blue bytes are its `identify_id`, lowest byte in red. A client shows it so that its user can pick objects by clicking them.

A client reads both files from the current job's project with [`GET /files/project_file`](#files-of-the-current-project), the project the job was started from. A plain `.gcode` lists no objects, so a job started with `print.gcode_file` has none to skip.

### Storage state in `print.push_status`

The Slicer refuses to print or send over the LAN unless the Printer reports usable storage. Two `push_status` fields gate it; `device.storage.removable_state` adds removable-storage diagnostics without gating it. **Required** uses the values of the [field registry](04-status-reporting.md#field-registry): *print* means the Slicer needs the field before it lets the user print or send.

| Field | Type | Required | Description |
|---|---|---|---|
| `sdcard` | boolean | print | `true` when the `gcodes` root can accept a job. A Slicer reads a full snapshot (`msg: 0`, or no `msg`) **without** this field as "no storage", so it MUST be present in every full snapshot. A diff carries it when it changes. |
| `support_send_to_sd` | boolean | print | `true` when the Printer accepts files sent to its storage. It is also read from the `flags` of the `info.get_capabilities` reply; the last value seen wins. |
| `device.storage.removable_state` | string | no | Removable storage diagnostic: `absent`, `ready`, `error`, `read_only` or `unknown`. Diagnostic only; never replaces `sdcard` as the authoritative LAN print/send usability gate. |

Free space is not part of the status: a client reads it with `files.space` before an upload ([Free space](#free-space)).

`device.storage.print_medium` reports `internal`, `removable`, `other` or `unknown`, paired with the manifest flag `support_internal_storage_print`. It describes the print medium only and is separate from `sdcard`, `support_send_to_sd`, free space and the timelapse storage rules; internal storage support does not change file-command or upload behaviour.

`device.storage.removable_state` reports the removable storage diagnostic state: `absent`, `ready`, `error`, `read_only` or `unknown`. It preserves five-state removable-storage diagnostics without changing the two gates above: `sdcard` remains authoritative for usability, so `ready` never substitutes for `sdcard: true`, and `absent`, `error` or `read_only` does not alone forbid a print when usable storage, such as internal storage, keeps `sdcard: true`. It is independent of `device.storage.print_medium`, free space and timelapse storage rules.

## File commands and transfers

A client reads and changes the Printer's storage with commands in the `files` namespace, sent on the MQTT session like every other command. Only a file's bytes travel over HTTP, in two transfers on the session's host and port: the download, which also serves a file's picture, and the upload.

The manifest flags `support_remote_file_transfer` and `support_model_download` are availability-only booleans or `null`; they carry no credentials, endpoints or new commands and do not change the HTTP transfers, their roots, or their `X-Api-Key` authentication rules.

| Operation | Wire | Answer | Level 4 |
|---|---|---|---|
| Free space | `files.space` | `free_bytes` ([Free space](#free-space)) | MUST |
| List a directory, sorted, filtered and a page at a time | `files.list` | `root`, `path`, `entries[]`, `total`, `truncated` ([Listing a directory](#listing-a-directory)) | MUST |
| A file's metadata | `files.metadata` | `path`, `size`, `modified`, `estimated_time`, `filament_total`, `filament_weight_total`, `bed_temp`, `nozzle_temp` ([File metadata](#file-metadata)) | MUST |
| The metadata of several files | `files.metadata` with `paths` | `results[]`, and `deferred` for the files not reached ([Metadata of several files](#metadata-of-several-files)) | MAY, with `support_files_batch` ([Capability flags](04-status-reporting.md#capability-flags)); a Printer without it answers `-19` |
| Delete a file | `files.delete` | `path` ([Deleting and moving files](#deleting-and-moving-files)) | MUST |
| Delete several files | `files.delete` with `paths` | `failed` when files are not known to be deleted ([Deleting several files](#deleting-several-files)) | MAY, with `support_files_batch`; a Printer without it answers `-19` |
| Rename or move a file, create or remove a directory | `files.move`, `files.mkdir`, `files.rmdir` | `path`, and `to` for `files.move` | MAY; a Printer without one answers `-19` |
| Download a file or its picture | `GET /files/download?root&path`, optionally `&part=thumbnail` | The file's bytes, or its picture ([Downloading a file](#downloading-a-file)) | MUST |
| Read a file of the current job's project | `GET /files/project_file?file_rel_path` | The file's bytes ([Files of the current project](#files-of-the-current-project)) | MUST with `support_skip_objects` |
| Upload a file | `POST /files/uploads`, then a `PUT` to its `upload_url` and `POST /files/uploads/{upload_id}/commit` | `{upload_id, upload_url, expires_at}`, then `201 {path, size}` at the commit ([Uploading a file](#uploading-a-file)) | MUST |

**File commands.** A file command is a request from the Slicer to the Printer in the `files` namespace, and its reply carries the same namespace, `command` and `sequence_id` ([Reply fields](03-message-envelope.md#reply-fields)). Every command but `files.space` names a `path` relative to a `root`, under the [confinement rules](#the-gcodes-root), and `root` is `gcodes` when it is absent; `files.list` may leave `path` empty or out to name the root itself. On a Printer that reports `support_files_batch` `true`, `files.metadata` and `files.delete` name either one file in `path` or several in `paths`, never both, and each entry of `paths` is confined as a `path` is ([Metadata of several files](#metadata-of-several-files), [Deleting several files](#deleting-several-files)). Every `path` and `to` that a reply or an upload's commit gives names the file as the Printer resolved it: relative to the root, without a leading `/`, in the form [the list](#listing-a-directory) gives. A request for `/Cube.gcode` is answered with `Cube.gcode`. The entries of `paths` are the exception: a reply repeats each exactly as sent, in `results`, `failed` and `deferred`, so that a client matches it to its request. `files.list`, `files.metadata` and `files.delete` take the `gcodes` and the `timelapse` root; `files.move`, `files.mkdir` and `files.rmdir` take only `gcodes`. A success reply carries `result` `0` and the fields its section below gives. A failure is a negative `result` and MAY include `reason` ([Error model](03-message-envelope.md#error-model)):

| Condition | `result` | `reason`, for example |
|---|---|---|
| A required field missing or empty, or a field of the wrong type | `-19` | `"path is required"`, `"to is required"` |
| Both `path` and `paths` | `-19` | `"send path or paths, not both"` |
| `paths` empty or with more entries than its command takes, 50 on `files.delete` and 20 on `files.metadata`, or an entry that is not a non-empty string of at most 512 characters | `-19` | `"paths must hold 1 to 50 entries"`, `"paths must hold 1 to 20 entries"` |
| Entries of `paths` that come to more than 48 KiB together, written as JSON strings the way the Printer's replies write them | `-19` | `"paths too long"` |
| A `root` other than `gcodes` or `timelapse` | `-19` | `"root must be gcodes or timelapse"` |
| `files.move`, `files.mkdir` or `files.rmdir` with a `root` other than `gcodes` | `-19` | `"only the gcodes root is writable"` |
| A path the [confinement rules](#the-gcodes-root) refuse | `-19` | `"path leaves the root"` |
| No such file or directory, or a request that breaks a rule of its command | `-19` | `"no such file"`, `"directory not empty"` |
| A write the Printer refuses while a job is loaded | `-19` | `"a job is loaded"` |
| Deleting a video the Printer is still recording | `-19` | `"the video is being recorded"` |
| An optional command the Printer does not implement | `-19` | `"unsupported command"` |
| Storage failed: an I/O error, full storage, or free space it cannot determine | `-4` | `"storage is not readable"` |

On a request with `paths`, a missing or malformed field, `path` and `paths` together, `paths` out of range or too long and a bad `root` refuse the whole request: the Printer reads or deletes nothing, and the reply carries neither `results` nor `failed`. Every other row fails a single entry, and the reply says which ([Metadata of several files](#metadata-of-several-files), [Deleting several files](#deleting-several-files)); `files.delete` counts a file that does not exist as deleted.

Like every `reason`, these MUST NOT contain absolute host paths ([Reply fields](03-message-envelope.md#reply-fields)). Like every reply, a file command's reply stays under 64 KiB ([Size limits](03-message-envelope.md#size-limits)): the `files.list` reply has a tighter limit of its own ([Listing a directory](#listing-a-directory)), a `files.metadata` reply with `paths` defers the files that would take it past the limit ([Metadata of several files](#metadata-of-several-files)), and a `files.delete` reply with `paths` shortens its `reason`, never `failed` ([Deleting several files](#deleting-several-files)).

**Byte transfers.** The download and the upload use the same host and port as the intended Printer's LAN session: `http` for `ws`, `https` for `wss`. Before a session exists, the Slicer uses the address being verified, not another Printer's active connection.

Every transfer request MUST carry `X-Api-Key` containing the Printer's nonempty LAN access code, for a whole file and a picture alike. The Printer MUST reject a missing, empty or incorrect code, including from trusted networks. The Printer MUST NOT redirect a request; the client MUST NOT follow redirects with the credential. HTTP without TLS exposes the access code and the files to the network; keep the Printer on a trusted network ([Residual risks on an untrusted LAN](11-security.md#residual-risks-on-an-untrusted-lan)).

A transfer that fails answers an HTTP status with a JSON object containing an `error` object. Its `message` and `code` fields are optional:

```http
HTTP/1.1 404 Not Found
Content-Type: application/json

{"error":{}}
```

The HTTP status is the request's outcome. When a device condition caused the failure, `error.code` MAY carry it, as a number in the layout of [Device conditions](14-error-identifiers.md#device-conditions); it is neither an HTTP outcome nor a command `result`. Omit it for a request-only failure instead of inventing a condition. Optional `message` explains the failure to a person and MUST NOT contain an absolute path on the Printer's host. The labels in the table are descriptions, not wire codes.

For example, a `503` caused by unusable storage can carry `{"error":{"code":83904516}}`, the condition `0x05004804`; the same status caused only by another transfer in progress carries no condition. Optional text adds to the code's words, or stands in for them ([Codes and explanatory text](14-error-identifiers.md#codes-and-explanatory-text)).

| Status | Case | Meaning |
|---|---|---|
| `400` | `VALIDATION_ERROR` | A bad root or path, a malformed body, or an upload outside the `gcodes` root |
| `401` | `UNAUTHORIZED` | The access code is missing or wrong |
| `403` | `FORBIDDEN` | A refused host or origin ([Topic and endpoint permissions](11-security.md#topic-and-endpoint-permissions)) |
| `404` | `NOT_FOUND` | No such file, or no such upload |
| `409` | `PRINTER_BUSY` | An upload the Printer refuses while a job is loaded |
| `409` | `CONFLICT` | A commit before the Printer holds all the bytes, or a `PUT` to an upload already committed |
| `410` | `GONE` | At a commit: the upload failed or expired |
| `413` | `PAYLOAD_TOO_LARGE` | A file larger than the Printer accepts |
| `416` | `RANGE_NOT_SATISFIABLE` | A range outside the file |
| `429` | `RATE_LIMITED` | Too many failed authentication attempts; a Printer MAY limit them |
| `503` | `TEMPORARILY_UNAVAILABLE` | The Printer cannot serve the transfer now: it is busy with another transfer, or its storage is unavailable. `Retry-After`, when present, says when to try again |
| `507` | `STORAGE_FULL` | Storage full |

### Free space

```json
{"files":{"command":"space","sequence_id":"20061"}}
```

```json
{"files":{"command":"space","sequence_id":"20061","result":0,"free_bytes":31457280000}}
```

The request carries no field but `command` and `sequence_id`.

| Reply field | Type | Required | Description |
|---|---|---|---|
| `free_bytes` | integer | yes | Bytes the Printer can still store in the `gcodes` root |

`free_bytes` is nonnegative and representable as an unsigned 64-bit integer. The value is advisory and MUST NOT be truncated to 32 bits. The Printer MUST fail the command with `result -4` if it cannot determine available space. The Slicer sends `files.space` before it uploads a job, and MUST fail closed if the command fails, the reply is malformed, or the available space is smaller than the file.

### Listing a directory

```json
{"files":{"command":"list","sequence_id":"20062","root":"gcodes","path":""}}
```

| Request field | Type | Required | Description |
|---|---|---|---|
| `root` | string | no | `gcodes` (default) or `timelapse` |
| `path` | string | no | Directory relative to the root. Omitted or empty: the root itself. |
| `sort` | string | no | The key the entries are sorted by: `name` (default), `modified` or `size` |
| `order` | string | no | `asc` (default) or `desc` |
| `filter` | string | no | A regular expression in [RE2 syntax](https://github.com/google/re2/wiki/Syntax), at most 256 characters, that a file's `name` must match to be listed. Omitted or empty: every file |
| `offset` | integer | no | ≥ 0. How many entries, in the sorted order, come before the first one the reply carries. Default `0` |

```json
{
  "files": {
    "command": "list",
    "sequence_id": "20062",
    "result": 0,
    "root": "gcodes",
    "path": "",
    "entries": [
      { "name": "archive", "path": "archive", "is_dir": true, "size": 4096, "modified": 1762900000 },
      { "name": "Cube.gcode", "path": "Cube.gcode", "is_dir": false, "size": 1834512, "modified": 1763012345 },
      { "name": "Vase.gcode.3mf", "path": "Vase.gcode.3mf", "is_dir": false, "size": 2241907, "modified": 1762998000 }
    ],
    "total": 3,
    "truncated": false
  }
}
```

| Reply field | Type | Required | Description |
|---|---|---|---|
| `root`, `path` | string | yes | Echo of the listed directory |
| `entries` | array | yes | One directory level, never recursive, in the order the request asks for (below) |
| `entries[].name` | string | yes | Base name |
| `entries[].path` | string | yes | Path relative to the root, used in later commands and transfers |
| `entries[].is_dir` | boolean | yes | `true` for a directory |
| `entries[].size` | integer | yes | Bytes |
| `entries[].modified` | number | yes | Unix seconds; a fraction is allowed |
| `total` | integer | yes | How many entries the directory holds after the filter, directories included: the length of the whole sorted list that `offset` counts into |
| `truncated` | boolean | yes | `true` when entries that follow the last one in `entries` were left out to fit the reply |

The Printer builds the list in three steps:

1. **Filter.** It keeps every directory, so that a client can still open one, and each file whose `name` the `filter` matches. The pattern matches anywhere in the name unless it uses `^` or `$`, and is case-sensitive unless it begins with `(?i)`.
2. **Sort.** Directories come first, then files, each group sorted by `sort` in `order`. `name` compares names character by character by Unicode code point, with the ASCII letters `A` to `Z` read as `a` to `z`, and orders two names that differ only in such letters by code point. `modified` and `size` compare those fields, and order entries with equal values by name, ascending.
3. **Page.** It skips the first `offset` entries and returns the ones that follow, as many as fit.

The whole serialized reply MUST stay within 56 KiB, inside the 64 KiB that OPCP allows any reply ([Size limits](03-message-envelope.md#size-limits)). A Printer ends `entries` where the next entry would take the reply past that limit, and sets `truncated: true`. A client reads the entries left out by sending the same request with `offset` raised by the number of entries it received. Each request reads the directory as it is at that moment, so when files are added or removed between two requests, the next page can repeat or miss an entry. An `offset` at or past `total` is no error: the reply carries no entries.

```json
{"files":{"command":"list","sequence_id":"20072","root":"gcodes","path":"","sort":"modified","order":"desc","filter":"(?i)benchy","offset":0}}
```

This request asks for the newest files first, of those whose names contain `benchy` in any case, and the directories.

A `path` that names a file, not a directory, fails with `-19`. So does a `sort` or an `order` the table does not give, and a `filter` that is not valid RE2 syntax or is longer than 256 characters (`"invalid filter"`). A Printer matches the filter in time that grows linearly with the name ([Input validation and path confinement](11-security.md#input-validation-and-path-confinement)).

### File metadata

```json
{"files":{"command":"metadata","sequence_id":"20063","root":"gcodes","path":"Cube.gcode"}}
```

| Request field | Type | Required | Description |
|---|---|---|---|
| `root` | string | no | `gcodes` (default) or `timelapse` |
| `path` | string | yes, or `paths` | A file's path relative to the root, as the list gives it |

```json
{"files":{"command":"metadata","sequence_id":"20063","result":0,"path":"Cube.gcode","size":1834512,"modified":1763012345,"estimated_time":3725,"filament_total":10500.5,"filament_weight_total":31.6,"bed_temp":60,"nozzle_temp":220}}
```

| Reply field | Type | Required | Description |
|---|---|---|---|
| `path`, `size`, `modified` | string, integer, number | yes | As in the list |
| `estimated_time` | integer | no | Seconds |
| `filament_total` | number | no | Millimetres of filament |
| `filament_weight_total` | number | no | Grams |
| `bed_temp`, `nozzle_temp` | integer | no | First-layer temperatures, °C |
| `plates` | array of integer | for a `.gcode.3mf` | The plates the archive holds G-code for: the `N` of each `Metadata/plate_<N>.gcode`, in ascending order. A client names one of them in [`print.project_file`](#printproject_file) |

The Printer derives these values from the file, from a `.gcode.3mf` the G-code of the first plate in `plates`, and leaves out a value the file does not give; a client reads a value left out as 0. The Slicer writes them into the G-code as comments: the estimated printing time, `filament used [mm]`, `filament used [g]` and the first-layer temperatures. A `path` that names a directory fails with `-19`. A Printer that reports `support_files_batch` `true` also gives the metadata of several files in one reply ([Metadata of several files](#metadata-of-several-files)).

### Metadata of several files

A Printer that reports `support_files_batch` `true` ([Capability flags](04-status-reporting.md#capability-flags)) answers one `files.metadata` for several files, named in `paths` instead of `path`. A client sends `paths` only when the flag is `true`, and otherwise one request per file.

```json
{"files":{"command":"metadata","sequence_id":"20066","root":"gcodes","paths":["Cube.gcode","box.gcode.3mf","gone.gcode","big.gcode.3mf"]}}
```

| Request field | Type | Required | Description |
|---|---|---|---|
| `root` | string | no | `gcodes` (default) or `timelapse` |
| `paths` | array of string | yes | 1 to 20 files' paths relative to the root, as the list gives them, each at most 512 characters and confined as a `path` is ([The `gcodes` root](#the-gcodes-root)) |

```json
{"files":{"command":"metadata","sequence_id":"20066","result":-19,"results":[{"path":"Cube.gcode","result":0,"size":1834512,"modified":1763012345,"estimated_time":3725,"filament_total":10500.5,"filament_weight_total":31.6,"bed_temp":60,"nozzle_temp":220},{"path":"box.gcode.3mf","result":0,"size":4021337,"modified":1763019000,"estimated_time":5400,"plates":[1,2]},{"path":"gone.gcode","result":-19,"reason":"no such file"}],"deferred":["big.gcode.3mf"]}}
```

| Reply field | Type | Required | Description |
|---|---|---|---|
| `results` | array of object | yes, but on a refusal of the whole request | One entry for each entry of `paths` the Printer handled, in the order of `paths`, a repeated entry each time it appears, so `results` then `deferred` give back every entry of `paths` |
| `results[].path` | string | yes | The entry of `paths`, exactly as sent |
| `results[].result` | integer | yes | `0`, or `-19` or `-4` with the meaning each has for a single `files.metadata` |
| `results[].reason` | string | no | Why the file failed, for people |
| `results[].size`, `results[].modified`, `results[].estimated_time`, `results[].filament_total`, `results[].filament_weight_total`, `results[].bed_temp`, `results[].nozzle_temp`, `results[].plates` | as for one file | as for one file, when `result` is `0` | The file's metadata, as in the reply for one file ([File metadata](#file-metadata)) |
| `deferred` | array of string | no | The entries of `paths` the Printer did not reach, exactly as sent, in the order of `paths`; left out when empty |

- The Printer handles the entries in order, each under the rules of a single `files.metadata`: a value the file does not give is left out. A file that does not exist fails its entry with `-19` (`"no such file"`), and so do a directory and a path the [confinement rules](#the-gcodes-root) refuse. An entry repeated in `paths` is handled, and has an entry in `results`, each time it appears.
- It stops before an entry when going on would pass the 10 s reply time ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)) or take the reply past 64 KiB ([Size limits](03-message-envelope.md#size-limits)), and lists the entries it did not reach in `deferred`. They are always the tail of `paths`, so `results` then `deferred` give back every entry of `paths`. The Printer handles at least the first entry.
- A deferred file is not a failure. A client asks for the deferred files again, in another request.
- `result` is `0` when every entry of `results` has `result` `0`; the deferred files do not count. Otherwise it is the `result` of the first entry that failed. A reply with a negative `result` still carries `results` and `deferred`, and a client takes the files that were read from `results`; only a refusal of the whole request (below) carries neither.
- A request with both `path` and `paths`, with `paths` empty or longer than 20 entries (`"paths must hold 1 to 20 entries"`), with an entry that is not a non-empty string or is longer than 512 characters, with entries of `paths` that, written as JSON strings the way the Printer's replies write them, come to more than 48 KiB together (`"paths too long"`), or with a bad `root`, is refused with `-19`. The Printer reads nothing, and the reply carries no `results`.
- A Printer that does not report `support_files_batch` answers a request with `paths` and no `path` with `-19` (`"path is required"`).

### Deleting and moving files

```json
{"files":{"command":"delete","sequence_id":"20064","root":"gcodes","path":"Cube.gcode"}}
```

```json
{"files":{"command":"delete","sequence_id":"20064","result":0,"path":"Cube.gcode"}}
```

```json
{"files":{"command":"move","sequence_id":"20065","root":"gcodes","path":"Cube.gcode","to":"archive/Cube.gcode"}}
```

```json
{"files":{"command":"move","sequence_id":"20065","result":0,"path":"Cube.gcode","to":"archive/Cube.gcode"}}
```

```json
{"files":{"command":"mkdir","sequence_id":"20066","root":"gcodes","path":"archive/2026"}}
```

```json
{"files":{"command":"mkdir","sequence_id":"20066","result":0,"path":"archive/2026"}}
```

```json
{"files":{"command":"rmdir","sequence_id":"20067","root":"gcodes","path":"archive/2026"}}
```

```json
{"files":{"command":"rmdir","sequence_id":"20067","result":0,"path":"archive/2026"}}
```

| Request field | Type | Required | Description |
|---|---|---|---|
| `root` | string | no | `gcodes`, the default; `files.delete` also takes `timelapse` |
| `path` | string | yes, or `paths` on `files.delete` | The file or directory, relative to the root; for `files.move`, the source |
| `to` | string | on `files.move` | The destination, relative to the same root |

| Command | Reply fields | Level 4 | Description |
|---|---|---|---|
| `files.delete` | `path` | MUST | Delete one regular file. A directory fails. In the `timelapse` root the file is a video, and its picture goes with it ([Timelapse](#timelapse)). |
| `files.move` | `path`, `to` | MAY | Rename or move inside the root. The destination MUST NOT already exist, and its parent directory must. |
| `files.mkdir` | `path` | MAY | Create a directory, with any missing parents. An existing directory is a success. |
| `files.rmdir` | `path` | MAY | Remove one empty directory. A regular file, a directory that is not empty, and the root itself fail. |

The success reply to a request with `path` gives `path`, and for `files.move` `to`, in the resolved form that [File commands and transfers](#file-commands-and-transfers) describes. `files.delete` works in the `gcodes` and the `timelapse` root. `files.move`, `files.mkdir` and `files.rmdir` work in `gcodes` only: any other `root` answers them `-19`, optionally with `reason: "only the gcodes root is writable"`. A request that breaks a rule of the table answers `-19` too. A write the Printer refuses while a job is loaded answers `-19`. A Printer that does not implement `files.move`, `files.mkdir` or `files.rmdir` answers it `-19`, optionally with `reason: "unsupported command"` ([Malformed requests](03-message-envelope.md#malformed-requests)). A Printer that reports `support_files_batch` `true` also deletes several files in one request ([Deleting several files](#deleting-several-files)).

### Deleting several files

A Printer that reports `support_files_batch` `true` ([Capability flags](04-status-reporting.md#capability-flags)) deletes several files in one `files.delete`, named in `paths` instead of `path`. A client sends `paths` only when the flag is `true`, and otherwise one request per file.

```json
{"files":{"command":"delete","sequence_id":"20065","root":"gcodes","paths":["Cube.gcode","box.gcode","parts/lid.gcode"]}}
```

| Request field | Type | Required | Description |
|---|---|---|---|
| `root` | string | no | `gcodes` (default) or `timelapse` |
| `paths` | array of string | yes | 1 to 50 files' paths relative to the root, as the list gives them, each at most 512 characters and confined as a `path` is ([The `gcodes` root](#the-gcodes-root)) |

When every file is deleted:

```json
{"files":{"command":"delete","sequence_id":"20065","result":0}}
```

When some are not:

```json
{"files":{"command":"delete","sequence_id":"20065","result":-19,"reason":"not deleted: parts/lid.gcode (a job is loaded)","failed":["parts/lid.gcode"]}}
```

| Reply field | Type | Required | Description |
|---|---|---|---|
| `failed` | array of string | when an entry failed | Every entry of `paths` that the Printer does not know to be deleted, exactly as sent, in the order of `paths`, a repeated entry each time it was not deleted; never shortened |
| `reason` | string | no | Names the files not deleted, and why, for people |

- The Printer handles the entries in order, each under the rules of a single `files.delete` ([Deleting and moving files](#deleting-and-moving-files)): it deletes regular files only, and a directory fails; in the `timelapse` root a video goes with its picture, and a picture's path and the video being recorded fail ([Timelapse](#timelapse)); a write the Printer refuses while a job is loaded fails, and so does a path the [confinement rules](#the-gcodes-root) refuse, each with `-19`; a storage failure is `-4`.
- An entry that names a file that does not exist counts as deleted: the file is already gone. A repeated request is therefore harmless, and so is an entry repeated within one. The Printer handles a repeated entry each time it appears, and lists it in `failed` as often as it was sent and not deleted.
- When every entry is deleted or already gone, the reply carries `result` `0` and no field of its own; unlike the reply for one file, it gives no `path`.
- When some entries are not known to be deleted, `result` is the `result` of the first entry that failed, `-19` or `-4`, and `failed` lists every such entry. Every entry not in `failed` was deleted or was already gone. When storage fails part-way, every entry the Printer had not yet handled is in `failed` too.
- The Printer replies within the reply time of 10 s ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). It SHOULD start no entry once too little of that time is left for it, and when it stops it answers `-4`, or the `result` of an earlier entry that failed, with every entry it did not finish in `failed`. It starts no entry after it replies. A deletion it started but saw no outcome for, such as one that timed out, may still complete after the reply; it is in `failed` because the Printer cannot confirm it. Because a file already gone counts as deleted, a client can always send the entries of `failed` again.
- `reason` names the files not deleted, for people. `failed` is never shortened: a Printer shortens `reason`, for example to `"3 files not deleted"`, or leaves it out, to keep the reply under 64 KiB ([Size limits](03-message-envelope.md#size-limits)), so a reply to `paths` is never answered `-1` for its size. `failed` is the authority: a client decides from it and from the codes, never from the text.
- A request with both `path` and `paths` (`"send path or paths, not both"`), with `paths` empty or longer than 50 entries (`"paths must hold 1 to 50 entries"`), with an entry that is not a non-empty string or is longer than 512 characters, with entries of `paths` that, written as JSON strings the way the Printer's replies write them, come to more than 48 KiB together (`"paths too long"`), or with a bad `root`, is refused with `-19`. The Printer deletes nothing, and the reply carries no `failed`. A failure reply without `failed` deleted nothing.
- A Printer that does not report `support_files_batch` answers a request with `paths` and no `path` with `-19` (`"path is required"`), and deletes nothing.

### Downloading a file

`GET /files/download` returns a file's bytes, from the `gcodes` or the `timelapse` root, on the session's scheme, host and port:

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

An error carries the body of [File commands and transfers](#file-commands-and-transfers). A Printer honours `Range` and `If-Range`: a player seeks and a client resumes an interrupted download with a range, and a range whose `If-Range` no longer matches the file's `ETag` gets the whole file with `200`.

With `part=thumbnail` the answer is the file's picture, `image/png` or `image/jpeg`:

- a `.gcode.3mf`'s picture of the first plate it holds G-code for, `Metadata/plate_<N>.png`, and an unsliced `.3mf`'s picture of plate 1 ([File types](#file-types));
- a G-code file's largest embedded image: the comment blocks that open with `; thumbnail begin WxH len` (PNG), `; thumbnail_JPG begin WxH len` (JPEG) or `; thumbnail_QOI begin WxH len` (QOI) and close with the matching `; thumbnail end`, `; thumbnail_JPG end` or `; thumbnail_QOI end`, with the base64 image on the comment lines between. PNG and JPEG are served as they are. The Slicer cannot decode QOI, so a QOI image MUST be converted to PNG;
- a video's picture, stored beside it: `<name>.jpg` beside `<name>.mp4`.

A Printer answers `204` when the file has none. A client fetches pictures only for the tiles on screen, and SHOULD fetch them again when it lists the directory again, since a file can change under the same path.

### Files of the current project

`GET /files/project_file` returns one file of the current job's project, the `.gcode.3mf` that [`print.project_file`](#printproject_file) started the job from, as Bambu's printers do. A job is current from its start until the next job starts or the job is cleared and `gcode_state` returns to `IDLE` ([Print state machine](04-status-reporting.md#print-state-machine)), so a client can still read the project of a job that has finished or failed. The request names only the file inside the archive. A client needs neither the project's path nor to follow which job runs, and it reads the project the job was actually started from, even when another file has since been stored under the same name or the stored one was deleted.

```http
GET /files/project_file?file_rel_path=Metadata/slice_info.config HTTP/1.1
Host: 192.0.2.10:8280
X-Api-Key: <access-code>
```

| Parameter | Required | Description |
|---|---|---|
| `file_rel_path` | yes | The file's path inside the archive, such as `Metadata/slice_info.config` or `Metadata/pick_1.png`. It names a file in the archive, never a path in the Printer's storage. |

| Response | Meaning |
|---|---|
| `200` | The file's bytes, with the `Content-Type` its extension gives and an `ETag` that changes when another job starts |
| `401` | The access code is missing or wrong |
| `404` | The current project holds no such file |
| `409` | No job started with `print.project_file` is current: the Printer is idle, or its job is a legacy `.gcode` |

An error carries the body of [File commands and transfers](#file-commands-and-transfers). A Printer that reports `support_skip_objects` `true` MUST serve every file of the project this way. A client that offers to skip objects reads `Metadata/slice_info.config` and `Metadata/pick_<N>.png` of the running plate `N`, `plate_idx` in status ([Objects of a job](#objects-of-a-job)), and can keep them for as long as the `ETag` stays the same.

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
| `root` | string | yes | `gcodes`, the only root a client uploads to |
| `path` | string | yes | The destination, relative to the root ([The `gcodes` root](#the-gcodes-root)). The commit creates any directory on it that is missing. |
| `size` | integer | yes | The number of bytes the client will send |

| Answer field | Type | Description |
|---|---|---|
| `upload_id` | string | Names the upload in its commit |
| `upload_url` | string | Where the client `PUT`s the bytes: the Printer's own `/files/uploads/{upload_id}`, with the same credential as every transfer |
| `expires_at` | integer | Unix seconds after which an upload not committed expires |

- Before it creates the upload of a job, the Slicer checks free space with `files.space` ([Free space](#free-space)); the connectivity check sends its 16 bytes without one ([Connectivity check upload](#connectivity-check-upload)).
- The Printer MUST accept files up to and including 1 GiB, and answers `413` to a `size` larger than it accepts.
- The `PUT` carries exactly `size` bytes. The Printer answers it with a `2xx` once it holds them all, `400` to another length, and `409` to a `PUT` to an upload already committed. A commit before the Printer holds all the bytes also answers `409`. It keeps the bytes in a temporary file, out of listings, until the commit.
- At the commit the Printer atomically replaces the destination, then answers `201 {path, size}`. It MUST NOT answer `201` before the file is in place. An upload that fails before its commit MUST leave any existing destination intact.
- The commit is idempotent. Repeated after a lost answer, it returns the upload's outcome: `201` once the file is in place, `410` when it failed or expired. A client that loses the answer repeats the commit to learn the outcome, and never resends the bytes for it.
- An upload does not start a print. The Slicer starts it separately with `print.project_file`, or `print.gcode_file` for a legacy `.gcode`, and only after a `201`.

### File sequence

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: MQTT files.list {root:"gcodes", path:""}
    Printer-->>Client: files.list success {root, path, entries, truncated}
    Client->>Printer: MQTT files.metadata {path:"Cube.gcode"}
    Printer-->>Client: files.metadata success {estimated_time, filament_weight_total, …}
    Client->>Printer: GET /files/download?root=gcodes&path=Cube.gcode&part=thumbnail (X-Api-Key)
    Printer-->>Client: 200 image/png | 204
    Client->>Printer: MQTT files.delete {root:"gcodes", path:"Cube.gcode"}
    Printer-->>Client: files.delete success {path}
```

## Starting a print

Two commands start a file that is already in the `gcodes` root. `print.project_file` starts one plate of a sliced project, a `.gcode.3mf`, and is how the Slicer starts its jobs. `print.gcode_file` starts a plain `.gcode`, the legacy form ([File types](#file-types)). The Slicer sends one of them after a LAN upload, and to start a file already stored.

### What the Printer does

1. Resolve the file, the `file` of `print.project_file` or the `param` of `print.gcode_file`, inside `gcodes` under the [confinement rules](#the-gcodes-root). If the file does not exist, answer an error. The Printer MUST NOT fall back to whatever file the firmware might find under that name.
2. Refuse the start while a job is in progress: `gcode_state` `PREPARE`, `RUNNING`, `PAUSE` or `SLICING` ([Print state machine](04-status-reporting.md#print-state-machine)). The Slicer's print dialog counts these states as printing and starts no print in them, but other clients may. The Printer checks this itself and does not leave it to the firmware: some firmware accepts a start while a job is paused, and drops the paused job. It MUST also refuse the start with `result -19` while status `upgrade_state.consistency_request` is `true`, while `upgrade_state.force_upgrade` is `true`, or while an update is in progress (`dis_state` `2` or an in-progress `status`), even when `consistency_request` is absent or `false` ([Firmware update state](04-status-reporting.md#firmware-update-state)). It need not keep track of a start that still waits in the firmware, behind a script for example; [Reply](#reply) gives the rule for a second start in that time.
3. For `print.project_file`, open the archive and take the plate's G-code that `param` names, refusing a file that is not a `.gcode.3mf` and a plate the archive holds no G-code for. For `print.gcode_file`, refuse a `.gcode.3mf`, which starts only with `print.project_file`.
4. Check the job options, if present: refuse an option the Printer does not offer, or a value above the level of its flag, with `result` `-19` before applying a mapping or sending anything to the firmware ([Job options](#job-options)).
5. Apply `filament_mapping`, if present, before the start ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)).
6. Send the start to the firmware, carrying out the job options, and answer once it was successfully sent. The answer does not wait for the start G-code, which may heat the bed and nozzle for minutes ([Firmware commands](03-message-envelope.md#firmware-commands)).

### `print.project_file`

```json
{
  "print": {
    "command": "project_file",
    "sequence_id": "20051",
    "param": "Metadata/plate_2.gcode",
    "file": "Cube.gcode.3mf",
    "filament_mapping": [
      { "filament_index": 0, "ams_id": 0, "slot_id": 2, "extruder_id": 0 },
      { "filament_index": 2, "ams_id": 255, "slot_id": 0, "extruder_id": 0 }
    ]
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"project_file"` |
| `sequence_id` | string | yes | Decimal digits. |
| `param` | string | yes | The plate to print, named by its G-code in the archive: `Metadata/plate_<N>.gcode`, `N` from 1. |
| `file` | string | yes | Path of the `.gcode.3mf` relative to `gcodes`; subdirectories are allowed. The Slicer strips a leading `/`. |
| `filament_mapping` | array of objects | no | Per-print filament-to-slot assignment, as on [`print.gcode_file`](#printgcode_file). |
| `timelapse`, `auto_bed_leveling`, `extrude_cali_flag`, `nozzle_offset_cali`, `pa_profile_mode`, `external_change_assist` | boolean, integer, string | no | Job options, each sent only when its flag offers it ([Job options](#job-options)). |

The command and its `param` are those of Bambu's printers. A Printer ignores Bambu's other fields, such as `url` and `ams_mapping`: the file is named by `file`, and the mapping is `filament_mapping`. While the job runs, the Printer reports the plate's `N` as `plate_idx` ([Job status](#job-status-in-printpush_status)).

### `print.gcode_file`

`print.gcode_file` starts a plain `.gcode`, the legacy form.

```json
{
  "print": {
    "command": "gcode_file",
    "sequence_id": "20052",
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
| `param` | string | yes | Path of the `.gcode` relative to `gcodes`; subdirectories are allowed. The Slicer strips a leading `/`. |
| `filament_mapping` | array of objects | no | Per-print filament-to-slot assignment ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)). Omitted when nothing is mapped. |
| `filament_mapping[].filament_index` | integer | yes | Position of the filament in the job's filament list (the `T<n>` number). Unused filaments are left out, never re-numbered. |
| `filament_mapping[].ams_id` | integer | yes | A unit id, 0–239, or tool n's spool holder, `255` − n, with `slot_id` `0` ([Slot identity](06-filament.md#slot-identity)). |
| `filament_mapping[].slot_id` | integer | yes | 0–63 |
| `filament_mapping[].extruder_id` | integer | when the slot reaches more than one tool | The tool that prints this filament, 0 to n − 1. Optional for a slot that reaches one tool, which then decides. Whenever it is present, the Printer refuses the start with `-19` if the slot cannot reach that tool. |
| `timelapse`, `auto_bed_leveling`, `extrude_cali_flag`, `nozzle_offset_cali`, `pa_profile_mode`, `external_change_assist` | boolean, integer, string | no | Job options, as on `print.project_file` ([Job options](#job-options)). |

### Job options

Both commands may carry job options: choices that apply to this print only, as a user makes them when sending it. Each is offered by a flag ([Capability flags](04-status-reporting.md#capability-flags)), and a client sends an option only when its flag offers it. A field left out means the Printer does as it would without the option: it records a timelapse or not by its standing setting, `ipcam.timelapse` ([Camera control commands](08-camera.md#camera-control-commands)), and runs its own start sequence for the rest.

| Field | Type | Values | Offered by |
|---|---|---|---|
| `timelapse` | boolean | `true` records a timelapse of this print and `false` records none, whatever `ipcam.timelapse` says | `support_timelapse` `true` |
| `auto_bed_leveling` | integer | `0` no bed leveling before this print, `1` level the bed, `2` the Printer decides, such as leveling only when a quick check finds the bed out of true | `support_bed_leveling` `1` or more; `2` only when it is `2` |
| `extrude_cali_flag` | integer | `0` no flow dynamics (pressure-advance) calibration before this print, `1` calibrate, `2` the Printer decides, such as leaving out a filament it calibrated recently | `support_pa_calibration` `1` or more; `2` only when it is `2` |
| `nozzle_offset_cali` | integer | `0` no nozzle offset calibration before this print, `1` calibrate, `2` the Printer decides | `support_nozzle_offset_calibration` `1` or more; `2` only when it is `2` |
| `pa_profile_mode` | string | `"shared"` uses one pressure-advance profile across tools that share a compatible material and nozzle type, while incompatible tools keep their own compatible profile; `"per_nozzle"` selects each nozzle's profile | `support_pa_profile_mode` `true` |
| `external_change_assist` | boolean | `true` asks for the Printer's external filament-change assistance for this print; `false` asks for none | `support_external_change_assist` `true` |

Automatic flow-dynamics calibration takes precedence over stored profile selection: when `extrude_cali_flag` `1` or `2` runs calibration for the print, its result is used for that print regardless of `pa_profile_mode`. An absent `pa_profile_mode` or `external_change_assist` keeps the Printer's existing behavior. The new options sit beside `filament_mapping`; they do not change the closed shape of `filament_mapping` entries. The options above use the values defined in this specification. How a Printer runs a step or leaves it out is its own; while a step runs, it reports it as a stage: `stg_cur` `1` for bed leveling, `8` for flow dynamics calibration and `39` for nozzle offset calibration ([Stage fields](04-status-reporting.md#stage-fields)). A Printer reports a flag at a level only when it can carry out every value that level offers on every job: one whose start sequence always levels the bed, and so cannot honour `auto_bed_leveling` `0`, does not report `support_bed_leveling`.

The Printer refuses a start that carries an option its flags do not offer, or a value above the level its flag reports, with `-19` before any side effect and starts nothing; an optional `reason` may name the option ([Reply](#reply)). Other vendor job fields, such as `bed_leveling`, `flow_cali`, `vibration_cali`, `layer_inspect`, `use_ams` and `bed_type`, are not OPCP job options, and a Printer ignores them.

```json
{"print":{"command":"project_file","sequence_id":"20131","param":"Metadata/plate_1.gcode","file":"Cube.gcode.3mf","timelapse":true,"auto_bed_leveling":2,"extrude_cali_flag":1}}
```

### Reply

The success reply means that the Printer checked the start and successfully sent it to the firmware:

```json
{"print":{"command":"project_file","sequence_id":"20051","result":0}}
```

```json
{"print":{"command":"project_file","sequence_id":"20051","result":-19,"reason":"cannot start a print while the printer is printing"}}
```

| Condition | `result` | Retry |
|---|---|---|
| `file` or `param` missing or empty | -19 | no |
| Name escapes the root, is a dotfile, or contains a character the Printer may refuse ([The `gcodes` root](#the-gcodes-root)) | -19 | no |
| File not in the `gcodes` root, or staging/extraction failed | -19 | no |
| `print.project_file` for a file that is not a `.gcode.3mf`, or a plate the archive holds no G-code for | -19 | no |
| `print.gcode_file` for a `.gcode.3mf` | -19 | no |
| A job is in progress: `gcode_state` `PREPARE`, `RUNNING`, `PAUSE` or `SLICING` | -19 | no |
| `upgrade_state.consistency_request` is `true`: components need repair before printing ([Firmware update state](04-status-reporting.md#firmware-update-state)) | -19 | no |
| Mapping invalid, or not supported by the Printer | -19 | no |
| A job option the Printer does not offer, or a value above the level of its flag ([Job options](#job-options)) | -19 | no |
| Print state unknown | -4 | yes, once `print.push_status` shows the state |
| The start could not be sent to the firmware, or its mapping could not be applied first | -4 | only when the cause is transient |
| The firmware is not connected | -6020 | yes, after reconnect |
| Command not supported | -19 (`reason: "unsupported command"`) | no |

A start that the firmware refuses after the reply gets no further message: the job does not appear in status ([Outcome after the reply](03-message-envelope.md#outcome-after-the-reply)).

A start that the firmware refuses MUST NOT change a job that is running or whose start was sent before it: that job keeps its G-code, its filament mapping, its job options and what status reports about it. This matters when two starts are sent while the firmware is still busy with a script. Status shows no job yet, so the Printer sends both, and the firmware runs the first and refuses the second. A Printer that cannot keep this rule refuses the second start itself with `-19`.

The Slicer does not wait for the reply and never sends a start again on its own: the Retry column tells a client that reads the reply, or its user, whether a new start can succeed. Progress after the start is visible only through `print.push_status` ([Job status](#job-status-in-printpush_status)), so a Printer MUST reflect a started print in its status promptly.

## Job status in `print.push_status`

The status chapter owns the full [field registry](04-status-reporting.md#field-registry). Job state and details are flat fields of `print`: `gcode_state` is the only job-state representation, and fields such as `subtask_name`, `gcode_file`, `print_percent`, `print_remain_time`, `layer_num` and `total_layer_num` carry details. There is no nested `job` object or `job_state` field. These fields are the ones that show a job's life:

| Field | Type | Description |
|---|---|---|
| `gcode_state` | string | `IDLE`, `PREPARE`, `RUNNING`, `PAUSE`, `FINISH`, `FAILED`, `SLICING` |
| `print_percent` | integer (or string of digits) | 0–100 |
| `print_remain_time` | integer (or numeric string) | Minutes |
| `subtask_name` | string | Name of the printing file, shown verbatim as the task name |
| `gcode_file` | string | Path of the printing file |
| `plate_idx` | integer or numeric string | The plate of a `print.project_file` job |
| `layer_num`, `total_layer_num` | integer | Current and total layer |
| `print_error` | integer | The fault's positive code on a print fault, and the cancel code `0x0300400C` after a cancel ([Print state machine](04-status-reporting.md#print-state-machine)) |
| `gcode_file_prepare_percent` | string | Optional progress while the Printer prepares the job. The Slicer reads it only as a string (`"42"`); a JSON number makes it throw while parsing the report, so it MUST NOT be sent as a number. Read while `gcode_state` is `PREPARE`. |

`gcode_file` names the file the job runs. It SHOULD be the path, relative to the `gcodes` root, of the file the job was started from, not a private staging copy, so that a client finds that file in [the list](#listing-a-directory), in [`files.metadata`](#file-metadata) and in the [download](#downloading-a-file). `subtask_name` SHOULD be that file's name. For a `print.project_file` job, that file is the `.gcode.3mf`, and `plate_idx` is the plate it prints. A client fetches the job's picture from `thumbnail_url` ([Job and progress](04-status-reporting.md#job-and-progress)), not by `gcode_file`.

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
| `pause` | Pause the running job | Success once the pause was successfully sent to the firmware | `gcode_state` → `PAUSE` |
| `resume` | Resume a paused job | Success once the resume was successfully sent to the firmware | `gcode_state` → `RUNNING` |
| `stop` | Cancel the running or paused job | Success once the cancel was successfully sent to the firmware | `gcode_state` → `FAILED` |

Which command acts in which `gcode_state`, and what the Printer replies:

| `gcode_state` | `pause` | `resume` | `stop` |
|---|---|---|---|
| `RUNNING` | Pauses: success, then `PAUSE` | Nothing to act on | Cancels: success, then `FAILED` |
| `PAUSE` | Nothing to act on | Resumes: success, then `RUNNING` | Cancels: success, then `FAILED` |
| `IDLE`, `FINISH`, `FAILED` | Nothing to act on | Nothing to act on | Nothing to act on |

The reply comes before the status change: send the reply, then the status report with the new `gcode_state` when the firmware has finished the action, which can take minutes for a resume that reheats the nozzle ([Firmware commands](03-message-envelope.md#firmware-commands)). Where the firmware refuses or fails the action, `gcode_state` does not change. These are action commands: the Printer MUST NOT repeat them on its own, and the Slicer does not retry them. The rule for repeated requests is in [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency).

*Nothing to act on* (pause outside `RUNNING`, resume outside `PAUSE`, stop with no job running or paused): the command MUST leave the job and the state unchanged, and MUST NOT change what a later command does. It SHOULD be answered `result -19` with a `reason`, since nothing ran ([Input validation](11-security.md#input-validation-and-path-confinement)). The Slicer never reads the reply, so a Printer that answers `success` still interoperates.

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
| `param` | string | no | `""`, or `"reserve"` when sent to handle a device error. |
| `err` | string | no | Device error code as a decimal string ([Value conventions](03-message-envelope.md#value-conventions)) when sent to handle a device error (`resume`, `stop`). |
| `sequence_id` | string | yes | Decimal digits |
| `job_id` | string | no | Sent with `resume` and `stop` after a device error, as status `job_id` or `""` ([Error dialog](05-commands.md#error-dialog)); ignore it. |

```json
{"print":{"command":"pause","sequence_id":"20017","result":0}}
```

Clients can send these commands in any state.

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

## Timelapse

Timelapse is a Printer-side feature. Neither start command carries a timelapse flag. A Printer keeps the videos it records in the `timelapse` root, which a client reads with `files.list`, `files.metadata` and the download, and from which it deletes a video with `files.delete` ([File commands and transfers](#file-commands-and-transfers)).

| Interaction | Wire | Notes |
|---|---|---|
| Enable or disable recording | `{"camera":{"command":"ipcam_timelapse","sequence_id":"20021","control":"enable"}}` | `control` is `enable` or `disable`; a client sends it only while `support_timelapse` is `true` (manifest or status). The Printer replies with `result` `0` and reports the setting as `ipcam.timelapse` (`"enable"`/`"disable"`) in `push_status`. The success reply MAY echo `control` ([Reply fields](03-message-envelope.md#reply-fields)). |
| List videos | `{"files":{"command":"list","sequence_id":"20022","root":"timelapse","path":""}}` | Videos are files in the `timelapse` root. A video there SHOULD be an MP4 file with H.264 video: clients play a fetched video as `video/mp4`. The list gives the videos only: a video's picture is not an entry of its own. |
| Fetch a video | `GET /files/download?root=timelapse&path=…` | Served as `video/mp4`. With ranges, a player streams the video while it downloads ([Downloading a file](#downloading-a-file)). |
| A video's picture | `GET /files/download?root=timelapse&path=…&part=thumbnail` | The `<name>.jpg` stored beside `<name>.mp4`; `204` when there is none. |
| Delete a video | `{"files":{"command":"delete","sequence_id":"20023","root":"timelapse","path":"2026-12-10_cube.mp4"}}` | The Printer deletes the video and its picture, then replies with `result` `0` and `path`. A `path` that names a picture or a directory answers `-19`, and so does a video the Printer is still recording, with `reason: "the video is being recorded"`. A Printer that reports `device.cam.tl_free_kb` then reports the room the delete freed ([Timelapse storage](08-camera.md#timelapse-storage)). |

Before a print while recording is on, a client may check that the timelapse storage has room for the print's video, and have the Printer delete its oldest videos to make room. [Timelapse storage](08-camera.md#timelapse-storage) gives the two commands, `camera.ipcam_get_media_info` and `camera.ipcam_delete_oldest_timelapse`, and the `device.cam` fields that report the room.

## Implementation checklist

- [ ] Serve the byte transfers on the LAN session port, each behind the access code as `X-Api-Key`: the download, and the upload with its commit.
- [ ] Report `sdcard: true` in every full `print.push_status` snapshot (and in a diff when it changes) while storage is usable, and `support_send_to_sd: true` in `push_status` or the capability flags.
- [ ] Answer `files.space` with `free_bytes` as a nonnegative integer.
- [ ] Take an upload in three requests: create, a `PUT` of exactly `size` bytes, commit. Accept at least 1 GiB, store the file atomically at the commit, replacing an existing file, answer `201` only once it is in place, and answer a repeated commit with the upload's outcome.
- [ ] Accept and keep or quietly clean up `verify_job.gcode`.
- [ ] Treat `support_remote_file_transfer` and `support_model_download` only as availability flags, with no credentials, endpoints or new commands, and no changes to existing transfer or authentication rules. Report `device.storage.print_medium` with `support_internal_storage_print` and `device.storage.removable_state` (`absent`, `ready`, `error`, `read_only` or `unknown`) separately from `sdcard`, free space and timelapse storage rules, keeping `sdcard` the authoritative usability gate.
- [ ] Implement `print.project_file` and `print.gcode_file`: confine `file` and `param` to `gcodes` (no escape, no dotfile, refusing a name only for a control character, whitespace, `;`, `#`, `*` or `\`), answer `result -19` for a missing file, refuse while a job is in progress (`PREPARE`, `RUNNING`, `PAUSE`, `SLICING`), while `upgrade_state.consistency_request` is `true`, while `upgrade_state.force_upgrade` is `true`, or while an update is in progress (`dis_state` `2` or an in-progress `status`), let no start that the firmware refuses change another job, print the plate `print.project_file` names and refuse a `.gcode.3mf` on `print.gcode_file`, apply an optional `filament_mapping`, send the start to the firmware, and reply once it was successfully sent.
- [ ] Carry out each job option whose flag you report, report each step as its stage, and refuse a start that carries an option you do not offer with `-19` before side effects; carry out `pa_profile_mode` (`shared`/`per_nozzle`, with `shared` scoped to compatible material and nozzle types and automatic flow-dynamics calibration taking precedence) and `external_change_assist` only under `support_pa_profile_mode` and `support_external_change_assist`, keep absent options at existing behavior, and keep `filament_mapping` entries closed and unchanged.
- [ ] Reflect the started job in `push_status` using flat fields (`gcode_state`, `subtask_name`, `gcode_file`, `print_percent`, `print_remain_time`, `layer_num`, `total_layer_num`, `plate_idx`) and move to `FINISH`/`FAILED` at the end; never send a nested `job` object or `job_state`. Report as `gcode_file` the path, relative to the `gcodes` root, of the file the job started from, as `subtask_name` that file's name, and for a `print.project_file` job the plate's `N` as `plate_idx`.
- [ ] Implement `print.pause`, `print.resume` and `print.stop` with `PAUSE`, `RUNNING` and `FAILED` status effects; answer a command that has nothing to act on `result -19` and let it affect nothing, and never replay cached replies across sessions.
- [ ] Answer `files.list` with one directory level, filtered, sorted and from `offset` as the request asks, within 56 KiB for the whole reply, with `total`, and with `truncated` when entries were left out, answer `files.metadata`, and answer `files.delete` in the `gcodes` and the `timelapse` root, deleting a video with its picture, with no host path in a `reason` or an error `message`.
- [ ] Optional, when you report `support_files_batch` `true`: take `paths` on `files.metadata` (1 to 20 entries) and `files.delete` (1 to 50), each entry at most 512 characters and confined as a `path` is, and handle the entries in order. Answer `files.metadata` with an entry in `results` for each entry of `paths` you handled, as sent, a repeated entry each time it appears, and the tail you did not reach within 10 s or 64 KiB in `deferred`. Answer `files.delete` with every entry not known to be deleted in `failed`, as sent, and count a file already gone as deleted; reply within the 10 s reply time, starting no entry once too little of it is left, answer `-4`, or the `result` of an earlier entry that failed, with every entry not finished in `failed`, and start no entry after you reply. Shorten `reason` or leave it out, never `failed`, to stay under 64 KiB. Refuse both `path` and `paths`, `paths` out of range, a malformed entry, or entries over 48 KiB together as JSON strings (`"paths too long"`) with `-19` before you touch a file, without `results` or `failed`.
- [ ] Serve downloads from the `gcodes` and `timelapse` roots with `Range`, `ETag` and `If-Range`; with `part=thumbnail`, serve the file's picture (a QOI image converted to PNG), and `204` when it has none.
- [ ] Keep every reply under 64 KiB, and keep the MQTT session serviced during long downloads and uploads.
- [ ] Optional: `files.move`, `files.mkdir` and `files.rmdir` (`-19` without them), timelapses (`support_timelapse`), with `camera.ipcam_timelapse` and the videos in the `timelapse` root, listed without their pictures, and `gcode_file_prepare_percent` with `PREPARE` while the job is prepared.
