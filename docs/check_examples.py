#!/usr/bin/env python3
"""Compare the tables and code blocks of the pages with the source.

Standard library only. The package is read as text, never imported.
"""
import ast
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "hivemind_plugin_manager"
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]


def tree(module):
    return ast.parse((PKG / f"{module}.py").read_text(encoding="utf-8"))


def classes(module):
    return {n.name: n for n in tree(module).body if isinstance(n, ast.ClassDef)}


def methods(cls):
    return {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}


def fields(cls):
    return [n for n in cls.body
            if isinstance(n, ast.AnnAssign)
            and not ast.unparse(n.annotation).startswith("ClassVar")]


def enum_members(cls):
    return [(n.targets[0].id, n.value.value) for n in cls.body
            if isinstance(n, ast.Assign)]


def decorators(func):
    return [ast.unparse(d) for d in func.decorator_list]


def signature(func, skip):
    args = func.args.args[skip:]
    defaults = [None] * (len(args) - len(func.args.defaults)) + func.args.defaults
    return ", ".join(a.arg if d is None else f"{a.arg}={ast.unparse(d)}"
                     for a, d in zip(args, defaults))


def expected_tables():
    init, database = classes("__init__"), classes("database")
    protocols, policy = classes("protocols"), classes("policy")

    factories, creates = {}, []
    for name, cls in init.items():
        if not name.endswith("Factory"):
            continue
        getter = methods(cls)["get_class"]
        member = re.search(r"HiveMindPluginTypes\.(\w+)", ast.unparse(getter))[1]
        base = re.fullmatch(r"Type\[(\w+)\]", ast.unparse(getter.returns))[1]
        factories[member] = (name, base)
        creates.append((name, signature(methods(cls)["create"], 1)))
    plugin_types = [(m, group, *factories[m])
                    for m, group in enum_members(init["HiveMindPluginTypes"])]

    client = []
    for f in fields(database["Client"]):
        if f.value is None:
            default = "required"
        else:
            default = ast.unparse(f.value)
            default = {"field(default_factory=list)": "[]",
                       "field(default_factory=dict)": "{}"}.get(default, default)
        client.append((f.target.id, default))

    sub = protocols["_SubProtocol"]
    shared = [(f.target.id,) for f in fields(sub)]
    shared += [(n,) for n, f in methods(sub).items() if "property" in decorators(f)]

    handlers = [(n, signature(f, 1))
                for n, f in methods(protocols["BinaryDataHandlerProtocol"]).items()
                if n.startswith("handle_") and n != "handle_agent_message"]

    db = [(n, "yes" if "abc.abstractmethod" in decorators(f) else "no")
          for n, f in methods(database["AbstractDB"]).items()
          if n.startswith("__") or not n.startswith("_")]

    tui = tree("tui")
    commands, choices = [], set()
    for func in (n for n in tui.body if isinstance(n, ast.FunctionDef)):
        for dec in func.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            if ast.unparse(dec.func) == "cli.command":
                commands.append((dec.args[0].value,))
            for kw in dec.keywords:
                if kw.arg == "type":
                    choices.add(tuple(ast.literal_eval(kw.value.args[0])))
    assert len(choices) == 1, f"tui.py has different type choices: {choices}"
    cast = next(n for n in tui.body
                if isinstance(n, ast.FunctionDef) and n.name == "cast_to_enum")
    groups = dict(enum_members(init["HiveMindPluginTypes"]))
    by_choice = dict(re.findall(
        r"plugin_type == '(\w+)':\s+plugin_type = HiveMindPluginTypes\.(\w+)",
        ast.unparse(cast)))
    hpm_types = [(c, groups[by_choice[c]]) for c in choices.pop()]

    default = next(n.value for n in tui.body
                   if isinstance(n, ast.Assign) and n.targets[0].id == "_DEFAULT")
    network = dict(zip((k.value for k in default.keys), default.values))["network_protocol"]
    transports = []
    for name, block in zip(network.keys, network.values):
        values = dict(zip((k.value for k in block.keys), block.values))
        transports.append((name.value, str(values["port"].value)))

    return {
        "plugin-types": plugin_types,
        "factory-create": creates,
        "client-fields": client,
        "deny-codes": enum_members(policy["DenyCodes"]),
        "shared-members": shared,
        "binary-handlers": handlers,
        "db-methods": db,
        "hpm-commands": commands,
        "hpm-types": hpm_types,
        "hpm-transports": transports,
    }


def documented_tables(text):
    """(name, rows) for each table under a `<!-- table: name -->` marker."""
    for match in re.finditer(r"<!-- table: ([\w-]+) -->\n((?:\|.*\n)+)", text):
        rows = [[cell.strip().strip("`") for cell in line.strip().strip("|").split("|")]
                for line in match[2].splitlines()[2:]]
        yield match[1], rows


def defined_names(module):
    names = set()
    for node in tree(module).body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            names.add(node.name)
        elif isinstance(node, ast.ImportFrom):
            names.update(a.asname or a.name for a in node.names)
    return names


def check_block(language, code):
    if language == "python":
        for node in ast.walk(ast.parse(code)):
            if isinstance(node, ast.ImportFrom) and \
                    (node.module or "").startswith("hivemind_plugin_manager"):
                module = node.module.partition(".")[2] or "__init__"
                missing = {a.name for a in node.names} - defined_names(module)
                if missing:
                    raise ValueError(f"{node.module} does not define {sorted(missing)}")
    elif language == "json":
        json.loads(code)
    elif language == "toml":
        for group in tomllib.loads(code)["project"]["entry-points"]:
            if group not in (g for _, g in enum_members(classes("__init__")["HiveMindPluginTypes"])):
                raise ValueError(f"unknown entry-point group {group}")


def main():
    expected, seen, errors, blocks = expected_tables(), set(), [], 0
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        rel = page.relative_to(ROOT)
        for name, rows in documented_tables(text):
            seen.add(name)
            want = sorted(tuple(row) for row in expected[name])
            got = sorted(tuple(row[:len(want[0])]) for row in rows)
            if want != got:
                errors.append(f"{rel}: table {name}\n  source only: {sorted(set(want) - set(got))}"
                              f"\n  page only:   {sorted(set(got) - set(want))}")
            print(f"{rel}: table {name}, {len(rows)} rows compared with {len(want)}")
        for language, code in re.findall(r"^```(\w+)\n(.*?)^```", text, re.S | re.M):
            blocks += 1
            try:
                check_block(language, code)
            except (SyntaxError, ValueError, KeyError) as e:
                errors.append(f"{rel}: {language} block: {e}")
    errors += [f"no page has the table {name}" for name in sorted(set(expected) - seen)]
    print(f"code blocks parsed: {blocks}")
    for error in errors:
        print(error)
    print(f"differences: {len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
