# pyright: reportAttributeAccessIssue=false
# (select.poll and the POLL* flags exist on Linux only; the type check runs on Windows)
"""Linux side of soundboard.online.net. Windows' environment ignores case, so setting
http_proxy there also sets HTTP_PROXY; on Linux they are two variables, and a
user's own HTTPS_PROXY or NO_PROXY left beside the relay's lowercase ones could
send a child program around the relay. Both spellings are set (and both saved for
own_env), and neither no_proxy is: FFmpeg would connect straight to what it lists,
so a radio station redirecting to 127.0.0.1 would step around the relay (upstream
took no_proxy out in 1.6.8; on Linux NO_PROXY has to go too).

child_env() (pip for add-ons, the voice helpers) and own_env() (links and folders opened
in the user's own programs) also get the user's own library path back in a built copy
(soundboard.linux.host_env): the system's python3 with the bundle's libraries couldn't
make an add-on's environment.

The relay's pump and the kept-connection check (netrelay, nethttp) wait with
select.select(), which on Linux takes no file number of 1024 or more (ValueError):
with that many files open, the relay dropped every connection it carried and the
radio got empty answers. `select` here is the same module with select() done by
poll() (soundboard.linux.poll_select), which has no such limit; on Windows select()
has none either."""
from __future__ import annotations

import os
import select as _select
import sys
import types

from soundboard.linux import poll_select

__all__ = ["_set_env", "child_env", "own_env", "select"]

# upstream's, kept for the two below: this module is imported by the last line of
# soundboard.online.net, which has defined it by then
_upstream_child_env = sys.modules["soundboard.online.network.net"].child_env
_upstream_own_env = sys.modules["soundboard.online.network.net"].own_env


def child_env(feature: str, env: dict[str, str] | None = None) -> dict[str, str]:
    from soundboard.linux import host_env
    return _upstream_child_env(feature, host_env(env))


def own_env(env: dict[str, str] | None = None) -> dict[str, str]:
    from soundboard.linux import host_env
    return _upstream_own_env(host_env(env))


def _set_env():
    from soundboard.online.network import net
    if net._env_saved is None:
        keys = list(net.ENV_KEYS) + [k.upper() for k in net.ENV_KEYS]
        # a copy started by an earlier one (a restart) may have its relay's address in
        # these: never the user's own
        old = os.environ.get(net.RELAY_MARK)
        net._env_saved = {k: (None if old and os.environ.get(k) == old else os.environ.get(k))
                          for k in keys}
    url = net.relay_url("radio")
    os.environ[net.RELAY_MARK] = url
    for k in ("http_proxy", "https_proxy", "all_proxy"):
        os.environ[k] = url
        os.environ[k.upper()] = url
    os.environ.pop("no_proxy", None)
    os.environ.pop("NO_PROXY", None)


class _Select(types.ModuleType):
    """The select module, with select() on poll()."""

    def __getattr__(self, name: str):
        return getattr(_select, name)


select = _Select("select")
select.select = poll_select
