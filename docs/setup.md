# Setup

<!-- agent-hint
covers: registration, install, identity, platform side, Docker, troubleshooting
source: hivemind_twilio_bridge/__init__.py, hivemind_twilio_bridge/__main__.py, Dockerfile, docker-compose.yml
generated: none
verify: ! grep -oE -e "^ +-{2}[a-z-]+" -e "^[|] \`-{2}[a-z-]+" docs/setup.md | grep -oE -e "-{2}[a-z-]+" | grep -vxE -e "-{2}help" | grep -vxF -f <(grep -oE -e "\"-{2}[a-z-]+" hivemind_twilio_bridge/__main__.py | tr -d "\"") | grep .
see: reference.md, index.md
-->

This page takes you from nothing to a reply on your phone. You need a hivemind-core server with an agent behind it, for example ovos-core. You also need a Twilio account and a machine that Twilio can reach.

With no agent, an SMS gets no reply. Install a prerelease of hivemind-core, because the stable release does not work.

## Start

After the [registration](#1-register-the-bridge-on-hivemind-core), these commands start the bridge. Replace `127.0.0.1` with the address of hivemind-core:

```bash
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow hivemind-twilio-bridge
hivemind-client --app twilio-bridge set-identity --key <access-key> --password <password> --host ws://127.0.0.1
hivemind-twilio-bridge \
  --twilio-account-sid <account-sid> \
  --twilio-auth-token <auth-token> \
  --twilio-number +15551234567
```

## 1. Register the bridge on hivemind-core

On the machine of hivemind-core, install a prerelease in the environment of hivemind-core. The current prereleases need Python 3.11 or later. `-U` replaces an installed stable release:

```bash
uv pip install -U --prerelease=allow hivemind-core
```

Then add the bridge as a client:

```bash
hivemind-core add-client --name twilio
hivemind-core allow-msg recognizer_loop:utterance <node-id>
```

`add-client` prints `Node ID`, `Access Key` and `Password`. A client that you add has no allowed message type:

```text
Allowed Message Types: (none — the client is DENIED on every message)
```

The bridge sends one type, `recognizer_loop:utterance`. `allow-msg` answers:

```text
Allowed 'recognizer_loop:utterance' for twilio
```

The replies need no `allow-msg`.

## 2. Install the bridge

Python 3.10 or later is necessary.

```bash
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow hivemind-twilio-bridge
```

The install also gives you the `hivemind-client` command.

## 3. Store the identity

On the machine of the bridge, store the credentials. Replace `127.0.0.1` with the address of hivemind-core:

```bash
hivemind-client --app twilio-bridge set-identity --key <access-key> --password <password> --host ws://127.0.0.1
```

The command writes `~/.config/hivemind/twilio-bridge/_identity.json`. The bridge reads this file.

You can also skip this step, and give `--access-key`, `--password` and `--host` to the bridge. The bridge then stores only its keys and the key of the server.

If that file does not exist and `~/.config/hivemind/_identity.json` exists, the bridge uses the shared file. It writes a warning to the log. Each program that uses the shared file presents the same node keys.

One user account has one identity for the bridge. To run two bridges with two identities, give each one its own `XDG_CONFIG_HOME`, for `set-identity` and for the bridge. `--site-id` does not separate identities.

## 4. Get a Twilio number

1. Make an account at [twilio.com](https://www.twilio.com/try-twilio).
2. Upgrade to a paid account. A [trial account](https://www.twilio.com/docs/usage/tutorials/how-to-use-your-free-trial-account) limits the message text and the recipients, so it cannot send the replies of the bridge.
3. Copy the Account SID and the Auth Token from the [console](https://console.twilio.com).
4. Get a phone number with SMS.

Keep the Auth Token secret, like a password.

## 5. Run the bridge

```bash
hivemind-twilio-bridge \
  --twilio-account-sid <account-sid> \
  --twilio-auth-token <auth-token> \
  --twilio-number +15551234567
```

`--access-key`, `--password` and `--host` replace the stored values. `--port` defaults to 5678. It replaces the stored port also when you do not give it.

The command connects to hivemind-core first, and then starts the web server. It does not check the Twilio credentials at start.

## 6. Point Twilio at the bridge

The bridge serves `POST /sms` on `0.0.0.0:8080`. `--web-host` and `--web-port` change the address. Twilio must reach this address, so use a public server or a tunnel, for example `ngrok http 8080`.

1. In the console, open your number and its messaging configuration.
2. For "A message comes in", select Webhook, method POST, URL `https://<your-host>/sms`.

`--public-url` only writes this URL to the log as a reminder. A reverse proxy can expose the path `/sms` only.

Send an SMS to the number. The reply of the assistant arrives on the same phone.

## Test the webhook without Twilio

You can test the incoming webhook and the HiveMind side without a Twilio account. Start the bridge with placeholder Twilio credentials:

```bash
hivemind-twilio-bridge --twilio-account-sid test --twilio-auth-token test --twilio-number +15551234567 --web-host 127.0.0.1 --web-port 18482
```

Then send one request. `--data-urlencode` keeps the `+` of the number:

```bash
curl -s -w ' [%{http_code}]\n' --data-urlencode 'From=+15551230000' --data-urlencode 'Body=hello from sms' http://127.0.0.1:18482/sms
```

```text
<Response/> [200]
```

The utterance reaches the agent of hivemind-core. The reply fails in the Twilio library, because the credentials are not real.

## Run with Docker

Build the image from a checkout:

```bash
git clone https://github.com/JarbasHiveMind/hivemind-twilio-bridge
cd hivemind-twilio-bridge
docker build -t hivemind-twilio-bridge .
docker run --rm -p 8080:8080 -v hivemind-twilio-bridge:/root/.config/hivemind \
  -e TWILIO_ACCOUNT_SID=<account-sid> \
  -e TWILIO_AUTH_TOKEN=<auth-token> \
  -e TWILIO_NUMBER=+15551234567 \
  -e HIVEMIND_HOST=ws://<server-host> \
  -e HIVEMIND_ACCESS_KEY=<access-key> \
  -e HIVEMIND_PASSWORD=<password> \
  hivemind-twilio-bridge
```

The volume is necessary. hivemind-core remembers the key of the bridge. Without the volume, the next container makes a different key and hivemind-core refuses it.

Set `HIVEMIND_HOST`, because the image default `ws://127.0.0.1` is the container itself. The three `TWILIO_` variables are necessary.

The image also reads these variables: `HIVEMIND_PORT` (5678), `HIVEMIND_SITE_ID` (`twilio`), `HIVEMIND_LANG` (`en-us`), `PUBLIC_URL`, `WEB_HOST`, `WEB_PORT`, and `EXTRA_ARGS` (more options).

`docker-compose.yml` passes the Twilio and HiveMind variables from your environment or from `.env`. Its `HIVEMIND_HOST` default is `ws://hivemind-core`. It has no volume, so add one to the service before you use it:

```yaml
    volumes:
      - hivemind-twilio-bridge:/root/.config/hivemind
```

Declare `hivemind-twilio-bridge` under the top-level `volumes:` key.

## Troubleshooting

**No reply to any SMS.** Make sure that `allow-msg recognizer_loop:utterance` was run for this node ID. Without it, hivemind-core answers `hive.policy.denied`. Make sure that hivemind-core has an agent. Make sure that the webhook URL ends with `/sms`.

**No reply to one SMS.** When no skill sends a `speak` reply, the sender gets nothing ([issue 12](https://github.com/JarbasHiveMind/hivemind-twilio-bridge/issues/12)).

**`failed to send SMS to <number>` in the log.** The call to the Twilio API failed. Check the Twilio credentials, the number and the account type.

**`ConnectionRefusedError: HiveMind refused this identity: invalid api key`.** hivemind-core does not know the access key. Compare it with the output of `add-client`.

**`ConnectionRefusedError: the password is wrong: the server rejected the Noise PSK derived from it`.** Store the password that `add-client` printed.

**`RuntimeError: NodeIdentity not set, please pass key and password or call 'hivemind-client set-identity'`.** The bridge found no access key or no password. Do step 3.

**`RuntimeError: host not set, please pass host and port or call 'hivemind-client set-identity'`.** The bridge found no host. Give `--host`, or store it with `set-identity`.

**`RuntimeError: timed out waiting for handshake`.** The server does not complete the handshake. Check the host, the port and that hivemind-core runs. The bridge tries 10 more times and stops.

**The server key changed.** The bridge stores the key of hivemind-core at the first connection. A server with a different key is refused:

```text
ConnectionRefusedError: HiveMind refused this identity: the server Noise static key for 127.0.0.1:5678 does not match the pinned key. Another machine may be answering at this address. Run 'hivemind-client --app twilio-bridge forget-server' only if the master was reinstalled or replaced
```

If you installed the server again, do steps 1 and 3 again, then remove the stored key:

```bash
hivemind-client --app twilio-bridge forget-server
```

The command reads the host and the port from the identity file. Give `--host` and `--port` if the file does not have them, or if they differ. If you did not change the server, find out which machine answers at that address.

**The bridge key changed.** The logs of the bridge and of hivemind-core show `client Noise static key contradicts the pinned key`. This occurs after you delete `~/.config/hivemind/twilio-bridge/`, or run a container without a volume. It also occurs when the bridge used the shared file and then gets an identity of its own. Run `hivemind-core reset-noise-pin <node-id>` on the server.

**The connection to hivemind-core is down.** The client reconnects by itself. An SMS that arrives in this time makes the request fail, and the bridge does not keep it.

---

[Home](index.md) · [Next →](reference.md)
