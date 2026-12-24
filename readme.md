# HiveMind Twilio Bridge

<!-- agent-hint
covers: what the bridge does, install, quickstart
source: hivemind_twilio_bridge/__init__.py, hivemind_twilio_bridge/__main__.py, pyproject.toml
generated: none
verify: ! grep -oE -e "^ +-{2}[a-z-]+" -e "^[|] \`-{2}[a-z-]+" readme.md | grep -oE -e "-{2}[a-z-]+" | grep -vxE -e "-{2}help" | grep -vxF -f <(grep -oE -e "\"-{2}[a-z-]+" hivemind_twilio_bridge/__main__.py | tr -d "\"") | grep .
see: docs/index.md, docs/setup.md, docs/reference.md
-->

Connects Twilio SMS to a HiveMind mesh. A text message to your Twilio number goes to [hivemind-core](https://github.com/JarbasHiveMind/HiveMind-core) as an utterance. The `speak` reply goes back to the sender as SMS. The bridge does not take voice calls.

> **Warning:** the bridge does not check the `X-Twilio-Signature` header ([issue 14](https://github.com/JarbasHiveMind/hivemind-twilio-bridge/issues/14)). A person who knows the webhook URL can give commands to your assistant and make your account send messages. Keep the URL secret, or check the signature in a reverse proxy.

## Install

Python 3.10 or later is necessary.

```bash
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow hivemind-twilio-bridge
```

Keep `--prerelease=allow`. The stable release `0.1.0` can wait without end for a server that does not answer ([issue 13](https://github.com/JarbasHiveMind/hivemind-twilio-bridge/issues/13)).

## Quickstart

You need these items:

- A hivemind-core server with an agent behind it, for example ovos-core. With no agent, an SMS gets no reply. Install a prerelease of hivemind-core, because the stable release does not work. [Setup](docs/setup.md#1-register-the-bridge-on-hivemind-core) gives the command.
- A Twilio account and a phone number with SMS.
- A public URL that reaches the bridge.

On the machine of hivemind-core, register the bridge. `add-client` prints the node ID, the access key and the password:

```bash
hivemind-core add-client --name twilio
hivemind-core allow-msg recognizer_loop:utterance <node-id>
```

On the machine of the bridge, store the credentials and start the bridge. Replace `127.0.0.1` with the address of hivemind-core:

```bash
hivemind-client --app twilio-bridge set-identity --key <access-key> --password <password> --host ws://127.0.0.1
hivemind-twilio-bridge \
  --twilio-account-sid <account-sid> \
  --twilio-auth-token <auth-token> \
  --twilio-number +15551234567
```

In the Twilio console, set the "A message comes in" webhook of the number to `https://<your-host>/sms`, method POST. Then send an SMS to the number.

## Documentation

| Page | Contents |
| :--- | :--- |
| [Setup](docs/setup.md) | Registration, identity, phone number, Docker, troubleshooting |
| [Reference](docs/reference.md) | Options, HTTP endpoint, message flow, limits, Python use |

Apache-2.0, see [LICENSE](LICENSE).
