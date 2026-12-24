import copy
import json
import os.path
from typing import List

import click
from hivemind_plugin_manager import find_plugins, HiveMindPluginTypes
from json_database import JsonStorageXDG
from json_database.utils import load_commented_json
from ovos_utils.xdg_utils import xdg_config_home, xdg_data_home

_DEFAULT = {
    "agent_protocol": {"module": "hivemind-ovos-agent-plugin",
                       "hivemind-ovos-agent-plugin": {
                           "host": "127.0.0.1",
                           "port": 8181
                       }},
    "binary_protocol": {"module": None},
    # each key is a transport that hivemind-core starts
    "network_protocol": {"hivemind-websocket-plugin": {
                             "host": "0.0.0.0",
                             "port": 5678,
                             "ssl": False,
                             "cert_dir": f"{xdg_data_home()}/hivemind",
                             "cert_name": "hivemind"
                         },
                         "hivemind-http-plugin": {
                             "host": "0.0.0.0",
                             "port": 5679,
                             "ssl": False,
                             "cert_dir": f"{xdg_data_home()}/hivemind",
                             "cert_name": "hivemind"
                         }},
}

mapping = {
    HiveMindPluginTypes.BINARY_PROTOCOL: "binary_protocol",
    HiveMindPluginTypes.AGENT_PROTOCOL: "agent_protocol",
    HiveMindPluginTypes.NETWORK_PROTOCOL: "network_protocol",
    HiveMindPluginTypes.DATABASE: "database"
}


def cast_to_enum(plugin_type: str) -> HiveMindPluginTypes:
    if plugin_type == "network":
        plugin_type = HiveMindPluginTypes.NETWORK_PROTOCOL
    elif plugin_type == "agent":
        plugin_type = HiveMindPluginTypes.AGENT_PROTOCOL
    elif plugin_type == "binary":
        plugin_type = HiveMindPluginTypes.BINARY_PROTOCOL
    elif plugin_type == "database":
        plugin_type = HiveMindPluginTypes.DATABASE
    else:
        raise ValueError("invalid plugin type")
    return plugin_type


class ServerConfigError(click.ClickException):
    """server.json exists but cannot be used; it is never overwritten."""


def _default_database() -> dict:
    """The backend that hivemind-core picks when server.json names none."""
    base = os.path.join(xdg_data_home(), "hivemind-core")
    module = "hivemind-sqlite-db-plugin"
    if os.path.isfile(os.path.join(base, "clients.json")) and \
            not os.path.isfile(os.path.join(base, "clients.db")):
        module = "hivemind-json-db-plugin"
    return {"module": module,
            module: {"name": "clients", "subfolder": "hivemind-core"}}


def _default_network_protocol() -> dict:
    """The transports that hivemind-core starts when server.json names none.

    This is the rule of ``_DEFAULT`` and ``_first_run_defaults`` in
    hivemind_core/config.py: WebSocket and HTTP, without the one that is not
    installed, or both when neither is.
    """
    defaults = copy.deepcopy(_DEFAULT["network_protocol"])
    installed = find_plugins(HiveMindPluginTypes.NETWORK_PROTOCOL)
    return {name: conf for name, conf in defaults.items()
            if name in installed} or defaults


def load_server_config() -> JsonStorageXDG:
    """The saved ~/.config/hivemind-core/server.json, without defaults."""
    path = os.path.join(xdg_config_home(), "hivemind-core", "server.json")
    parsed = None
    if os.path.isfile(path):
        # the storage object comes up empty on a parse error, and storing it
        # would erase the file, so the file is parsed first and the storage
        # is filled from that parse
        try:
            parsed = load_commented_json(path)
        except (OSError, ValueError) as e:
            raise ServerConfigError(f"cannot parse {path}: {e}") from e
        if not isinstance(parsed, dict):
            raise ServerConfigError(f"{path} is not a JSON object")
    db = JsonStorageXDG("server",
                        xdg_folder=xdg_config_home(),
                        subfolder="hivemind-core")
    if parsed is not None:
        db.clear()
        db.update(parsed)
    return db


def get_server_config() -> dict:
    """The saved configuration with the defaults filled in. Writes nothing."""
    defaults = copy.deepcopy({**_DEFAULT, "database": _default_database()})
    saved = load_server_config()
    config = {**defaults, **saved}
    if not isinstance(saved.get("network_protocol"), dict):
        config["network_protocol"] = _default_network_protocol()
    # as in hivemind-core, a block that names one plugin keeps the defaults
    # for what it leaves out
    for key, default in defaults.items():
        if "module" in default and isinstance(config[key], dict):
            config[key] = {**default, **config[key]}
    return config


def _block(config: dict, key: str) -> dict:
    """The block of ``key``, or an empty one when there is none."""
    block = config.get(key, {})
    if not isinstance(block, dict):
        raise ServerConfigError(f"'{key}' in server.json is not a JSON object")
    return block


def list_plugins(plugin_type: str) -> List[str]:
    """Find all plugins of the specified type."""
    return list(find_plugins(HiveMindPluginTypes(plugin_type)))


@click.group()
def cli():
    """A TUI for managing HiveMind configuration."""
    pass


@cli.command("list")
@click.argument("plugin_type", type=click.Choice(["network", "agent", "binary", "database"]))
def list_plugins_command(plugin_type):
    """List available plugins of the given type. Valid: "network", "agent", "binary", "database" """
    if plugin_type not in ["network", "agent", "binary", "database"]:
        click.echo(f"Invalid plugin type: {plugin_type}", err=True)
        return
    plugin_type = cast_to_enum(plugin_type)
    plugins = list_plugins(plugin_type)
    click.echo(json.dumps(plugins, indent=2))


@cli.command("set")
@click.argument("plugin_type", type=click.Choice(["network", "agent", "binary", "database"]))
@click.argument("plugin_name")
def set_plugin(plugin_type, plugin_name):
    """Set the plugin for a specific type. Valid: "network", "agent", "binary", "database" """
    if plugin_type not in ["network", "agent", "binary", "database"]:
        click.echo(f"Invalid plugin type: {plugin_type}", err=True)
        return

    plugin_type = cast_to_enum(plugin_type)

    available_plugins = list_plugins(plugin_type)
    if plugin_name not in available_plugins:
        click.echo(f"Plugin '{plugin_name}' not available for '{plugin_type}'.", err=True)
        return

    config = load_server_config()
    key = mapping[plugin_type]
    if plugin_type == HiveMindPluginTypes.NETWORK_PROTOCOL:
        block = config.get(key)
        if not isinstance(block, dict):
            block = _default_network_protocol()
        block.pop("module", None)  # not a transport
        block.setdefault(plugin_name, {})
        config[key] = block
    else:
        config[key] = {**_block(config, key), "module": plugin_name}
    config.store()
    click.echo(f"Set {plugin_type} to {plugin_name}.")


@cli.command("get")
@click.argument("plugin_type", type=click.Choice(["network", "agent", "binary", "database"]))
def get_plugin(plugin_type):
    """Get the current plugin for a specific type. Valid: "network", "agent", "binary", "database" """
    if plugin_type not in ["network", "agent", "binary", "database"]:
        click.echo(f"Invalid plugin type: {plugin_type}", err=True)
        return
    plugin_type = cast_to_enum(plugin_type)
    config = get_server_config()
    key = mapping[plugin_type]
    block = _block(config, key)
    if plugin_type == HiveMindPluginTypes.NETWORK_PROTOCOL:
        names = [name for name in block if name != "module"]
    else:
        names = [block["module"]] if block.get("module") else []
    if names:
        click.echo("\n".join(names))
    else:
        click.echo(f"No plugin set for {plugin_type}.")


@cli.command("show-config")
def show_config():
    """Show the full configuration."""
    config = get_server_config()
    click.echo(json.dumps(config, indent=2, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    cli()
