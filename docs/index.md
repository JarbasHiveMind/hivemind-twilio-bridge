# HiveMind Twilio Bridge

<!-- agent-hint
covers: reading order
source: hivemind_twilio_bridge/__init__.py, hivemind_twilio_bridge/__main__.py
generated: none
verify: ! grep -oE -e "^ +-{2}[a-z-]+" -e "^[|] \`-{2}[a-z-]+" docs/index.md | grep -oE -e "-{2}[a-z-]+" | grep -vxE -e "-{2}help" | grep -vxF -f <(grep -oE -e "\"-{2}[a-z-]+" hivemind_twilio_bridge/__main__.py | tr -d "\"") | grep .
see: setup.md, reference.md, ../readme.md
-->

Talk to your HiveMind assistant by SMS. These pages show how to run the bridge and what it does with each message.

```mermaid
flowchart LR
    Phone -- SMS --> Twilio
    Twilio -- "POST /sms" --> Bridge[hivemind-twilio-bridge]
    Bridge -- "recognizer_loop:utterance" --> Core[hivemind-core]
    Core --> Agent
    Agent -- speak --> Core
    Core -- speak --> Bridge
    Bridge -- "REST API" --> Twilio
    Twilio -- SMS --> Phone
```

## Quickstart

[Register the bridge](setup.md#1-register-the-bridge-on-hivemind-core) on hivemind-core first. Then run these commands on the machine of the bridge. Replace `127.0.0.1` with the address of hivemind-core:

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

## Pages

| Page | What you get |
| :--- | :--- |
| [Setup](setup.md) | A running bridge, and the fix for each usual error |
| [Reference](reference.md) | Each option, what the bridge sends, what it ignores |
