# Client record
<!-- agent-hint
covers: the fields of the Client dataclass, serialization and cast2client
source: hivemind_plugin_manager/database.py
generated: no
verify: python3 docs/check_examples.py
see: plugins/database.md
-->

`Client` is the record of one client that the server admits. A database plugin stores these records.

## Fields

<!-- table: client-fields -->
| Field | Default | Meaning |
|---|---|---|
| `client_id` | required | the row id, an `int` |
| `api_key` | required | the access key. It identifies the client and is not a secret |
| `name` | `''` | a label |
| `description` | `''` | free text |
| `is_admin` | `False` | a `bool` |
| `last_seen` | `-1` | the time of the last contact |
| `allowed_types` | `[]` | the bus message types that the client can send |
| `password` | `None` | the secret of the client |
| `can_broadcast` | `True` | permission for `BROADCAST`. The client also needs `is_admin` |
| `can_escalate` | `True` | permission for `ESCALATE` and `QUERY` |
| `can_propagate` | `True` | permission for `PROPAGATE` and `CASCADE` |
| `metadata` | `{}` | data of plugins |

The constructor raises `ValueError` when `client_id` is not an `int` or `is_admin` is not a `bool`. It replaces a `metadata` value that is not a dictionary with `{}`.

hivemind-core 5.4.22a1 enforces the three `can_` permissions. It closes the connection of a client that sends a `BROADCAST`, `ESCALATE`, `QUERY`, `PROPAGATE` or `CASCADE` message without permission.

An empty `allowed_types` denies each bus message and each binary payload that the client sends for the agent. hivemind-core enforces the list. The three `can_` permissions control only `BROADCAST`, `ESCALATE`, `QUERY`, `PROPAGATE` and `CASCADE` messages. Add a type with `hivemind-core allow-msg <type> <client id>`.

## Serialize

```python
from hivemind_plugin_manager.database import Client

client = Client(client_id=1, api_key="kitchen", name="Kitchen",
                allowed_types=["recognizer_loop:utterance"])
text = client.serialize()
copy = Client.deserialize(text)
assert copy == client
```

`serialize()` returns JSON with sorted keys. The JSON holds the password, so protect it. `repr(client)` returns the same text.

`Client.deserialize` takes JSON text or a dictionary. It does not remove keys from the dictionary that you give. That dictionary can have a `metadata` dictionary and a top-level blacklist. In that case, `deserialize` also adds the blacklist to your `metadata`. Pass a deep copy if you use the dictionary again.

`deserialize` handles records from other shapes:

- A non-empty top-level `skill_blacklist` or `intent_blacklist` moves into `metadata`, with a `DeprecationWarning`. A key that is already in `metadata` keeps its value.
- A top-level `message_blacklist` is dropped.
- Each other unknown key moves into `metadata`. A key that is already in `metadata` keeps its value.

`cast2client(value)` takes a `Client`, JSON text, a dictionary, a list of these or `None`. It returns a `Client`, a list or `None`, and raises `TypeError` for other input.

## Access by key

`client["name"]` reads a field and raises `KeyError` for an unknown name. `client["name"] = value` writes a field and raises `ValueError` for an unknown name.

## Older names

`client.skill_blacklist` and `client.intent_blacklist` read `metadata`. A write through them gives a `DeprecationWarning`, so write to `metadata`. `client.message_blacklist` always returns `[]` with a warning.

---

[← Database plugins](plugins/database.md) · [Home](index.md) · [Next: Policy plugins →](plugins/policy.md)
