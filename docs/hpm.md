# The `hpm` command
<!-- agent-hint
covers: the four hpm commands, the plugin types they take and the defaults they show
source: hivemind_plugin_manager/tui.py
generated: no
verify: python3 docs/check_examples.py
see: load-plugins.md
-->

`hpm` lists the installed plugins and reads or changes the plugin selection in `~/.config/hivemind-core/server.json`. `XDG_CONFIG_HOME` moves that file.

## Commands

```bash
hpm list database
hpm get database
hpm set database hivemind-json-db-plugin
hpm show-config
```

<!-- table: hpm-commands -->
| Command | What it does |
|---|---|
| `list` | `hpm list TYPE` prints the installed plugin names as a JSON list |
| `set` | `hpm set TYPE NAME` writes the selection |
| `get` | `hpm get TYPE` prints the selected names, one on each line, or a message when none is set |
| `show-config` | `hpm show-config` prints the saved file with the plugin defaults filled in |

`TYPE` is one of these values. `hpm` has no policy type. Edit `policy.chain` in the file for that.

<!-- table: hpm-types -->
| Type | Entry-point group |
|---|---|
| `network` | `hivemind.network.protocol` |
| `agent` | `hivemind.agent.protocol` |
| `binary` | `hivemind.binary.protocol` |
| `database` | `hivemind.database` |

## What `set` writes

Only `set` writes the file.

- For `agent`, `binary` and `database`, it sets `module` in the block and keeps the other keys.
- For `network`, each key of the block is a transport that the server starts. `set` adds a key with an empty block and keeps the other transports. It removes a `module` key. When the file has no `network_protocol` block, it first adds the default transports.
- When `NAME` is not installed, it prints an error and writes nothing. The exit status is `0`, so a script must check the result with `hpm get`.
- It writes plain JSON, so comments in the file are lost.

A change of `database` does not move the clients to the other store. Restart hivemind-core after a change.

When the file is not valid JSON, or is not a JSON object, the commands that read it stop with an error and leave the file as it is.

## Defaults

`get` and `show-config` fill in these defaults for blocks that the file does not have. In an `agent_protocol`, `binary_protocol` or `database` block, they also fill in the keys that the block leaves out. A `network_protocol` block stays as it is in the file. `show-config` does not show the other defaults of hivemind-core, such as the policy chain.

| Block | Default |
|---|---|
| `agent_protocol` | `hivemind-ovos-agent-plugin`, on `127.0.0.1` port `8181` |
| `binary_protocol` | no plugin |
| `database` | `hivemind-sqlite-db-plugin`. When `clients.json` exists and `clients.db` does not, `hivemind-json-db-plugin` |

The two database files are in `~/.local/share/hivemind-core/`.

The default transports are these. `hpm` takes the installed ones, or both when neither is installed. Each listens on `0.0.0.0` with `ssl` off.

<!-- table: hpm-transports -->
| Transport | Port |
|---|---|
| `hivemind-websocket-plugin` | `5678` |
| `hivemind-http-plugin` | `5679` |

---

[← Policy plugins](plugins/policy.md) · [Home](index.md)
