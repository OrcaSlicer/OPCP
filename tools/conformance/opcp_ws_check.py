#!/usr/bin/env python3
"""Probe the LAN session of an OPCP Printer.

  python3 tools/conformance/opcp_ws_check.py HOST PORT DEVICE_ID ACCESS_CODE

Opens the session at /mqtt with the protocol's user name and subprotocol, subscribes to the report topic at QoS 0,
sends the three handshake requests and listens for 40 s. It prints one line per message on the report topic: the
command, the sequence_id, and `ok` or the problems found. Only push_status, get_version and get_capabilities
messages are checked, against orca_printer_comm_v1_1.schema.json and for the `result` a reply has to carry. The last
line gives the longest silence on the topic.

Needs paho-mqtt 2.0 or later and jsonschema 4.0 or later.
"""
import json
import pathlib
import sys
import time

import paho.mqtt.client as mqtt
from jsonschema import Draft202012Validator

SCHEMA = pathlib.Path(__file__).resolve().parents[2] / "orca_printer_comm_v1_1.schema.json"
NAMESPACES = ("pushing", "info", "print", "system", "camera", "xcam", "upgrade", "files", "event")
CHECKED = ("push_status", "get_version", "get_capabilities")
# The three handshake requests.
REQUESTS = (
    {"pushing": {"command": "pushall", "sequence_id": "20002", "version": 1, "push_target": 1}},
    {"info": {"command": "get_version", "sequence_id": "20003"}},
    {"info": {"command": "get_capabilities", "sequence_id": "20004"}},
)
LISTEN_SECONDS = 40


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    host, port, device_id, code = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    schema = Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    report, request = f"device/{device_id}/report", f"device/{device_id}/request"
    seen = [time.monotonic()]

    def on_message(client, userdata, m):
        seen.append(time.monotonic())
        body = json.loads(m.payload)
        # The namespace object, found by key: metadata such as t_utc may come first.
        inner = None
        if isinstance(body, dict):
            inner = next((body[k] for k in body if k in NAMESPACES and isinstance(body[k], dict)), None)
        if inner is None:
            print("no namespace object:", m.payload[:80])
            return
        errors = []
        if inner.get("command") in CHECKED:
            errors = [e.message for e in schema.iter_errors(body)]
            status = inner["command"] == "push_status" and "msg" in inner
            if not status and "result" not in inner:
                errors.append("reply lacks result")
        print(inner.get("command"), inner.get("sequence_id"), "ok" if not errors else errors)

    def on_connect(client, userdata, flags, reason_code, properties=None):
        client.subscribe(report, qos=0)

    def on_subscribe(client, userdata, mid, reason_codes, properties=None):
        for message in REQUESTS:
            client.publish(request, json.dumps(message), qos=0)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"opcp-check-{device_id}",
                         protocol=mqtt.MQTTv311, transport="websockets")
    client.ws_set_options(path="/mqtt")
    client.username_pw_set("orcasonar", code)
    client.on_connect, client.on_subscribe, client.on_message = on_connect, on_subscribe, on_message
    client.connect(host, port, keepalive=60)
    client.loop_start()
    time.sleep(LISTEN_SECONDS)
    client.loop_stop()
    client.disconnect()
    seen.append(time.monotonic())
    print("longest silence on the report topic: %.1f s" % max(b - a for a, b in zip(seen, seen[1:])))


if __name__ == "__main__":
    main()
