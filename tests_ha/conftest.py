"""A Home Assistant to test in, with a fake Pixoo and a fake RevenueCat."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pixoocat.engine.revenuecat import RevenueCat, RevenueCatError

KEY = "sk_test_key"


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations, socket_enabled):
    """Load custom_components/, and let the watchface reach the fake Pixoo on this machine."""


class FakePixoo:
    """Answers like a Pixoo and remembers the commands."""

    def __init__(self):
        self.commands = []
        pixoo = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                pixoo.commands.append(body)
                data = b'{"ReturnCode":0}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()
        self.address = f"127.0.0.1:{self.server.server_address[1]}"

    def names(self):
        return [c["Command"] for c in self.commands]

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


@pytest.fixture
def pixoo(socket_enabled):
    fake = FakePixoo()
    yield fake
    fake.close()


class FakeRevenueCat:
    """What RevenueCat answers. Set `error` to make it fail."""

    def __init__(self):
        self.today, self.error, self.calls = 100.0, None, 0

    def get(self, client, path, **params):
        self.calls += 1
        if self.error:
            raise self.error
        if client.api_key != KEY:
            raise RevenueCatError("bad key", 401)
        if path == "/projects":
            return {"items": [{"id": "proj1", "name": "Tidepool"}]}
        if path.endswith("/metrics/overview"):
            values = {"mrr": 500, "revenue": 2000.5, "active_subscriptions": 40, "active_trials": 3, "active_users": 900}
            return {"metrics": [{"id": key, "value": value} for key, value in values.items()]}
        return {"value": self.today}


@pytest.fixture(autouse=True)
def revenuecat():
    fake = FakeRevenueCat()
    with patch.object(RevenueCat, "_get", lambda client, path, **params: fake.get(client, path, **params)):
        yield fake


@pytest.fixture(autouse=True)
def discovered():
    """Never ask Divoom's server from a test."""
    with patch("custom_components.pixoocat.config_flow.discover", return_value=[]) as mock:
        yield mock


@pytest.fixture
def entry(hass, pixoo):
    entry = MockConfigEntry(
        domain="pixoocat",
        title="Pixoocat",
        data={"api_keys": [KEY], "project_ids": ["proj1"], "currency": "EUR", "host": pixoo.address, "webhook_id": "hook"},
        options={"buzzer": "off", "celebrate_seconds": 5},
    )
    entry.add_to_hass(hass)
    return entry
