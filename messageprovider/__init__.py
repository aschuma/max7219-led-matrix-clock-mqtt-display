import json
import logging

import paho.mqtt.client as mqtt

import ttldict

log = logging.getLogger(__name__)

class MessageProvider:
    
    def __init__(self, mqtt_config):
        self.ttl_cache = ttldict.TTLOrderedDict(60 * 3)
        self.config = mqtt_config
        self.client = None
    
    def loop_start(self, on_reading=None):
        def mqtt_on_connect(cl, userdata, flags, reason_code, properties):
            if reason_code == 0:
                cl.subscribe("display/#")
        
        def mqtt_on_connect_fail(cl, userdata):
            log.warning("MQTT broker %s:%s is unreachable, trying again",
                        self.config.mqtt_server['ip_address'],
                        self.config.mqtt_server['port'])
        
        def mqtt_on_message(cl, userdata, msg):
            try:
                reading = json.loads(msg.payload)
                if not isinstance(reading, dict):
                    raise ValueError("expected a JSON object")
                weight = reading.get("weight")
                if isinstance(weight, bool) or not isinstance(
                        weight, (int, float)):
                    raise ValueError("weight must be a number")
                self.format_reading(reading)
                if on_reading is not None:
                    on_reading(reading)
            except (TypeError, ValueError, KeyError) as exc:
                log.warning("Ignoring MQTT reading on %s: %s: %s", msg.topic,
                            type(exc).__name__, exc)
                return
            self.ttl_cache[msg.topic] = reading
        
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_connect = mqtt_on_connect
        self.client.on_connect_fail = mqtt_on_connect_fail
        self.client.on_message = mqtt_on_message
        self.client.username_pw_set(
            username=self.config.mqtt_server['username'],
            password=self.config.mqtt_server['password'])
        # Not connect(): it raises if the broker is unreachable. This way the
        # network thread connects, and keeps trying until it succeeds.
        self.client.connect_async(
            self.config.mqtt_server['ip_address'],
            self.config.mqtt_server['port'], 60)
        self.client.loop_start()
    
    def loop_stop(self):
        if self.client is not None:
            self.client.disconnect()
            self.client.loop_stop()
            self.client = None
    
    def readings(self):
        return sorted(self.ttl_cache.values(), key=lambda reading: reading["weight"])

    def messages(self):
        return [self.format_reading(reading) for reading in self.readings()]

    @staticmethod
    def format_reading(reading):
        return f'{reading["name"]} {reading["value"]}{reading["unit"]}'.strip()
