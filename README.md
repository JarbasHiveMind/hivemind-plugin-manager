# HiveMind Plugin Manager
<!-- agent-hint
covers: what the library does, how to install it, a first plugin listing and the page table
source: hivemind_plugin_manager/__init__.py, pyproject.toml
generated: no
verify: python3 docs/check_examples.py
see: docs/index.md
-->

HiveMind Plugin Manager is the Python library for the plugins of [hivemind-core](https://github.com/JarbasHiveMind/HiveMind-core), the HiveMind server. It defines a base class for each plugin type, finds the installed plugins through entry points, and creates them. It also has the `hpm` command, which reads and changes the plugin selection of the server.

## Install

```bash
uv pip install --prerelease=allow hivemind-plugin-manager
```

The command must allow prereleases, because the stable release 0.5.0 on PyPI has no policy plugin type. hivemind-core installs this package as a dependency.

## Quickstart

```python
from hivemind_plugin_manager import HiveMindPluginTypes, find_plugins

for plugin_type in HiveMindPluginTypes:
    print(plugin_type.value, sorted(find_plugins(plugin_type)))
```

The script prints one line for each plugin type, with the names of the installed plugins.

## Plugin types

<!-- table: plugin-types -->
| Type | Entry-point group | Factory | Base class |
|---|---|---|---|
| `DATABASE` | `hivemind.database` | `DatabaseFactory` | `AbstractDB` |
| `NETWORK_PROTOCOL` | `hivemind.network.protocol` | `NetworkProtocolFactory` | `NetworkProtocol` |
| `AGENT_PROTOCOL` | `hivemind.agent.protocol` | `AgentProtocolFactory` | `AgentProtocol` |
| `BINARY_PROTOCOL` | `hivemind.binary.protocol` | `BinaryDataHandlerProtocolFactory` | `BinaryDataHandlerProtocol` |
| `POLICY` | `hivemind.policy` | `PolicyPluginFactory` | `PolicyPlugin` |

## Documentation

| Page | What you get there |
|---|---|
| [Load plugins](docs/load-plugins.md) | `find_plugins`, the factories and the entry-point registration |
| [Shared members](docs/plugins/base.md) | what each plugin receives, and how hivemind-core builds it |
| [Agent protocol plugins](docs/plugins/agent-protocol.md) | the contract for the part that answers |
| [Network protocol plugins](docs/plugins/network-protocol.md) | the contract for a transport |
| [Binary protocol plugins](docs/plugins/binary-protocol.md) | the handlers for audio, images and files |
| [Database plugins](docs/plugins/database.md) | the contract for a client store |
| [Client record](docs/client.md) | the fields of a client and how it is serialized |
| [Policy plugins](docs/plugins/policy.md) | allow, deny or change a message before the agent gets it |
| [The `hpm` command](docs/hpm.md) | list, set and show the plugin selection |
| [Writing Plugins (HiveMind community docs)](https://jarbashivemind.github.io/HiveMind-community-docs/developers/writing-plugins/) | a walkthrough for each plugin type inside hivemind-core |

## Related repositories

- [hivemind-sqlite-database](https://github.com/JarbasHiveMind/hivemind-sqlite-database), [hivemind-json-db-plugin](https://github.com/JarbasHiveMind/hivemind-json-db-plugin) and [hivemind-redis-database](https://github.com/JarbasHiveMind/hivemind-redis-database): database plugins.
- [hivemind-websocket-protocol](https://github.com/JarbasHiveMind/hivemind-websocket-protocol) and [hivemind-http-protocol](https://github.com/JarbasHiveMind/hivemind-http-protocol): network protocol plugins.
- [hivemind-ovos-agent-plugin](https://github.com/JarbasHiveMind/hivemind-ovos-agent-plugin) and [hivemind-persona-agent-plugin](https://github.com/JarbasHiveMind/hivemind-persona-agent-plugin): agent protocol plugins.
- [hivemind-audio-binary-protocol](https://github.com/JarbasHiveMind/hivemind-audio-binary-protocol): binary protocol plugin for audio.

## License

Apache-2.0. See [LICENSE.md](LICENSE.md).
