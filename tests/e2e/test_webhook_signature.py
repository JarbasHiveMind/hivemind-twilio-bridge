"""Only a request that Twilio signed reaches the assistant.

The bridge runs its real HiveMind client against a real hivemind-core on a
loopback port. Only the outbound client of Twilio is a mock.
"""
import base64
import hashlib
import hmac
from queue import Queue
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from hivemind_bus_client.message import HiveMessageType
from hivescope import Link, TopologyBuilder

from hivemind_twilio_bridge import HiveMindTwilioBridge

ACCESS_KEY = "bridge-access-key"
PASSWORD = "pinned-horse-battery-staple-92"
AUTH_TOKEN = "twilio-auth-token"
WEBHOOK_URL = "http://testserver/sms"
ALLOWED = ["recognizer_loop:utterance"]


@pytest.fixture
def topology(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    topology = TopologyBuilder()
    yield topology
    topology.stop_all()


@pytest.fixture
def server(topology):
    server = topology.add_master("M0", use_loopback=True)
    server.register_satellite(ACCESS_KEY, password=PASSWORD, allowed_types=ALLOWED)
    return server


@pytest.fixture
def other_satellite(topology, server):
    satellite = topology.add_satellite("S1", server, link=Link(), allowed_types=ALLOWED)
    topology.start_all()
    return satellite


@pytest.fixture
def utterances(server):
    """Each utterance that reaches the OVOS bus."""
    received = Queue()
    server.agent_protocol.bus.on("recognizer_loop:utterance", received.put)
    return received


@pytest.fixture
def bridge(server, other_satellite):
    port = int(server.network_protocol.url.rstrip("/").rsplit(":", 1)[1])
    bridge = HiveMindTwilioBridge(auth_token=AUTH_TOKEN, twilio_client=MagicMock(),
                                  key=ACCESS_KEY, password=PASSWORD,
                                  host="ws://127.0.0.1", port=port)
    bridge.connect_hivemind()
    yield bridge
    bridge.stop()


def _sign(params, auth_token=AUTH_TOKEN, url=WEBHOOK_URL):
    """The algorithm of https://www.twilio.com/docs/usage/security#validating-requests"""
    signed = url + "".join(name + params[name] for name in sorted(params))
    digest = hmac.new(auth_token.encode(), signed.encode(), hashlib.sha1).digest()
    return {"X-Twilio-Signature": base64.b64encode(digest).decode()}


def _sms(text, sender="+15550001111"):
    return {"MessageSid": "SM1", "From": sender, "To": "+15550002222", "Body": text}


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="hivemind-twilio-bridge#14")
def test_a_request_that_twilio_did_not_sign_is_refused(bridge, utterances):
    web = TestClient(bridge.app)
    unsigned = web.post("/sms", data=_sms("no signature"))
    wrong = web.post("/sms", data=_sms("wrong token"),
                     headers=_sign(_sms("wrong token"), auth_token="guess"))
    changed = web.post("/sms", data=_sms("changed text"), headers=_sign(_sms("signed text")))
    web.post("/sms", data=_sms("signed"), headers=_sign(_sms("signed")))

    # one connection keeps the order, so a refused text would arrive first
    assert utterances.get(timeout=30).data["utterances"] == ["signed"]
    assert utterances.empty()
    assert [r.status_code for r in (unsigned, wrong, changed)] == [403, 403, 403]


def test_a_signed_request_is_answered_to_its_sender_only(bridge, server, other_satellite,
                                                         utterances):
    sms = _sms("what time is it")
    response = TestClient(bridge.app).post("/sms", data=sms, headers=_sign(sms))

    assert response.status_code == 200
    utterance = utterances.get(timeout=30)
    assert utterance.data["utterances"] == ["what time is it"]

    replied = Queue()
    bridge.twilio_client.messages.create.side_effect = lambda **sent: replied.put(sent)
    server.emit_on_bus(utterance.reply("speak", {"utterance": "noon"}))
    assert replied.get(timeout=30) == {"body": "noon", "from_": bridge.twilio_number,
                                       "to": "+15550001111"}
    other_satellite.recorder.assert_not_received(HiveMessageType.BUS.value)
