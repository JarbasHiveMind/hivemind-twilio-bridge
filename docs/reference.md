# Reference

<!-- agent-hint
covers: command options, message flow, limits, use from Python
source: hivemind_twilio_bridge/__init__.py, hivemind_twilio_bridge/__main__.py
generated: none
verify: ! grep -oE -e "^ +-{2}[a-z-]+" -e "^[|] \`-{2}[a-z-]+" docs/reference.md | grep -oE -e "-{2}[a-z-]+" | grep -vxE -e "-{2}help" | grep -vxF -f <(grep -oE -e "\"-{2}[a-z-]+" hivemind_twilio_bridge/__main__.py | tr -d "\"") | grep .
see: setup.md, index.md
-->

This page lists the options of `hivemind-twilio-bridge` and what the bridge does with each SMS.

## Options

The output of `hivemind-twilio-bridge --help`:

```text
Usage: hivemind-twilio-bridge [OPTIONS]

  Bridge Twilio SMS to a HiveMind node.

Options:
  --twilio-account-sid TEXT  Twilio Account SID (from the Twilio console)
                             [required]
  --twilio-auth-token TEXT   Twilio Auth Token (from the Twilio console)
                             [required]
  --twilio-number TEXT       The Twilio phone number this bridge sends replies
                             from, E.164 format e.g. +15551234567  [required]
  --public-url TEXT          Public base URL this bridge is reachable at
                             (informational; printed at startup as a reminder
                             of what to configure as the Twilio webhook, e.g.
                             https://example.com)
  --web-host TEXT            address to bind the webhook server to
  --web-port INTEGER         port to bind the webhook server to
  --access-key TEXT          HiveMind access key (default: from identity file)
  --password TEXT            HiveMind password (default: from identity file)
  --host TEXT                HiveMind host, e.g. ws://127.0.0.1 (default: from
                             identity file)
  --port INTEGER             HiveMind port (default: 5678)
  --site-id TEXT             this bridge's HiveMind site id
  --self-signed              accept self-signed SSL certificates
  --lang TEXT                utterance language
  --help                     Show this message and exit.
```

`--web-host` defaults to `0.0.0.0` and `--web-port` to 8080. `--site-id` defaults to `twilio` and `--lang` to `en-us`. A `--host` without `ws://` or `wss://` gets `ws://`. `--self-signed` accepts a self-signed certificate on a `wss://` server.

## Credentials

The identity file is `~/.config/hivemind/twilio-bridge/_identity.json`. `XDG_CONFIG_HOME` replaces `~/.config`. If this file does not exist, the bridge reads the shared `~/.config/hivemind/_identity.json`, if there is one. An option replaces the stored value.

| Option | Field in the identity file |
| :--- | :--- |
| `--access-key` | `access_key` |
| `--password` | `password` |
| `--host` | `default_master` |
| `--port` | none: the command always uses the option, default 5678 |

## HTTP endpoint

The bridge serves `POST /sms`. It reads two form fields, `From` and `Body`.

| Request | Answer | Utterance |
| :--- | :--- | :--- |
| `From` and `Body` with text | 200, empty TwiML `<Response/>` | sent |
| `Body` with only spaces | 200, empty TwiML `<Response/>` | none |
| `From` or `Body` absent or empty | 422 | none |

A picture message with no text has an empty `Body`. The bridge does not read media. The reply goes later through the Twilio REST API.

## Message flow

For each SMS, the bridge sends one `recognizer_loop:utterance` message:

| Field | Value |
| :--- | :--- |
| `data.utterances` | a list with the text |
| `data.lang` | the value of `--lang` |
| `context.session.session_id` | `twilio-<sender number>` |
| `context.session.site_id` | the value of `--site-id` |
| `context.platform`, `context.source` | `HiveMindTwilioBridgeV0.1` |
| `context.destination` | `HiveMind` |
| `context.from_number`, `context.user.phone_number` | the sender number |

For each `speak` reply, the bridge sends `data.utterance` without changes to the number in `context.from_number`. It ignores a reply without that number or without text. If the Twilio API call fails, the bridge writes the error to the log and does not try again.

The code also has a fixed reply, `I don't know how to answer that`, for the topic `hive.complete_intent_failure`. Neither hivemind-core nor ovos-core sends that topic ([issue 12](https://github.com/JarbasHiveMind/hivemind-twilio-bridge/issues/12)).

## Limits

- It does not take voice calls.
- It does not check the `X-Twilio-Signature` header ([issue 14](https://github.com/JarbasHiveMind/hivemind-twilio-bridge/issues/14)).
- It has no list of allowed senders.
- It does not keep an SMS that it cannot send to hivemind-core.

## Use from Python

The class `HiveMindTwilioBridge` is in the package `hivemind_twilio_bridge`.

| Parameter | Default |
| :--- | :--- |
| `account_sid`, `auth_token`, `twilio_number` | none, necessary without `twilio_client` |
| `key`, `password`, `host` | from the identity |
| `port` | 5678 |
| `self_signed` | `False` |
| `lang`, `site_id` | `en-us`, `twilio` |
| `handshake_max_retries` | 10 |
| `client` | a `HiveMessageBusClient` that the bridge builds |
| `identity` | `NodeIdentity(app_name="twilio-bridge")` |
| `twilio_client` | a `twilio.rest.Client` that the bridge builds at the first reply |

Call `connect_hivemind()`, then serve the FastAPI application in `bridge.app`. Call `stop()` to close the HiveMind connection. The class does not start a web server. It drops an SMS that arrives before `connect_hivemind()` returns.

## Tests

In a checkout:

```bash
uv pip install --prerelease=allow -e ".[test]"
pytest tests/
```

`tests/test_bridge.py` replaces the Twilio client and the HiveMind client with mocks. `tests/test_identity.py` starts a hivemind-core on a loopback port and checks which identity the bridge uses. `tests/test_version_file.py` checks the version block. No test uses a Twilio account.

---

[← Prev](setup.md) · [Home](index.md)
