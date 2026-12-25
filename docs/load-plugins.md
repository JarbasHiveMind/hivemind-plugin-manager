# Load plugins
<!-- agent-hint
covers: find_plugins, the five factories and the entry-point registration of a plugin
source: hivemind_plugin_manager/__init__.py
generated: no
verify: python3 docs/check_examples.py
see: plugins/base.md
-->

This page shows how to find installed plugins, how to create them, and how to register your own.

## Register a plugin

A plugin is a class in a Python package. The package declares it as an entry point in the group of its type. The entry-point name is the plugin name that a factory takes.

```toml
# pyproject.toml
[project.entry-points."hivemind.database"]
"my-db-plugin" = "my_package.db:MemoryDB"
```

`HiveMindPluginTypes` holds the group names:

<!-- table: plugin-types -->
| Type | Entry-point group | Factory | Base class |
|---|---|---|---|
| `DATABASE` | `hivemind.database` | `DatabaseFactory` | `AbstractDB` |
| `NETWORK_PROTOCOL` | `hivemind.network.protocol` | `NetworkProtocolFactory` | `NetworkProtocol` |
| `AGENT_PROTOCOL` | `hivemind.agent.protocol` | `AgentProtocolFactory` | `AgentProtocol` |
| `BINARY_PROTOCOL` | `hivemind.binary.protocol` | `BinaryDataHandlerProtocolFactory` | `BinaryDataHandlerProtocol` |
| `POLICY` | `hivemind.policy` | `PolicyPluginFactory` | `PolicyPlugin` |

## Find plugins

```python
from hivemind_plugin_manager import HiveMindPluginTypes, find_plugins

databases = find_plugins(HiveMindPluginTypes.DATABASE)  # {name: class}
policies = find_plugins("hivemind.policy")              # a group name also works
everything = find_plugins()                             # all five groups
```

- `find_plugins()` with no argument puts all groups in one dictionary. When two groups use the same name, the dictionary keeps only one of them.
- When a plugin fails to import, `find_plugins` leaves it out. It writes the error to the log once for each entry point. A later call leaves the plugin out with no message.
- `find_plugins` keeps no cache. Each call reads the entry points again.

## Create a plugin

Each factory has `get_class(plugin_name)` and `create(plugin_name, ...)`. `get_class` returns the class. It raises `KeyError` with the list of installed names when the name is not there.

<!-- table: factory-create -->
| Factory | `create` arguments |
|---|---|
| `DatabaseFactory` | `plugin_name, name='clients', subfolder='hivemind-core', password=None, host=None, port=None` |
| `AgentProtocolFactory` | `plugin_name, config=None, bus=None, hm_protocol=None` |
| `NetworkProtocolFactory` | `plugin_name, config=None, hm_protocol=None` |
| `BinaryDataHandlerProtocolFactory` | `plugin_name, config=None, hm_protocol=None, agent_protocol=None` |
| `PolicyPluginFactory` | `plugin_name, config=None, hm_protocol=None` |

```python
from hivemind_plugin_manager import DatabaseFactory

db = DatabaseFactory.create("hivemind-sqlite-db-plugin")
for client in db:
    print(client.client_id, client.name)
```

This example needs the `hivemind-sqlite-database` package. It reads the client database of the server.

Obey these rules:

- A `config` of `None` becomes `{}`.
- `create` records the plugin name in `plugin.plugin_id`, except for a database. A class with `__slots__` and no `plugin_id` slot gets no name.
- `DatabaseFactory.create` gives `host` and `port` only to a subclass of `AbstractRemoteDB`. It gives them also when they are `None`, so the class defaults do not apply. Pass both values for a remote database.
- `AgentProtocolFactory.create` always gives `bus` to the plugin. When you pass no bus, the plugin gets `bus=None` and not the `FakeBus` default. Pass a bus.

---

[Home](index.md) · [Next: Shared members →](plugins/base.md)
