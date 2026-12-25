# Shared members
<!-- agent-hint
covers: the members of the four protocol and policy base classes, and how hivemind-core builds each plugin
source: hivemind_plugin_manager/protocols.py
generated: no
verify: python3 docs/check_examples.py
see: ../load-plugins.md
-->

This page lists what a network, agent, binary or policy plugin receives. A database plugin does not use this base class. See [Database plugins](database.md).

## Members

<!-- table: shared-members -->
| Member | What it is |
|---|---|
| `config` | the settings dictionary of the plugin |
| `hm_protocol` | the `HiveMindListenerProtocol` of hivemind-core, or `None` |
| `callbacks` | a `ClientCallbacks` object |
| `plugin_id` | the name that `create` recorded, or `""`. It is keyword-only |
| `identity` | `hm_protocol.identity`, or `NodeIdentity(app_name="hivemind-core")` |
| `database` | `hm_protocol.db`, or `None` |
| `clients` | `hm_protocol.clients`, or `{}` |

The base classes are dataclasses. Put `@dataclass` on your subclass when it adds a field or a `__post_init__`. Without the decorator, Python does not call a `__post_init__` that you add to a subclass of `NetworkProtocol`, `AgentProtocol` or `PolicyPlugin`. `BinaryDataHandlerProtocol` has its own `__post_init__`, so call `super().__post_init__()` when you replace it.

## Client callbacks

`ClientCallbacks` holds `on_connect`, `on_disconnect`, `on_invalid_key` and `on_invalid_protocol`. Each one takes the client connection. The defaults write a debug log line. hivemind-core 5.4.22a1 calls the callbacks of the agent plugin and of the binary plugin. It does not call those of a network or policy plugin.

## How hivemind-core builds a plugin

The table applies to hivemind-core 5.4.22a1. It reads the selection from `~/.config/hivemind-core/server.json` at start, so restart the server after a change.

| Type | Selection in `server.json` | Constructor arguments |
|---|---|---|
| Network protocol | each key of `network_protocol` | `hm_protocol`, `config` (the block of that key) |
| Agent protocol | `agent_protocol.module` | `config` (the block `agent_protocol.<name>`) |
| Binary protocol | `binary_protocol.module` | `agent_protocol`, `config` (the block `binary_protocol.<name>`) |
| Database | `database.module` | each key of the block `database.<name>` |
| Policy | each entry of `policy.chain` | `config` (the `config` of the entry), `hm_protocol` |

- The agent and binary plugins get `hm_protocol` after construction. In `__post_init__`, `database` is `None` and `clients` is empty.
- hivemind-core calls `get_class` and builds the database, network, agent and binary plugins itself. Only a policy plugin goes through `create`, so only a policy plugin has a `plugin_id` there.

---

[← Load plugins](../load-plugins.md) · [Home](../index.md) · [Next: Agent protocol plugins →](agent-protocol.md)
