"""Unit tests: construct the bridge offline and drive it with mocks.

No live Twilio or HiveMind connection is made. A pre-built mock
twilio.rest.Client and a pre-built mock HiveMessageBusClient are
injected so the bridge never touches the network.
"""
import base64
import hashlib
import hmac
from unittest.mock import MagicMock

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

AUTH_TOKEN = "twilio-auth-token"


def _sign(url, params):
    """The algorithm of https://www.twilio.com/docs/usage/security#validating-requests"""
    signed = url + "".join(name + params[name] for name in sorted(params))
    digest = hmac.new(AUTH_TOKEN.encode(), signed.encode(), hashlib.sha1).digest()
    return {"X-Twilio-Signature": base64.b64encode(digest).decode()}


def _post(bridge, params, *, path="/sms", signed_url="http://testserver/sms", **kwargs):
    client = TestClient(bridge.app)
    return client.post(path, data=params, headers=_sign(signed_url, params), **kwargs)


def _make_bridge(**kwargs):
    from hivemind_twilio_bridge import HiveMindTwilioBridge

    fake_client = MagicMock(name="HiveMessageBusClient")
    fake_twilio = MagicMock(name="TwilioClient")
    fake_twilio.messages = MagicMock()
    fake_twilio.messages.create = MagicMock()

    bridge = HiveMindTwilioBridge(auth_token=AUTH_TOKEN, client=fake_client,
                                  twilio_client=fake_twilio, **kwargs)
    return bridge, fake_client, fake_twilio


def test_import_package_and_version():
    import hivemind_twilio_bridge
    from hivemind_twilio_bridge.version import __version__

    assert isinstance(__version__, str)
    assert __version__
    assert hivemind_twilio_bridge.platform.startswith("HiveMindTwilioBridge")


def test_construct_bridge_without_connecting():
    bridge, fake_client, fake_twilio = _make_bridge()
    assert bridge._connected is False
    fake_client.connect.assert_not_called()


def test_credentials_required_without_injected_twilio_client():
    from hivemind_twilio_bridge import HiveMindTwilioBridge

    with pytest.raises(ValueError, match="account_sid"):
        HiveMindTwilioBridge(auth_token=AUTH_TOKEN, client=MagicMock())


@pytest.mark.parametrize("auth_token", [None, ""])
def test_auth_token_is_always_required(auth_token):
    """Without it no signature can be checked."""
    from hivemind_twilio_bridge import HiveMindTwilioBridge

    with pytest.raises(ValueError, match="auth_token"):
        HiveMindTwilioBridge(auth_token=auth_token, client=MagicMock(),
                             twilio_client=MagicMock())


def test_signature_covers_the_public_url_behind_a_proxy():
    sms = {"From": "+15551234567", "Body": "hello"}
    bridge, fake_client, _ = _make_bridge(public_url="https://example.com/bridge/")
    bridge.connect_hivemind()

    assert _post(bridge, sms).status_code == 403
    fake_client.emit.assert_not_called()
    assert _post(bridge, sms, signed_url="https://example.com/bridge/sms").status_code == 200
    fake_client.emit.assert_called_once()


@pytest.mark.parametrize("public_url, base", [
    (None, "http://testserver"), ("", "http://testserver"),
    ("https://example.com", "https://example.com"),
])
def test_signature_covers_the_query_of_the_webhook_url(public_url, base):
    sms = {"From": "+15551234567", "Body": "hello"}
    bridge, _, _ = _make_bridge(public_url=public_url)

    assert _post(bridge, sms, path="/sms?a=b%20c",
                 signed_url=f"{base}/sms?a=b%20c").status_code == 200
    assert _post(bridge, sms, path="/sms?a=x",
                 signed_url=f"{base}/sms?a=b%20c").status_code == 403


@pytest.mark.parametrize("public_url, base", [
    (None, "http://testserver"), ("https://example.com/bridge", "https://example.com/bridge"),
])
def test_signature_covers_the_path_of_the_request(public_url, base):
    """A path that is added to the app can use the same check."""
    sms = {"From": "+155****4567", "Body": "hello"}
    bridge, _, _ = _make_bridge(public_url=public_url)
    bridge.app.add_api_route("/mms", bridge.handle_sms_webhook, methods=["POST"],
                             dependencies=[Depends(bridge.check_signature)])

    assert _post(bridge, sms, path="/mms", signed_url=f"{base}/mms").status_code == 200
    assert _post(bridge, sms, path="/mms", signed_url=f"{base}/sms").status_code == 403


def test_a_refusal_logs_the_url_that_was_checked(monkeypatch):
    log = MagicMock()
    monkeypatch.setattr("hivemind_twilio_bridge.LOG", log)
    bridge, _, _ = _make_bridge(public_url="https://example.com/bridge")

    assert _post(bridge, {"From": "+155****4567", "Body": "hello"}).status_code == 403
    text, *args = log.warning.call_args.args
    line = text % tuple(args)
    assert line.startswith("refused a webhook request")
    assert "'https://example.com/bridge/sms'" in line


def test_a_form_with_too_many_fields_is_refused_before_the_signature_check():
    """The time that the Twilio SDK needs grows with the square of the field count."""
    bridge, fake_client, _ = _make_bridge()
    bridge.connect_hivemind()
    bridge._request_validator = MagicMock()

    response = TestClient(bridge.app).post("/sms", data={f"f{i}": "" for i in range(10000)})

    assert response.status_code == 400
    bridge._request_validator.validate.assert_not_called()
    fake_client.emit.assert_not_called()


def test_signature_covers_empty_and_non_ascii_parameters():
    bridge, fake_client, _ = _make_bridge()
    bridge.connect_hivemind()

    resp = _post(bridge, {"From": "+15551234567", "Body": "olá 👋", "FromCity": ""})

    assert resp.status_code == 200
    assert fake_client.emit.call_args[0][0].payload.data["utterances"] == ["olá 👋"]


@pytest.mark.parametrize("request_args", [
    {"files": {"Body": ("a.txt", b"hello")}, "data": {"From": "+15551234567"}},
    {"json": {"From": "+15551234567", "Body": "hello"}},
    {"data": {"From": "+15551234567", "Body": "hello"}, "headers": {"Host": "x:port"}},
    {"data": {"From": "+15551234567", "Body": "hello"},
     "headers": {"X-Twilio-Signature": "é".encode()}},
    {},
])
def test_a_malformed_request_is_refused(request_args):
    bridge, fake_client, _ = _make_bridge()
    bridge.connect_hivemind()

    assert TestClient(bridge.app).post("/sms", **request_args).status_code == 403
    fake_client.emit.assert_not_called()


def test_command_line_public_url_reaches_the_signature_check(monkeypatch):
    from click.testing import CliRunner

    from hivemind_twilio_bridge import __main__ as cli

    served = []
    monkeypatch.setattr("hivemind_twilio_bridge.HiveMessageBusClient", MagicMock())
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kwargs: served.append(app))
    result = CliRunner().invoke(cli.main, [
        "--twilio-account-sid", "AC1", "--twilio-auth-token", AUTH_TOKEN,
        "--twilio-number", "+15550002222", "--public-url", "https://example.com",
    ], catch_exceptions=False)

    assert result.exit_code == 0, result.output
    sms = {"From": "+15551234567", "Body": "hello"}
    resp = TestClient(served[0]).post("/sms", data=sms,
                                      headers=_sign("https://example.com/sms", sms))
    assert resp.status_code == 200


def test_connect_hivemind_calls_connect_once_and_registers_handlers():
    """connect_hivemind() must call connect() exactly once, never run_forever()."""
    bridge, fake_client, fake_twilio = _make_bridge()
    bridge.connect_hivemind()

    from hivemind_twilio_bridge import DEFAULT_HANDSHAKE_MAX_RETRIES

    fake_client.connect.assert_called_once_with(
        site_id="twilio", handshake_max_retries=DEFAULT_HANDSHAKE_MAX_RETRIES
    )
    fake_client.run_forever.assert_not_called()
    assert bridge._connected is True
    registered = {call.args[0] for call in fake_client.on_mycroft.call_args_list}
    assert registered == {"speak", "hive.complete_intent_failure"}


def test_connect_hivemind_bounds_handshake_retries():
    """connect() must never be called with unbounded (None) handshake retries.

    hivemind-bus-client's connect() blocks synchronously on the
    handshake; handshake_max_retries=None is its own default and retries
    forever, hanging the bridge against a stalled/unreachable hub.
    """
    bridge, fake_client, fake_twilio = _make_bridge()
    bridge.connect_hivemind()

    _, kwargs = fake_client.connect.call_args
    assert kwargs["handshake_max_retries"] is not None
    assert kwargs["handshake_max_retries"] > 0


def test_handshake_max_retries_is_configurable():
    bridge, fake_client, fake_twilio = _make_bridge(handshake_max_retries=3)
    bridge.connect_hivemind()

    fake_client.connect.assert_called_once_with(site_id="twilio", handshake_max_retries=3)


def test_inbound_sms_forwarded_to_hivemind_after_connect():
    from hivemind_bus_client import HiveMessage, HiveMessageType

    bridge, fake_client, fake_twilio = _make_bridge()
    bridge.connect_hivemind()

    resp = _post(bridge, {"From": "+15551234567", "Body": "turn on the lights"})

    assert resp.status_code == 200
    fake_client.emit.assert_called_once()
    sent = fake_client.emit.call_args[0][0]
    assert isinstance(sent, HiveMessage)
    assert sent.msg_type == HiveMessageType.BUS
    payload = sent.payload
    assert payload.msg_type == "recognizer_loop:utterance"
    assert payload.data["utterances"] == ["turn on the lights"]
    assert payload.context["from_number"] == "+15551234567"
    assert payload.context["session"]["session_id"] == "twilio-+15551234567"


def test_no_forward_before_hivemind_connected():
    bridge, fake_client, fake_twilio = _make_bridge()
    # deliberately not calling bridge.connect_hivemind()

    resp = _post(bridge, {"From": "+15551234567", "Body": "hello"})

    assert resp.status_code == 200
    fake_client.emit.assert_not_called()


def test_empty_body_is_ignored():
    bridge, fake_client, fake_twilio = _make_bridge()
    bridge.connect_hivemind()

    resp = _post(bridge, {"From": "+15551234567", "Body": "   "})

    assert resp.status_code == 200
    fake_client.emit.assert_not_called()


def test_speak_sends_sms_to_originating_number():
    from ovos_bus_client.message import Message

    bridge, fake_client, fake_twilio = _make_bridge()
    msg = Message("speak", {"utterance": "hi there"}, {"from_number": "+15551234567"})
    bridge.handle_speak(msg)

    fake_twilio.messages.create.assert_called_once_with(
        body="hi there", from_=bridge.twilio_number, to="+15551234567"
    )


def test_speak_with_no_from_number_is_ignored():
    from ovos_bus_client.message import Message

    bridge, fake_client, fake_twilio = _make_bridge()
    msg = Message("speak", {"utterance": "hi"}, {})
    bridge.handle_speak(msg)
    fake_twilio.messages.create.assert_not_called()


def test_intent_failure_sends_fallback_sms():
    from ovos_bus_client.message import Message

    bridge, fake_client, fake_twilio = _make_bridge()
    msg = Message("hive.complete_intent_failure", {}, {"from_number": "+15551234567"})
    bridge.handle_intent_failure(msg)

    fake_twilio.messages.create.assert_called_once()
    _, kwargs = fake_twilio.messages.create.call_args
    assert kwargs["to"] == "+15551234567"
    assert "don't know" in kwargs["body"]
