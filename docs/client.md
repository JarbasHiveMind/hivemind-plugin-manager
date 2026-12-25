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
| `can_broadcast` | `True` | permission for `BROADCAST` |
| `can_escalate` | `True` | permission for `ESCALATE` |
| `can_propagate` | `True` | permission for `PROPAGATE` |
| `metadata` | `{}` | data of plugins |

The constructor raises `ValueError` when `client_id` is not an `int` or `is_admin` is not a `bool`. It replaces a `metadata` value that is not a dictionary with `{}`.

An empty `allowed_types` denies each message. hivemind-core enforces the list. Add a type with `hivemind-core allow-msg <type> <client id>`.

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

`Client.deserialize` takes JSON text or a dictionary, and does not change the dictionary that you give. It handles records from other shapes:

- A top-level `skill_blacklist` or `intent_blacklist` moves into `metadata`, with a `DeprecationWarning`.
- A top-level `message_blacklist` is dropped.
- Each other unknown key moves into `metadata`. A key that is already in `metadata` keeps its value.

`cast2client(value)` takes a `Client`, JSON text, a dictionary, a list of these or `None`. It returns a `Client`, a list or `None`, and raises `TypeError` for other input.

## Access by key

`client["name"]` reads a field and raises `KeyError` for an unknown name. `client["name"] = value` writes a field and raises `ValueError` for an unknown name.

## Older names

`client.skill_blacklist` and `client.intent_blacklist` read `metadata`. A write through them gives a `DeprecationWarning`, so write to `metadata`. `client.message_blacklist` always returns `[]` with a warning.

---

[← Database plugins](plugins/database.md) · [Home](index.md) · [Next: Policy plugins →](plugins/policy.md)
