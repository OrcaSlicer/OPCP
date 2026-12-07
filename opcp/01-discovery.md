# Discovery

Part of the [Orca Printing Communication Protocol](README.md) specification.

Discovery is how a Slicer finds out that a Printer is on the local network, what the Printer is called, which model it is, and which address to connect to. A Printer that implements it is found by a Slicer on its own. One that does not can still be added by its address, which uses a smaller part of the same contract. Build this part first: everything that follows (the LAN connection, status reports, printing) is keyed by the device identity that discovery establishes.

## What a Printer must do

1. MUST generate a `device_id` of at most 82 bytes once, never change it, and use the same value in the device description, the SSDP `USN`, the identity page and the MQTT topics ([Device identity](#device-identity)).
2. MUST listen on UDP port 1900, joined to `239.255.255.250` on the LAN interface, and answer an `M-SEARCH` with `ST: urn:schemas-upnp-org:device:Basic:1` with a unicast `HTTP/1.1 200 OK` sent to the requester's address and port ([SSDP search](#ssdp-search)).
3. SHOULD send that response within 2 s, the request's `MX` ([Search response](#search-response-printer--slicer)).
4. MUST send that response from an address on which the Printer's HTTP endpoint is reachable, because the Slicer ignores the `LOCATION` host ([Network scope](#network-scope)).
5. MUST put `USN: uuid:<device_id>::urn:schemas-upnp-org:device:Basic:1` and a `LOCATION` in the response, and MUST keep it within 4096 bytes ([Search response](#search-response-printer--slicer)).
6. SHOULD give `LOCATION` an explicit port (`http://<ip>:8280/<path>`), and SHOULD send no `SERVER` header: a non-empty one that lacks the token `OrcaSonar` makes the Slicer ignore the response ([Search response](#search-response-printer--slicer)).
7. MUST answer an unauthenticated `GET <path>` on that port with `200` and a UPnP description, `<root><device><UDN>uuid:<device_id></UDN>` ([Device description](#device-description-slicer--printer-http)).
8. SHOULD put `friendlyName` and `modelNumber` (an OrcaSlicer profile `model_id`) in that description ([Device identity](#device-identity)).
9. MUST, to be added by address, answer an unauthenticated `GET /` whose `Accept` does not name `text/html` with `text/plain` that carries a `device_id=<device_id>` line, and SHOULD add `device_name=` and `model_id=` lines that give the added printer its name and model. It MAY answer a `GET /` whose `Accept` names `text/html` with a web page for people ([Manual add by IP address](#manual-add-by-ip-address)).
10. MUST serve the LAN MQTT-over-WebSocket endpoint at `/mqtt` on TCP 8280, accepting user name `orcasonar` and the access code as the password ([Ports and the LAN connection](#ports-and-the-lan-connection)).
11. MUST generate an access code of 8 to 12 ASCII letters and digits, and SHOULD show it to the user ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)).

Items 2 and 4 to 7 are the minimum for a Slicer to find the Printer, item 9 to add it by address, and item 10 to connect.

## Mechanisms at a glance

| Mechanism | Transport | Used by a Slicer | Printer requirement |
|---|---|---|---|
| SSDP search: `M-SEARCH`, then a unicast response | UDP, IPv4 multicast `239.255.255.250:1900` | Yes: the only automatic discovery | REQUIRED for automatic discovery |
| Device description at the response's `LOCATION` | HTTP `GET` | Yes: identity, discovery path | REQUIRED for automatic discovery |
| Identity page `GET /` | HTTP `GET` | Yes: identity, add-by-address path | REQUIRED for add-by-IP |
| SSDP `ssdp:alive` / `ssdp:byebye` announcements | UDP multicast | No | OPTIONAL |
| mDNS / DNS-SD | UDP `224.0.0.251:5353` | No | OPTIONAL |

The SSDP search and the device description follow the shape of UPnP; the device type, the filters and the way identity is mapped are this protocol's own.

A Slicer learns of the Printers bound to its user's Cloud account from the Cloud printer list, not from discovery ([List printers](10-cloud-client.md#list-printers)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: M-SEARCH * HTTP/1.1 (multicast 239.255.255.250:1900)
    Printer-->>Slicer: HTTP/1.1 200 OK (unicast, USN + LOCATION)
    Slicer->>Printer: GET /upnp/device.xml (datagram source IP, LOCATION port)
    Printer-->>Slicer: 200, UPnP device description (UDN, friendlyName, modelNumber)
    Note over Slicer: device record added or updated, keyed by device_id
```

## Device identity

Discovery carries three identity attributes. Both discovery paths carry them, and later chapters rely on them.

| Field | Type | Required | Description |
|---|---|---|---|
| `device_id` | string | Yes | The primary key of the printer. It is carried as UPnP `UDN` `uuid:<device_id>`, in the SSDP `USN`, and as `device_id=` on the identity page. The Slicer stores the access code and last address under this key, and uses it in the MQTT topics `device/{device_id}/report` and `device/{device_id}/request`. |
| `device_name` | string | No | The display name, the owner's name for this printer. It is carried as UPnP `friendlyName` and as `device_name=`. The field of the same name in the Cloud register request is a different thing, the model's name ([Register request](09-cloud-printer.md#register-request)). |
| `model_id` | string | No | The printer model. It is carried as UPnP `modelNumber` and as `model_id=`. |

Rules for `device_id`:

- It MUST be unique per printer and stable across reboots, address changes and firmware updates. A changed id shows up as a new printer: the stored access code is lost and the old MQTT topic namespace is orphaned.
- It MUST be identical in the device description, the SSDP `USN`, the identity page and the MQTT topics.
- It MUST be usable as a single MQTT topic level, so it MUST NOT contain `/`, `+` or `#`.
- It MUST be at most 82 bytes: a Slicer does not subscribe to a report topic longer than 96 bytes ([Topics and QoS](02-lan-connection.md#topics-and-qos)).
- It SHOULD be a lowercase DNS label: 1–63 characters from `[a-z0-9-]`, with no leading or trailing `-`.

Rules for `model_id`:

- It SHOULD equal the `model_id` of the printer's OrcaSlicer system profile, for example `Qidi-Q1Pro`.
- Before sending a print, a Slicer compares the Printer's `model_id` with the model of the printer preset the print was sliced for, and refuses to send when both name known models that differ.
- A Printer whose users print from a vendor's system preset MUST therefore report that preset's `model_id`.

`model_id` values come from the OrcaSlicer profile library. Adding a model there is outside this protocol, and version 1.1 defines no other way to register one.

Discovery does not carry a firmware version or protocol capabilities. The Printer reports those after the LAN connection is up ([Status reporting](04-status-reporting.md)).

## SSDP search

The Printer MUST listen on UDP 1900, joined to the group `239.255.255.250` on its LAN interface. It MUST answer a search whose `ST` is `urn:schemas-upnp-org:device:Basic:1`.

A Slicer repeats its search while it looks for printers and fetches the device description after every response, so a Printer answers every search and every description request.

### M-SEARCH request (Slicer → Printer)

A Slicer sends the request below from an ephemeral UDP port to `239.255.255.250:1900` and reads responses only on that port. Lines end in CRLF and the request ends with an empty line.

```http
M-SEARCH * HTTP/1.1
HOST: 239.255.255.250:1900
MAN: "ssdp:discover"
MX: 2
ST: urn:schemas-upnp-org:device:Basic:1

```

### Search response (Printer → Slicer)

The Printer answers with one unicast datagram sent to the request's source address and source port. The Slicer never reads from port 1900. The response SHOULD arrive within `MX` (2 s). A Slicer stops collecting responses shortly after `MX`, 3 s after its request, so a later response is lost. The response MUST fit in 4096 bytes: a Slicer reads no more of a datagram, so a larger response is truncated.

A search response without a `SERVER` header:

```http
HTTP/1.1 200 OK
EXT: 
ST: urn:schemas-upnp-org:device:Basic:1
USN: uuid:printer-0a1b2c3d4e::urn:schemas-upnp-org:device:Basic:1
LOCATION: http://192.0.2.10:8280/upnp/device.xml
CACHE-CONTROL: max-age=180

```

| Field | Type | Required | Description |
|---|---|---|---|
| `USN` | string | Yes | Must be `uuid:<device_id>::urn:schemas-upnp-org:device:Basic:1`. A Slicer uses `USN` only to recognise the response; it takes the identity from the device description. |
| `LOCATION` | string (URL) | Yes | The URL of the device description. It must contain `://`. The Slicer ignores the host part and uses the datagram's source address instead. It takes the port from the URL, and uses **8280 when the URL has no port**, never 80. A non-numeric port rejects the response. The path, including any query string, is kept. |
| `SERVER` | string | Conditional | When present with a non-empty value, it MUST contain the token `OrcaSonar` as a case-insensitive substring anywhere in the value, or the response is ignored; the filter accepts, for example, `SERVER: Linux/6.1 UPnP/1.1 ExampleFW/2.3 OrcaSonar/1.1`. A response without `SERVER`, or with an empty value, is accepted. Version 1.1 defines no vendor-neutral token, so a Printer SHOULD omit `SERVER` rather than send a product token that is not its own. |
| `ST` | string | No | `urn:schemas-upnp-org:device:Basic:1`. The Slicer does not read it. |
| `CACHE-CONTROL` | string | No | `max-age=<seconds>`. The Slicer does not read it. |
| `EXT` | string | No | Empty, as UPnP requires. The Slicer does not read it. |

Other standard SSDP headers are allowed and ignored.

The `USN` form, and the `SERVER` rule, let a Slicer tell an OPCP Printer from other UPnP `Basic:1` devices such as routers and media servers. A stock Moonraker answers only `upnp:rootdevice` and `ssdp:all` searches, with a `upnp:rootdevice` `USN`, so it never answers this search.

### Announcements (optional)

A Slicer does not listen for `NOTIFY` messages, `ssdp:alive` or `ssdp:byebye`. A Printer MAY send them for other UPnP clients.

```http
NOTIFY * HTTP/1.1
HOST: 239.255.255.250:1900
NT: urn:schemas-upnp-org:device:Basic:1
NTS: ssdp:alive
USN: uuid:printer-0a1b2c3d4e::urn:schemas-upnp-org:device:Basic:1
LOCATION: http://192.0.2.10:8280/upnp/device.xml
CACHE-CONTROL: max-age=180

```

## Device description (Slicer → Printer, HTTP)

The Printer serves a UPnP device description at the `LOCATION` URL. It SHOULD answer within a few hundred milliseconds: a Slicer may fetch descriptions one after another within its search window, so a slow answer can keep other Printers from being found in that round.

For every accepted response the Slicer sends `GET <scheme>://<datagram source IP>:<LOCATION port><LOCATION path>`, with `/` as the path when `LOCATION` has none. The scheme is the one in `LOCATION`; the LAN session that follows uses plain `ws://` either way ([TLS](02-lan-connection.md#tls)), and a Printer SHOULD advertise `http://`. The Slicer uses no authentication and requires a final status of `200`.

```http
GET /upnp/device.xml HTTP/1.1
Host: 192.0.2.10:8280
User-Agent: <client>/<version>
Accept: */*

```

A description from a Printer that has a name, manufacturer and model set:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<root xmlns="urn:schemas-upnp-org:device-1-0">
  <specVersion>
    <major>1</major>
    <minor>0</minor>
  </specVersion>
  <device>
    <deviceType>urn:schemas-upnp-org:device:Basic:1</deviceType>
    <friendlyName>Workshop Q1 Pro</friendlyName>
    <manufacturer>Qidi</manufacturer>
    <modelName>Q1 Pro</modelName>
    <modelNumber>Qidi-Q1Pro</modelNumber>
    <UDN>uuid:printer-0a1b2c3d4e</UDN>
  </device>
</root>
```

| Field | Type | Required | Description |
|---|---|---|---|
| `root/device/UDN` | string | Yes | `uuid:<device_id>`, where the prefix is case-insensitive. The text after `uuid:`, trimmed, becomes `device_id`. An empty id rejects the printer. |
| `root/device/friendlyName` | string | No | Becomes `device_name`. |
| `root/device/modelNumber` | string | No | Becomes `model_id`. |
| `root/device/deviceType`, `manufacturer`, `modelName`, `root/specVersion` | string | No | Not read by the Slicer. They are present for UPnP conformance. |

The parser matches the literal element names `root`, `device`, `UDN` and so on. A default namespace (`xmlns="urn:schemas-upnp-org:device-1-0"`) is fine, but prefixed element names such as `<upnp:root>` are not recognised. All values are trimmed.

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
device_name=Workshop Q1 Pro
model_id=Qidi-Q1Pro
```

| Field | Type | Required | Description |
|---|---|---|---|
| `device_id=` | string | Yes | The `device_id`. It MUST equal the `UDN` id, so that discovery and add-by-IP refer to the same record. |
| `device_name=` | string | No | The display name. |
| `model_id=` | string | No | The model id. |
| Other lines | — | No | The Slicer ignores lines it does not look for, subject to the first-occurrence rule below. |

The body has one `key=value` per line, and the Slicer does not check `Content-Type`. For each key, the Slicer finds the **first occurrence of the key text anywhere in the body** and takes the value up to the end of that line, trimmed. A Printer MUST NOT place another key that ends in the same text, such as `cloud_device_id=`, before the real one, and MUST keep each value on one line.

A Printer MAY also serve a web page for people at this address, and tells the two kinds of request apart by their `Accept` header. A request whose `Accept` names the media type `text/html` itself, as a browser's does, MAY get the web page. Every other request MUST get the identity page, including one with no `Accept` and one whose `Accept` holds only wildcards such as `*/*` or `text/*`. A Printer that serves both SHOULD send `Vary: Accept` with each answer. A Slicer MUST NOT name `text/html` in the `Accept` of its probe.

The Slicer then opens the LAN session ([Ports and the LAN connection](#ports-and-the-lan-connection)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Note over Slicer: user enters 192.0.2.10 and the access code
    Slicer->>Printer: GET http://192.0.2.10:8280/
    Printer-->>Slicer: 200 text/plain (device_id=…, device_name=…, model_id=…)
    Slicer->>Printer: WebSocket upgrade GET /mqtt, MQTT CONNECT (port 8280)
    Printer-->>Slicer: CONNACK
```

## Ports and the LAN connection

A Printer MUST serve `/mqtt` on TCP 8280. A Slicer reads the device description from the port in `LOCATION`, probes the identity page on the port the user typed (8280 when none is typed), and may open the LAN connection either on 8280 or on the port of the address it reached the Printer through. A Printer SHOULD therefore serve the device description and the identity page on 8280 as well and name 8280 in `LOCATION`, so that every Slicer reaches `/mqtt`.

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

The Slicer always uses the **source address of the response datagram** and never the `LOCATION` host, so the Printer MUST send its response from an address at which its HTTP endpoint is reachable.

Discovery is IPv4 multicast on one network segment: a Slicer's search does not cross a router. Printers on other subnets, across a VPN or in a container network without multicast forwarding are added by address.

## mDNS / DNS-SD advertisements (optional)

A Slicer does not use mDNS for OPCP discovery. A Printer MAY advertise DNS-SD services for other tools.

## Implementation checklist

- [ ] Generate a unique `device_id` once, persist it, and never change it. Use the same value in `UDN`, `USN`, the identity page and the MQTT topics, as a lowercase DNS label with no `/`, `+` or `#`, and at most 82 bytes.
- [ ] Serve HTTP on TCP 8280: the device description, `GET /`, and `/mqtt`.
- [ ] Join `239.255.255.250:1900` (IPv4) and answer `M-SEARCH` for `urn:schemas-upnp-org:device:Basic:1` by unicast within 2 s, in one datagram of at most 4096 bytes.
- [ ] Send `USN: uuid:<device_id>::urn:schemas-upnp-org:device:Basic:1`, a `LOCATION` with an explicit port, and no `SERVER` header.
- [ ] Send each response from the address that serves HTTP. Do not rely on the `LOCATION` host.
- [ ] Return the UPnP description with an un-prefixed `root/device/UDN` of `uuid:<device_id>`, plus `friendlyName` and `modelNumber`, within a few hundred milliseconds and without authentication.
- [ ] Set `modelNumber` and `model_id=` to the printer's OrcaSlicer profile `model_id`. Set `friendlyName` and `device_name=` to a human name.
- [ ] Return `text/plain` from `GET /` with single-line `device_id=`, `device_name=` and `model_id=` entries, with no other key ending in those names placed before them. If you serve a web page there too, serve it only to a request whose `Accept` names `text/html`.
- [ ] Generate an access code of 8 to 12 ASCII letters and digits (the codes a Slicer accepts), show it to the user, and accept it as the LAN MQTT password.
- [ ] Optionally send `ssdp:alive` announcements and advertise DNS-SD services for other tools. A Slicer uses neither.
