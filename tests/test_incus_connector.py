import unittest
from io import BytesIO
from unittest.mock import MagicMock, patch

from pyinfra.api import Config, Inventory, State, StringCommand

from pyinfra_incus.connectors.incus import IncusConnector, LXCConnector


def make_inventory(hosts=()):
    """
    Helper to create a pyinfra inventory object.
    """
    return Inventory((hosts, {}))


def make_host(**data):
    host = MagicMock()
    host.data = data
    return host


class TestIncusConnector(unittest.TestCase):
    def setUp(self):
        self.state = State(make_inventory(), Config())

    @patch("pyinfra_incus.connectors.incus.LocalConnector")
    def test_local_connection(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))

        self.assertIsNotNone(connector.local)

        connector.connect()
        connector.local.connect.assert_called_once()

    @patch("pyinfra_incus.connectors.incus._list_instances")
    def test_a_single_name_is_not_listed(self, mock_list_instances):
        # Listing needs a local `incus` binary, and a connector used as a chain layer has to
        # expand to exactly one host: a name is therefore yielded as-is.
        data = list(IncusConnector.make_names_data("my-remote:mycontainer"))

        self.assertEqual(
            data,
            [("@incus/my-remote:mycontainer", {"incus_name": "my-remote:mycontainer"}, ["@incus"])],
        )
        mock_list_instances.assert_not_called()

    @patch("pyinfra_incus.connectors.incus._list_instances")
    def test_the_local_daemon_is_listed_without_a_name(self, mock_list_instances):
        mock_list_instances.return_value = ["mycontainer"]

        data = list(IncusConnector.make_names_data())

        self.assertEqual(data, [("@incus/mycontainer", {"incus_name": "mycontainer"}, ["@incus"])])
        mock_list_instances.assert_called_once_with("incus", None)

    @patch("pyinfra_incus.connectors.incus._list_instances")
    def test_lxc_make_names_data_with_explicit_name(self, mock_list_instances):
        data = list(LXCConnector.make_names_data("mycontainer"))

        expected = [("@lxc/mycontainer", {"incus_name": "mycontainer"}, ["@lxc"])]
        self.assertEqual(data, expected)
        mock_list_instances.assert_not_called()

    @patch("pyinfra_incus.connectors.incus.LocalConnector")
    def test_run_shell_command_local(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))

        connector.run_shell_command("echo hello")

        # args[0][0] is the StringCommand. Check string representation.
        cmd_str = str(connector.local.run_shell_command.call_args[0][0])
        self.assertIn("incus exec mycontainer -- sh -c", cmd_str)
        self.assertIn("'echo hello'", cmd_str)

    def test_get_runtime_id_qualifies_the_remote(self):
        connector = IncusConnector(
            self.state,
            make_host(incus_name="mycontainer", incus_remote="my-remote"),
        )
        self.assertEqual(connector.get_runtime_id(), "my-remote:mycontainer")

        # A name that already carries its remote is left alone, so it is not prefixed twice.
        connector = IncusConnector(
            self.state,
            make_host(incus_name="my-remote:mycontainer", incus_remote="other-remote"),
        )
        self.assertEqual(connector.get_runtime_id(), "my-remote:mycontainer")

    @patch("pyinfra_incus.connectors.incus.LocalConnector")
    def test_wrap_exec_command_uses_the_container_id_from_the_chain(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="from-data"))

        # The chain resolves the runtime identifier and passes it in: it must be the one used,
        # not a second resolution from the connector data.
        command = connector.wrap_exec_command(StringCommand("echo hi"), "from-chain")

        self.assertIn("from-chain", str(command))
        self.assertNotIn("from-data", str(command))

    @patch("pyinfra_incus.connectors.incus.LocalConnector")
    def test_put_file_reports_a_failed_push(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))
        mock_local.return_value.run_shell_command.return_value = (False, MagicMock(stderr="boom"))

        with self.assertRaises(IOError) as context:
            connector.put_file(BytesIO(b"content"), "/dest/file")

        self.assertEqual(str(context.exception), "boom")
