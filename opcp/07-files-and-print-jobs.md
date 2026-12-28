# Files and print jobs

Part of the [Orca Printing Communication Protocol](README.md) specification.

A Client prints over the LAN by storing a sliced file on the Printer and starting it. The commands travel on the LAN session like every other command ([Message envelope](03-message-envelope.md)); a file's bytes travel over HTTP ([File commands and transfers](#file-commands-and-transfers)).

This chapter defines the Printer's storage, the file commands of the `files` namespace, the HTTP byte transfers, the two commands that start a print, the job's status, job control, and timelapse videos. The storage, the file commands, the download, the upload and the print starts belong to level 4, job control to level 3 ([What a printer has to implement](README.md#what-a-printer-has-to-implement)). The read of a [file of the current project](#files-of-the-current-project) belongs with [`print.skip_objects`](05-commands.md#printskip_objects), outside the levels.

## A LAN print job

A print is an upload followed by a start:

1. **Upload.** `POST /files/uploads`, a `PUT` of the bytes to its `upload_url`, and the commit, which puts the file in place ([Uploading a file](#uploading-a-file)).
2. **Start.** [`print.project_file`](#printproject_file) names the stored `.gcode.3mf` and its plate, or [`print.gcode_file`](#printgcode_file) names a stored `.gcode` ([Starting a print](#starting-a-print)).
3. **Report.** `print.push_status` shows the job until it ends ([Job status](#job-status-in-printpush_status)).

An upload without a start only stores the file, and a start can name any file already stored. `files.space` gives the free space ([Free space](#free-space)), and status `sdcard` says whether the storage is usable ([Storage state](#storage-state-in-printpush_status)).

### LAN print sequence

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: MQTT files.space
    Printer-->>Client: files.space result 0, free_bytes
    Client->>Printer: POST /files/uploads {root, path: Cube.gcode.3mf, size} (X-Api-Key)
    Printer-->>Client: 200 {upload_id, upload_url, expires_at}
    Client->>Printer: PUT upload_url (the sliced project), then POST …/commit
    Printer-->>Client: 201 {path, size}
    Client->>Printer: MQTT print.project_file file=Cube.gcode.3mf param=Metadata/plate_1.gcode sequence_id=20051
    Printer-->>Client: MQTT {"print":{"command":"project_file","sequence_id":"20051","result":0}}
    Printer-->>Client: print.push_status gcode_state=RUNNING, subtask_name, print_percent…
    Printer-->>Client: print.push_status gcode_state=FINISH
```

### Connectivity check upload

`verify_job.gcode` in the `gcodes` root is the name of a small test file, uploaded with the requests of [Uploading a file](#uploading-a-file) to check that an upload reaches the Printer. A Printer MUST accept it as it accepts any upload. It MAY leave `verify_job.gcode` out of its `files.list` replies, and MAY delete it once it has answered the commit.

## Printer storage

### The `gcodes` root

The Printer's files are in roots, and a path is relative to the root that its request names. A Printer that implements level 4 has the `gcodes` root, its print storage: the `file` of `print.project_file` and the `param` of `print.gcode_file` are paths in it. A Printer that records timelapse videos also has the `timelapse` root ([Timelapse](#timelapse)). [File commands and transfers](#file-commands-and-transfers) says which root each request takes. A leading `/` of a path is ignored: `/Cube.gcode` names the same file as `Cube.gcode`.

A Printer MUST confine every path that a Client sends to its root:

- It never resolves a path outside the root. A path whose `..` segments would leave the root, or that is still absolute after the leading `/` is removed, such as `//etc`, is either refused or resolved to a path inside the root, which a reply then names. A symbolic link that points outside the root is not followed.
- It refuses the path `.` and a path that contains NUL, CR or LF. It refuses an empty path everywhere but on `files.list` ([Listing a directory](#listing-a-directory)).

A Printer MUST refuse to start a print from a file whose base name starts with `.`. It MAY refuse, with `-19`, to start a file whose path contains a control character, whitespace, `;`, `#`, `*` or `\`, which some firmware does not take in a file name. It MUST be able to start a file under every other path that the confinement rules accept.

### File types

| Type | Started with |
|---|---|
| `.gcode.3mf` (sliced project) | [`print.project_file`](#printproject_file) |
| `.gcode` (plain G-code) | [`print.gcode_file`](#printgcode_file) |
| `.3mf` (unsliced project) | No start: it holds no plate's G-code, and a Printer answers a start of one `-19` |
| Anything else | No start is defined |

An upload stores a file of any type, under whatever path it names within the [confinement rules](#the-gcodes-root).

A `.gcode.3mf` is a sliced project: a 3MF file, which is a ZIP archive. It holds the G-code of each sliced plate as `Metadata/plate_<N>.gcode`, `N` counting the project's plates from 1. Beside the G-code the archive can hold the plate's picture, `Metadata/plate_<N>.png`, and the project's `Metadata/slice_info.config` ([Objects of a job](#objects-of-a-job)). A plate keeps its number when others are left out, so a project sliced from plate 3 alone holds `Metadata/plate_3.gcode`.

### Objects of a job

`Metadata/slice_info.config` of a `.gcode.3mf` lists the objects of each plate. Each `plate` element names its plate in the `index` metadata entry, the `N` of `Metadata/plate_<N>.gcode`, and holds one `object` element for each object copy on the plate:

```xml
<plate>
  <metadata key="index" value="2"/>
  <metadata key="label_object_enabled" value="true"/>
  <object identify_id="148" name="Cube_id_0_copy_0" skipped="false"/>
  <object identify_id="151" name="Vase_id_1_copy_0" skipped="false"/>
</plate>
```

- `identify_id` is the object's id on the wire: [`print.skip_objects`](05-commands.md#printskip_objects) names the objects to skip by it, and status `s_obj` reports the skipped ones by it ([Fields defined in other chapters](04-status-reporting.md#fields-defined-in-other-chapters)).
- `label_object_enabled` `true` says that the plate's G-code labels each object, so that its moves can be skipped. Any other plate has no objects to skip, and can leave out its `object` elements.
- `name` is the label that the plate's G-code gives the object. G-code that labels its objects by id carries the object's `identify_id` instead.

The project can also hold `Metadata/pick_<N>.png`, a picture of plate `N` from above in which each object copy is one flat colour whose red, green and blue bytes are its `identify_id`, lowest byte in red, so that a point of the picture gives the object at that place.

[`GET /files/project_file`](#files-of-the-current-project) serves both files from the project that the current job was started from. A plain `.gcode` lists no objects, so a job started with `print.gcode_file` has none to skip.

### Storage state in `print.push_status`

The first two `push_status` fields below say whether the Printer can take a file. The third describes the removable storage. **Required** uses the values of the [field registry](04-status-reporting.md#field-registry).

| Field | Type | Required | Description |
|---|---|---|---|
| `sdcard` | boolean | print | The `gcodes` root is present and usable ([Storage and status-level capability flags](04-status-reporting.md#storage-and-status-level-capability-flags)) |
| `support_send_to_sd` | boolean | print | The Printer accepts files sent to its storage ([Capability flags](04-status-reporting.md#capability-flags)) |
| `device.storage.removable_state` | string | no | The state of the removable storage ([Device hardware, power and links](04-status-reporting.md#device-hardware-power-and-links)) |

A Printer that implements level 4 MUST report `support_send_to_sd` `true`. Free space is not part of the status: `files.space` gives it ([Free space](#free-space)).

## File commands and transfers

A Client reads and changes the Printer's storage with commands in the `files` namespace, sent on the LAN session like every other command. Only a file's bytes travel over HTTP, in three byte transfers: the download, which also serves a file's picture, the read of a file of the current job's project, and the upload.

| Operation | Wire | Answer | Level 4 |
|---|---|---|---|
| Free space | `files.space` | `free_bytes` ([Free space](#free-space)) | Required |
| List a directory, sorted, filtered and a page at a time | `files.list` | `root`, `path`, `entries[]`, `total`, `truncated` ([Listing a directory](#listing-a-directory)) | Required |
| A file's metadata | `files.metadata` | `path`, `size`, `modified`, and where the file gives them `estimated_time`, `filament_total`, `filament_weight_total`, `bed_temp`, `nozzle_temp` and `plates` ([File metadata](#file-metadata)) | Required |
| The metadata of several files | `files.metadata` with `paths` | `results[]`, and `deferred` for the files not reached ([Metadata of several files](#metadata-of-several-files)) | Required with `support_files_batch` ([Capability flags](04-status-reporting.md#capability-flags)) |
| Delete a file | `files.delete` | `path` ([Deleting and moving files](#deleting-and-moving-files)) | Required |
| Delete several files | `files.delete` with `paths` | `failed` when files are not known to be deleted ([Deleting several files](#deleting-several-files)) | Required with `support_files_batch` |
| Rename or move a file or a directory, create or remove a directory | `files.move`, `files.mkdir`, `files.rmdir` | `path`, and `to` for `files.move` ([Deleting and moving files](#deleting-and-moving-files)) | Optional |
| Download a file or its picture | `GET /files/download?root&path`, optionally `&part=thumbnail` | The file's bytes, or its picture ([Downloading a file](#downloading-a-file)) | Required |
| Read a file of the current job's project | `GET /files/project_file?file_rel_path` | The file's bytes ([Files of the current project](#files-of-the-current-project)) | [Outside the levels](05-commands.md#commands-outside-the-levels): required with `support_skip_objects` |
| Upload a file | `POST /files/uploads`, then a `PUT` to its `upload_url` and `POST /files/uploads/{upload_id}/commit` | `200 {upload_id, upload_url, expires_at}`, then `201 {path, size}` at the commit ([Uploading a file](#uploading-a-file)) | Required |

A Printer that implements level 4 MUST answer `files.space`, `files.list`, `files.metadata` and `files.delete`, and MUST serve the download and the upload. It MAY implement `files.move`, `files.mkdir` and `files.rmdir`. It MAY take several files in one `files.metadata` or `files.delete`, and reports `support_files_batch` `true` when it does.

**File commands.** A file command is a request in the `files` namespace, answered like every command ([Reply fields](03-message-envelope.md#reply-fields)).

- **Root.** `root` names the root, and is `gcodes` when a command leaves it out. `files.list`, `files.metadata`, `files.delete` and the download take the `gcodes` and the `timelapse` root. `files.move`, `files.mkdir`, `files.rmdir` and an upload take only `gcodes`: the Printer MUST refuse one that names another root.
- **Path.** Every command but `files.space` takes a `path` relative to the root, under the [confinement rules](#the-gcodes-root).
- **Several files.** On a Printer that reports `support_files_batch` `true`, `files.metadata` and `files.delete` name either one file in `path` or several in `paths`, never both. Each entry of `paths` is confined as a `path` is ([Metadata of several files](#metadata-of-several-files), [Deleting several files](#deleting-several-files)). A Printer that does not report the flag does not know `paths`: it refuses a request without `path` with `-19`, and handles one with both as a request for `path`.
- **Paths in a reply.** A `path` or `to` in a reply, and the `path` that an upload's commit answers, names the file as the Printer resolved it: relative to the root, without a leading `/`, as [the list](#listing-a-directory) gives it. A request for `/Cube.gcode` is answered with `Cube.gcode`. An entry of `paths` is the exception: `results`, `failed` and `deferred` repeat it exactly as sent, so that a reply can be matched to its request.
- **Outcome.** The Printer MUST send a success reply with `result` `0` and the fields that the command's section gives. A failure reply carries a negative `result` from the table below and, optionally, a `reason` ([Error model](03-message-envelope.md#error-model)).

| Condition | `result` | `reason`, for example |
|---|---|---|
| A required field missing or empty, or a field of the wrong type | `-19` | `"path is required"`, `"to is required"` |
| Both `path` and `paths`, on a Printer that reports `support_files_batch` `true` | `-19` | `"send path or paths, not both"` |
| `paths` empty or with more entries than its command takes, or an entry that is not a non-empty string of at most 512 Unicode code points | `-19` | `"paths must hold 1 to 50 entries"`, `"paths must hold 1 to 20 entries"` |
| Entries of `paths` that come to more than 48 KiB together, written as JSON strings the way the Printer's replies write them | `-19` | `"paths too long"` |
| A `root` other than `gcodes` or `timelapse` | `-19` | `"root must be gcodes or timelapse"` |
| `files.move`, `files.mkdir` or `files.rmdir` with a `root` other than `gcodes` | `-19` | `"only the gcodes root is writable"` |
| A path the [confinement rules](#the-gcodes-root) refuse | `-19` | `"path leaves the root"` |
| No such file or directory, or a request that breaks a rule of its command | `-19` | `"no such file"`, `"directory not empty"` |
| A write the Printer refuses while a job is loaded | `-19` | `"a job is loaded"` |
| Deleting a video the Printer is still recording | `-19` | `"the video is being recorded"` |
| An optional command the Printer does not implement | `-19` | |
| Storage failed: an I/O error, full storage, or free space it cannot determine | `-4` | `"storage is not readable"` |

The `reason` texts are examples ([Error model](03-message-envelope.md#error-model)).

A Printer that reports `support_files_batch` `true` MUST refuse a request with `paths` as a whole, with `-19`, for a missing or malformed field, for a bad `root`, for `path` and `paths` together, for `paths` with too few or too many entries or too long in all, and for a single entry that is empty, too long or not a string: it reads or deletes nothing, and the reply carries neither `results` nor `failed`. Any other failure of one file fails its entry alone, as [Metadata of several files](#metadata-of-several-files) and [Deleting several files](#deleting-several-files) give.

**Byte transfers.** A byte transfer is an HTTP request. The Printer MUST serve its byte transfers on the host and port of its LAN session, over `http`. A byte transfer needs no MQTT session: the access code in the request authorises it.

A Client MUST send `X-Api-Key` with the Printer's access code on every byte transfer, for a file and for a picture alike. The Printer MUST reject a request whose code is missing, empty or incorrect, whatever address it comes from. The Printer MUST NOT answer a byte transfer with a redirect, and a Client MUST NOT follow one with the access code. Without TLS the access code and the files cross the network in clear ([Trust model](11-security.md#trust-model)).

A Printer answers a byte transfer that fails with an HTTP status and a JSON body that holds an `error` object, which can be empty:

```http
HTTP/1.1 404 Not Found
Content-Type: application/json

{"error":{}}
```

The HTTP status alone is the outcome of the request.

| `error` field | Type | Required | Description |
|---|---|---|---|
| `code` | integer | no | The device condition that caused the failure, in the layout of [Device conditions](14-error-identifiers.md#device-conditions); left out when no device condition caused it. It is neither an HTTP status nor a command `result`. |
| `message` | string | no | Explains the failure to a person ([Codes and explanatory text](14-error-identifiers.md#codes-and-explanatory-text)). The Printer MUST NOT put an absolute path on its host in it. |

For example, a `503` caused by unusable storage can carry `{"error":{"code":83904516}}`, the condition `0x05004804`; the same status caused only by another transfer in progress carries no `code`.

| Status | Meaning |
|---|---|
| `400` | A bad root or path, a missing or empty `file_rel_path`, a malformed body, or an upload outside the `gcodes` root |
| `401` | The access code is missing or wrong |
| `403` | A refused host or origin ([Topic and endpoint permissions](11-security.md#topic-and-endpoint-permissions)) |
| `404` | No such file, or no such upload |
| `409` | An upload the Printer refuses while a job is loaded; a commit before the Printer holds all the bytes; a `PUT` to an upload already committed; or a request for a project file while no job started with `print.project_file` is current |
| `410` | At a commit: the upload failed or expired |
| `413` | A file larger than the Printer accepts |
| `416` | A range outside the file |
| `429` | Too many failed authentication attempts |
| `503` | The Printer cannot serve the transfer now: it is busy with another transfer, or its storage is unavailable. `Retry-After`, when present, says when to try again |
| `507` | Storage full |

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

`free_bytes` is nonnegative and representable as an unsigned 64-bit integer. The value is advisory: it reserves nothing, and an upload can still fail with `507`. The Printer MUST fail the command with `result` `-4` if it cannot determine the free space.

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
| `filter` | string | no | A regular expression in [RE2 syntax](https://github.com/google/re2/wiki/Syntax), at most 256 Unicode code points, that a file's `name` must match to be listed. Omitted or empty: every file |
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
| `root`, `path` | string | yes | The listed directory: its root, and its path as the Printer resolved it ([File commands and transfers](#file-commands-and-transfers)) |
| `entries` | array | yes | One directory level, never recursive, in the order the request asks for (below) |
| `entries[].name` | string | yes | Base name |
| `entries[].path` | string | yes | Path relative to the root, used in later commands and transfers |
| `entries[].is_dir` | boolean | yes | `true` for a directory |
| `entries[].size` | integer | yes | Bytes. For a directory the value has no meaning in this protocol |
| `entries[].modified` | number | yes | Unix seconds; a fraction is allowed |
| `total` | integer | yes | How many entries the directory holds after the filter, directories included: the length of the whole sorted list that `offset` counts into |
| `truncated` | boolean | yes | `true` when entries that follow the last one in `entries` were left out to fit the reply |

The Printer MUST list one directory level, filtered, sorted and paged as the request asks, in three steps:

1. **Filter.** The `filter` applies to files only: every directory stays, and so does each file whose `name` the `filter` matches. The pattern matches anywhere in the name unless it uses `^` or `$`, and is case-sensitive unless it begins with `(?i)`.
2. **Sort.** Directories come first, then files, each group sorted by `sort` in `order`. `name` compares names character by character by Unicode code point, with the ASCII letters `A` to `Z` read as `a` to `z`, and orders two names that differ only in such letters by code point. `modified` and `size` compare those fields, and order entries with equal values by name, ascending.
3. **Page.** It skips the first `offset` entries and returns the ones that follow, as many as fit.

A Printer MAY leave a file or a directory whose base name starts with `.` out of the list; `total` then does not count it.

The Printer MUST keep the whole serialized reply within 56 KiB, a tighter limit than the general one ([Size limits](03-message-envelope.md#size-limits)). It ends `entries` where the next entry would take the reply past that limit, and sets `truncated` `true`. The same request with `offset` raised by the number of entries received gives the entries left out. Each request reads the directory as it is at that moment, so when files are added or removed between two requests, the next page can repeat or miss an entry. An `offset` at or past `total` is no error: the reply carries no entries.

```json
{"files":{"command":"list","sequence_id":"20072","root":"gcodes","path":"","sort":"modified","order":"desc","filter":"(?i)benchy","offset":0}}
```

This request asks for the newest files first, of those whose names contain `benchy` in any case, and the directories.

A `path` that names a file, not a directory, fails with `-19`, and so does an `offset` that is negative or a fraction. The Printer MUST answer `-19` to a `sort` or an `order` the table does not give, and to a `filter` that is not valid RE2 syntax or is too long.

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
| `estimated_time` | integer | no | The estimated printing time, in seconds |
| `filament_total` | number | no | Millimetres of filament |
| `filament_weight_total` | number | no | Grams |
| `bed_temp`, `nozzle_temp` | integer | no | First-layer temperatures, °C |
| `plates` | array of integer | for a `.gcode.3mf` | The plates the archive holds G-code for: the `N` of each `Metadata/plate_<N>.gcode`, in ascending order. [`print.project_file`](#printproject_file) starts one of them |

The printing time, the filament figures and the temperatures come from the file's G-code, which states them in comments: the estimated printing time, `filament used [mm]`, `filament used [g]` and the first-layer temperatures. For a `.gcode.3mf` this is the G-code of the first plate in `plates`. A Printer leaves out a value the file does not state. A `path` that names a directory fails with `-19`. A Printer that reports `support_files_batch` `true` also gives the metadata of several files in one reply ([Metadata of several files](#metadata-of-several-files)).

### Metadata of several files

A Printer that reports `support_files_batch` `true` ([Capability flags](04-status-reporting.md#capability-flags)) MUST answer one `files.metadata` for several files, named in `paths` instead of `path`, as this section says. `paths` is gated on that flag ([Command gating](04-status-reporting.md#command-gating)).

```json
{"files":{"command":"metadata","sequence_id":"20073","root":"gcodes","paths":["Cube.gcode","box.gcode.3mf","gone.gcode","big.gcode.3mf"]}}
```

| Request field | Type | Required | Description |
|---|---|---|---|
| `root` | string | no | `gcodes` (default) or `timelapse` |
| `paths` | array of string | yes | 1 to 20 files' paths relative to the root, as the list gives them, each confined as a `path` is ([The `gcodes` root](#the-gcodes-root)) and within the length limits of [File commands and transfers](#file-commands-and-transfers) |

```json
{"files":{"command":"metadata","sequence_id":"20073","result":-19,"results":[{"path":"Cube.gcode","result":0,"size":1834512,"modified":1763012345,"estimated_time":3725,"filament_total":10500.5,"filament_weight_total":31.6,"bed_temp":60,"nozzle_temp":220},{"path":"box.gcode.3mf","result":0,"size":4021337,"modified":1763019000,"estimated_time":5400,"plates":[1,2]},{"path":"gone.gcode","result":-19,"reason":"no such file"}],"deferred":["big.gcode.3mf"]}}
```

| Reply field | Type | Required | Description |
|---|---|---|---|
| `results` | array of object | yes, except in a refusal of the whole request | One entry for each entry of `paths` the Printer handled, in the order of `paths` |
| `results[].path` | string | yes | The entry of `paths`, exactly as sent |
| `results[].result` | integer | yes | `0`, or `-19` or `-4` with the meaning each has for a single `files.metadata` |
| `results[].reason` | string | no | Why the file failed, for people |
| `results[].size`, `results[].modified`, `results[].estimated_time`, `results[].filament_total`, `results[].filament_weight_total`, `results[].bed_temp`, `results[].nozzle_temp`, `results[].plates` | as for one file | as for one file, when `result` is `0` | The file's metadata, as in the reply for one file ([File metadata](#file-metadata)) |
| `deferred` | array of string | when an entry was not reached | The entries of `paths` the Printer did not reach, exactly as sent, in the order of `paths`; left out when empty |

- The Printer handles each entry of `paths` under the rules of a single `files.metadata`: a value the file does not state is left out. A file that does not exist fails its entry with `-19`, and so do a directory and a path the [confinement rules](#the-gcodes-root) refuse. An entry repeated in `paths` is handled, and has an entry in `results`, each time it appears.
- It stops before an entry when going on would pass the reply time ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)) or the size limit of a reply ([Size limits](03-message-envelope.md#size-limits)), and lists the entries it did not reach in `deferred`. They are always the tail of `paths`, so `results` then `deferred` give back every entry of `paths`. The Printer handles at least the first entry.
- `result` is `0` when every entry of `results` has `result` `0`; the deferred files do not count. Otherwise it is the `result` of the first entry that failed, and the reply still carries `results`, and `deferred` when an entry was not reached.
- A request that is refused whole ([File commands and transfers](#file-commands-and-transfers)) reads nothing, and its reply carries neither `results` nor `deferred`.

### Deleting and moving files

Delete a file:

```json
{"files":{"command":"delete","sequence_id":"20064","root":"gcodes","path":"Cube.gcode"}}
```

```json
{"files":{"command":"delete","sequence_id":"20064","result":0,"path":"Cube.gcode"}}
```

Rename or move:

```json
{"files":{"command":"move","sequence_id":"20065","root":"gcodes","path":"Cube.gcode","to":"archive/Cube.gcode"}}
```

```json
{"files":{"command":"move","sequence_id":"20065","result":0,"path":"Cube.gcode","to":"archive/Cube.gcode"}}
```

Create a directory:

```json
{"files":{"command":"mkdir","sequence_id":"20066","root":"gcodes","path":"archive/2026"}}
```

```json
{"files":{"command":"mkdir","sequence_id":"20066","result":0,"path":"archive/2026"}}
```

Remove an empty directory:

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

| Command | Reply fields | Description |
|---|---|---|
| `files.delete` | `path` | Delete one regular file. A directory fails, and so does a file that does not exist. In the `timelapse` root the file is a video: the Printer MUST delete the video's picture with it, and MUST answer `-19` for a video it is still recording and, where it keeps the pictures as files in the root, for the path of a picture ([Timelapse](#timelapse)). |
| `files.move` | `path`, `to` | Rename or move a file or a directory inside the root; `to` is its whole new path, name included. The Printer MUST refuse a move whose destination already exists or whose destination's parent directory does not. A directory cannot move into itself. |
| `files.mkdir` | `path` | Create a directory, with any missing parents. An existing directory is a success; a file at the path, or in place of a parent, fails. |
| `files.rmdir` | `path` | Remove one empty directory. A regular file, a directory that is not empty, and the root itself fail. |

`files.move`, `files.mkdir` and `files.rmdir` are optional. The success reply to a request with `path` gives `path`, and for `files.move` `to`, in the resolved form that [File commands and transfers](#file-commands-and-transfers) describes. That section's table gives the `result` of every failure; a request that breaks a rule of the table above answers `-19`. A Printer that reports `support_files_batch` `true` also deletes several files in one request ([Deleting several files](#deleting-several-files)).

### Deleting several files

A Printer that reports `support_files_batch` `true` ([Capability flags](04-status-reporting.md#capability-flags)) MUST take several files in one `files.delete`, named in `paths` instead of `path`. `paths` is gated on that flag ([Command gating](04-status-reporting.md#command-gating)).

```json
{"files":{"command":"delete","sequence_id":"20074","root":"gcodes","paths":["Cube.gcode","box.gcode","parts/lid.gcode"]}}
```

| Request field | Type | Required | Description |
|---|---|---|---|
| `root` | string | no | `gcodes` (default) or `timelapse` |
| `paths` | array of string | yes | 1 to 50 files' paths relative to the root, as the list gives them, each confined as a `path` is ([The `gcodes` root](#the-gcodes-root)) and within the length limits of [File commands and transfers](#file-commands-and-transfers) |

When every file is deleted:

```json
{"files":{"command":"delete","sequence_id":"20074","result":0}}
```

When some are not:

```json
{"files":{"command":"delete","sequence_id":"20074","result":-19,"reason":"not deleted: parts/lid.gcode (a job is loaded)","failed":["parts/lid.gcode"]}}
```

| Reply field | Type | Required | Description |
|---|---|---|---|
| `failed` | array of string | when an entry is not known to be deleted | Every entry of `paths` that the Printer does not know to be deleted, exactly as sent, in the order of `paths`, a repeated entry each time it was not deleted |
| `reason` | string | no | Which files were not deleted and why, for people ([Codes and explanatory text](14-error-identifiers.md#codes-and-explanatory-text)) |

- The Printer MUST apply the rules of a single `files.delete` ([Deleting and moving files](#deleting-and-moving-files)) to each entry of `paths` that it handles, with one exception: an entry that names a file that does not exist counts as deleted. An entry that fails has the `result` it would have alone. An entry repeated in `paths` is handled each time it appears.
- When every entry is deleted or already gone, the Printer MUST answer `result` `0`, without `failed`. That reply has no field of its own: unlike the reply for one file, it gives no `path`.
- Otherwise `failed` lists every entry that is not known to be deleted, and every entry not in it was deleted or was already gone. The Printer MUST answer the `result` of the first entry in `failed`: the entry's own, `-19` or `-4`, and `-4` for an entry the Printer did not handle or finish. A Printer MAY stop at an entry that fails with `-4`; every entry it then does not handle is in `failed` too.
- The Printer replies within the reply time ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)), whether or not it has finished every entry. An entry it has not finished when it replies is in `failed`. The Printer MUST NOT start an entry after it replies. A deletion already under way can still complete, so a file named in `failed` can be gone afterwards.
- The Printer MUST NOT shorten `failed` to keep the reply within its size limit ([Size limits](03-message-envelope.md#size-limits)), and a request with `paths` is never answered `-1` for the size of its reply.
- A request that is refused whole ([File commands and transfers](#file-commands-and-transfers)) deletes nothing, and its reply carries no `failed`. A failure reply without `failed` therefore means that no file was deleted.

### Downloading a file

`GET /files/download` returns a file's bytes, from the `gcodes` or the `timelapse` root:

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
| `path` | yes | A file's path relative to the root, as the list gives it, under the [confinement rules](#the-gcodes-root) |
| `part` | no | `thumbnail` asks for the file's picture instead of the file (below) |

A Client MUST percent-encode the value of a query parameter as UTF-8, a `+` included (`%2B`): an unencoded `+` reads as a space. A `/` needs no encoding. The rule holds for `file_rel_path` too ([Files of the current project](#files-of-the-current-project)).

The Printer MUST answer with the file's bytes and an `ETag`, and for `part=thumbnail` with the file's picture, or with `204` when the file has none:

| Response | Meaning |
|---|---|
| `200`, or `206` for a range | The file's bytes, with `Content-Length`; `Content-Type` by extension (`video/mp4` for an `.mp4`, `application/octet-stream` when unknown); `Content-Disposition: attachment` with the file's name; `X-Content-Type-Options: nosniff`; a strong `ETag` that changes whenever the file does. A `206` carries `Content-Range`. |
| `200` with `part=thumbnail` | The file's picture, as `image/png` or `image/jpeg` |
| `204` | With `part=thumbnail`: the file has no picture |

The Printer MUST answer `404` when there is no such file and `416` to a range outside the file. [File commands and transfers](#file-commands-and-transfers) gives the other failures, and the body of an error.

The Printer MUST honour `Range` and `If-Range` as [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110) defines them.

A request for a file's picture, and its answer:

```http
GET /files/download?root=gcodes&path=Cube.gcode&part=thumbnail HTTP/1.1
Host: 192.0.2.10:8280
X-Api-Key: <access-code>
```

```http
HTTP/1.1 200 OK
Content-Type: image/png
Content-Length: 5123
ETag: "<etag>"

<PNG bytes>
```

The picture that `part=thumbnail` returns is:

- for a `.gcode.3mf`, that of the first plate it holds G-code for, `Metadata/plate_<N>.png`, and for an unsliced `.3mf`, that of plate 1 ([File types](#file-types));
- for a G-code file, its largest embedded image. The images are the comment blocks that open with `; thumbnail begin WxH len` (PNG), `; thumbnail_JPG begin WxH len` (JPEG) or `; thumbnail_QOI begin WxH len` (QOI) and close with the matching `; thumbnail end`, `; thumbnail_JPG end` or `; thumbnail_QOI end`, with the base64 image on the comment lines between. The Printer MUST convert a QOI image to PNG, since the answer is PNG or JPEG only;
- for a video, the picture that goes with it ([Timelapse](#timelapse)).

### Files of the current project

`GET /files/project_file` returns one file of the current job's project, the `.gcode.3mf` that [`print.project_file`](#printproject_file) started the job from. A Printer that reports `support_skip_objects` `true` MUST serve every file of the project this way; [Objects of a job](#objects-of-a-job) names the files that describe a plate's objects.

The request names only the file inside the archive. The Printer answers from the project the job was started from, even after another file was stored under the same path or the stored file was deleted. The project of a job that has finished or failed can still be read while the job is current ([Print state machine](04-status-reporting.md#print-state-machine)).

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
| `404` | The current project holds no such file |
| `409` | No job is current, or the current job was not started with `print.project_file` |

[File commands and transfers](#file-commands-and-transfers) gives the other failures, and the body of an error.

### Uploading a file

An upload takes three requests: a `POST` creates it, a `PUT` sends the bytes to the `upload_url` of the answer, and a second `POST` commits it.

```http
POST /files/uploads HTTP/1.1
Host: 192.0.2.10:8280
X-Api-Key: <access-code>
Content-Type: application/json

{"root":"gcodes","path":"Cube.gcode","size":1834512}
```

```http
HTTP/1.1 200 OK
Content-Type: application/json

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
| `root` | string | yes | `gcodes`; any other root answers `400` |
| `path` | string | yes | The destination, relative to the root ([The `gcodes` root](#the-gcodes-root)). The commit creates any directory on it that is missing. |
| `size` | integer | yes | The number of bytes the `PUT` sends |

The answer to the create request is `200`, and the Printer MUST give these three fields in it:

| Answer field | Type | Description |
|---|---|---|
| `upload_id` | string | Names the upload in its commit |
| `upload_url` | string | Where the bytes are `PUT`: an absolute URL with the scheme, host and port the create request was sent to and the path `/files/uploads/{upload_id}`. The `PUT` carries the access code, as every byte transfer does. |
| `expires_at` | integer | Unix seconds after which an upload not committed expires |

- The Printer MUST accept files up to and including 1 GiB, and answers the create request `413` when `size` is larger than it accepts. Any other failure of [File commands and transfers](#file-commands-and-transfers), such as `503` or `507`, can answer any of the three requests.
- The `PUT` carries exactly `size` bytes. The Printer answers it with a `2xx` once it holds them all, `400` to another length, and `409` when the upload is already committed.
- A commit before the Printer holds all the bytes answers `409`. The Printer MUST NOT show an upload in a `files.list` reply before its commit ([Listing a directory](#listing-a-directory)).
- At the commit the Printer MUST put the file in the place of any existing destination atomically: a list, a download or a print start finds the old file whole or the new one whole, never a part. It then answers `201` with `path`, the destination as the Printer resolved it, and `size`, the bytes stored, and it MUST NOT answer `201` before the file is in place. When an upload fails before its commit, the Printer MUST leave any existing destination intact.
- The commit is idempotent: repeated, for example after a lost answer, it returns the upload's outcome, `201` once the file is in place and `410` when the upload failed or expired.
- An upload does not start a print. A print of the file is started with a command of its own, once the commit has answered `201` ([Starting a print](#starting-a-print)).

### File sequence

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: MQTT files.list {root:"gcodes", path:""}
    Printer-->>Client: files.list success {root, path, entries, total, truncated}
    Client->>Printer: MQTT files.metadata {path:"Cube.gcode"}
    Printer-->>Client: files.metadata success {estimated_time, filament_weight_total, …}
    Client->>Printer: GET /files/download?root=gcodes&path=Cube.gcode&part=thumbnail (X-Api-Key)
    Printer-->>Client: 200 image/png | 204
    Client->>Printer: MQTT files.delete {root:"gcodes", path:"Cube.gcode"}
    Printer-->>Client: files.delete success {path}
```

## Starting a print

Two commands start a print of a file that is already in the `gcodes` root, and a Printer that implements level 4 MUST implement both. `print.project_file` starts one plate of a sliced project, a `.gcode.3mf`. `print.gcode_file` starts a plain `.gcode` ([File types](#file-types)). A start transfers no file: [A LAN print job](#a-lan-print-job) shows where it comes in a print.

### What the Printer does

A Printer MUST do the following for every start. Steps 1 to 4 are checks, which it can make in any order: a start that fails one is refused with the `result` that [Reply](#reply) gives, and nothing starts.

1. Resolve the file, the `file` of `print.project_file` or the `param` of `print.gcode_file`, inside `gcodes` under the [confinement rules](#the-gcodes-root), and refuse the start when there is no such file. The Printer MUST NOT start any other file in its place.
2. Refuse the start while a job is in progress ([Print state machine](04-status-reporting.md#print-state-machine)). The states `IDLE`, `FINISH` and `FAILED` are no reason to refuse one.
3. For `print.project_file`, take the G-code of the plate that `param` names from the archive. Refuse a file that is not a `.gcode.3mf`, and a plate the archive holds no G-code for. For `print.gcode_file`, refuse a `.gcode.3mf`, which starts only with `print.project_file`, and an unsliced `.3mf` ([File types](#file-types)).
4. Check the job options and `filament_mapping`, if present. Refuse an option, or a value of one, that the Printer's flags do not offer ([Job options](#job-options)), and a map that the [mapping rules](06-filament.md#mapping-rules) refuse.
5. Apply `filament_mapping`, if present, as the [mapping rules](06-filament.md#mapping-rules) give it.
6. Send the start to the firmware with the job options it carries, and reply as to every [firmware command](03-message-envelope.md#firmware-commands): once the start was successfully sent, without waiting for the print to begin.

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
| `sequence_id` | string | yes | Decimal digits ([`sequence_id`](03-message-envelope.md#sequence_id)) |
| `param` | string | yes | The plate to print, named by its G-code in the archive: `Metadata/plate_<N>.gcode`, `N` from 1 |
| `file` | string | yes | Path of the `.gcode.3mf`, relative to [the `gcodes` root](#the-gcodes-root); subdirectories are allowed |
| `filament_mapping` | array of objects | no | Per-print filament-to-slot assignment. [Per-print filament mapping](06-filament.md#per-print-filament-mapping) defines its entries, its rules and its errors |
| `timelapse`, `auto_bed_leveling`, `extrude_cali_flag`, `nozzle_offset_cali` | boolean, integer | no | [Job options](#job-options) |
| `pa_profile_mode` | string | no | Pressure-advance profile scope: `shared` or `per_nozzle` |
| `external_change_assist` | boolean | no | External filament-change assistance |

### `print.gcode_file`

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
| `sequence_id` | string | yes | Decimal digits ([`sequence_id`](03-message-envelope.md#sequence_id)) |
| `param` | string | yes | Path of the `.gcode`, relative to [the `gcodes` root](#the-gcodes-root); subdirectories are allowed |
| `filament_mapping` | array of objects | no | Per-print filament-to-slot assignment. [Per-print filament mapping](06-filament.md#per-print-filament-mapping) defines its entries, its rules and its errors |
| `timelapse`, `auto_bed_leveling`, `extrude_cali_flag`, `nozzle_offset_cali` | boolean, integer | no | [Job options](#job-options) |
| `pa_profile_mode` | string | no | As on [`print.project_file`](#printproject_file) |
| `external_change_assist` | boolean | no | As on [`print.project_file`](#printproject_file) |

### Job options

Both commands can carry job options, which apply to that print only. A flag offers each option ([Capability flags](04-status-reporting.md#capability-flags), [Command gating](04-status-reporting.md#command-gating)). For an option left out, the Printer does as it would without the option: it records a timelapse or not by its standing setting, `ipcam.timelapse` ([Camera control commands](08-camera.md#camera-control-commands)), and runs its own start sequence for the rest.

| Field | Type | Values | Offered by |
|---|---|---|---|
| `timelapse` | boolean | `true` records a timelapse of this print and `false` records none, whatever `ipcam.timelapse` says | `support_timelapse` `true` |
| `auto_bed_leveling` | integer | `0` no bed levelling before this print, `1` level the bed, `2` the Printer decides whether to level it | `support_bed_leveling` `1` or more; `2` only when it is `2` |
| `extrude_cali_flag` | integer | `0` no pressure-advance calibration before this print, `1` calibrate, `2` the Printer decides whether to calibrate | `support_pa_calibration` `1` or more; `2` only when it is `2` |
| `nozzle_offset_cali` | integer | `0` no nozzle offset calibration before this print, `1` calibrate, `2` the Printer decides whether to calibrate | `support_nozzle_offset_calibration` `1` or more; `2` only when it is `2` |

A Printer MUST carry out each job option that a start carries and whose flag it reports. It therefore reports a flag at a level only when it can carry out, on every job, every value that level offers.

While a Printer runs a step governed by an option whose flag it reports, it MUST report the step as the current stage ([Stage fields](04-status-reporting.md#stage-fields)): `stg_cur` `1` for bed levelling, `8` for pressure-advance calibration and `39` for nozzle offset calibration.

A Printer MUST refuse with `-19`, rather than ignore the option, a start that carries an option its flags do not offer, or a value that the level of its flag does not offer, and start nothing.

```json
{"print":{"command":"project_file","sequence_id":"20131","param":"Metadata/plate_1.gcode","file":"Cube.gcode.3mf","timelapse":true,"auto_bed_leveling":2,"extrude_cali_flag":1}}
```

### Reply

A success reply means that the Printer has checked the start and successfully sent it to the firmware ([Firmware commands](03-message-envelope.md#firmware-commands)):

```json
{"print":{"command":"project_file","sequence_id":"20051","result":0}}
```

A start refused because a job is in progress:

```json
{"print":{"command":"project_file","sequence_id":"20051","result":-19,"reason":"cannot start a print while the printer is printing"}}
```

The Printer answers a start that it refuses or cannot send with the `result` of this table, and starts nothing. [Error model](03-message-envelope.md#error-model) gives the meaning of each code.

| Condition | `result` |
|---|---|
| `file` or `param` missing or empty, or a `param` of `print.project_file` that is not `Metadata/plate_<N>.gcode` | `-19` |
| The path leaves the root, its base name starts with `.`, or it contains a character with which the Printer refuses to start a file ([The `gcodes` root](#the-gcodes-root)) | `-19` |
| No such file in the `gcodes` root, or the Printer could not prepare it for the start | `-19` |
| `print.project_file` for a file that is not a `.gcode.3mf`, or a plate the archive holds no G-code for | `-19` |
| `print.gcode_file` for a `.gcode.3mf`, or for an unsliced `.3mf` ([File types](#file-types)) | `-19` |
| A job is in progress ([Print state machine](04-status-reporting.md#print-state-machine)) | `-19` |
| `filament_mapping` invalid, or a non-empty one that the Printer does not support ([Errors](06-filament.md#errors)) | `-19` |
| A job option the Printer does not offer, or a value the level of its flag does not offer ([Job options](#job-options)) | `-19` |
| The print state is not known | `-4` |
| The start could not be sent to the firmware, or its mapping could not be applied first ([Errors](06-filament.md#errors)) | `-4` |
| The firmware is not connected | `-6020` |

A Printer SHOULD also refuse a start with `-19` while `upgrade_state.status` has an in-progress value ([Firmware update state](04-status-reporting.md#firmware-update-state)).

A start that the firmware refuses after the reply gets no further message: the job does not appear in status ([Outcome after the reply](03-message-envelope.md#outcome-after-the-reply)). Only `print.push_status` shows how an accepted start goes on ([Job status](#job-status-in-printpush_status)). A start is not safe to repeat ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).

A Printer MUST NOT let a start that the firmware refuses change a job that is running or whose start was sent before it: that job keeps its G-code, its filament mapping, its job options and what status reports about it. This covers a second start that arrives before status shows the first. The Printer can refuse that start with `-19`, or send it to a firmware that refuses it and answer `0`.

## Job status in `print.push_status`

These status fields show a job's life. [Job and progress](04-status-reporting.md#job-and-progress) and [Errors](04-status-reporting.md#errors) define them.

| Field | Type | Description |
|---|---|---|
| `gcode_state` | string | The job's state ([Print state machine](04-status-reporting.md#print-state-machine)) |
| `print_percent` | integer (or string of decimal digits) | Progress |
| `print_remain_time` | integer (or string of decimal digits) | Remaining time |
| `subtask_name` | string | The name of the file the job was started from (below) |
| `gcode_file` | string | The path of that file (below) |
| `plate_idx` | integer (or string of decimal digits) | The plate a `print.project_file` job prints (below) |
| `layer_num`, `total_layer_num` | integer | Current layer and layer count |
| `print_error` | integer | The fault's code on a print fault, the cancel code after a cancel ([Print state machine](04-status-reporting.md#print-state-machine)) |
| `gcode_file_prepare_percent` | string | Progress of `PREPARE` |

A Printer MUST report a started job in `print.push_status` through to `FINISH` or `FAILED`. [Print state machine](04-status-reporting.md#print-state-machine) gives the states a job passes through and the transitions between them.

A Printer SHOULD report in `gcode_file` the path, relative to the `gcodes` root, of the file the job was started from, and not of a copy it prints from, so that a Client can name that file in [`files.list`](#listing-a-directory), [`files.metadata`](#file-metadata) and the [download](#downloading-a-file). It SHOULD report that file's name in `subtask_name`. For a `print.project_file` job the file is the `.gcode.3mf`, and the Printer SHOULD report in `plate_idx` the `N` of the plate it prints. `thumbnail_url` gives the job's picture ([Job and progress](04-status-reporting.md#job-and-progress)).

## Job control: pause, resume, stop

`print.pause`, `print.resume` and `print.stop` act on the current job. Their request fields are in [their entry of the command reference](05-commands.md#printpause--printresume--printstop). The Printer MUST carry out each command as this table gives it for the current `gcode_state`:

| `gcode_state` | `print.pause` | `print.resume` | `print.stop` |
|---|---|---|---|
| `RUNNING` | Pauses: success, and status reaches `PAUSE` | Nothing to act on | Cancels: success, and status reaches `FAILED` with the cancel code ([Print state machine](04-status-reporting.md#print-state-machine)) |
| `PAUSE` | Nothing to act on | Resumes: success, and status reaches `RUNNING` | Cancels, as in `RUNNING` |
| `IDLE`, `FINISH`, `FAILED` | Nothing to act on | Nothing to act on | Nothing to act on |

The Printer replies once the command was successfully sent to the firmware ([Firmware commands](03-message-envelope.md#firmware-commands)), and reports the new state when the firmware has finished the action. Where the firmware refuses or fails the action, `gcode_state` does not change. The three are Action commands ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)): the Printer MUST NOT repeat one on its own.

*Nothing to act on* is a pause outside `RUNNING`, a resume outside `PAUSE`, or a stop with no job running or paused. The Printer MUST then leave the job and the state unchanged, and MUST NOT let the command change what a later command does: a pause sent while no job runs does not pause the next job. It SHOULD answer `-19`, since nothing ran. A `0` reply to such a command does not say that the job changed; `gcode_state` does.

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    participant Firmware
    Client->>Printer: print.pause {param:"", sequence_id:"20017"}
    Printer->>Firmware: pause
    Printer-->>Client: pause success
    Printer-->>Client: push_status gcode_state=PAUSE
    Client->>Printer: print.resume {sequence_id:"20018"}
    Printer->>Firmware: resume
    Printer-->>Client: resume success
    Printer-->>Client: push_status gcode_state=RUNNING
    Client->>Printer: print.stop {sequence_id:"20019"}
    Printer->>Firmware: cancel
    Printer-->>Client: stop success
    Printer-->>Client: push_status gcode_state=FAILED
```

## Timelapse

On a Printer that reports `support_timelapse` `true` ([Capability flags](04-status-reporting.md#capability-flags)), the `timelapse` job option of a start says whether that print is recorded ([Job options](#job-options)). For a start without the option the standing setting `ipcam.timelapse` decides, which `camera.ipcam_timelapse` changes ([Camera control commands](08-camera.md#camera-control-commands)).

The Printer keeps the videos it records in the `timelapse` root, which takes `files.list`, `files.metadata`, `files.delete` and the download ([File commands and transfers](#file-commands-and-transfers)), with these rules of its own:

- The Printer SHOULD record each video as an MP4 file with H.264 video, so that every Client can play it.
- The Printer MUST answer `files.list` with the videos only: a video's picture is not an entry of its own. The download returns the picture with `part=thumbnail` ([Downloading a file](#downloading-a-file)).
- `files.delete` takes the path of a video, and the video's picture goes with it ([Deleting and moving files](#deleting-and-moving-files)). `device.cam.tl_free_kb` reports the room the delete freed ([Timelapse storage](08-camera.md#timelapse-storage)).

The request that deletes a video:

```json
{"files":{"command":"delete","sequence_id":"20023","root":"timelapse","path":"2026-12-10_cube.mp4"}}
```

[Timelapse storage](08-camera.md#timelapse-storage) defines how a Client can make room for the video of a print before it starts the print: the commands `camera.ipcam_get_media_info` and `camera.ipcam_delete_oldest_timelapse`, and the status fields that report the room.
