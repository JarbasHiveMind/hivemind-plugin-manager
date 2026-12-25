import unittest
from dataclasses import dataclass
from unittest.mock import MagicMock

from ovos_bus_client.message import Message

from hivemind_plugin_manager.protocols import (
    AgentProtocol,
    BinaryDataHandlerProtocol,
    ClientCallbacks,
    NetworkProtocol,
    on_connect,
    on_disconnect,
    on_invalid_key,
    on_invalid_protocol,
)


class _ConcreteAgent(AgentProtocol):
    """Minimal concrete AgentProtocol for testing base infrastructure
    (AgentProtocol is abstract — agent plugins must implement
    natural_language_query)."""

    def natural_language_query(self, utterance, lang):
        yield None


class TestModuleLevelCallbacks(unittest.TestCase):
    def test_callbacks_are_callable_and_return_none(self):
        # Each just logs and returns None; calling with a sentinel must not raise.
        sentinel = object()
        self.assertIsNone(on_connect(sentinel))
        self.assertIsNone(on_disconnect(sentinel))
        self.assertIsNone(on_invalid_key(sentinel))
        self.assertIsNone(on_invalid_protocol(sentinel))


class TestClientCallbacks(unittest.TestCase):
    def test_defaults_bound_to_module_functions(self):
        cb = ClientCallbacks()
        self.assertIs(cb.on_connect, on_connect)
        self.assertIs(cb.on_disconnect, on_disconnect)
        self.assertIs(cb.on_invalid_key, on_invalid_key)
        self.assertIs(cb.on_invalid_protocol, on_invalid_protocol)

    def test_custom_callbacks_assigned(self):
        f = lambda c: None  # noqa: E731
        cb = ClientCallbacks(on_connect=f)
        self.assertIs(cb.on_connect, f)


class Test_ConcreteAgent(unittest.TestCase):
    def test_defaults(self):
        p = _ConcreteAgent()
        self.assertEqual(p.config, {})
        self.assertIsNone(p.hm_protocol)
        self.assertIsInstance(p.callbacks, ClientCallbacks)

    def test_identity_returns_new_when_no_hm_protocol(self):
        p = _ConcreteAgent()
        # NodeIdentity instantiable; just ensure property doesn't blow up
        self.assertIsNotNone(p.identity)

    def test_identity_delegates_to_hm_protocol(self):
        sentinel = object()
        hm = MagicMock(identity=sentinel)
        p = _ConcreteAgent(hm_protocol=hm)
        self.assertIs(p.identity, sentinel)

    def test_database_none_when_no_hm_protocol(self):
        self.assertIsNone(_ConcreteAgent().database)

    def test_database_delegates_to_hm_protocol(self):
        sentinel = object()
        hm = MagicMock(db=sentinel)
        self.assertIs(_ConcreteAgent(hm_protocol=hm).database, sentinel)

    def test_clients_empty_when_no_hm_protocol(self):
        self.assertEqual(_ConcreteAgent().clients, {})

    def test_clients_delegates_to_hm_protocol(self):
        hm = MagicMock(clients={"a": 1})
        self.assertEqual(_ConcreteAgent(hm_protocol=hm).clients, {"a": 1})

    def test_get_bus_defaults_to_shared_bus(self):
        # Default hook: every client shares the one agent bus.
        p = _ConcreteAgent()
        self.assertIs(p.get_bus(client=object()), p.bus)
        self.assertIs(p.get_bus(), p.bus)

    def test_answer_query_defaults_to_natural_language_query(self):
        # Default hook ignores client and delegates to the NLQ primitive.
        p = _ConcreteAgent()
        self.assertEqual(list(p.answer_query("hello", "en-us", client=object())),
                         [None])


class TestMultiplexingAgentOverrides(unittest.TestCase):
    """A multiplexing agent (one sub-agent per access key) overrides the
    default hooks to route by client — the seam MultiMind relies on."""

    def test_get_bus_and_answer_query_route_per_client(self):
        buses = {"key-a": object(), "key-b": object()}

        class _Mux(AgentProtocol):
            def natural_language_query(self, utterance, lang):
                yield None  # unused; routing happens in answer_query

            def get_bus(self, client=None):
                return buses[client.key]

            def answer_query(self, utterance, lang, client=None):
                yield f"{client.key}:{utterance}"
                yield None

        mux = _Mux()
        self.assertIs(mux.get_bus(MagicMock(key="key-a")), buses["key-a"])
        self.assertIs(mux.get_bus(MagicMock(key="key-b")), buses["key-b"])
        self.assertEqual(
            list(mux.answer_query("hi", "en-us", client=MagicMock(key="key-b"))),
            ["key-b:hi", None],
        )


class TestNetworkProtocol(unittest.TestCase):
    def test_agent_protocol_none_when_no_hm_protocol(self):
        # NetworkProtocol is abstract; use a concrete subclass.
        class _N(NetworkProtocol):
            def run(self): pass
        self.assertIsNone(_N().agent_protocol)

    def test_agent_protocol_delegates(self):
        class _N(NetworkProtocol):
            def run(self): pass
        sentinel = object()
        hm = MagicMock(agent_protocol=sentinel)
        self.assertIs(_N(hm_protocol=hm).agent_protocol, sentinel)

    def test_stop_is_not_abstract_and_does_nothing_by_default(self):
        # a binding written before stop() existed still loads and still
        # runs; the node just cannot tell it to stop
        class _Old(NetworkProtocol):
            def run(self): pass
        binding = _Old()
        self.assertIsNone(binding.stop())
        self.assertIsNone(binding.stop())  # idempotent

    def test_a_binding_overrides_stop_to_end_its_run_loop(self):
        import threading

        class _Stoppable(NetworkProtocol):
            def run(self):
                self._stop_event.wait(timeout=5)

            @property
            def _stop_event(self):
                if not hasattr(self, "_event"):
                    self._event = threading.Event()
                return self._event

            def stop(self) -> None:
                self._stop_event.set()

        binding = _Stoppable()
        thread = threading.Thread(target=binding.run, daemon=True)
        thread.start()
        binding.stop()
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive(), "run() did not return after stop()")
        # and a stop before run makes run return at once
        early = _Stoppable()
        early.stop()
        early.run()


class TestBinaryDataHandlerProtocol(unittest.TestCase):
    def test_defaults(self):
        p = BinaryDataHandlerProtocol()
        self.assertEqual(p.config, {})
        self.assertIsNone(p.agent_protocol)

    def test_post_init_inherits_agent_protocol_from_hm(self):
        agent = object()
        hm = MagicMock(agent_protocol=agent)
        p = BinaryDataHandlerProtocol(hm_protocol=hm)
        self.assertIs(p.agent_protocol, agent)

    def test_post_init_does_not_overwrite_explicit_agent(self):
        explicit = object()
        other = object()
        hm = MagicMock(agent_protocol=other)
        p = BinaryDataHandlerProtocol(hm_protocol=hm, agent_protocol=explicit)
        self.assertIs(p.agent_protocol, explicit)

    def test_a_plugin_leaves_agent_messages_to_the_bus_by_default(self):
        @dataclass
        class _PluginWithoutTheMethod(BinaryDataHandlerProtocol):
            pass

        message = Message("speak:synth", {"utterance": "hi"})
        for plugin in (BinaryDataHandlerProtocol(), _PluginWithoutTheMethod()):
            self.assertIs(plugin.handle_agent_message(message, object()), False)

    def test_default_handlers_are_noops(self):
        p = BinaryDataHandlerProtocol()
        client = object()
        # Each handler just logs; calling must not raise.
        p.handle_microphone_input(b"x", 16000, 2, client)
        p.handle_stt_transcribe_request(b"x", 16000, 2, "en", client)
        p.handle_stt_handle_request(b"x", 16000, 2, "en", client)
        p.handle_numpy_image(b"x", "cam0", client)
        p.handle_receive_tts(b"x", "hi", "en", "out.wav", client)
        p.handle_receive_file(b"x", "out.bin", client)


if __name__ == "__main__":
    unittest.main()


def test_identity_fallback_has_key_on_fresh_install(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    identity = _ConcreteAgent().identity
    identity.create_keys()
    assert isinstance(identity.public_key, str)
    assert "PUBLIC KEY" in identity.public_key
    assert identity.IDENTITY_FILE.path.startswith(str(tmp_path / "config" / "hivemind" / "hivemind-core"))
