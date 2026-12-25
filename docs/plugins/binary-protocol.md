# Binary protocol plugins
<!-- agent-hint
covers: the BinaryDataHandlerProtocol handlers and handle_agent_message
source: hivemind_plugin_manager/protocols.py
generated: no
verify: python3 docs/check_examples.py
see: base.md
-->

A binary protocol plugin handles the binary data that clients send, such as audio, images and files. Subclass `BinaryDataHandlerProtocol` and register the class in the group `hivemind.binary.protocol`. No method is abstract, so replace only the handlers that you need.

## Example

```python
from hivemind_plugin_manager.protocols import BinaryDataHandlerProtocol


class CountingHandler(BinaryDataHandlerProtocol):
    def handle_microphone_input(self, bin_data, sample_rate, sample_width, client):
        samples = len(bin_data) // sample_width
        print(client.peer, samples / sample_rate, "seconds of audio")
```

```toml
# pyproject.toml
[project.entry-points."hivemind.binary.protocol"]
"my-counting-handler" = "my_package.binary:CountingHandler"
```

## Handlers

The default of each handler writes a warning and ignores the data. The last column shows which binary type makes hivemind-core 5.4.22a1 call the handler.

<!-- table: binary-handlers -->
| Method | Arguments | Binary type |
|---|---|---|
| `handle_microphone_input` | `bin_data, sample_rate, sample_width, client` | `RAW_AUDIO` |
| `handle_stt_transcribe_request` | `bin_data, sample_rate, sample_width, lang, client` | `STT_AUDIO_TRANSCRIBE` |
| `handle_stt_handle_request` | `bin_data, sample_rate, sample_width, lang, client` | `STT_AUDIO_HANDLE` |
| `handle_numpy_image` | `bin_data, camera_id, client` | `NUMPY_IMAGE` |
| `handle_receive_tts` | `bin_data, utterance, lang, file_name, client` | `TTS_AUDIO` |
| `handle_receive_file` | `bin_data, file_name, client` | `FILE` |

hivemind-core 5.4.22a1 asks the [policy chain](policy.md) first. It calls a handler directly on the thread that handles the frame, so put slow work on another thread.

## Agent messages

A client can ask for binary work with a bus message. `handle_agent_message(message, client)` lets the plugin take such a message.

- Return `True` to take the message. The plugin then answers the client, and the message does not go to the agent bus.
- Return `False` to leave it on the bus. This is the default.
- Return at once and do the work on your own thread. The server calls this method on the thread that serves all clients.
- Do not change `message`.

The method is in hivemind-plugin-manager 0.12.0a1 and later. hivemind-core 5.4.22a1 calls it after the policies admit the message, and gives it a copy. If the method raises, the message goes to the agent bus. Only the value `True` takes the message, so do not declare the method `async`.

## The agent

The field `agent_protocol` gives the plugin the agent. When you pass no agent and `hm_protocol` is set, the constructor takes `hm_protocol.agent_protocol`.

---

[← Network protocol plugins](network-protocol.md) · [Home](../index.md) · [Next: Database plugins →](database.md)
