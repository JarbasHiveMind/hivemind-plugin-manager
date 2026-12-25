# AGENTS.md: hivemind-plugin-manager

The base classes, factories and entry-point discovery for the plugins of hivemind-core, and the `hpm` command. Plugin packages and hivemind-core import these classes, so a change to a signature, a default or a `Client` field is a change for other repositories. Search them before you make it.

## Map

| Path | Content |
|---|---|
| `hivemind_plugin_manager/__init__.py` | `HiveMindPluginTypes`, the five factories, `find_plugins` |
| `hivemind_plugin_manager/database.py` | `Client`, `AbstractDB`, `AbstractRemoteDB`, `KeyInUseError` |
| `hivemind_plugin_manager/protocols.py` | `AgentProtocol`, `NetworkProtocol`, `BinaryDataHandlerProtocol`, `ClientCallbacks` |
| `hivemind_plugin_manager/policy.py` | `PolicyPlugin`, `Verdict`, `Mutation`, `DenyCodes` |
| `hivemind_plugin_manager/tui.py` | the `hpm` command |
| `tests/`, `tests/e2e/` | unit tests, and tests with published plugins in an in-process mesh |
| `docs/` | user pages, and `check_examples.py`, which compares their tables with the source |

## Setup, test and lint

```bash
uv venv
uv pip install --python .venv/bin/python --prerelease=allow -e ".[test]"
.venv/bin/pytest tests -v
uvx ruff check .
python3 docs/check_examples.py
```

- `.github/workflows/build_tests.yml` installs the `test` extra and runs `pytest tests`.
- `.github/workflows/coverage.yml` sets a coverage floor of 40 percent. `.coveragerc` leaves out `tui.py` and `version.py`.
- `.github/workflows/lint.yml` runs `ruff`.
- No workflow runs `docs/check_examples.py`, so run it after a change to a documented table.

## Rules that tests enforce

- `plugin_id` is keyword-only. The positional order of `AgentProtocol` ends with `bus`, and that of `BinaryDataHandlerProtocol` ends with `agent_protocol` (`tests/test_factories.py`).
- Concrete mutations are not part of this package (`tests/test_policy.py`).
- An empty `allowed_types` stays empty (`tests/test_database.py`).
- `Client.deserialize` does not change its input when it moves unknown keys into `metadata` (`tests/test_client_deserialize.py`).
- `NetworkProtocol.stop` is not abstract and does nothing by default, and `handle_agent_message` returns `False` (`tests/test_protocols.py`).
- `hpm get` and `hpm show-config` write nothing, `hpm set` writes only what it changes, and a file that does not parse stays as it is (`tests/test_tui_server_config.py`).
- The id of a revoked client is not used again, and a failed write raises (`tests/test_atomic_writes.py`).

## Other rules

- The release workflows write `hivemind_plugin_manager/version.py` and `CHANGELOG.md`. Do not edit them.
- Dependencies are in `pyproject.toml`. Use floor pins.
- `_DEFAULT` in `tui.py` repeats the plugin defaults of `hivemind_core/config.py`. Keep the two equal.
