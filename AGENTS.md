# AGENTS.md: hivemind-twilio-bridge

Connects Twilio SMS to a HiveMind mesh. A text message to your Twilio number goes to [hivemind-core](https://github.com/JarbasHiveMind/HiveMind-core) as an utterance. The `speak` reply goes back to the sender as SMS.

## Map

- `hivemind_twilio_bridge/__init__.py`: the `HiveMindTwilioBridge` class.
- `hivemind_twilio_bridge/__main__.py`: the command line.
- `tests/`: `test_bridge.py` (mocks), `test_identity.py` (a hivemind-core on loopback), `test_version_file.py`.
- `docs/`: [index](docs/index.md), setup, reference.
- `Dockerfile`, `docker-compose.yml`: the container.

## Setup and test

```bash
uv venv
uv pip install -p .venv/bin/python --prerelease=allow -e ".[test]"
.venv/bin/python -m pytest tests/ -q
```

`test_identity.py` proves the handshake and one utterance. `test_bridge.py` checks the reply with a mock Twilio client. No test gets a reply from a running hivemind-core, and no test uses the Twilio service.

## Rules

- `HiveMindTwilioBridge.__init__` builds the client and does not connect. `connect_hivemind()` calls `connect()` one time. Do not call `run_forever()`: `connect()` starts the reconnect thread.
- `connect()` gets a finite `handshake_max_retries`. The client default retries without end.
- Drop input that arrives before the connection is complete.
- Send the text of a `speak` reply without changes.
- The default identity is `NodeIdentity(app_name="twilio-bridge")`. An installation with only the shared identity file keeps its key.
- The release workflow reads the block between the two markers in `version.py`. Keep the markers.
- hivemind-core owns the permissions of the client. Do not work around a denial.
- Reply handlers run on the thread of the HiveMind client and send with a blocking call.

## Contributions

- Open a draft pull request into `dev`. Do not push to `dev` or `master`. Do not merge release pull requests.
- Use conventional commits. `feat:` is only for a change that a user sees.
- Do not edit `version.py` or `CHANGELOG.md`.
- A regression test fails without the fix.
- Use floor pins and no lockfile. Do not add a GPL or AGPL dependency.
