import unittest
from unittest.mock import MagicMock, patch

from pyinfra.api import Config, Inventory, State

from pyinfra_incus.connectors.incus import IncusConnector, IncusSSHConnector


def make_inventory(hosts=()):
    """
    Helper to create a pyinfra inventory object.
    """
    return Inventory((hosts, {}))


class TestIncusConnector(unittest.TestCase):
    def setUp(self):
        self.state = State(make_inventory(), Config())

    @patch("pyinfra_incus.connectors.incus.SSHConnector")
    @patch("pyinfra_incus.connectors.incus.LocalConnector")
    @patch("shutil.which")
    def test_local_connection(self, mock_which, mock_local, mock_ssh):
        # Setup: 'incus' binary exists locally
        mock_which.return_value = "/usr/bin/incus"

        # Test: @incus/mycontainer
        host = MagicMock()
        host.data = {"incus_name": "mycontainer"}

        connector = IncusConnector(self.state, host)

        # Verify: Defaults to LocalConnector
        self.assertIsNone(connector.ssh)
        self.assertIsNotNone(connector.local)

        # Verify connection
        connector.connect()
        connector.local.connect.assert_called_once()
        mock_ssh.assert_not_called()

    @patch("pyinfra_incus.connectors.incus.SSHConnector")
    @patch("pyinfra_incus.connectors.incus.LocalConnector")
    @patch("shutil.which")
    def test_ssh_connection_implicit(self, mock_which, mock_local, mock_ssh):
        # Setup: 'incus' binary DOES NOT exist locally
        mock_which.return_value = None

        # Test: @incus/remotehost:mycontainer
        host = MagicMock()
        host.data = {"incus_name": "remotehost:mycontainer"}

        connector = IncusConnector(self.state, host)

        # Verify: Switch to SSHConnector
        self.assertIsNotNone(connector.ssh)

        # Check SSHConnector initialization data
        # Note: We can't easily check the modifications to ssh.data immediately because they happen in __init__
        # But we can verify that the split happened
        self.assertEqual(connector.data["incus_name"], "mycontainer")

        # Verify connection
        connector.connect()
        connector.ssh.connect.assert_called_once()
        connector.local.connect.assert_not_called()

    @patch("pyinfra_incus.connectors.incus.SSHConnector")
    @patch("pyinfra_incus.connectors.incus.LocalConnector")
    @patch("shutil.which")
    def test_ssh_connection_explicit(self, mock_which, mock_local, mock_ssh):
        # Setup: 'incus' binary exists locally, but we might want SSH anyway?
        # Current logic: only uses SSH if remote bit exists AND local incus is missing.
        # Wait, let's verify logic:
        # if target_remote and not has_local_incus: -> SSH
        # So if we have local incus, it assumes it's a remote accessed via local incus CLI (remotes).

        mock_which.return_value = "/bin/incus"
        host = MagicMock()
        host.data = {"incus_name": "remotehost:mycontainer"}

        connector = IncusConnector(self.state, host)

        # Verify: Uses local (incus remotes feature)
        self.assertIsNone(connector.ssh)
        self.assertEqual(connector._get_instance_name(), "remotehost:mycontainer")

    @patch("pyinfra_incus.connectors.incus.LocalConnector")
    @patch("shutil.which")
    def test_make_names_data(self, mock_which, mock_local):
        # Test generator
        data = list(IncusConnector.make_names_data("mycontainer"))
        expected = [("@incus/mycontainer", {"incus_name": "mycontainer"}, ["@incus"])]
        self.assertEqual(data, expected)

    @patch("pyinfra_incus.connectors.incus.SSHConnector")
    @patch("pyinfra_incus.connectors.incus.LocalConnector")
    @patch("shutil.which")
    def test_run_shell_command_local(self, mock_which, mock_local, mock_ssh):
        mock_which.return_value = "/bin/incus"

        host = MagicMock()
        host.data = {"incus_name": "mycontainer"}
        connector = IncusConnector(self.state, host)

        # Execute
        connector.run_shell_command("echo hello")

        # Verify LocalConnector called with correct incus wrap
        args = connector.local.run_shell_command.call_args
        # args[0][0] is the StringCommand. Check string representation.
        cmd_str = str(args[0][0])
        self.assertIn("incus exec mycontainer -- sh -c", cmd_str)
        self.assertIn("'echo hello'", cmd_str)

    def test_incusssh_make_names_data_splits_user_and_host(self):
        data = list(IncusSSHConnector.make_names_data("root@lx4:mycontainer"))
        expected = [
            (
                "@incusssh/root@lx4:mycontainer",
                {
                    "ssh_hostname": "lx4",
                    "ssh_user": "root",
                    "incus_name": "mycontainer",
                },
                ["@incusssh"],
            )
        ]
        self.assertEqual(data, expected)

    def test_incusssh_make_names_data_without_explicit_user(self):
        data = list(IncusSSHConnector.make_names_data("lx4:mycontainer"))
        expected = [
            (
                "@incusssh/lx4:mycontainer",
                {
                    "ssh_hostname": "lx4",
                    "ssh_user": None,
                    "incus_name": "mycontainer",
                },
                ["@incusssh"],
            )
        ]
        self.assertEqual(data, expected)
