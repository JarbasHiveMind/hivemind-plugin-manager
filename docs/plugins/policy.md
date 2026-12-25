# Policy plugins
<!-- agent-hint
covers: PolicyPlugin hooks, Verdict, DenyCodes, Mutation and the chain of hivemind-core
source: hivemind_plugin_manager/policy.py
generated: no
verify: python3 docs/check_examples.py
see: base.md
-->

A policy plugin decides what happens to the data of a client before the agent gets it. It can allow, deny, or allow with changes. Subclass `PolicyPlugin` and register the class in the group `hivemind.policy`.

## Example

```python
from hivemind_plugin_manager import PolicyPlugin, Verdict


class BlockTypesPolicy(PolicyPlugin):
    def review(self, message, client) -> Verdict:
        if message.msg_type in self.config.get("blocked_types", []):
            return Verdict.deny("type_blocked",
                                f"{message.msg_type} is blocked",
                                msg_type=message.msg_type)
        return Verdict.allow()
```

```toml
# pyproject.toml
[project.entry-points."hivemind.policy"]
"my-block-policy" = "my_package.policy:BlockTypesPolicy"
```

Add the plugin to the chain in `server.json`. Keep the entries that are already there.

```json
{
  "policy": {
    "chain": [
      {"module": "hivemind-ovos-agent-policy"},
      {"module": "my-block-policy",
       "config": {"blocked_types": ["speak"]},
       "optional": false}
    ]
  }
}
```

## Hooks

| Hook | When hivemind-core 5.4.22a1 calls it | Default |
|---|---|---|
| `review(message, client)` | before a client message goes to the agent | allow |
| `review_binary(payload, client)` | before a binary payload is handled | allow |
| `observe(message, client)` | after the message goes to the agent bus, after the binary plugin takes it, and after a `QUERY` or `CASCADE` utterance is admitted | nothing |

The hooks are synchronous. `observe` must not raise.

## Verdict

`Verdict` is a frozen dataclass with the fields `denied`, `code`, `reason`, `data` and `mutations`.

- `Verdict.allow(*mutations)` allows the message.
- `Verdict.deny(code, reason="", **data)` denies it. The client gets `code`, `reason` and `data` in a `hive.policy.denied` message.

`code` is a string that a program can test. You can give your own string or a `DenyCodes` member.

<!-- table: deny-codes -->
| Member | Code |
|---|---|
| `POLICY_ERROR` | `policy_error` |
| `POLICY_CHAIN_UNAVAILABLE` | `policy_chain_unavailable` |
| `ACL_DISALLOWED_TYPE` | `acl_disallowed_type` |
| `SESSION_ID_DEFAULT_FORBIDDEN` | `session_id_default_forbidden` |

## Mutations

`Mutation` is an abstract class with one method, `apply(message, client)`. This package ships no concrete mutation. The agent plugin that knows the message shape ships them.

`apply` changes the message and returns `None`, or returns a replacement `Message`. Copy the context of the old message into a replacement, because the agent gets the context of the replacement.

```python
from hivemind_plugin_manager import Mutation


class TagSource(Mutation):
    def apply(self, message, client):
        message.context["tagged"] = True
```

Return it with `Verdict.allow(TagSource())`.

## The chain of hivemind-core

hivemind-core 5.4.22a1 does these things:

- It runs `allowed_types` and default-session checks before the plugins of `policy.chain`. The configuration cannot remove them.
- It stops at the first denial.
- When `review` raises, or does not return a `Verdict`, it denies with `policy_error`. With `"optional": true` on the entry, it logs the error and goes to the next plugin.
- When `apply` raises or returns another object, it denies with `policy_error`, also for an optional plugin.
- It ignores the mutations of `review_binary`, and of a denial.
- It logs an exception from `observe` and continues.
- When a plugin of the chain does not load, it denies each message for the agent and each binary payload. Data that passes the two built-in checks gets the code `policy_chain_unavailable`.

`client.is_admin` does not skip a plugin. A plugin that treats administrators differently must test it.

## Factory

```python
from hivemind_plugin_manager import PolicyPluginFactory

policy = PolicyPluginFactory.create("my-block-policy",
                                    config={"blocked_types": ["speak"]})
```

---

[← Client record](../client.md) · [Home](../index.md) · [Next: The hpm command →](../hpm.md)
