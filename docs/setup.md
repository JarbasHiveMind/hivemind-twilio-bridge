# Setup

<!-- agent-hint
covers: registration, identity, platform side, Docker, troubleshooting
source: hivemind_twilio_bridge/__init__.py, hivemind_twilio_bridge/__main__.py, Dockerfile, docker-compose.yml
generated: none
verify: ! grep -oE -e "^ +-{2}[a-z-]+" -e "^[|] \`-{2}[a-z-]+" docs/setup.md | grep -oE -e "-{2}[a-z-]+" | grep -vxE -e "-{2}help" | grep -vxF -f <(grep -oE -e "\"-{2}[a-z-]+" hivemind_twilio_bridge/__main__.py | tr -d "\"") | grep .
see: reference.md, index.md
-->

This page takes you from nothing to a reply on your phone number.

## Start

```bash
git clone https://github.com/JarbasHiveMind/hivemind-twilio-bridge
cd hivemind-twilio-bridge
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow .
hivemind-twilio-bridge \
  --twilio-account-sid <account-sid> \
  --twilio-auth-token <auth-token> \
  --twilio-number +15551234567 \
  --host ws://127.0.0.1 \
  --port 5678
```

The command needs the identity file of step 2.

## Get a Twilio number

1. Make an account at [twilio.com](https://www.twilio.com/try-twilio).
2. Copy the Account SID and the Auth Token from the [console](https://console.twilio.com).
3. Get a phone number with SMS.

A trial account adds the text "Sent from a Twilio trial account" to each message, and sends only to numbers that you verified in the console. Keep the Auth Token secret, like a password.

## Point Twilio at the bridge

The bridge serves `POST /sms` on `0.0.0.0:8080`. `--web-host` and `--web-port` change the address. Twilio must reach this address, so use a public server or a tunnel.

1. Start the bridge.
2. In the console, open your number and its messaging configuration.
3. For "A message comes in", select Webhook, method POST, URL `https://<your-host>/sms`.

`--public-url` only writes this URL to the log as a reminder.

## 1. Register the bridge on hivemind-core

On the machine of hivemind-core:

```bash
hivemind-core add-client --name twilio
hivemind-core allow-msg recognizer_loop:utterance <node-id>
```

`add-client` prints `Node ID`, `Access Key` and `Password`. A new client has no allowed message type:

```text
Allowed Message Types: (none — the client is DENIED on every message)
```

The bridge sends one type, `recognizer_loop:utterance`. `allow-msg` answers:

```text
Allowed 'recognizer_loop:utterance' for twilio
```

The replies need no `allow-msg`.

## 2. Store the identity

On the machine of the bridge:

```bash
hivemind-client --shared set-identity --key <access-key> --password <password> --host ws://127.0.0.1
```

The command ends with `identity saved: .../.config/hivemind/_identity.json`.

The `--shared` option is necessary. The bridge reads only `~/.config/hivemind/_identity.json`, not an identity of an application made with `--app` ([issue 11](https://github.com/JarbasHiveMind/hivemind-twilio-bridge/issues/11)). Without that file it stops, also when you give the credentials as options:

```text
ValueError: refusing to pin a server key in the shared .../.config/hivemind/_identity.json: HIVEMIND-CRYPTO-1 §2 forbids an identity location shared by every application of this user. ...
```

Each program that reads this file uses the same node keys. To run two bridges on one machine, give each one its own `XDG_CONFIG_HOME`, for `set-identity` and for the bridge. `--site-id` does not separate identities.

## 3. Run the bridge

```bash
hivemind-twilio-bridge \
  --twilio-account-sid <account-sid> \
  --twilio-auth-token <auth-token> \
  --twilio-number +15551234567 \
  --host ws://127.0.0.1 \
  --port 5678
```

`--access-key`, `--password` and `--host` replace the stored values. `--port` defaults to 5678 and replaces the stored port also when you do not give it. Then send an SMS. The reply of the assistant arrives on the same phone number.

## Test the webhook without Twilio

The HiveMind side and the incoming webhook work without a Twilio account. Start the bridge with placeholder credentials and `--web-host 127.0.0.1 --web-port 18482`. Then send one request:

```bash
curl -s -w ' [%{http_code}]\n' -d From=+15551230000 -d 'Body=hello from sms' http://127.0.0.1:18482/sms
```

```text
<Response/> [200]
```

The utterance reaches the agent of hivemind-core. The reply fails in the Twilio library, because the credentials are not real.

## Run with Docker

The image has no identity file, so the container needs a volume with one. Build the image, write the identity to a volume, then start the bridge with the same volume:

```bash
docker build -t hivemind-twilio-bridge .
docker run --rm -v hivemind-twilio-bridge:/root/.config/hivemind --entrypoint hivemind-client hivemind-twilio-bridge --shared set-identity --key <access-key> --password <password> --host ws://hivemind-core
docker run --rm -p 8080:8080 -v hivemind-twilio-bridge:/root/.config/hivemind \
  -e TWILIO_ACCOUNT_SID=<account-sid> \
  -e TWILIO_AUTH_TOKEN=<auth-token> \
  -e TWILIO_NUMBER=+15551234567 \
  -e HIVEMIND_HOST=ws://hivemind-core \
  hivemind-twilio-bridge
```

Set `HIVEMIND_HOST`, because the image default is `ws://127.0.0.1`. The image also reads these variables: `HIVEMIND_ACCESS_KEY`, `HIVEMIND_PASSWORD`, `HIVEMIND_PORT` (5678), `HIVEMIND_SITE_ID`, `HIVEMIND_LANG`, `PUBLIC_URL`, `WEB_HOST`, `WEB_PORT`, `EXTRA_ARGS` (more options).

`docker-compose.yml` sets the same variables and has no volume. Add the volume to the service before you use it:

```yaml
    volumes:
      - hivemind-twilio-bridge:/root/.config/hivemind
```

Declare `hivemind-twilio-bridge` under the top-level `volumes:` key, with `name: hivemind-twilio-bridge`, so that Compose uses the volume from the commands above.

## Troubleshooting

**No reply to any SMS.** Make sure that `allow-msg recognizer_loop:utterance` was run for this node ID. Without it, hivemind-core answers `hive.policy.denied`, and the bridge sends nothing to the phone number.

**No reply to one SMS.** When no skill answers, the sender gets nothing ([issue 12](https://github.com/JarbasHiveMind/hivemind-twilio-bridge/issues/12)).

**`RuntimeError: timed out waiting for handshake`.** The server does not answer, or the password is wrong. The bridge tries the handshake 10 more times and stops.

**The server key changed.** The bridge stores the key of hivemind-core at the first connection. A server that was installed again has a different key, and the bridge refuses it:

```text
ConnectionRefusedError: HiveMind refused this identity: the server Noise static key for 127.0.0.1:18472 does not match the pinned key. Run 'hivemind-client forget-server' if the master was reinstalled or replaced
```

If you installed the server again, remove the stored key. Give `--host` and `--port` to this command if they differ from the values in the identity file:

```bash
hivemind-client forget-server
```

```text
forgot pinned key for 127.0.0.1:18472
the next connection will trust and pin the key it sees
```

If you did not change the server, find out which machine answers at that address.

**The identity file of the bridge was deleted.** hivemind-core keeps the old key of the client. Run `hivemind-core reset-noise-pin <node-id>` on the server.

---

[Home](index.md) · [Next →](reference.md)
