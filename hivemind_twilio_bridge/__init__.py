"""HiveMind <-> Twilio SMS bridge.

A HiveMind bridge is a satellite whose input and output are a chat
platform instead of a microphone. This one is a small FastAPI web
server: Twilio POSTs inbound SMS to a webhook this bridge exposes, the
text is forwarded onto the HiveMind bus, and the hub's ``speak`` reply
is sent back to the sender through the Twilio REST API.

Connection lifecycle, spelled out because getting it wrong is the
recurring bug across every HiveMind bridge written so far:

- ``HiveMessageBusClient.connect()`` already starts and owns the
  reconnect worker in a background thread, and blocks synchronously
  until the handshake completes (or fails). Call it exactly once. Do
  not also call ``run_forever()`` afterwards -- there is nothing left
  to start, the connection is already live in its own thread.
- Nothing is forwarded to HiveMind before ``connect()`` returns.
- host/port are configuration, not constants.
- a freshly registered HiveMind client is denied every message type
  until a hub admin runs ``hivemind-core allow-msg
  recognizer_loop:utterance <client_id>`` (and usually ``speak`` too);
  this bridge cannot do that step itself. See the README.
"""
from typing import Optional

from fastapi import Depends, FastAPI, Form, HTTPException, Request, Response
from hivemind_bus_client import (
    HiveMessage,
    HiveMessageType,
    HiveMessageBusClient,
)
from hivemind_bus_client.identity import NodeIdentity
from ovos_bus_client.message import Message
from ovos_utils.log import LOG
from twilio.request_validator import RequestValidator

platform = "HiveMindTwilioBridgeV0.1"

# hivemind-bus-client >= 1.0.13a1 makes HiveMessageBusClient.connect()
# block on the handshake; handshake_max_retries=None (the client's own
# default) retries forever. Bound it here so a stalled/unreachable hub
# (down, wrong password) fails fast instead of hanging the bridge.
DEFAULT_HANDSHAKE_MAX_RETRIES = 10


class HiveMindTwilioBridge:
    """Bridge Twilio SMS to a HiveMind node."""

    def __init__(self,
                 account_sid: Optional[str] = None,
                 auth_token: Optional[str] = None,
                 twilio_number: Optional[str] = None,
                 key: Optional[str] = None,
                 password: Optional[str] = None,
                 host: Optional[str] = None,
                 port: int = 5678,
                 self_signed: bool = False,
                 lang: str = "en-us",
                 site_id: str = "twilio",
                 handshake_max_retries: int = DEFAULT_HANDSHAKE_MAX_RETRIES,
                 *,
                 client: Optional[HiveMessageBusClient] = None,
                 identity: Optional[NodeIdentity] = None,
                 twilio_client=None,
                 public_url: Optional[str] = None):
        """
        Parameters
        ----------
        account_sid: Twilio account, used to send replies via the REST API.
            Required unless ``twilio_client`` is injected (tests).
        auth_token: Twilio Auth Token of the account. It sends the replies,
            and it checks the signature of each webhook request. Always
            required.
        twilio_number: the Twilio phone number this bridge sends replies
            from. Required unless ``twilio_client`` is injected.
        key, password, host, port, self_signed: HiveMind hub connection.
        lang: default utterance language tag.
        site_id: this bridge's HiveMind site id.
        handshake_max_retries: bound on connect()'s handshake retries so
            a stalled/unreachable hub fails fast instead of hanging the
            bridge forever (the client's own default is unbounded).
        client: pre-built HiveMessageBusClient (tests / advanced setups).
            NOTE: HiveMessageBusClient does NOT open a connection in
            __init__ -- call connect_hivemind() to connect.
        identity: HiveMind identity of this bridge; default: the identity of
            the application ``twilio-bridge``.
        twilio_client: pre-built ``twilio.rest.Client`` (tests). When not
            given, one is built lazily from account_sid/auth_token the
            first time a reply needs to be sent.
        public_url: base URL at which Twilio reaches this bridge, without
            ``/sms``. Twilio signs the URL that it calls, so a bridge behind
            a proxy that changes the scheme, the host or the path needs it.
            Default: the URL of the request as the web server sees it.
        """
        if not auth_token:
            raise ValueError("auth_token is required to check the signature "
                             "of the webhook requests")
        if twilio_client is None and not (account_sid and twilio_number):
            raise ValueError(
                "account_sid and twilio_number are required "
                "unless a twilio_client is injected"
            )

        self.account_sid = account_sid
        self.auth_token = auth_token
        self.twilio_number = twilio_number
        self.lang = lang
        self.site_id = site_id
        self.handshake_max_retries = handshake_max_retries
        self.public_url = public_url.rstrip("/") if public_url else None
        self._twilio_client = twilio_client
        self._request_validator = RequestValidator(auth_token)

        self.client = client or HiveMessageBusClient(
            key=key,
            password=password,
            host=host,
            port=port,
            useragent=platform,
            self_signed=self_signed,
            identity=identity or NodeIdentity(app_name="twilio-bridge"),
        )
        self._connected = False

        self.app = FastAPI()
        self.app.add_api_route("/sms", self.handle_sms_webhook, methods=["POST"],
                               dependencies=[Depends(self.check_signature)])

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    def connect_hivemind(self) -> None:
        """Connect to the HiveMind hub and wait for the handshake.

        Calls ``HiveMessageBusClient.connect()`` exactly once; that call
        already starts and owns the reconnect worker thread. Never call
        ``run_forever()`` in addition to this.
        """
        self.client.connect(site_id=self.site_id,
                            handshake_max_retries=self.handshake_max_retries)
        self.client.on_mycroft("speak", self.handle_speak)
        self.client.on_mycroft("hive.complete_intent_failure",
                               self.handle_intent_failure)
        self._connected = True
        LOG.info("== connected to HiveMind")
        LOG.warning(
            "a freshly registered HiveMind client is denied every message "
            "type until an admin runs `hivemind-core allow-msg "
            "recognizer_loop:utterance <client_id>` on the hub (and "
            "usually `speak` too). If messages seem to vanish silently, "
            "check that first."
        )

    def stop(self) -> None:
        try:
            self.client.close()
        except Exception:
            LOG.exception("error closing HiveMind client")
        self._connected = False

    @property
    def twilio_client(self):
        if self._twilio_client is None:
            from twilio.rest import Client
            self._twilio_client = Client(self.account_sid, self.auth_token)
        return self._twilio_client

    # ------------------------------------------------------------------
    # Twilio -> HiveMind
    # ------------------------------------------------------------------
    async def check_signature(self, request: Request) -> None:
        """Refuse a request that Twilio did not sign with ``auth_token``."""
        url = str(request.url)
        if self.public_url:
            query = f"?{request.url.query}" if request.url.query else ""
            url = f"{self.public_url}{request.url.path}{query}"
        form = await request.form()
        signature = request.headers.get("X-Twilio-Signature", "")
        try:
            signed = self._request_validator.validate(url, form, signature)
        except (TypeError, ValueError):
            # an uploaded file, or a Host header with a malformed port
            signed = False
        if not signed:
            LOG.warning("refused a webhook request: X-Twilio-Signature does not "
                        "match %r. If Twilio sent it, check the auth token, and set "
                        "the public URL to the webhook URL in the Twilio console, "
                        "without /sms and without a user name and password", url)
            raise HTTPException(status_code=403)

    async def handle_sms_webhook(self, From: str = Form(...),
                                  Body: str = Form(...)) -> Response:
        """Twilio's inbound-SMS webhook.

        Twilio POSTs ``From`` (the sender's E.164 number) and ``Body``
        (the message text) as form fields. Empty bodies are dropped, and
        nothing is forwarded before the HiveMind handshake has completed
        -- forwarding earlier would get the connection killed by the hub
        instead of just failing the one message. Twilio expects a 200
        with an (optionally empty) TwiML response; an empty
        ``<Response/>`` means "no immediate reply", the actual reply is
        sent later via the REST API from the hub's ``speak``.
        """
        if not Body or not Body.strip():
            return Response(content="<Response/>", media_type="application/xml")

        if not self._connected:
            LOG.warning("dropping SMS from %s, not connected to HiveMind yet", From)
            return Response(content="<Response/>", media_type="application/xml")

        self.forward_to_hivemind(Body, From)
        return Response(content="<Response/>", media_type="application/xml")

    def forward_to_hivemind(self, text: str, from_number: str) -> None:
        msg = Message(
            "recognizer_loop:utterance",
            {"utterances": [text], "lang": self.lang},
            {
                "source": platform,
                "destination": "HiveMind",
                "platform": platform,
                "from_number": from_number,
                "user": {"phone_number": from_number},
                "session": {"session_id": f"twilio-{from_number}"},
            },
        )
        self.client.emit(HiveMessage(HiveMessageType.BUS, msg))

    # ------------------------------------------------------------------
    # HiveMind -> Twilio
    # ------------------------------------------------------------------
    def handle_speak(self, message: Message) -> None:
        to_number = message.context.get("from_number")
        if to_number is None:
            return
        utterance = message.data.get("utterance")
        if not utterance:
            return
        self.send_sms(utterance, to_number)

    def handle_intent_failure(self, message: Message) -> None:
        to_number = message.context.get("from_number")
        if to_number is None:
            return
        LOG.error("complete intent failure")
        self.send_sms("I don't know how to answer that", to_number)

    def send_sms(self, text: str, to_number: str) -> None:
        """Send ``text`` back to ``to_number`` via the Twilio REST API.

        Called from the HiveMind bus's own worker thread, not from the
        web server's event loop; the Twilio SDK's ``messages.create`` is
        a plain blocking HTTP call, so no extra scheduling is needed.
        """
        LOG.debug(f"Sending SMS to {to_number}: {text}")
        try:
            self.twilio_client.messages.create(
                body=text, from_=self.twilio_number, to=to_number
            )
        except Exception:
            LOG.exception(f"failed to send SMS to {to_number}")


__all__ = ["HiveMindTwilioBridge", "platform"]
