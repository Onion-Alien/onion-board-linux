"""Every function a Linux module puts in place of a Windows one still takes the arguments
upstream's callers pass: a merge changing one (Apps tab's `list_apps(strict=, alive=)`)
fails here, not on a user's desktop. Upstream's own definitions are read from its source,
since the Linux ones have replaced them by the time a test runs."""
import ast
import inspect
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux only")

ROOT = Path(__file__).resolve().parents[1]
PAIRS = {
    "soundboard.linux.appaudio": ("engine/capture/appaudio.py", "engine/capture/appprocs.py",
                                  "engine/capture/appmics.py", "engine/capture/appcom.py"),
    "soundboard.linux.directmic": ("engine/mic/directmic.py", "engine/mic/micbase.py",
                                   "engine/mic/micring.py", "engine/mic/micstate.py",
                                   "engine/mic/micadmin.py"),
    "soundboard.linux.engine": ("engine/playback/devicelist.py",),
    "soundboard.linux.michelper": ("engine/mic/michelper.py",),
    "soundboard.linux.cableremove": ("engine/mic/cableremove.py",),
    "soundboard.linux.updates": ("soundboard/core/upkeep/updates.py",),
    "soundboard.linux.modules": ("soundboard/addons/modules.py",),
    "soundboard.linux.pyget": ("soundboard/online/tools/pyget.py",),
}


def upstream_defs(files):
    """{name: (positional names, keyword-only names, required count)} of the top-level
    functions, and {Class.method: ...} of the classes' methods (without self)."""
    out = {}

    def add(key, fn, skip_self):
        a = fn.args
        pos = [p.arg for p in (*a.posonlyargs, *a.args)][1 if skip_self else 0:]
        out[key] = (pos, [p.arg for p in a.kwonlyargs], len(pos) - len(a.defaults))

    for f in files:
        for node in ast.parse((ROOT / f).read_text(encoding="utf-8")).body:
            if isinstance(node, ast.FunctionDef):
                add(node.name, node, False)
            elif isinstance(node, ast.ClassDef):
                for m in node.body:
                    if isinstance(m, ast.FunctionDef):
                        add(f"{node.name}.{m.name}", m, True)
    return out


def accepts(fn, pos, kw, skip_self=False):
    """Whatever's wrong with calling `fn` as upstream's signature allows, or ''."""
    params = list(inspect.signature(fn).parameters.values())[1 if skip_self else 0:]
    by_name = {p.name: p for p in params}
    any_kw = any(p.kind is p.VAR_KEYWORD for p in params)
    any_pos = any(p.kind is p.VAR_POSITIONAL for p in params)
    positional = [p for p in params if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    if len(positional) < len(pos) and not any_pos:
        return f"takes {len(positional)} positional arguments, upstream {len(pos)}"
    for name in (*pos, *kw):
        if name not in by_name and not any_kw:
            return f"has no {name!r}"
    for i, name in enumerate(pos):   # a second argument that means something else
        if i < len(positional) and positional[i].name != name and name not in by_name \
                and not any_kw and not any_pos:
            return f"argument {i} is {positional[i].name!r}, upstream {name!r}"
    return ""


def _replaced(module_name):
    """(name, the Linux object) of what the module puts in place (its __all__)."""
    import importlib
    # the upstream module first: its last line is what imports the Linux one
    upstream = {"appaudio": "engine.capture.appaudio", "directmic": "engine.mic.directmic",
                "engine": "engine.playback.engine", "michelper": "engine.mic.michelper",
                "cableremove": "engine.mic.cableremove",
                "updates": "soundboard.core.upkeep.updates",
                "modules": "soundboard.addons.modules",
                "pyget": "soundboard.online.tools.pyget"}[module_name.rsplit(".", 1)[1]]
    importlib.import_module(upstream)
    mod = sys.modules[module_name]
    return [(n, getattr(mod, n)) for n in mod.__all__]


@pytest.mark.parametrize("module_name", sorted(PAIRS))
def test_replacements_take_upstreams_arguments(module_name):
    defs = upstream_defs(PAIRS[module_name])
    wrong = []
    for name, obj in _replaced(module_name):
        if inspect.isclass(obj):
            for key, (pos, kw, _req) in defs.items():
                if key.startswith(f"{name}.") and not key.endswith("__"):
                    meth = getattr(obj, key.split(".", 1)[1], None)
                    if callable(meth) and not isinstance(meth, property):
                        why = accepts(meth, pos, kw, skip_self=True)
                        if why:
                            wrong.append(f"{key}: {why}")
            if f"{name}.__init__" in defs:
                pos, kw, _req = defs[f"{name}.__init__"]
                why = accepts(obj.__init__, pos, kw, skip_self=True)
                if why:
                    wrong.append(f"{name}(): {why}")
        elif callable(obj) and name in defs:
            pos, kw, _req = defs[name]
            why = accepts(obj, pos, kw)
            if why:
                wrong.append(f"{name}: {why}")
    assert not wrong, wrong


def test_the_check_itself_finds_a_missing_argument():
    def old(strict=False):
        return strict
    assert "positional" in accepts(old, ["strict", "alive"], [])
    assert "keep" in accepts(old, ["strict"], ["keep"])
    assert not accepts(old, ["strict"], [])


def patched_methods(source):
    """(line, name, the function) of every `thing.name = function` in a Linux module: how
    the hooks in linux/ui.py and others replace one upstream method or function."""
    tree = ast.parse(source)
    fns = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
    for n in ast.walk(tree):
        if (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Attribute)
                and isinstance(n.value, ast.Name)):
            made = [f for f in fns if f.name == n.value.id and f.lineno < n.lineno]
            if made:
                yield n.lineno, n.targets[0].attr, max(made, key=lambda f: f.lineno)


def _words(fn):
    a = fn.args
    return [p.arg for p in (*a.posonlyargs, *a.args, *a.kwonlyargs)], len(a.defaults)


def test_patched_methods_take_upstreams_arguments():
    """2.16's overlay `_screen()` lost an argument and the Linux one still asked for it: the
    overlay never opened. `*a, **k` passes whatever comes on, so it can't go wrong."""
    upstream = {}
    for folder in ("soundboard", "engine"):
        for f in (ROOT / folder).rglob("*.py"):
            if "linux" not in f.relative_to(ROOT).parts:
                for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                    if isinstance(n, ast.FunctionDef):
                        upstream.setdefault(n.name, []).append(_words(n))
    wrong = []
    for f in sorted((ROOT / "soundboard" / "linux").glob("*.py")):
        for line, name, fn in patched_methods(f.read_text(encoding="utf-8")):
            if name in upstream and not (fn.args.vararg and fn.args.kwarg) \
                    and _words(fn) not in upstream[name]:
                wrong.append(f"{f.name}:{line} {name}{_words(fn)[0]}, upstream "
                             f"{[w for w, _n in upstream[name]][:3]}")
    assert not wrong, wrong
