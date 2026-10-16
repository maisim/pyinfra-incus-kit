import os
from unittest.mock import MagicMock, patch

import pytest

from pyinfra_incus_kit._remote import qualify, remote_arg, resolve_remote


@pytest.mark.parametrize(
    "name, remote, expected",
    [
        ("mycontainer", "my-remote", "my-remote:mycontainer"),
        ("mycontainer", None, "mycontainer"),
        ("mycontainer", "", "mycontainer"),
        # The caller was explicit, and prefixing again would address a remote that does not exist.
        ("other-remote:mycontainer", "my-remote", "other-remote:mycontainer"),
    ],
)
def test_qualify(name, remote, expected):
    assert qualify(name, remote) == expected


@pytest.mark.parametrize(
    "remote, expected",
    [
        ("my-remote", ["my-remote:"]),
        (None, []),
        ("", []),
    ],
)
def test_remote_arg(remote, expected):
    assert remote_arg(remote) == expected


def test_the_argument_wins():
    with patch.dict(os.environ, {"INCUS_REMOTE": "from-env"}):
        assert resolve_remote("my-remote") == "my-remote"


def test_the_environment_is_the_fallback():
    # The incus CLI reads INCUS_REMOTE too, so a caller that sets it once is understood.
    with patch.dict(os.environ, {"INCUS_REMOTE": "from-env"}):
        assert resolve_remote() == "from-env"


def test_host_data_names_the_remote():
    host = MagicMock()
    host.data = {"incus_remote": "my-remote"}

    with patch("pyinfra.host", host):
        assert resolve_remote() == "my-remote"


def test_without_a_host_or_the_environment_nothing_is_resolved():
    # Out of a deploy there is no inventory to read, and that is not an error: the emitted command
    # simply targets the client's default remote, as it did before.
    environment = {key: value for key, value in os.environ.items() if key != "INCUS_REMOTE"}

    with patch.dict(os.environ, environment, clear=True):
        assert resolve_remote() is None
