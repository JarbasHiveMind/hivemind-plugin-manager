# Database plugins
<!-- agent-hint
covers: the AbstractDB contract, the safe writes, revoked rows and schema versions
source: hivemind_plugin_manager/database.py
generated: no
verify: python3 docs/check_examples.py
see: ../client.md
-->

A database plugin stores the [client records](../client.md) of a server. Subclass `AbstractDB` for a local store, or `AbstractRemoteDB` for a network store, and register the class in the group `hivemind.database`.

## Example

This store keeps the rows in memory.

```python
from dataclasses import dataclass
from typing import Iterator, List

from hivemind_plugin_manager.database import AbstractDB, Client


@dataclass
class MemoryDB(AbstractDB):
    def __post_init__(self):
        self._rows = {}

    def add_item(self, client: Client) -> bool:
        self._rows[client.client_id] = client
        return True

    def search_by_value(self, key, val) -> List[Client]:
        return [c for c in self if c[key] == val]

    def __len__(self) -> int:
        return len(self._rows)

    def __iter__(self) -> Iterator[Client]:
        return iter(list(self._rows.values()))
```

## Fields

`AbstractDB` has `name` (`"clients"`), `subfolder` (`"hivemind-core"`) and `password` (`None`). `AbstractRemoteDB` adds `host` (`"127.0.0.1"`) and `port` (`None`).

hivemind-core 5.4.22a1 gives each key of the block `database.<name>` of `server.json` to the constructor. A setting of your plugin is thus a dataclass field with a default.

## Methods

<!-- table: db-methods -->
| Method | Required | What it does |
|---|---|---|
| `add_item` | yes | stores a client, and replaces the row with the same `client_id` |
| `search_by_value` | yes | returns the clients whose field equals the value |
| `__len__` | yes | counts the rows |
| `__iter__` | yes | gives each row, revoked rows included |
| `insert_item` | no | stores a new client under a new id, and returns the id |
| `replace_item_if_unchanged` | no | writes a row only when it did not change |
| `touch_item` | no | writes `last_seen` only |
| `delete_item` | no | revokes a row |
| `update_item` | no | calls `add_item` |
| `replace_item` | no | calls `delete_item`, then `add_item` |
| `get_client_by_id` | no | finds a row with `search_by_value` |
| `get_client_by_api_key` | no | finds a row with `search_by_value` |
| `refresh` | no | reads one row again, by default with `get_client_by_id` |
| `sync` | no | reloads from disk, by default nothing |
| `migrate` | no | changes old stored data, by default nothing |
| `commit` | no | saves the changes, by default returns `True` |

## Revoked rows

`delete_item` does not remove a row. It writes a row with the same `client_id` and the access key `revoked`. The id is thus not used again.

- `add_item` must replace a row with the same `client_id`. A second row would keep the old access key valid.
- `__len__` must count revoked rows. hivemind-core 5.4.22a1 gives a new client the id `len(db) + 1`.
- `revoked` is a mark and not an access key. Many rows can have it.

## Safe writes between processes

The server and its command line can open the same store. Three methods write without the loss of a change that another writer makes. They are in hivemind-plugin-manager 0.13.0a1 and later.

| Method | Result | Errors |
|---|---|---|
| `insert_item(client)` | the new id. The id of `client` is ignored | `KeyInUseError` when a row holds the access key, `ValueError` for the key `revoked` |
| `replace_item_if_unchanged(old, new)` | `False` when the row changed or is gone. `last_seen` is not compared and not written | `ValueError` for two different ids, `KeyInUseError` when another row holds the new access key |
| `touch_item(client_id, api_key, last_seen)` | `False` when no row with this id and key was found | none for a missing row |

Each method saves the change before it returns, and raises when the database fails. A `False` from `touch_item` does not prove a revoke, because a backend can hide a failed read.

The default of each method uses `add_item`, `update_item` and `commit`. The defaults protect only against each other and the default `delete_item`, and only in one process. When two processes can open your store, replace all three with one transaction or one lock each. Then set `atomic_writes = True` on the class. `Client.same_row(other)` compares two clients without `last_seen`.

hivemind-core 5.4.22a1 does not call these three methods. It writes with `add_item`, `update_item` and `delete_item`.

## Failures

- When a read fails, raise. An empty result means that there is no such client.
- When a write or a save fails, return `False` or raise.

## Reads by the server

hivemind-core 5.4.22a1 calls `refresh` for a connected client when its cached row is old, and from a periodic check (`revoke_check_interval` in `server.json`, default 30 seconds). Make `refresh` safe for more than one thread, and do not scan the whole store there.

## Schema version

`SCHEMA_VERSION` is `2`. It is the version of the `Client` shape. A backend stores the version of its data. At start, it does these steps:

1. Call `self._check_forward_compat(stored)`. It raises `RuntimeError` when the data is newer than the code.
2. When the stored version is lower than `SCHEMA_VERSION`, call `self.migrate(from_version=stored)` and store the new version.

Write `migrate` so that a second run after a crash gives the same result. From version 1 to 2, it moves the top-level `skill_blacklist` and `intent_blacklist` values into `Client.metadata`.

---

[← Binary protocol plugins](binary-protocol.md) · [Home](../index.md) · [Next: Client record →](../client.md)
