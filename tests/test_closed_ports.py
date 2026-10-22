"""conftest's closed_port(): connecting to it is refused at once (Windows' ~2 s
refusal skipped), and the number never goes to a later test's server (one did, and
every connection to it was "refused": test_net.py failed about one run in seven)."""
import socket

import pytest

from conftest import closed_port


def test_a_closed_port_is_refused_at_once():
    port = closed_port()
    with socket.socket() as c:
        assert c.connect_ex(("127.0.0.1", port)) != 0


def test_a_port_taken_as_closed_is_never_handed_to_a_later_server():
    """conftest keeps the closed port's socket bound for the whole run, so the system
    can't give that number to a later test's server."""
    port = closed_port()
    with socket.socket() as srv, pytest.raises(OSError):
        srv.bind(("127.0.0.1", port))
