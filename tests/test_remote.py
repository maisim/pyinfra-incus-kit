import os
import unittest
from unittest.mock import patch

from pyinfra_incus._remote import qualify, remote_arg, resolve_remote


class TestQualify(unittest.TestCase):
    def test_a_remote_is_prefixed(self):
        self.assertEqual(qualify("mycontainer", "my-remote"), "my-remote:mycontainer")

    def test_no_remote_leaves_the_name_alone(self):
        self.assertEqual(qualify("mycontainer", None), "mycontainer")
        self.assertEqual(qualify("mycontainer", ""), "mycontainer")

    def test_a_remote_already_in_the_name_is_kept(self):
        # The caller was explicit, and prefixing again would address a remote that does not exist.
        self.assertEqual(qualify("other-remote:mycontainer", "my-remote"), "other-remote:mycontainer")


class TestRemoteArg(unittest.TestCase):
    def test_a_remote_becomes_a_standalone_argument(self):
        self.assertEqual(remote_arg("my-remote"), ["my-remote:"])

    def test_no_remote_is_no_argument(self):
        self.assertEqual(remote_arg(None), [])
        self.assertEqual(remote_arg(""), [])


class TestResolveRemote(unittest.TestCase):
    def test_the_argument_wins(self):
        with patch.dict(os.environ, {"INCUS_REMOTE": "from-env"}):
            self.assertEqual(resolve_remote("my-remote"), "my-remote")

    def test_the_environment_is_the_fallback(self):
        # The incus CLI reads INCUS_REMOTE too, so a caller that sets it once is understood.
        with patch.dict(os.environ, {"INCUS_REMOTE": "from-env"}):
            self.assertEqual(resolve_remote(), "from-env")

    def test_host_data_names_the_remote(self):
        with patch("pyinfra.host") as host:
            host.data = {"incus_remote": "my-remote"}

            self.assertEqual(resolve_remote(), "my-remote")

    def test_without_a_host_or_the_environment_nothing_is_resolved(self):
        # Out of a deploy there is no inventory to read, and that is not an error: the emitted
        # command simply targets the client's default remote, as it did before.
        environment = {key: value for key, value in os.environ.items() if key != "INCUS_REMOTE"}

        with patch.dict(os.environ, environment, clear=True):
            self.assertIsNone(resolve_remote())
