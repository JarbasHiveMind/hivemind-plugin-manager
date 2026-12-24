import enum
from typing import Optional, Dict, Any, Union, Type

from ovos_utils.log import LOG
from importlib.metadata import entry_points
from hivemind_plugin_manager.database import (AbstractDB, AbstractRemoteDB,
                                              KeyInUseError)
from hivemind_plugin_manager.policy import (DenyCodes, Mutation, PolicyPlugin,
                                             Verdict)
from hivemind_plugin_manager.protocols import (AgentProtocol,
                                               BinaryDataHandlerProtocol,
                                               NetworkProtocol)

# Public re-exports — ``Mutation`` and ``Verdict`` are only referenced
# via this module by downstream plugin authors, so the imports above
# look unused to a flake8/ruff F401 pass. Listing them here marks them
# as the package's public surface and silences the warning.
__all__ = [
    "AbstractDB",
    "AbstractRemoteDB",
    "AgentProtocol",
    "AgentProtocolFactory",
    "BinaryDataHandlerProtocol",
    "BinaryDataHandlerProtocolFactory",
    "DatabaseFactory",
    "DenyCodes",
    "HiveMindPluginTypes",
    "KeyInUseError",
    "Mutation",
    "NetworkProtocol",
    "NetworkProtocolFactory",
    "PolicyPlugin",
    "PolicyPluginFactory",
    "Verdict",
    "find_plugins",
]


class HiveMindPluginTypes(str, enum.Enum):
    DATABASE = "hivemind.database"
    NETWORK_PROTOCOL = "hivemind.network.protocol"
    AGENT_PROTOCOL = "hivemind.agent.protocol"
    BINARY_PROTOCOL = "hivemind.binary.protocol"
    POLICY = "hivemind.policy"


class DatabaseFactory:
    @classmethod
    def get_class(cls, plugin_name: str) -> Type[AbstractDB]:
        plugins = find_plugins(HiveMindPluginTypes.DATABASE)
        if plugin_name not in plugins:
            raise KeyError(f"'{plugin_name}' not found. Available plugins: {list(plugins.keys())}")
        return plugins[plugin_name]

    @classmethod
    def create(cls, plugin_name: str,
               name: str = "clients",
               subfolder: str = "hivemind-core",
               password: Optional[str] = None,
               host: Optional[str] = None,
               port: Optional[int] = None) -> Union[AbstractRemoteDB, AbstractDB]:
        plugin = cls.get_class(plugin_name)
        if issubclass(plugin, AbstractRemoteDB):
            return plugin(name=name, subfolder=subfolder, password=password, host=host, port=port)
        return plugin(name=name, subfolder=subfolder, password=password)


def _label(plugin, plugin_id: str):
    """Record the entry-point name a plugin was loaded under, on the instance.

    The name is set AFTER construction, not passed as a keyword: a third-party
    plugin is free to define its own ``__init__``, and an unexpected keyword
    argument would break it. A plugin built directly keeps the empty default,
    so a caller that needs a label must handle an empty ``plugin_id``.
    """
    try:
        plugin.plugin_id = plugin_id
    except AttributeError:  # a plugin with __slots__ and no such slot
        LOG.debug(f"cannot record plugin_id on {type(plugin).__name__}")
    return plugin


class AgentProtocolFactory:
    @classmethod
    def get_class(cls, plugin_name: str) -> Type[AgentProtocol]:
        plugins = find_plugins(HiveMindPluginTypes.AGENT_PROTOCOL)
        if plugin_name not in plugins:
            raise KeyError(f"'{plugin_name}' not found. Available plugins: {list(plugins.keys())}")
        return plugins[plugin_name]

    @classmethod
    def create(cls, plugin_name: str,
               config: Optional[Dict[str, Any]] = None,
               bus: Optional[Union['FakeBus', 'MessageBusClient']] = None,
               hm_protocol: Optional['HiveMindListenerProtocol'] = None) -> AgentProtocol:
        config = config or {}
        plugin = cls.get_class(plugin_name)
        return _label(plugin(config=config, bus=bus,
                             hm_protocol=hm_protocol), plugin_name)


class NetworkProtocolFactory:
    @classmethod
    def get_class(cls, plugin_name: str) -> Type[NetworkProtocol]:
        plugins = find_plugins(HiveMindPluginTypes.NETWORK_PROTOCOL)
        if plugin_name not in plugins:
            raise KeyError(f"'{plugin_name}' not found. Available plugins: {list(plugins.keys())}")
        return plugins[plugin_name]

    @classmethod
    def create(cls, plugin_name: str,
               config: Optional[Dict[str, Any]] = None,
               hm_protocol: Optional['HiveMindListenerProtocol'] = None) -> NetworkProtocol:
        config = config or {}
        plugin = cls.get_class(plugin_name)
        return _label(plugin(config=config, hm_protocol=hm_protocol),
                      plugin_name)


class BinaryDataHandlerProtocolFactory:

    @classmethod
    def get_class(cls, plugin_name: str) -> Type[BinaryDataHandlerProtocol]:
        plugins = find_plugins(HiveMindPluginTypes.BINARY_PROTOCOL)
        if plugin_name not in plugins:
            raise KeyError(f"'{plugin_name}' not found. Available plugins: {list(plugins.keys())}")
        return plugins[plugin_name]

    @classmethod
    def create(cls, plugin_name: str,
               config: Optional[Dict[str, Any]] = None,
               hm_protocol: Optional['HiveMindListenerProtocol'] = None,
               agent_protocol: Optional['AgentProtocol'] = None) -> BinaryDataHandlerProtocol:
        config = config or {}
        plugin = cls.get_class(plugin_name)
        return _label(plugin(config=config, hm_protocol=hm_protocol,
                             agent_protocol=agent_protocol), plugin_name)


class PolicyPluginFactory:
    """Discover and instantiate policy plugins registered under
    ``hivemind.policy``. Consumed by ``hivemind-core``'s chain runner
    when assembling the configured ``policy.chain``.
    """

    @classmethod
    def get_class(cls, plugin_name: str) -> Type[PolicyPlugin]:
        plugins = find_plugins(HiveMindPluginTypes.POLICY)
        if plugin_name not in plugins:
            raise KeyError(f"'{plugin_name}' not found. Available plugins: {list(plugins.keys())}")
        return plugins[plugin_name]

    @classmethod
    def create(cls, plugin_name: str,
               config: Optional[Dict[str, Any]] = None,
               hm_protocol: Optional['HiveMindListenerProtocol'] = None) -> PolicyPlugin:
        config = config or {}
        plugin = cls.get_class(plugin_name)
        return _label(plugin(config=config, hm_protocol=hm_protocol),
                      plugin_name)


def find_plugins(plug_type: HiveMindPluginTypes = None) -> dict:
    """
    Finds all plugins matching specific entrypoint type.

    Arguments:
        plug_type (str): plugin entrypoint string to retrieve

    Returns:
        dict mapping plugin names to plugin entrypoints
    """
    entrypoints = {}
    if not plug_type:
        plugs = list(HiveMindPluginTypes)
    elif isinstance(plug_type, str):
        plugs = [plug_type]
    else:
        plugs = plug_type
    for plug in plugs:
        for entry_point in entry_points(group=plug):
            try:
                entrypoints[entry_point.name] = entry_point.load()
                if entry_point.name not in entrypoints:
                    LOG.debug(f"Loaded plugin entry point {entry_point.name}")
            except Exception as e:
                if entry_point not in find_plugins._errored:
                    find_plugins._errored.append(entry_point)
                    # NOTE: this runs in a loop inside skills manager, this would endlessly spam logs
                    LOG.error(f"Failed to load plugin entry point {entry_point}: "
                              f"{e}")
    return entrypoints


find_plugins._errored = []

if __name__ == "__main__":
    print(find_plugins(HiveMindPluginTypes.DATABASE))
    # {'hivemind-json-db-plugin': <class 'json_database.hpm.JsonDB'>,
    # 'hivemind-sqlite-db-plugin': <class 'hivemind_sqlite_database.SQLiteDB'>,
    # 'hivemind-redis-db-plugin': <class 'hivemind_redis_database.RedisDB'>}
    print(find_plugins(HiveMindPluginTypes.NETWORK_PROTOCOL))
    # {'hivemind-websocket-plugin': <class 'hivemind_websocket_protocol.HiveMindWebsocketProtocol'>}
    print(find_plugins(HiveMindPluginTypes.AGENT_PROTOCOL))
    # {'hivemind-ovos-agent-plugin': <class 'ovos_bus_client.hpm.OVOSProtocol'>,
    # 'hivemind-persona-agent-plugin': <class 'ovos_persona.hpm.PersonaProtocol'>}}
    print(find_plugins(HiveMindPluginTypes.BINARY_PROTOCOL))
    # {'hivemind-audio-binary-protocol-plugin': <class 'hivemind_listener.protocol.AudioBinaryProtocol'>}
