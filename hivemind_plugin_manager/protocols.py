import abc
import dataclasses
from dataclasses import dataclass
from typing import Dict, Any, Iterator, List, Union, Optional, Callable

from ovos_bus_client import MessageBusClient
from ovos_bus_client.message import Message
from ovos_utils.fakebus import FakeBus
from ovos_utils.log import LOG

from hivemind_bus_client.identity import NodeIdentity


def on_disconnect(client: 'HiveMindClientConnection'):
    LOG.debug(f"callback: client disconnected: {client}")

def on_connect(client: 'HiveMindClientConnection'):
    LOG.debug(f"callback: client connected: {client}")

def on_invalid_key(client: 'HiveMindClientConnection'):
    LOG.debug(f"callback: invalid access key: {client}")

def on_invalid_protocol(client: 'HiveMindClientConnection'):
    LOG.debug(f"callback: protocol requirements failure: {client}")


@dataclass
class ClientCallbacks:
    on_connect: Callable[['HiveMindClientConnection'], None] = on_connect
    on_disconnect: Callable[['HiveMindClientConnection'], None] = on_disconnect
    on_invalid_key: Callable[['HiveMindClientConnection'], None] = on_invalid_key
    on_invalid_protocol: Callable[['HiveMindClientConnection'], None] = on_invalid_protocol


@dataclass
class _SubProtocol:
    """base class all protocols derive from"""
    config: Dict[str, Any] = dataclasses.field(default_factory=dict)
    hm_protocol: Optional['HiveMindListenerProtocol'] = None
    callbacks: ClientCallbacks = dataclasses.field(default_factory=ClientCallbacks)
    # The entry-point name this plugin was loaded under, set by the factory
    # that loaded it (see the ``*Factory.create`` classmethods). A plugin built
    # directly, as tests do, leaves it empty: a caller that needs a label must
    # handle the empty string rather than assume the attribute names a plugin.
    #
    # ``kw_only`` is REQUIRED, not a style choice. A subclass that re-declares
    # an inherited field keeps that field's inherited position, so a plain
    # field added here lands in the MIDDLE of the subclass order --
    # ``AgentProtocol`` becomes config, hm_protocol, callbacks, plugin_id, bus.
    # A caller passing four positional arguments would then hand its bus to
    # ``plugin_id`` and get a default bus nobody else holds, with no exception:
    # the agent would listen on a bus of its own and simply never answer.
    # Keyword-only keeps every positional signature exactly as it was.
    plugin_id: str = dataclasses.field(default="", kw_only=True)

    @property
    def identity(self) -> NodeIdentity:
        if not self.hm_protocol:
            return NodeIdentity(app_name="hivemind-core")
        return self.hm_protocol.identity

    @property
    def database(self) -> Optional['ClientDatabase']:
        if not self.hm_protocol:
            return None
        return self.hm_protocol.db

    @property
    def clients(self) -> Dict[str, 'HiveMindClientConnection']:
        if not self.hm_protocol:
            return {}
        return self.hm_protocol.clients


@dataclass
class AgentProtocol(_SubProtocol, abc.ABC):
    """protocol to handle Message objects, the payload of HiveMessage objects"""
    bus: Union[FakeBus, MessageBusClient] = dataclasses.field(default_factory=FakeBus)
    config: Dict[str, Any] = dataclasses.field(default_factory=dict)
    hm_protocol: Optional['HiveMindListenerProtocol'] = None # usually AgentProtocol is passed as kwarg to hm_protocol
                                                             # and only then assigned in hm_protocol.__post_init__
    callbacks: ClientCallbacks = dataclasses.field(default_factory=ClientCallbacks)

    @abc.abstractmethod
    def natural_language_query(self, utterance: str,
                               lang: str) -> Iterator[Optional[str]]:
        """Stream an answer to a natural-language query.

        A generator: ``yield`` each answer chunk — the text of one ``speak`` —
        as it is produced, then ``yield None`` once to signal end-of-query.
        Yielding ``None`` immediately (no chunks) means the agent has no answer,
        and the node escalates the query upstream instead of stalling.

        Streaming lets a satellite start speaking the first sentence while the
        rest is still being generated — an LLM/persona agent yields sentences as
        the model produces them; an OVOS agent yields each ``speak`` as it lands
        and ``None`` when the utterance is handled. This is the mandatory seam
        hivemind-core's QUERY/CASCADE handlers consume, because *how* an agent
        answers is backend-specific (a media-only agent just ``yield None``).

        Yields:
            ``str`` answer chunks, then a final ``None`` end-of-query sentinel.
        """
        raise NotImplementedError

    def get_bus(self, client: Optional['HiveMindClientConnection'] = None
                ) -> Union[FakeBus, MessageBusClient]:
        """Return the bus a given client's injected messages should land on.

        Default: the single shared agent bus. A *multiplexing* agent (e.g. one
        isolated brain per access key) overrides this to return a per-client
        bus; ``hivemind-core`` calls it for every injected message, so per-key
        routing on the inject path stays transparent and needs no peer-sniffing.
        """
        return self.bus

    def answer_query(self, utterance: str, lang: str,
                     client: Optional['HiveMindClientConnection'] = None
                     ) -> Iterator[Optional[str]]:
        """Context-aware entry point for the QUERY/CASCADE streaming path.

        ``natural_language_query`` is the backend primitive (utterance + lang,
        no caller identity). ``answer_query`` is what ``hivemind-core`` calls,
        additionally passing the originating ``client`` so a multiplexing agent
        can dispatch to the right per-key sub-agent. The default ignores the
        client and delegates to ``natural_language_query``, so existing agents
        need no changes.
        """
        yield from self.natural_language_query(utterance, lang)

@dataclass
class NetworkProtocol(_SubProtocol):
    """protocol to transport HiveMessage objects around"""
    config: Dict[str, Any] = dataclasses.field(default_factory=dict)
    hm_protocol: Optional['HiveMindListenerProtocol'] = None
    callbacks: ClientCallbacks = dataclasses.field(default_factory=ClientCallbacks)

    @property
    def agent_protocol(self) -> Optional['AgentProtocol']:
        if not self.hm_protocol:
            return None
        return self.hm_protocol.agent_protocol

    @abc.abstractmethod
    def run(self):
        pass

    def stop(self) -> None:
        """Ask ``run()`` to return.

        Idempotent, callable from any thread, and safe before ``run()``:
        ``run()`` then returns at once. After it the binding admits no new
        peer and delivers ``handle_client_disconnected`` for every admitted
        peer, the disconnect signal HIVEMIND-TRANSPORT-1 §2 owes the node
        for each peer that leaves.

        This default does nothing. A binding that does not override it keeps
        its thread when the node shuts down, and the node does not wait for
        it. The node still ends; the binding just cannot be told to stop.
        """
        return None


@dataclass
class BinaryDataHandlerProtocol(_SubProtocol):
    """protocol to handle Binary data HiveMessage objects"""
    config: Dict[str, Any] = dataclasses.field(default_factory=dict)
    hm_protocol: Optional['HiveMindListenerProtocol'] = None # usually BinaryDataHandlerProtocol is passed as kwarg to hm_protocol
                                                             # and only then assigned in hm_protocol.__post_init__
    agent_protocol: Optional['AgentProtocol'] = None
    callbacks: ClientCallbacks = dataclasses.field(default_factory=ClientCallbacks)

    def __post_init__(self):
        # NOTE: the most common scenario is having self.agent_protocol but not having self.hm_protocol yet
        if not self.agent_protocol and self.hm_protocol:
            self.agent_protocol = self.hm_protocol.agent_protocol

    def handle_agent_message(self, message: Message,
                             client: 'HiveMindClientConnection') -> bool:
        """Take a message that ``client`` sent for the agent, or leave it.

        ``hivemind-core`` offers each message here after its policies admit it
        and after it sets the source and the session. True means that this
        plugin answers the message, and core does not emit it on the agent bus.

        Return at once and do the work on a thread of the plugin: core calls
        this on the thread that serves every client. Do not change ``message``,
        because core reads it after the call.
        """
        return False

    def handle_microphone_input(self, bin_data: bytes,
                                sample_rate: int,
                                sample_width: int,
                                client: 'HiveMindClientConnection'):
        LOG.warning(f"Ignoring received binary audio input: {len(bin_data)} bytes at sample_rate: {sample_rate}")

    def handle_stt_transcribe_request(self, bin_data: bytes,
                                      sample_rate: int,
                                      sample_width: int,
                                      lang: str,
                                      client: 'HiveMindClientConnection'):
        LOG.warning(f"Ignoring received binary STT input: {len(bin_data)} bytes")

    def handle_stt_handle_request(self, bin_data: bytes,
                                  sample_rate: int,
                                  sample_width: int,
                                  lang: str,
                                  client: 'HiveMindClientConnection'):
        LOG.warning(f"Ignoring received binary STT input: {len(bin_data)} bytes")

    def handle_numpy_image(self, bin_data: bytes,
                           camera_id: str,
                           client: 'HiveMindClientConnection'):
        LOG.warning(f"Ignoring received binary image: {len(bin_data)} bytes")

    def handle_receive_tts(self, bin_data: bytes,
                           utterance: str,
                           lang: str,
                           file_name: str,
                           client: 'HiveMindClientConnection'):
        LOG.warning(f"Ignoring received binary TTS audio: {utterance} with {len(bin_data)} bytes")

    def handle_receive_file(self, bin_data: bytes,
                            file_name: str,
                            client: 'HiveMindClientConnection'):
        LOG.warning(f"Ignoring received binary file: {file_name} with {len(bin_data)} bytes")
