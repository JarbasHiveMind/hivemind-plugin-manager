# Agent protocol plugins
<!-- agent-hint
covers: the AgentProtocol contract, its streaming answer and the two request paths
source: hivemind_plugin_manager/protocols.py
generated: no
verify: python3 docs/check_examples.py
see: base.md
-->

An agent protocol plugin answers the requests that clients send. Subclass `AgentProtocol` and register the class in the group `hivemind.agent.protocol`.

## Example

```python
from typing import Iterator, Optional

from hivemind_plugin_manager.protocols import AgentProtocol


class EchoAgent(AgentProtocol):
    def natural_language_query(self, utterance: str,
                               lang: str) -> Iterator[Optional[str]]:
        yield f"You said: {utterance}"
        yield None
```

```toml
# pyproject.toml
[project.entry-points."hivemind.agent.protocol"]
"my-echo-agent" = "my_package.agent:EchoAgent"
```

## The answer stream

`natural_language_query(utterance, lang)` is the one abstract method. It is a generator:

1. Yield each answer chunk, which is the text of one spoken reply.
2. Yield `None` once to end the answer.

When the first value is `None`, the agent has no answer. What hivemind-core 5.4.22a1 does next depends on the request type:

- For a `QUERY`, a server with an upstream server sends the query to it.
- For a `QUERY`, a server without an upstream server sends the client a `hive.query.timeout` message with the error `no_answer`. The upstream connection is off by default.
- For a `CASCADE`, the server sends no answer of its own.

## Two request paths

| Request from a client | What hivemind-core 5.4.22a1 does |
|---|---|
| `QUERY` or `CASCADE` with an utterance | calls `answer_query(utterance, lang, client=client)` and sends the chunks back |
| `BUS` message | emits it on `get_bus(client)`, unless the [binary plugin](binary-protocol.md) takes it |

The `QUERY` path alone does not answer a `BUS` utterance. For that, the plugin subscribes to `recognizer_loop:utterance` and `ovos.utterance.handle` on its bus and sends the reply to the client. The [community docs](https://jarbashivemind.github.io/HiveMind-community-docs/developers/writing-plugins/) show a full example.

## Methods to replace for one agent for each client

- `answer_query(utterance, lang, client=None)` calls `natural_language_query` by default and ignores `client`.
- `get_bus(client=None)` returns `self.bus` by default. hivemind-core calls it for each client message that goes to the agent bus.

## The bus

`AgentProtocol` adds the field `bus` to the [shared members](base.md). Its default is a `FakeBus`. hivemind-core 5.4.22a1 passes no bus, so the plugin connects its own bus when it needs one. When the constructor raises `ConnectionError`, that release tries again after a delay.

---

[← Shared members](base.md) · [Home](../index.md) · [Next: Network protocol plugins →](network-protocol.md)
