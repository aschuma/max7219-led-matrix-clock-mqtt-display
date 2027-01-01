import json
import socket
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

from display_runtime_v1 import DisplayLoop
from ledfx.recording import FakeClock, RecordingDevice
from ledfx.render import hidden
from messageprovider import MessageProvider


class FakeMQTT:
    def __init__(self, *args, **kwargs):
        pass

    def username_pw_set(self, **kwargs):
        pass

    def connect_async(self, *args):
        pass

    def loop_start(self):
        pass

    def publish_to_callback(self, payload):
        msg = SimpleNamespace(topic="display/sensor",
                              payload=json.dumps(payload).encode())
        self.on_message(self, None, msg)


def make_provider(monkeypatch):
    client = FakeMQTT()
    monkeypatch.setattr("messageprovider.mqtt.Client", lambda *a, **k: client)
    config = SimpleNamespace(mqtt_server=dict(username="", password="",
                                             ip_address="localhost", port=1883))
    return MessageProvider(config), client


def test_mqtt_delivers_valid_readings_and_ignores_bad_payloads(monkeypatch):
    provider, client = make_provider(monkeypatch)
    received = []
    provider.loop_start(on_reading=received.append)
    reading = dict(name="Temp", value="22.5", unit="°C", weight=1)
    client.publish_to_callback({"name": "incomplete"})
    client.publish_to_callback(reading)
    assert received == [reading]
    assert provider.messages() == ["Temp 22.5°C"]


def test_service_queues_valid_mqtt_without_blocking_clock(monkeypatch):
    provider, client = make_provider(monkeypatch)
    clock = FakeClock()
    device = RecordingDevice(clock=clock)
    start = datetime(2026, 12, 30, 12, 34, 59, 900_000)
    loop = DisplayLoop(device, provider, clock=clock,
                       now=lambda: start + timedelta(seconds=clock.now))
    provider.loop_start(on_reading=loop.post_reading)
    reading = dict(name="Temp", value="22.5", unit="°C", weight=1)
    client.publish_to_callback({**reading, "effect_in": "typo"})
    assert provider.messages() == []
    client.publish_to_callback(reading)
    loop.tick()
    clock_zone, message_zone = loop.animator.zones
    assert (clock_zone.W, message_zone.W) == (40, 24)
    assert message_zone.message.text == "Temp 22.5°C"
    client.publish_to_callback({**reading, "name": "Humidity"})
    while clock.now < 0.7:
        loop.tick()
        clock.advance(0.005)
    assert message_zone.message.text == "Temp 22.5°C"
    assert [m.text for m in message_zone.queue] == ["Humidity 22.5°C"]
    expected = clock_zone.renderer.render(hidden("12:35", ":"))
    assert clock_zone.image.tobytes() == expected.tobytes()


def test_service_recap_uses_cached_weight_order(monkeypatch):
    provider, client = make_provider(monkeypatch)
    clock = FakeClock()
    device = RecordingDevice(clock=clock)
    start = datetime(2026, 12, 30, 12, 34, 9, 900_000)
    loop = DisplayLoop(device, provider, clock=clock,
                       now=lambda: start + timedelta(seconds=clock.now))
    provider.loop_start()
    client.publish_to_callback(dict(name="Temp", value="22.5", unit="°C", weight=2))
    client.on_message(client, None, SimpleNamespace(
        topic="display/humidity",
        payload=b'{"name":"Humidity","value":40,"unit":"%","weight":1}'))
    clock.advance(0.15)
    loop.tick()
    playlist = loop.animator.zones[1].playlist
    assert [m.text for m in playlist.messages] == [
        "30.12.2026", "Humidity 40%", "Temp 22.5°C",
    ]


def test_recap_finishes_before_the_next_one_starts(monkeypatch):
    provider, client = make_provider(monkeypatch)
    clock = FakeClock()
    start = datetime(2026, 12, 30, 12, 34, 9, 900_000)
    loop = DisplayLoop(RecordingDevice(clock=clock), provider, clock=clock,
                       now=lambda: start + timedelta(seconds=clock.now))
    provider.loop_start()
    for i in range(12):
        client.on_message(client, None, SimpleNamespace(
            topic=f"display/{i}", payload=json.dumps(dict(
                name="Sensor number", value=i, unit="°C", weight=i)).encode()))
    shown = set()
    while clock.now < 60:
        loop.tick()
        message = loop.animator.zones[1].message
        if message is not None:
            shown.add(message.text)
        clock.advance(0.01)
    assert shown >= {f"Sensor number {i}°C" for i in range(12)}


def test_rejected_reading_is_logged_with_topic_and_reason(monkeypatch, caplog):
    provider, client = make_provider(monkeypatch)
    provider.loop_start()
    client.publish_to_callback(dict(name="Temp", value=1, unit="", weight="x"))
    assert "display/sensor" in caplog.text and "weight" in caplog.text


def test_starts_without_broker_and_connects_once_it_is_there(caplog):
    with socket.create_server(("127.0.0.1", 0)) as server:
        address = server.getsockname()       # closed again: refuses
    provider = MessageProvider(SimpleNamespace(mqtt_server=dict(
        username="", password="", ip_address=address[0], port=address[1])))
    provider.loop_start()                    # must not raise
    try:
        deadline = time.monotonic() + 10
        while "unreachable" not in caplog.text:
            assert time.monotonic() < deadline
            time.sleep(0.01)
        with socket.create_server(address) as server:    # the broker is up
            server.settimeout(10)
            connection, _ = server.accept()
            with connection:
                connection.settimeout(10)
                assert connection.recv(1) == b"\x10"     # MQTT CONNECT
    finally:
        provider.loop_stop()
