import json
import os
import tempfile
import unittest
from unittest import mock

from click.testing import CliRunner

_REAL = os.path.join(os.path.expanduser("~"), ".config", "hivemind-core", "server.json")
_REAL_MTIME = os.stat(_REAL).st_mtime_ns if os.path.exists(_REAL) else None
_ISOLATED = tempfile.mkdtemp()
_SAVED = os.environ.get("XDG_CONFIG_HOME")
os.environ["XDG_CONFIG_HOME"] = _ISOLATED
try:
    # tui may load its config at import time, so the import happens isolated
    from hivemind_plugin_manager import tui
finally:
    if _SAVED is None:
        os.environ.pop("XDG_CONFIG_HOME")
    else:
        os.environ["XDG_CONFIG_HOME"] = _SAVED


class TestServerConfigGuard(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self._tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.dir = os.path.join(self._tmp.name, "hivemind-core")
        os.makedirs(self.dir)
        self.path = os.path.join(self.dir, "server.json")

    def tearDown(self):
        real = os.stat(_REAL).st_mtime_ns if os.path.exists(_REAL) else None
        self.assertEqual(real, _REAL_MTIME, "test touched the real server.json")

    def _set(self):
        with mock.patch.object(tui, "list_plugins", return_value=["p"]):
            return CliRunner().invoke(tui.cli, ["set", "network", "p"])

    def test_unparseable_file_is_left_untouched(self):
        raw = b'{"admin_pass": "secret", "network_protocol": {"module": "x"},}'
        with open(self.path, "wb") as f:
            f.write(raw)
        result = self._set()
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("server.json", result.output)
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), raw)

    def test_non_object_file_is_left_untouched(self):
        for raw in (b"[1, 2]", b"null"):
            with self.subTest(raw=raw):
                with open(self.path, "wb") as f:
                    f.write(raw)
                result = self._set()
                self.assertNotEqual(result.exit_code, 0)
                self.assertIn("not a JSON object", result.output)
                with open(self.path, "rb") as f:
                    self.assertEqual(f.read(), raw)

    def test_commented_file_keeps_other_settings(self):
        with open(self.path, "w") as f:
            f.write('// hub settings\n# more\n{"admin_pass": "secret"}\n')
        result = self._set()
        self.assertEqual(result.exit_code, 0, result.output)
        with open(self.path) as f:
            data = json.load(f)
        self.assertEqual(data["admin_pass"], "secret")
        self.assertIn("p", data["network_protocol"])

    def test_valid_file_keeps_other_settings(self):
        with open(self.path, "w") as f:
            json.dump({"admin_pass": "secret"}, f)
        result = self._set()
        self.assertEqual(result.exit_code, 0, result.output)
        with open(self.path) as f:
            data = json.load(f)
        self.assertEqual(data["admin_pass"], "secret")
        self.assertIn("p", data["network_protocol"])

    def test_absent_file_is_created(self):
        result = self._set()
        self.assertEqual(result.exit_code, 0, result.output)
        with open(self.path) as f:
            self.assertIn("p", json.load(f)["network_protocol"])


class TestGetAndSet(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        env = mock.patch.dict(os.environ, {
            "XDG_CONFIG_HOME": os.path.join(self._tmp.name, "config"),
            "XDG_DATA_HOME": os.path.join(self._tmp.name, "data")})
        env.start()
        self.addCleanup(env.stop)
        self.path = os.path.join(self._tmp.name, "config", "hivemind-core",
                                 "server.json")

    def _write(self, data):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w") as f:
            json.dump(data, f)

    def _saved(self):
        with open(self.path) as f:
            return json.load(f)

    def _run(self, *args, transports=("hivemind-websocket-plugin",
                                      "hivemind-http-plugin")):
        with mock.patch.object(tui, "list_plugins", return_value=["p"]), \
                mock.patch.object(tui, "find_plugins",
                                  return_value=dict.fromkeys(transports)):
            result = CliRunner().invoke(tui.cli, list(args))
        self.assertEqual(result.exit_code, 0, (result.output, result.exception))
        return result.output.split()

    def test_get_prints_the_module_that_is_set(self):
        for kind, key in (("agent", "agent_protocol"),
                          ("binary", "binary_protocol"),
                          ("database", "database")):
            with self.subTest(kind=kind):
                self._write({key: {"module": "mine"}})
                self.assertEqual(self._run("get", kind), ["mine"])

    def test_get_network_prints_the_transports(self):
        self._write({"network_protocol": {"a": {}, "b": {"port": 1}}})
        self.assertEqual(self._run("get", "network"), ["a", "b"])

    def test_set_network_adds_a_transport_and_keeps_the_others(self):
        self._write({"network_protocol": {"a": {"port": 5700}}})
        self._run("set", "network", "p")
        self.assertEqual(self._saved(),
                         {"network_protocol": {"a": {"port": 5700}, "p": {}}})

    def test_set_network_removes_the_module_key(self):
        self._write({"network_protocol": {"module": "p", "p": {"port": 1}}})
        self._run("set", "network", "p")
        self.assertEqual(self._saved(), {"network_protocol": {"p": {"port": 1}}})

    def test_the_default_transports_are_those_of_hivemind_core(self):
        both = ["hivemind-websocket-plugin", "hivemind-http-plugin"]
        for installed, expected in ((both, both), (both[:1], both[:1]),
                                    ([], both)):
            with self.subTest(installed=installed):
                self.assertEqual(
                    self._run("get", "network", transports=installed), expected)

    def test_set_network_without_a_file_keeps_the_default_transports(self):
        self._run("set", "network", "p")
        saved = self._saved()["network_protocol"]
        self.assertEqual(list(saved), ["hivemind-websocket-plugin",
                                       "hivemind-http-plugin", "p"])
        self.assertEqual(saved["hivemind-http-plugin"]["port"], 5679)

    def test_get_prints_the_default_for_a_block_without_module(self):
        self._write({"agent_protocol": {"hivemind-ovos-agent-plugin": {}}})
        self.assertEqual(self._run("get", "agent"),
                         ["hivemind-ovos-agent-plugin"])

    def test_a_block_that_is_no_object_is_a_one_line_error(self):
        for value in (None, "text"):
            for args in (("set", "agent", "p"), ("get", "agent")):
                with self.subTest(value=value, args=args):
                    self._write({"agent_protocol": value})
                    with mock.patch.object(tui, "list_plugins",
                                           return_value=["p"]):
                        result = CliRunner().invoke(tui.cli, list(args))
                    self.assertEqual(result.exit_code, 1, result.exception)
                    self.assertEqual(
                        result.output,
                        "Error: 'agent_protocol' in server.json is not a JSON object\n")
                    self.assertEqual(self._saved(), {"agent_protocol": value})

    def test_set_writes_only_what_it_changes(self):
        self._write({"admin_pass": "secret"})
        self._run("set", "agent", "p")
        self.assertEqual(self._saved(), {"admin_pass": "secret",
                                         "agent_protocol": {"module": "p"}})

    def test_reading_commands_write_nothing(self):
        for args in (("show-config",), ("get", "network"), ("get", "database")):
            with self.subTest(args=args):
                self._run(*args)
                self.assertFalse(os.path.exists(self.path))

    def test_the_default_database_is_the_one_of_hivemind_core(self):
        self.assertEqual(self._run("get", "database"),
                         ["hivemind-sqlite-db-plugin"])
