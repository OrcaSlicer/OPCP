# Discovery

Part of the [Orca Printing Communication Protocol](README.md) specification.

Discovery tells a Client that a Printer is on the local network, what it is called, which model it is and at which address to connect. A Printer is found through the SSDP search without its address being known, and is added by its address through the identity page.

This chapter defines the SSDP search and its response, the optional announcements, the identity page, and the three identity values they carry. It applies from level 1 ([What a printer has to implement](README.md#what-a-printer-has-to-implement)).

## Mechanisms at a glance

| Mechanism | Transport | Carries | For a Printer |
|---|---|---|---|
| SSDP search: `M-SEARCH`, then a unicast response | UDP, IPv4 multicast `239.255.255.250:1900` | The Printer's identity and address | Required |
| Identity page `GET /` | HTTP | The identity of a Printer whose address is known | Required |
| SSDP `ssdp:alive` announcements | UDP, IPv4 multicast `239.255.255.250:1900` | The same as a search response | Optional |

This protocol defines no discovery by mDNS or DNS-SD.

The search borrows SSDP's message forms from UPnP Device Architecture: an `M-SEARCH` request, a unicast response and `NOTIFY` announcements. This chapter states everything that binds them: no other rule of UPnP applies, and `LOCATION` does not name a UPnP device description. The device type and the two identity headers are this protocol's own.

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: M-SEARCH * HTTP/1.1 for the OPCP device type (multicast 239.255.255.250:1900)
    Printer-->>Client: HTTP/1.1 200 OK (unicast, USN, LOCATION, name and model headers)
    Note over Client: the Client has the Printer's identity and address
```

## Device identity

Discovery carries three identity values. The search response, an announcement and the identity page each carry them, and later chapters rely on them.

| Field | Type | Required | Description |
|---|---|---|---|
| `device_id` | string | Yes | Identifies the Printer. It is carried in the `USN` of a search response and an announcement, as `device_id=` on the identity page, and as the `{device_id}` of the MQTT topics ([Topics and QoS](02-lan-connection.md#topics-and-qos)). |
| `device_name` | string | No | The display name, the owner's name for this printer. It is carried in the `DEVICE-NAME.ORCASLICER.ORG` header and as `device_name=`. |
| `model_id` | string | No | The printer model. It is carried in the `MODEL-ID.ORCASLICER.ORG` header and as `model_id=`. |

A Printer SHOULD send `device_name` and `model_id` in the search response, in an announcement and on the identity page.

The Printer MUST use a `device_id` that:

- is unique per printer and stable across reboots, address changes and firmware updates: the id is all that identifies a Printer, so a Printer whose id changes is another Printer;
- is identical in the SSDP `USN`, the identity page and the MQTT topics;
- does not contain `::`, which ends it in the `USN`;
- is usable as a single MQTT topic level, and so does not contain `/`, `+` or `#`;
- is at most 82 bytes long, so that every Client can subscribe to the report topic ([Topics and QoS](02-lan-connection.md#topics-and-qos)).

Rules for `model_id`:

- The Printer SHOULD use the `model_id` of the printer's system profile in the OrcaSlicer printer profile library, the registry of `model_id` values, for example `Qidi-Q1Pro`.
- A Printer whose prints are prepared with a vendor's system profile MUST report that profile's `model_id`, so that a Client can tell whether a print was prepared for this model.

Rules for `device_name` and `model_id`:

- Each is UTF-8 text without control characters and without white space at either end, `device_name` at most 512 bytes and `model_id` at most 128 bytes, so that a search response stays within its size limit ([Search response](#search-response-printer--client)).
- The search response, an announcement and the identity page carry the same value.

Discovery does not carry a firmware version or protocol capabilities. The Printer reports those in the LAN session ([Status reporting](04-status-reporting.md)).

## SSDP search

The SSDP group is the IPv4 multicast address `239.255.255.250` on UDP port 1900. The Printer MUST join it and listen there on each network interface it is to be found on. It MUST answer every search ([M-SEARCH request](#m-search-request-client--printer)) whose `ST` is `urn:orcaslicer-org:device:orcasonar`, the OPCP device type, however often the search is repeated.

The search, the search response and an announcement have the form of an HTTP/1.1 message without a body: each line ends in CRLF, and an empty line ends the message.

This protocol defines no other search target: what a Printer answers to another `ST`, such as `ssdp:all`, is outside it.

### M-SEARCH request (Client → Printer)

The search is the request below, sent to the SSDP group from any UDP port. In this search a Client MUST send the request line, `MAN` and `ST` as shown.

```http
M-SEARCH * HTTP/1.1
HOST: 239.255.255.250:1900
MAN: "ssdp:discover"
MX: 2
ST: urn:orcaslicer-org:device:orcasonar

```

### Search response (Printer → Client)

The Printer MUST answer with one unicast `HTTP/1.1 200 OK` datagram, sent to the source address and source port of the request. It SHOULD send it within 2 s of the request, the request's `MX`: a later response can be missed. The Printer MUST put a `USN` and a `LOCATION` in the response, and MUST keep the response within 4096 bytes: a receiver need not read more of a datagram.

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
| `USN` | string | Yes | `uuid:<device_id>::urn:orcaslicer-org:device:orcasonar`. The `uuid:` prefix is case-insensitive, and white space around the id is not part of it. |
| `LOCATION` | string (URL) | Yes | The Printer SHOULD give the URL of the identity page with an explicit port, `http://<address>:<port>/`. Only the port carries meaning ([Network scope](#network-scope)). A URL without a port means the default port, **8280**, never 80. |
| `DEVICE-NAME.ORCASLICER.ORG` | string | No | The `device_name` ([Device identity](#device-identity)). |
| `MODEL-ID.ORCASLICER.ORG` | string | No | The `model_id` ([Device identity](#device-identity)). |

A datagram whose `USN` is not of this form or gives no id, or whose `LOCATION` lacks `://` or names a port that is not a number, is neither a search response nor an [announcement](#announcements-optional).

Header names are case-insensitive, and white space around a header's value is not part of it. A Printer MAY send other SSDP headers, such as the `ST`, `CACHE-CONTROL` and `EXT` of the example. This protocol gives them no meaning.

### Announcements (optional)

A Printer MAY send announcements: a `NOTIFY` with `NTS: ssdp:alive`, sent to the SSDP group, with the same `USN`, `LOCATION` and identity headers as its search response and within the same size limit ([Search response](#search-response-printer--client)). An announcement means the same as a search response.

This protocol gives no meaning to `NT`, to `CACHE-CONTROL` or to an `ssdp:byebye`.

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

Through the identity page a Printer is added by its address, also where a search does not reach it ([Network scope](#network-scope)).

The identity page is the answer to a `GET /` over plain HTTP, sent to the port given with the Printer's address, or to 8280, the default port, when none is given. A Printer MUST serve it without asking for credentials, with status `200` and a `text/plain` body that holds a `device_id=` line. A body in which `device_id=` is not followed by a non-empty value does not identify a Printer.

A Printer MAY answer a request whose `Accept` names the media type `text/html` itself with a web page for people instead. It MUST answer every other request with the identity page, including one with no `Accept` and one whose `Accept` holds only wildcards such as `*/*` or `text/*`. A Client MUST NOT name `text/html` in the `Accept` of its request for the identity page.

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
| `device_id=` | string | Yes | The `device_id` ([Device identity](#device-identity)). |
| `model_id=` | string | No | The `model_id`. |
| `device_name=` | string | No | The `device_name`. |
| Other lines | — | No | A Printer MAY add lines, within the rule below. This protocol gives them no meaning. |

The body has one `key=value` per line, and a Printer MUST keep each value on one line. A value is the text after the key, up to the end of its line, without the white space at either end. A Client MAY find a key by the **first occurrence of the key's text anywhere in the body**. A Printer therefore MUST NOT send a key's text before that key's own line: neither in another key that ends in it, such as `vendor_device_id=`, nor in a value that holds it, such as a `device_name` that contains `model_id=` on a line before the `model_id=` line.

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Note over Client: the Client has the address 192.0.2.10
    Client->>Printer: GET http://192.0.2.10:8280/
    Printer-->>Client: 200 text/plain (device_id=…, model_id=…, device_name=…)
```

## Ports and the LAN connection

The LAN session that follows discovery is defined in [LAN connection and handshake](02-lan-connection.md), and its port in [Addressing](02-lan-connection.md#addressing). Instead of that port, a Client MAY use the port at which it learned of the Printer: the port of `LOCATION`, or the port given with the address. A Printer SHOULD therefore serve the identity page on port 8280, the port of `/mqtt`, and name that port in `LOCATION`, so that every Client reaches `/mqtt`.

## Network scope

The address of a Printer found by a search response or an announcement is the **source address of that datagram**; the host of `LOCATION` carries nothing. A Printer MUST therefore send each search response and each announcement from an address at which its HTTP endpoints ([LAN HTTP surface](02-lan-connection.md#lan-http-surface)) are reachable, `/mqtt` ([Addressing](02-lan-connection.md#addressing)) included.

Discovery is IPv4 multicast on one network segment: neither a Client's search nor a Printer's announcement crosses a router.
