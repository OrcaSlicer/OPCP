# Discovery

Part of the [Orca Printing Communication Protocol](README.md) specification.

Discovery is how a Slicer finds out that a Printer is on the local network, what the Printer is called, which model it is, and which address to connect to. A Printer that implements it is found by a Slicer on its own. One that does not can still be added by its address, which uses a smaller part of the same contract. Build this part first: everything that follows (the LAN connection, status reports, printing) is keyed by the device identity that discovery establishes.

## What a Printer must do

1. MUST generate a `device_id` of at most 82 bytes once, never change it, and use the same value in the SSDP `USN`, the identity page and the MQTT topics ([Device identity](#device-identity)).
2. MUST listen on UDP port 1900, joined to `239.255.255.250` on the LAN interface, and answer an `M-SEARCH` with `ST: urn:orcaslicer-org:device:orcasonar` with a unicast `HTTP/1.1 200 OK` sent to the requester's address and port ([SSDP search](#ssdp-search)).
3. SHOULD send that response within 2 s, the request's `MX` ([Search response](#search-response-printer--slicer)).
4. MUST send that response from an address on which the Printer's HTTP endpoint is reachable, because the Slicer ignores the `LOCATION` host ([Network scope](#network-scope)).
5. MUST put `USN: uuid:<device_id>::urn:orcaslicer-org:device:orcasonar` and a `LOCATION` in the response, and MUST keep it within 4096 bytes ([Search response](#search-response-printer--slicer)).
6. SHOULD give the identity page's URL, with an explicit port, as `LOCATION`: `http://<ip>:8280/` ([Search response](#search-response-printer--slicer)).
7. SHOULD put the printer's name and model in the response, in the headers `DEVICE-NAME.ORCASLICER.ORG` and `MODEL-ID.ORCASLICER.ORG` (an OrcaSlicer profile `model_id`) ([Device identity](#device-identity)).
8. MUST, to be added by address, answer an unauthenticated `GET /` whose `Accept` does not name `text/html` with `text/plain` that carries a `device_id=<device_id>` line, and SHOULD add `device_name=` and `model_id=` lines that give the added printer its name and model. It MAY answer a `GET /` whose `Accept` names `text/html` with a web page for people ([Manual add by IP address](#manual-add-by-ip-address)).
9. MUST serve the LAN MQTT-over-WebSocket endpoint at `/mqtt` on TCP 8280, accepting user name `orcasonar` and the access code as the password ([Ports and the LAN connection](#ports-and-the-lan-connection)).
10. MUST generate an access code of 8 to 12 ASCII letters and digits, and SHOULD show it to the user ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)).

Items 2, 4 and 5 are the minimum for a Slicer to find the Printer, item 8 to add it by address, and item 9 to connect.

## Mechanisms at a glance

| Mechanism | Transport | Used by a Slicer | Printer requirement |
|---|---|---|---|
| SSDP search: `M-SEARCH`, then a unicast response that carries the identity | UDP, IPv4 multicast `239.255.255.250:1900` | Yes: identity, the main automatic discovery | REQUIRED for automatic discovery |
| Identity page `GET /` | HTTP `GET` | Yes: identity, add-by-address path | REQUIRED for add-by-IP |
| SSDP `ssdp:alive` announcements | UDP, IPv4 multicast `239.255.255.250:1900` | Yes: identity, on a network that drops the Slicer's search; `ssdp:byebye` is not read | OPTIONAL |
| mDNS / DNS-SD | UDP `224.0.0.251:5353` | No | OPTIONAL |

The SSDP search follows the shape of UPnP. The device type and the two identity headers are this protocol's own; the headers take UPnP's form for a vendor's header, `name.domain`.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: M-SEARCH * HTTP/1.1 for the OPCP device type (multicast 239.255.255.250:1900)
    Printer-->>Slicer: HTTP/1.1 200 OK (unicast, USN, LOCATION, name and model headers)
    Note over Slicer: device record added or updated, keyed by device_id
```

## Device identity

Discovery carries three identity attributes. Both discovery paths carry them, and later chapters rely on them.

| Field | Type | Required | Description |
|---|---|---|---|
| `device_id` | string | Yes | The primary key of the printer. It is carried in the SSDP `USN`, `uuid:<device_id>::urn:orcaslicer-org:device:orcasonar`, and as `device_id=` on the identity page. The Slicer stores the access code and last address under this key, and uses it in the MQTT topics `device/{device_id}/report` and `device/{device_id}/request`. |
| `device_name` | string | No | The display name, the owner's name for this printer. It is carried in the search response's `DEVICE-NAME.ORCASLICER.ORG` header and as `device_name=`. |
| `model_id` | string | No | The printer model. It is carried in the search response's `MODEL-ID.ORCASLICER.ORG` header and as `model_id=`. |

Rules for `device_id`:

- It MUST be unique per printer and stable across reboots, address changes and firmware updates. A changed id shows up as a new printer: the stored access code is lost and the old MQTT topic namespace is orphaned.
- It MUST be identical in the SSDP `USN`, the identity page and the MQTT topics.
- It MUST NOT contain `::`, which ends it in the `USN`.
- It MUST be usable as a single MQTT topic level, so it MUST NOT contain `/`, `+` or `#`.
- It MUST be at most 82 bytes: a Slicer does not subscribe to a report topic longer than 96 bytes ([Topics and QoS](02-lan-connection.md#topics-and-qos)).
- It SHOULD be a lowercase DNS label: 1–63 characters from `[a-z0-9-]`, with no leading or trailing `-`.

Rules for `model_id`:

- It SHOULD equal the `model_id` of the printer's OrcaSlicer system profile, for example `Qidi-Q1Pro`.
- Before sending a print, a Slicer compares the Printer's `model_id` with the model of the printer preset the print was sliced for, and refuses to send when both name known models that differ.
- A Printer whose users print from a vendor's system preset MUST therefore report that preset's `model_id`.

Rules for `device_name` and `model_id`:

- Each is UTF-8 text without control characters and without white space at either end, `device_name` at most 512 bytes and `model_id` at most 128 bytes, so the search response always fits in its 4096 bytes.
- The search response and the identity page carry the same value. How a Printer keeps an owner's name within these rules, by refusing it or by cleaning it when it is set, is its own choice.

`model_id` values come from the OrcaSlicer profile library. Adding a model there is outside this protocol, and version 1.1 defines no other way to register one.

Discovery does not carry a firmware version or protocol capabilities. The Printer reports those after the LAN connection is up ([Status reporting](04-status-reporting.md)).

## SSDP search

The Printer MUST listen on UDP 1900, joined to the group `239.255.255.250` on its LAN interface. It MUST answer a search whose `ST` is `urn:orcaslicer-org:device:orcasonar`, the OPCP device type. Only an OPCP Printer answers that type, so a Slicer's search finds no routers, media servers or other UPnP devices.

A Printer MAY also answer other search targets, such as `ssdp:all` or `urn:schemas-upnp-org:device:Basic:1`, for other tools, with the same headers as its search response. A Slicer sends no other search.

A Slicer repeats its search while it looks for printers, so a Printer answers every search. The response carries the whole identity: the Slicer sends the Printer no other request before it connects.

### M-SEARCH request (Slicer → Printer)

A Slicer sends the request below from an ephemeral UDP port to `239.255.255.250:1900` and reads responses only on that port. Lines end in CRLF and the request ends with an empty line.

```http
M-SEARCH * HTTP/1.1
HOST: 239.255.255.250:1900
MAN: "ssdp:discover"
MX: 2
ST: urn:orcaslicer-org:device:orcasonar

```

### Search response (Printer → Slicer)

The Printer answers with one unicast datagram sent to the request's source address and source port. The Slicer reads search responses only on that port; it reads port 1900 only for [announcements](#announcements-optional). The response SHOULD arrive within `MX` (2 s). A Slicer stops collecting responses shortly after `MX`, 3 s after its request, so a later response is lost. The response MUST fit in 4096 bytes: a Slicer reads no more of a datagram, so a larger response is truncated.

A search response from a Printer that has a name and model set:

```http
HTTP/1.1 200 OK
EXT: 
ST: urn:orcaslicer-org:device:orcasonar
USN: uuid:printer-0a1b2c3d4e::urn:orcaslicer-org:device:orcasonar
LOCATION: http://192.0.2.10:8280/
CACHE-CONTROL: max-age=180
DEVICE-NAME.ORCASLICER.ORG: Workshop Q1 Pro
MODEL-ID.ORCASLICER.ORG: Qidi-Q1Pro

```

| Field | Type | Required | Description |
|---|---|---|---|
| `USN` | string | Yes | `uuid:<device_id>::urn:orcaslicer-org:device:orcasonar`, where the `uuid:` prefix is case-insensitive. The text between `uuid:` and `::`, trimmed, becomes `device_id`; a response whose `USN` gives no id is ignored. |
| `LOCATION` | string (URL) | Yes | The identity page's URL. It must contain `://`. The Slicer takes only the port from it, using the datagram's source address instead of the host, and **8280 when the URL has no port**, never 80. A non-numeric port rejects the response. |
| `DEVICE-NAME.ORCASLICER.ORG` | string | No | Becomes `device_name`. |
| `MODEL-ID.ORCASLICER.ORG` | string | No | Becomes `model_id`. |
| `ST` | string | No | `urn:orcaslicer-org:device:orcasonar`. The Slicer does not read it. |
| `CACHE-CONTROL` | string | No | `max-age=<seconds>`. The Slicer does not read it. |
| `EXT` | string | No | Empty, as UPnP requires. The Slicer does not read it. |

Header names are case-insensitive. The values of the two identity headers follow the rules for `device_name` and `model_id` in [Device identity](#device-identity), so each stays on its line, and the Slicer trims them. They carry the same values as the identity page ([Manual add by IP address](#manual-add-by-ip-address)). Other standard SSDP headers are allowed and ignored.

### Announcements (optional)

A Printer MAY send `ssdp:alive` announcements: a `NOTIFY` to `239.255.255.250:1900` with the same `USN`, `LOCATION` and identity headers as its search response, within the same 4096 bytes. They let a Slicer find the Printer on a network that drops the Slicer's multicast search but carries the Printer's multicast.

Between its searches a Slicer listens on UDP 1900, joined to `239.255.255.250`, when its host lets it bind that port. It takes a datagram whose `NTS` is `ssdp:alive` and that carries a `LOCATION` as a discovery answer, read like a search response: the `USN` must name the OPCP device type, and the Slicer uses the datagram's source address and the port of `LOCATION` ([Search response](#search-response-printer--slicer), [Network scope](#network-scope)). It reads at most one announcement a minute from the same source address and `LOCATION`. It does not read `NT` or `CACHE-CONTROL`, and ignores `ssdp:byebye`.

```http
NOTIFY * HTTP/1.1
HOST: 239.255.255.250:1900
NT: urn:orcaslicer-org:device:orcasonar
NTS: ssdp:alive
USN: uuid:printer-0a1b2c3d4e::urn:orcaslicer-org:device:orcasonar
LOCATION: http://192.0.2.10:8280/
CACHE-CONTROL: max-age=180
DEVICE-NAME.ORCASLICER.ORG: Workshop Q1 Pro
MODEL-ID.ORCASLICER.ORG: Qidi-Q1Pro

```

## Manual add by IP address

A Printer that serves the identity page `GET /` can also be added by typing its address, which reaches a printer that discovery cannot, for example one on another subnet or behind a VPN. The user gives the Slicer the address and the access code.

The Slicer probes `GET http://<host>:<port>/` with plain HTTP, even when the user typed `https://`. The port is the one typed, or 8280 when none was typed. It requires status `200`. Any body in which `device_id=` is followed by a non-empty value identifies a printer.

```http
GET / HTTP/1.1
Host: 192.0.2.10:8280
User-Agent: <client>/<version>
Accept: */*

```

An identity page from a Printer that has a name and model set:

```text
device_id=printer-0a1b2c3d4e
model_id=Qidi-Q1Pro
device_name=Workshop Q1 Pro
```

| Field | Type | Required | Description |
|---|---|---|---|
| `device_id=` | string | Yes | The `device_id`. It MUST equal the id in the `USN`, so that discovery and add-by-IP refer to the same record. |
| `model_id=` | string | No | The model id. |
| `device_name=` | string | No | The display name. |
| Other lines | — | No | The Slicer ignores lines it does not look for, subject to the first-occurrence rule below. |

The body has one `key=value` per line, and the Slicer does not check `Content-Type`. For each key, the Slicer finds the **first occurrence of the key text anywhere in the body** and takes the value up to the end of that line, trimmed. The text before a key's own line MUST NOT contain that key's text: neither another key that ends in it, such as `vendor_device_id=`, nor a value that holds it, such as a `device_name` that contains `model_id=` on a line before the `model_id=` line. A Printer meets this for an owner's name, the value most likely to hold such text, by sending `device_id=` and `model_id=` first and `device_name=` after them. It MUST keep each value on one line.

A Printer MAY also serve a web page for people at this address, and tells the two kinds of request apart by their `Accept` header. A request whose `Accept` names the media type `text/html` itself, as a browser's does, MAY get the web page. Every other request MUST get the identity page, including one with no `Accept` and one whose `Accept` holds only wildcards such as `*/*` or `text/*`. A Printer that serves both SHOULD send `Vary: Accept` with each answer. A Slicer MUST NOT name `text/html` in the `Accept` of its probe.

The Slicer then opens the LAN session ([Ports and the LAN connection](#ports-and-the-lan-connection)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Note over Slicer: user enters 192.0.2.10 and the access code
    Slicer->>Printer: GET http://192.0.2.10:8280/
    Printer-->>Slicer: 200 text/plain (device_id=…, model_id=…, device_name=…)
    Slicer->>Printer: WebSocket upgrade GET /mqtt, MQTT CONNECT (port 8280)
    Printer-->>Slicer: CONNACK
```

## Ports and the LAN connection

A Printer MUST serve `/mqtt` on TCP 8280. A Slicer takes a port from the `LOCATION` of a search response or an announcement, probes the identity page on the port the user typed (8280 when none is typed), and may open the LAN connection either on 8280 or on the port of the address it reached the Printer through. A Printer SHOULD therefore serve the identity page on 8280 as well and name 8280 in `LOCATION`, so that every Slicer reaches `/mqtt`.

The LAN connection is MQTT over WebSocket at `ws://<host>:8280/mqtt`, with user name `orcasonar` and the access code as the password ([Addressing](02-lan-connection.md#addressing), [LAN connection and handshake](02-lan-connection.md)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Note over Slicer: the Slicer has the access code
    Slicer->>Printer: WebSocket upgrade GET /mqtt (port 8280)
    Slicer->>Printer: MQTT CONNECT (username orcasonar, password = access code)
    Printer-->>Slicer: CONNACK
    Slicer->>Printer: SUBSCRIBE device/printer-0a1b2c3d4e/report
```

## Network scope

The Slicer always uses the **source address of the datagram**, a search response or an announcement, and never the `LOCATION` host, so the Printer MUST send its response, and every announcement, from an address at which its HTTP endpoint is reachable.

Discovery is IPv4 multicast on one network segment: neither a Slicer's search nor a Printer's announcement crosses a router. Printers on other subnets, across a VPN or in a container network without multicast forwarding are added by address.

## mDNS / DNS-SD advertisements (optional)

A Slicer does not use mDNS for OPCP discovery. A Printer MAY advertise DNS-SD services for other tools.

## Implementation checklist

- [ ] Generate a unique `device_id` once, persist it, and never change it. Use the same value in `USN`, the identity page and the MQTT topics, as a lowercase DNS label with no `/`, `+`, `#` or `::`, and at most 82 bytes.
- [ ] Serve HTTP on TCP 8280: `GET /` and `/mqtt`.
- [ ] Join `239.255.255.250:1900` (IPv4) and answer `M-SEARCH` for `urn:orcaslicer-org:device:orcasonar` by unicast within 2 s, in one datagram of at most 4096 bytes.
- [ ] Send `USN: uuid:<device_id>::urn:orcaslicer-org:device:orcasonar`, the identity page's URL with an explicit port as `LOCATION`, and the `DEVICE-NAME.ORCASLICER.ORG` and `MODEL-ID.ORCASLICER.ORG` headers.
- [ ] Send each response from the address that serves HTTP. Do not rely on the `LOCATION` host.
- [ ] Set `MODEL-ID.ORCASLICER.ORG` and `model_id=` to the printer's OrcaSlicer profile `model_id`. Set `DEVICE-NAME.ORCASLICER.ORG` and `device_name=` to a human name, in UTF-8 without control characters.
- [ ] Return `text/plain` from `GET /` with single-line `device_id=`, `model_id=` and `device_name=` entries, in that order, with no text before an entry that contains its key, neither another key ending in it nor a value holding it. If you serve a web page there too, serve it only to a request whose `Accept` names `text/html`.
- [ ] Generate an access code of 8 to 12 ASCII letters and digits (the codes a Slicer accepts), show it to the user, and accept it as the LAN MQTT password.
- [ ] Optionally send `ssdp:alive` announcements, from the address that serves HTTP, so that a Slicer finds the Printer on a network that drops its search. Optionally advertise DNS-SD services for other tools; a Slicer does not use them.
