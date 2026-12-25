# Network protocol plugins
<!-- agent-hint
covers: the NetworkProtocol contract, run() and stop()
source: hivemind_plugin_manager/protocols.py
generated: no
verify: python3 docs/check_examples.py
see: base.md
-->

A network protocol plugin is a transport: it moves HiveMind messages between the server and its clients. Subclass `NetworkProtocol` and register the class in the group `hivemind.network.protocol`.

## Example

This class has the life cycle and no listener.

```python
import threading
from dataclasses import dataclass

from hivemind_plugin_manager.protocols import NetworkProtocol


@dataclass
class IdleTransport(NetworkProtocol):
    def __post_init__(self):
        self._stopped = threading.Event()

    def run(self):
        # open the listener here
        self._stopped.wait()
        # close the listener and its connections here

    def stop(self) -> None:
        self._stopped.set()
```

```toml
# pyproject.toml
[project.entry-points."hivemind.network.protocol"]
"my-idle-transport" = "my_package.network:IdleTransport"
```

## `run()`

`run()` starts the transport and blocks while the transport serves clients. The class marks it abstract, but Python does not enforce that: a subclass with no `run()` can be created, and it serves nothing.

## `stop()`

`stop()` asks `run()` to return. The default does nothing. A replacement must obey this contract:

- A second call is safe, and each thread can call it.
- A call before `run()` is safe, and `run()` then returns at once.
- After the call, the transport admits no new peer.
- The transport calls `hm_protocol.handle_client_disconnected` for each admitted peer.

## The other member

`agent_protocol` is `hm_protocol.agent_protocol`, or `None`. The rest are the [shared members](base.md).

## What hivemind-core does

hivemind-core 5.4.22a1 runs each `run()` on a daemon thread. An exception in one transport does not stop the others. At shutdown it calls `stop()` on each transport that replaces it, and waits at most 5 seconds for all of them.

A transport also creates a connection object of hivemind-core for each peer. The [community docs](https://jarbashivemind.github.io/HiveMind-community-docs/developers/writing-plugins/) give those steps.

---

[← Agent protocol plugins](agent-protocol.md) · [Home](../index.md) · [Next: Binary protocol plugins →](binary-protocol.md)
