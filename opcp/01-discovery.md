# Discovery

Part of the [Orca Printing Communication Protocol](README.md) specification.

Discovery is how a Slicer finds out that a Printer is on the local network, what the Printer is called, which model it is, and which address to connect to. A Printer that implements it appears in OrcaSlicer's device list on its own. A Printer that does not can still be added by typing its address, which uses a smaller part of the same contract. Build this part first: everything that follows (the LAN connection, status reports, printing) is keyed by the device identity that discovery establishes.

## What a Printer must do

1. MUST generate a `device_id` once, never change it, and use the same value in the device description, the SSDP `USN`, the identity page and the MQTT topics ([Device identity](#device-identity)).
2. MUST listen on UDP port 1900, joined to `239.255.255.250` on the LAN interface, and answer an `M-SEARCH` with `ST: urn:schemas-upnp-org:device:Basic:1` with a unicast `HTTP/1.1 200 OK` sent to the requester's address and port ([SSDP search](#ssdp-search)).
3. SHOULD send that response within 2 s, the request's `MX` ([Search response](#search-response-printer--slicer)).
4. MUST send that response from an address on which the Printer's HTTP endpoint is reachable, because the Slicer ignores the `LOCATION` host ([Network scope](#network-scope)).
5. MUST put `USN: uuid:<device_id>::urn:schemas-upnp-org:device:Basic:1` and a `LOCATION` in the response ([Search response](#search-response-printer--slicer)).
6. SHOULD give `LOCATION` an explicit port (`http://<ip>:8280/<path>`), and SHOULD send no `SERVER` header: a non-empty one that lacks `OrcaSonar` makes the Slicer ignore the response ([Search response](#search-response-printer--slicer)).
7. MUST answer an unauthenticated `GET <path>` on that port with `200` and a UPnP description, `<root><device><UDN>uuid:<device_id></UDN>` ([Device description](#device-description-slicer--printer-http)).
8. SHOULD put `friendlyName` and `modelNumber` (an OrcaSlicer profile `model_id`) in that description ([Device identity](#device-identity)).
9. MUST, to be added by address, answer an unauthenticated `GET /` with `text/plain` that carries a `device_id=<device_id>` line (add-by-IP runs on Windows and Linux), and SHOULD add `device_name=` and `model_id=` lines that give the added printer its name and model ([Manual add by IP address](#manual-add-by-ip-address)).
10. MUST serve the LAN MQTT-over-WebSocket endpoint at `/mqtt` on TCP 8280, accepting user name `orcasonar` and the access code as the password ([Ports and the LAN connection](#ports-and-the-lan-connection)).
11. MUST generate an access code of 8 to 12 ASCII letters and digits, and SHOULD show it to the user ([LAN authentication and the access code](02-lan-connection.md#lan-authentication-and-the-access-code)).

Items 2 and 4 to 7 are the minimum a Printer must emit to appear in OrcaSlicer through discovery, and item 9 to be added by address; item 10 lets the Slicer connect.

## Mechanisms at a glance

| Mechanism | Transport | Used by the Slicer's Orca agent | Printer requirement |
|---|---|---|---|
| SSDP search: `M-SEARCH`, then a unicast response | UDP, IPv4 multicast `239.255.255.250:1900` | Yes. It is the only way the agent finds printers on its own | REQUIRED for automatic discovery |
| Device description at the response's `LOCATION` | HTTP `GET` | Yes. It is where SSDP discovery reads identity | REQUIRED for automatic discovery |
| Identity page `GET /` | HTTP `GET` | Yes. It is where add-by-IP reads identity | REQUIRED for add-by-IP |
| SSDP `ssdp:alive` / `ssdp:byebye` announcements | UDP multicast | No | OPTIONAL |
| mDNS / DNS-SD (`_mqtt._tcp`, `_http._tcp`, `_octoprint._tcp`) | UDP `224.0.0.251:5353` | No | OPTIONAL |

The SSDP search and the device description follow the shape of UPnP; the device type, the filters and the way identity is mapped are this protocol's own.

Printers bound to a Cloud account reach the device list through the Cloud printer list, not through discovery ([List printers](10-cloud-client.md#list-printers)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Note over Slicer: Orca agent active, search round starts
    Slicer->>Printer: M-SEARCH * HTTP/1.1 (multicast 239.255.255.250:1900)
    Printer-->>Slicer: HTTP/1.1 200 OK (unicast, USN + LOCATION)
    Slicer->>Printer: GET /upnp/device.xml (datagram source IP, LOCATION port)
    Printer-->>Slicer: 200, UPnP device description (UDN, friendlyName, modelNumber)
    Note over Slicer: device record added or updated, keyed by device_id
    Note over Slicer: printer listed under Other Device, locked until an access code is entered
    Note over Slicer: 3 s window closes, next round after 5 s (idle rounds back off to 60 s)
```

## Device identity

Discovery carries three identity attributes. Both discovery paths carry them, and later chapters rely on them.

| Field | Type | Required | Description |
|---|---|---|---|
| `device_id` | string | Yes | The primary key of the printer. It is carried as UPnP `UDN` `uuid:<device_id>`, in the SSDP `USN`, and as `device_id=` on the identity page. The Slicer stores the access code and last address under this key, and uses it in the MQTT topics `device/{device_id}/report` and `device/{device_id}/request` and in the LAN client id `orcaslicer-lan-{device_id}-{8 hex}`. |
| `device_name` | string | No | The display name, the owner's name for this printer. It is carried as UPnP `friendlyName` and as `device_name=`. When it is empty or absent, the Slicer shows `orcasonar`. The field of the same name in the Cloud register request is a different thing, the model's name ([Register request](09-cloud-printer.md#register-request)). |
| `model_id` | string | No | The printer model. It is carried as UPnP `modelNumber` and as `model_id=`. When it is empty or absent, the Slicer uses `orcasonar`. |

Rules for `device_id`:

- It MUST be unique per printer and stable across reboots, address changes and firmware updates. A changed id shows up as a new printer: the stored access code is lost and the old MQTT topic namespace is orphaned.
- It MUST be identical in the device description, the SSDP `USN`, the identity page and the MQTT topics.
- It MUST be usable as a single MQTT topic level, so it MUST NOT contain `/`, `+` or `#`. It SHOULD be a lowercase DNS label: 1–63 characters from `[a-z0-9-]`, with no leading or trailing `-`.

Rules for `model_id`:

- It SHOULD equal the `model_id` of the printer's OrcaSlicer system profile, for example `Qidi-Q1Pro`.
- When it matches a vendor model, the device list shows that model's name. The value `orcasonar` shows as "OrcaSonar Printer", and any other value shows as "Unknown".
- Before a print is sent, the Slicer compares `model_id` with the `model_id` of the active printer preset. When both are present and differ, the *Send print job* dialog reports that the selected printer is incompatible with the print file configuration and disables *Send* ([L-SLICER-19](appendix-c-known-limitations.md#l-slicer-19)). A preset with no vendor model skips the check: the dialog then notes that the printer's model is unknown and still sends. Because an absent `model_id` becomes `orcasonar`, a Printer that leaves it out cannot be printed to from any vendor preset.
- A Printer whose users print from a vendor's system preset MUST therefore report that preset's `model_id`.

A vendor whose model has no OrcaSlicer system profile yet has no matching `model_id`. Its users can send prints only from a custom printer preset that has no vendor model. Adding printer profiles to OrcaSlicer is outside this protocol; version 1.1 defines no other way to register a model.

Discovery does not carry a firmware version or protocol capabilities. The Printer reports those after the LAN connection is up ([Status reporting](04-status-reporting.md)).

> **Reference implementation.** OrcaSonar generates `device_id` on first start as `orcasonar-` followed by 10 lowercase hex characters (40 random bits), for example `orcasonar-0a1b2c3d4e`, and never rotates it. In its default state its `device_name` and `model_id` are empty, so the Slicer lists it as `orcasonar` with the model "OrcaSonar Printer".

## SSDP search

The Printer MUST listen on UDP 1900, joined to the group `239.255.255.250` on its LAN interface. It MUST answer a search whose `ST` is `urn:schemas-upnp-org:device:Basic:1`.

The Slicer searches in rounds while the Orca agent is active. Each round sends one `M-SEARCH` and collects responses for 3 s. While a Printer is present it receives an `M-SEARCH` about every 8 s, and a device-description request after every response it sends. [When the Slicer searches](#when-the-slicer-searches) gives the start conditions and the back-off between rounds.

### M-SEARCH request (Slicer → Printer)

For each round the Slicer opens a new IPv4 UDP socket bound to an ephemeral port on all addresses, sends the request below to `239.255.255.250:1900`, and reads replies on that same socket. Lines end in CRLF and the request ends with an empty line.

```http
M-SEARCH * HTTP/1.1
HOST: 239.255.255.250:1900
MAN: "ssdp:discover"
MX: 2
ST: urn:schemas-upnp-org:device:Basic:1

```

### Search response (Printer → Slicer)

The Printer answers with one unicast datagram sent to the request's source address and source port. The Slicer never reads from port 1900. The response SHOULD arrive within `MX` (2 s). The Slicer reads responses only until 3 s after its request: anything still unread then, including a datagram queued behind a slow description fetch, is discarded. It reads each datagram into a 4096-byte buffer, so a larger one is truncated.

A search response from a Printer that is not OrcaSonar:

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
| `USN` | string | Yes | Must be `uuid:<device_id>::urn:schemas-upnp-org:device:Basic:1`. The Slicer checks, case-insensitively, that the value starts with `uuid:` and contains `::urn:schemas-upnp-org:device:basic:1`. It does not take the identity from this header. |
| `LOCATION` | string (URL) | Yes | The URL of the device description. It must contain `://`. The Slicer ignores the host part and uses the datagram's source address instead. It takes the port from the URL, and uses **8280 when the URL has no port**, never 80. A non-numeric port rejects the response. The path, including any query string, is kept. |
| `SERVER` | string | Conditional | When present with a non-empty value, it MUST contain `OrcaSonar` as a case-insensitive substring anywhere in the value (for example `SERVER: Linux/6.1 UPnP/1.1 ExampleFW/2.3 OrcaSonar/1.1`), or the response is ignored ([L-SLICER-06](appendix-c-known-limitations.md#l-slicer-06)). A response without `SERVER`, or with an empty value, is accepted. Version 1.1 defines no vendor-neutral token, so a Printer that is not OrcaSonar SHOULD omit `SERVER`. |
| `ST` | string | No | `urn:schemas-upnp-org:device:Basic:1`. The Slicer does not read it. |
| `CACHE-CONTROL` | string | No | `max-age=<seconds>`. The Slicer does not read it. |
| `EXT` | string | No | Empty, as UPnP requires. The Slicer does not read it. |

Header names are matched case-insensitively, lines may end in LF or CRLF, values are trimmed, and the first line carrying a header name wins; if its value is empty, the header counts as absent. The Slicer does not check the status line. Other standard SSDP headers are allowed and ignored.

The `USN` and `SERVER` checks are the Orca filter: they keep other UPnP `Basic:1` devices, such as routers and media servers, out of the device list. A stock Moonraker answers only `upnp:rootdevice` and `ssdp:all` searches, with a `upnp:rootdevice` `USN`, so it never answers this search.

> **Reference implementation.** OrcaSonar sends the headers in the order shown, with `SERVER: OrcaSonar/1.1 UPnP/1.1` between `LOCATION` and `CACHE-CONTROL`. It answers an `M-SEARCH` only when `MAN` is exactly `"ssdp:discover"` and `ST` is `ssdp:all`, `upnp:rootdevice` or `urn:schemas-upnp-org:device:Basic:1`, and always with the `Basic:1` `ST` and `USN`. It answers at once, without the random `MX` delay, from its socket on UDP port 1900, and it also answers a search sent by unicast to that port.

### Announcements (optional)

The Slicer never binds UDP 1900 and never joins the multicast group, so it ignores `NOTIFY` messages, both `ssdp:alive` and `ssdp:byebye`. A Printer MAY send them for other UPnP clients.

```http
NOTIFY * HTTP/1.1
HOST: 239.255.255.250:1900
NT: urn:schemas-upnp-org:device:Basic:1
NTS: ssdp:alive
USN: uuid:printer-0a1b2c3d4e::urn:schemas-upnp-org:device:Basic:1
LOCATION: http://192.0.2.10:8280/upnp/device.xml
CACHE-CONTROL: max-age=180

```

> **Reference implementation.** OrcaSonar multicasts `ssdp:alive` every 60 s, the first one 60 s after start-up, on every active multicast-capable IPv4 interface, with the same type, `USN`, `LOCATION` and `SERVER` it uses in search responses. It never sends `ssdp:byebye`, not even when it shuts down.

## Device description (Slicer → Printer, HTTP)

The Printer serves a UPnP device description at the `LOCATION` URL. It SHOULD answer within a few hundred milliseconds: the Slicer handles responses one at a time inside the 3 s search window, so a slow description delays every other printer in the same round.

For every accepted response the Slicer sends `GET <scheme>://<datagram source IP>:<LOCATION port><LOCATION path>`, with `/` as the path when `LOCATION` has none. The scheme is the one in `LOCATION`, so an `https://` `LOCATION` is fetched over TLS, without certificate verification; the LAN session that follows uses plain `ws://` either way ([TLS](02-lan-connection.md#tls)), and a Printer SHOULD advertise `http://`. The Slicer uses no authentication, follows redirects, and requires a final status of `200`. It allows 4 s to connect and 6 s for the whole request, and it does not check `Content-Type`.

```http
GET /upnp/device.xml HTTP/1.1
Host: 192.0.2.10:8280
User-Agent: OrcaSlicer/<version>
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
| `root/device/device_id` | string | No | The id to use when `UDN` does not start with `uuid:`. |
| `root/device/device_name` | string | No | The name to use when `friendlyName` is empty or absent. If this is also empty, the name becomes `orcasonar`. |
| `root/device/model_id` | string | No | The model to use when `modelNumber` is empty or absent. If this is also empty, the model becomes `orcasonar`. |
| `root/device/deviceType`, `manufacturer`, `modelName`, `root/specVersion` | string | No | Not read by the Slicer. They are present for UPnP conformance. |

The parser matches the literal element names `root`, `device`, `UDN` and so on. A default namespace (`xmlns="urn:schemas-upnp-org:device-1-0"`) is fine, but prefixed element names such as `<upnp:root>` are not recognised. All values are trimmed.

> **Reference implementation.** OrcaSonar sends the description as `application/xml`, with its `modelName` fixed to `OrcaSonar Core LAN MVP`. With nothing configured it sends `<friendlyName></friendlyName>` and `<manufacturer></manufacturer>` and leaves `modelNumber` out, and the Slicer then records the name and model as `orcasonar`.

## Manual add by IP address

A Printer that serves the identity page `GET /` can also be added by typing its address, which reaches a printer that discovery cannot, for example one on another subnet or behind a VPN. The user enters an address and an access code ([The add-by-address dialog](#the-add-by-address-dialog)).

The Slicer probes `GET http://<host>:<port>/` with plain HTTP, even when the user typed `https://`. The port is the one typed, or 8280 when none was typed. As with the device description, it allows 4 s to connect and 6 s in total, and requires status `200`. Any body in which `device_id=` is followed by a non-empty value identifies a printer.

```http
GET / HTTP/1.1
Host: 192.0.2.10:8280
User-Agent: OrcaSlicer/<version>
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
| `device_name=` | string | No | The display name. When absent or empty, the Slicer shows `orcasonar`. |
| `model_id=` | string | No | The model id. When absent or empty, the Slicer uses `orcasonar`. |
| `OrcaSonar running`, `mqtt=` | string | No | OrcaSonar-specific. The Slicer ignores them. `mqtt=` is the broker address as seen from the printer itself and is not reachable from the LAN. |

The body has one `key=value` per line, and the Slicer does not check `Content-Type`. For each key, the Slicer finds the **first occurrence of the key text anywhere in the body** and takes the value up to the end of that line, trimmed. A Printer MUST NOT place another key that ends in the same text, such as `cloud_device_id=`, before the real one, and MUST keep each value on one line.

> **Reference implementation.** OrcaSonar sends the page as `text/plain; charset=utf-8`. It starts with the line `OrcaSonar running`, ends with an `mqtt=` line such as `mqtt=127.0.0.1:2026`, and carries `device_name=` and `model_id=` only when those values are set.

On success the Slicer creates the record with `connect_type` `lan` and `bind_state` `free`. It stores the address exactly as typed, saves the access code, selects the printer and connects, on port 8280 even when another port was typed ([Ports and the LAN connection](#ports-and-the-lan-connection)). The probe runs on Windows and Linux only, so on macOS a Printer whose `device_id` follows the rules above can be added only through discovery ([L-SLICER-07](appendix-c-known-limitations.md#l-slicer-07)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Note over Slicer: user enters 192.0.2.10 and the access code
    Slicer->>Printer: GET http://192.0.2.10:8280/
    Printer-->>Slicer: 200 text/plain (device_id=…, device_name=…, model_id=…)
    Slicer->>Slicer: create the lan/free record, save the access code, select the printer
    Slicer->>Printer: WebSocket upgrade GET /mqtt, MQTT CONNECT (port 8280)
    Printer-->>Slicer: CONNACK
```

Two later effects of the stored address reach the Printer:

- A discovery sighting replaces the stored address with `<source IP>:<LOCATION port>`, so a printer added as `https://…` connects with `ws://` from then on ([L-SLICER-08](appendix-c-known-limitations.md#l-slicer-08)).
- Adding a printer by address also copies the typed address into the active preset's print-host field, and a typed port into its print-host port. Whenever the user changes to a printer preset that has a print host, the Slicer selects the printer whose `device_id` or stored address equals that print host, taken without scheme or path and combined with the print-host port when one is set. When none matches, for example because discovery has since rewritten the address, the Slicer creates a printer whose `device_id` and name are that address and whose access code is the preset's API key (or `88888888`), and connects to it. The Printer then sees a LAN connection whose client id and topics carry the address instead of its `device_id` ([L-SLICER-14](appendix-c-known-limitations.md#l-slicer-14)). A Printer need not serve such a session: it publishes only on `device/{device_id}/report`, so the address-keyed printer shows no status, and the user selects the discovered printer instead. A Printer MAY refuse the SUBSCRIBE to another device's report topic.

## Ports and the LAN connection

A Printer MUST serve `/mqtt` on TCP 8280, because **the connection always uses port 8280** ([L-SLICER-01](appendix-c-known-limitations.md#l-slicer-01)). The Slicer strips the port from the stored address and ignores the preset's print-host port, so it reads the device description from the port in `LOCATION` (and probes the identity page on the port the user typed) but opens the LAN connection on 8280 whatever port discovery reported or the user typed. A Printer SHOULD serve the device description and the identity page on the same port and name 8280 in `LOCATION`: the Slicer probes the identity page on 8280 when the user types no port.

The LAN connection is MQTT over WebSocket at `ws://<host>:8280/mqtt` (`wss://` when the stored address starts with `https`), with user name `orcasonar` and the access code as the password ([Addressing](02-lan-connection.md#addressing), [LAN connection and handshake](02-lan-connection.md)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Note over Slicer: printer listed as locked
    Note over Slicer: user enters the access code
    Slicer->>Slicer: save device_id, dev_ip, model, access code
    Slicer->>Printer: WebSocket upgrade GET /mqtt (port 8280)
    Slicer->>Printer: MQTT CONNECT (username orcasonar, password = access code)
    Printer-->>Slicer: CONNACK
    Slicer->>Printer: SUBSCRIBE device/printer-0a1b2c3d4e/report
```

## Network scope

The Slicer always uses the **source address of the response datagram** and never the `LOCATION` host, so the Printer MUST send its response from an address at which its HTTP endpoint is reachable.

On the Slicer side, discovery uses IPv4 only. The `M-SEARCH` leaves through the operating system's default multicast interface, with the default multicast TTL (1 on common operating systems, so it never crosses a router). The Slicer neither loops over its interfaces nor sends a unicast `M-SEARCH`, so automatic discovery covers only the network segment of that interface. Printers on other subnets, across a VPN, or inside a container network without multicast forwarding must be added by IP, which is possible only on Windows and Linux.

> **Reference implementation.** OrcaSonar serves `/upnp/device.xml`, `/` and `/mqtt` without HTTP authentication on its HTTP port (8280 by default). `LOCATION` and the mDNS records always name that port, so with any other value the Slicer discovers the printer but cannot connect to it.

## mDNS / DNS-SD advertisements (optional)

The Orca agent does not use mDNS. A Printer MAY advertise DNS-SD services for other tools, and for OrcaSlicer's physical-printer **Browse** dialog. That dialog fills in the print host for the OctoPrint-compatible host type, a separate path from the Orca agent.

<details>
<summary>The services OrcaSonar registers, and how the Browse dialog reads them</summary>

OrcaSonar registers every service with the instance name `<device_id>` and the host `<device_id>.local.`:

| Service | Port | TXT | When advertised |
|---|---|---|---|
| `_mqtt._tcp.local.` | MQTT TCP port (2026) | `device_id=<device_id>` | Always, while mDNS is enabled |
| `_http._tcp.local.` | HTTP port (8280) | `device_id=<device_id>` | Always, while mDNS is enabled |
| `_octoprint._tcp.local.` | HTTP port (8280) | `device_id=<device_id>`, `path=/`, `version=OrcaSonar <version>` | Only while the Moonraker-compatible API is served on the HTTP port, the HTTP listener is not bound to loopback, and the record would carry an IPv4 address |

```text
_octoprint._tcp.local.                     PTR  printer-0a1b2c3d4e._octoprint._tcp.local.
printer-0a1b2c3d4e._octoprint._tcp.local.  SRV  port=8280 target=printer-0a1b2c3d4e.local.
printer-0a1b2c3d4e._octoprint._tcp.local.  TXT  "device_id=printer-0a1b2c3d4e" "path=/" "version=OrcaSonar 1.2.3"
printer-0a1b2c3d4e.local.                  A    192.0.2.10
```

The Browse dialog queries `_octoprint._tcp.local` only, with 3 retries and a 4 s timeout. It reads the TXT keys `version`, shown in the "OctoPrint version" column, `model`, where a value of `SL1` hides the entry for FFF printers, and `path`. It builds the address from the A record, or the AAAA record when there is no A record, and when a message carries several A records the last one wins. The address takes the form `<ip>:<port>`. The port is left out for 80 and for 443, which also adds the `https://` prefix, and `path` is appended unless it is `/`. Because an IPv6 address is not bracketed in that form, a record that carries only AAAA is unusable. OrcaSonar therefore withholds `_octoprint._tcp` in that case.

</details>

## How OrcaSlicer behaves (informative)

This section describes how OrcaSlicer's device list and dialogs use discovery. None of it changes what a Printer must do; it helps when testing against OrcaSlicer.

### When the Slicer searches

The Slicer searches only while the active printer preset uses the Orca agent. That is the case when the preset's `printer_agent` option is `orca`, or when it is empty and the preset's vendor is not one that OrcaSlicer assigns to another agent by default. The Slicer finds the vendor by looking up the preset's `printer_model` among the vendor profiles, so:

| Printer preset | Agent when `printer_agent` is empty |
|---|---|
| A system preset of a vendor that OrcaSlicer does not assign to another agent | Orca |
| A user preset derived from such a system preset (it keeps the parent's `printer_model`) | Orca |
| A custom printer the user created without a vendor model | Orca |
| A system preset of a vendor that OrcaSlicer assigns to another agent, or a user preset derived from one | That agent |

A user picks another agent, or forces the Orca agent on a preset assigned to another agent, in the printer settings: page *Basic information*, group *Advanced*, option *Printer Agent* (shown in the *Advanced* settings mode and above), where the Orca agent is listed as *Orca*. Choosing the default agent of the preset stores an empty value. A vendor's system profile normally leaves `printer_agent` empty and so gets the Orca agent; until it ships, users of a printer get the Orca agent from a custom printer or from a preset of any vendor that is not assigned to another agent.

For a preset of a vendor that is not assigned to another agent, OrcaSlicer shows the native device page, and with it the device selection list and printing through the agent, only while the preference *Use printer agents instead of print hosts* is on. It is off by default, and the *Device* tab then asks for a print-host connection instead ([L-SLICER-20](appendix-c-known-limitations.md#l-slicer-20)).

Searching starts in either of these cases:

- at startup or on a switch to such a preset, if the Orca agent already has a printer: a LAN printer with a stored access code, or a printer bound to the user's Cloud account;
- otherwise, the first time the user opens the device selection list.

Once started, searching runs until the agent shuts down, normally when the Slicer exits. It keeps running after the user switches to a preset that uses another agent; its results are then discarded, but Printers still receive the searches and description requests. The first round starts at once. The time to the next round depends on the result:

| Round result | Wait before the next round |
|---|---|
| At least one printer accepted | 5 s |
| No printer accepted | 5 s, 10 s, 20 s, 40 s, then 60 s for every later idle round. The sequence resets after any round that accepts a printer. |

### How the Slicer records a printer

The Orca agent turns each accepted printer into the device record below and passes it to the device list. A printer is recorded at most once per round. On later rounds the record is refreshed by `dev_id`: the name and model are replaced with the reported ones, and if the address changed, `dev_ip` is updated (see `connection_name` below). Nothing removes a printer that stops answering: it stays listed until the Slicer exits. The record is internal to the Slicer, but a printer-agent plugin that reports discovery results uses the same JSON.

```json
{"bind_state":"free","connect_type":"lan","connection_name":"printer-0a1b2c3d4e","dev_id":"printer-0a1b2c3d4e","dev_ip":"192.0.2.10:8280","dev_name":"Workshop Q1 Pro","dev_signal":"0","dev_type":"Qidi-Q1Pro","sec_link":"secure","ssdp_version":"v1"}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `dev_id` | string | Yes | `device_id`. |
| `dev_name` | string | Yes | `device_name`, or `orcasonar`. |
| `dev_type` | string | Yes | `model_id`, or `orcasonar`. |
| `dev_ip` | string | Yes | `<datagram source IPv4>:<LOCATION port>`. |
| `dev_signal` | string | Yes | Always `"0"`. |
| `connect_type` | string | Yes | Always `"lan"`. Only `lan` records are treated as LAN printers. `farm` is mapped to `lan`, and a `cloud` value is refused by add-by-IP. |
| `bind_state` | string | Yes | Always `"free"`. Only `free` records are listed and connectable. `occupied` is refused by add-by-IP. |
| `sec_link` | string | No | Always `"secure"`. It has no effect for Orca printers. |
| `ssdp_version` | string | No | Always `"v1"`. It has no effect for Orca printers. |
| `connection_name` | string | No | Always the same as `dev_id`. A known printer's address is updated when its stored connection name is empty or matches this value. |

If any required field is missing or is not a string, the record is dropped without a message. A record may also carry `dev_version` (a firmware string), which the device list ignores. Every value except identity and address is a constant set by the Slicer. The only things a Printer controls are `UDN`, `friendlyName`, `modelNumber` (or their fallbacks `device_id`, `device_name` and `model_id`), the `LOCATION` port, and the address it responds from.

### Listing and unlocking a discovered printer

A discovered printer is listed under "Other Device" in a locked state until the user enters its access code, unless an access code is already stored for its `device_id`. The access-code dialog accepts ASCII letters and digits only, at most 12 characters (the field takes no more) and no minimum length, and an empty entry becomes `88888888`. The Slicer then saves the device id, name, address, model and access code, moves the printer to "My Device", and reloads it at the next start. After that, the printer appears without waiting for discovery, and every later sighting updates its name, model and address.

### The add-by-address dialog

The dialog asks for an address and an access code:

| Field | Type | Required | Description |
|---|---|---|---|
| IP | string | Yes | `host`, `host:port`, `http://host[:port][/…]` or `https://host[:port][/…]`. It must contain no whitespace. |
| Access Code | string | No | ASCII letters and digits only, either empty or at least 8 characters, with no upper limit. An empty entry becomes `88888888`. |
| HTTPS CA file | path | No | Used for a `wss://` connection to a self-signed Printer. |

If the probe fails, the dialog shows "Failed to connect to printer." and offers a "Manual Setup" form. That form asks for a printer name, a serial number of exactly 15 characters, which it converts to upper case and uses as the `device_id`, and a model from a fixed built-in list. It records the printer without probing it, so it can describe an Orca printer only if that printer's `device_id` is 15 upper-case characters, and even then only with a model id from that list.

On macOS the Slicer never probes: pressing **Connect** goes straight to the Manual Setup form.

## Implementation checklist

- [ ] Generate a unique `device_id` once, persist it, and never change it. Use the same value in `UDN`, `USN`, the identity page and the MQTT topics, as a lowercase DNS label with no `/`, `+` or `#`.
- [ ] Serve HTTP on TCP 8280: the device description, `GET /`, and `/mqtt`.
- [ ] Join `239.255.255.250:1900` (IPv4) and answer `M-SEARCH` for `urn:schemas-upnp-org:device:Basic:1` by unicast within 2 s.
- [ ] Send `USN: uuid:<device_id>::urn:schemas-upnp-org:device:Basic:1`, a `LOCATION` with an explicit port, and no `SERVER` header.
- [ ] Send each response from the address that serves HTTP. Do not rely on the `LOCATION` host.
- [ ] Return the UPnP description with an un-prefixed `root/device/UDN` of `uuid:<device_id>`, plus `friendlyName` and `modelNumber`, in well under 4 s and without authentication.
- [ ] Set `modelNumber` and `model_id=` to the printer's OrcaSlicer profile `model_id`. Set `friendlyName` and `device_name=` to a human name.
- [ ] Return `text/plain` from `GET /` with single-line `device_id=`, `device_name=` and `model_id=` entries, with no other key ending in those names placed before them.
- [ ] Generate an access code of 8 to 12 ASCII letters and digits (the add-by-IP dialog needs at least 8, the dialog for a discovered printer takes at most 12), show it to the user, and accept it as the LAN MQTT password.
- [ ] Optionally send `ssdp:alive` announcements and register `_http._tcp`, `_mqtt._tcp` and `_octoprint._tcp` (TXT `device_id`, `path=/`, `version`) for other clients. The Orca agent uses neither.
