# HiveMind Plugin Manager documentation
<!-- agent-hint
covers: the reading order of the pages and where each plugin type sits in the server
source: hivemind_plugin_manager/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: ../README.md
-->

Write a plugin that hivemind-core can load, or load HiveMind plugins from your own program. The [README](../README.md) gives the install command.

```mermaid
flowchart LR
    S[Satellite] <--> N[Network protocol]
    N --> C{hivemind-core}
    C --> D[Database]
    C -->|messages and binary data| P[Policy chain]
    P -->|messages| A[Agent protocol]
    P -->|binary data and offered messages| B[Binary protocol]
```

| Page | What you get there |
|---|---|
| [Load plugins](load-plugins.md) | discovery, factories and entry-point registration |
| [Shared members](plugins/base.md) | what each plugin receives, and how hivemind-core builds it |
| [Agent protocol plugins](plugins/agent-protocol.md) | the contract for the part that answers |
| [Network protocol plugins](plugins/network-protocol.md) | the contract for a transport |
| [Binary protocol plugins](plugins/binary-protocol.md) | the handlers for binary data |
| [Database plugins](plugins/database.md) | the contract for a client store |
| [Client record](client.md) | the fields of a client |
| [Policy plugins](plugins/policy.md) | admission control |
| [The `hpm` command](hpm.md) | the plugin selection of the server |
