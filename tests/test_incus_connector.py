import os
import unittest
from io import BytesIO
from tempfile import mkstemp
from unittest.mock import MagicMock, patch

from pyinfra.api import Config, Inventory, State, StringCommand

from pyinfra_incus_kit.connectors.incus import IncusConnector, LXCConnector


def make_inventory(hosts=()):
    """
    Helper to create a pyinfra inventory object.
    """
    return Inventory((hosts, {}))


def make_host(**data):
    host = MagicMock()
    host.data = data
    return host


def make_temp_filename():
    fd, filename = mkstemp()
    os.close(fd)
    return filename


class TestIncusConnector(unittest.TestCase):
    def setUp(self):
        self.state = State(make_inventory(), Config())

    @patch("pyinfra_incus_kit.connectors.incus.LocalConnector")
    def test_local_connection(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))

        self.assertIsNotNone(connector.local)

        connector.connect()
        connector.local.connect.assert_called_once()

    @patch("pyinfra_incus_kit.connectors.incus._list_instances")
    def test_a_single_name_is_not_listed(self, mock_list_instances):
        # Listing needs a local `incus` binary, and a connector used as a chain layer has to
        # expand to exactly one host: a name is therefore yielded as-is.
        data = list(IncusConnector.make_names_data("my-remote:mycontainer"))

        self.assertEqual(
            data,
            [("@incus/my-remote:mycontainer", {"incus_name": "my-remote:mycontainer"}, ["@incus"])],
        )
        mock_list_instances.assert_not_called()

    @patch("pyinfra_incus_kit.connectors.incus._list_instances")
    def test_a_remote_lists_its_instances(self, mock_list_instances):
        # `@incus/<remote>:` is a remote and nothing else, so it lists, as the incus CLI does.
        mock_list_instances.return_value = ["my-remote:container-a", "my-remote:container-b"]

        data = list(IncusConnector.make_names_data("my-remote:"))

        self.assertEqual(
            data,
            [
                ("@incus/my-remote:container-a", {"incus_name": "my-remote:container-a"}, ["@incus"]),
                ("@incus/my-remote:container-b", {"incus_name": "my-remote:container-b"}, ["@incus"]),
            ],
        )
        mock_list_instances.assert_called_once_with("incus", "my-remote:")

    @patch("pyinfra_incus_kit.connectors.incus._list_instances")
    def test_the_local_daemon_is_listed_without_a_name(self, mock_list_instances):
        mock_list_instances.return_value = ["mycontainer"]

        data = list(IncusConnector.make_names_data())

        self.assertEqual(data, [("@incus/mycontainer", {"incus_name": "mycontainer"}, ["@incus"])])
        mock_list_instances.assert_called_once_with("incus", None)

    @patch("pyinfra_incus_kit.connectors.incus._list_instances")
    def test_lxc_make_names_data_with_explicit_name(self, mock_list_instances):
        data = list(LXCConnector.make_names_data("mycontainer"))

        expected = [("@lxc/mycontainer", {"incus_name": "mycontainer"}, ["@lxc"])]
        self.assertEqual(data, expected)
        mock_list_instances.assert_not_called()

    @patch("pyinfra_incus_kit.connectors.incus._list_instances")
    def test_lxc_lists_a_remote(self, mock_list_instances):
        # LXC shares the Incus implementation, differing only by its binary and name prefix.
        mock_list_instances.return_value = ["my-remote:container-a"]

        data = list(LXCConnector.make_names_data("my-remote:"))

        self.assertEqual(
            data,
            [("@lxc/my-remote:container-a", {"incus_name": "my-remote:container-a"}, ["@lxc"])],
        )
        mock_list_instances.assert_called_once_with("lxc", "my-remote:")

    @patch("pyinfra_incus_kit.connectors.incus.LocalConnector")
    def test_run_shell_command_local(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))

        connector.run_shell_command("echo hello")

        # args[0][0] is the StringCommand. Check string representation.
        cmd_str = str(connector.local.run_shell_command.call_args[0][0])
        self.assertIn("incus exec mycontainer -- sh -c", cmd_str)
        self.assertIn("'echo hello'", cmd_str)

    @patch("pyinfra_incus_kit.connectors.incus.LocalConnector")
    def test_the_project_and_the_instance_are_quoted(self, mock_local):
        connector = IncusConnector(
            self.state,
            make_host(incus_name="c; echo pwned", incus_project="my project"),
        )

        connector.run_shell_command("echo hello")

        cmd_str = str(connector.local.run_shell_command.call_args[0][0])
        self.assertIn("incus exec --project 'my project' 'c; echo pwned' -- sh -c", cmd_str)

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

    @patch("pyinfra_incus_kit.connectors.incus.LocalConnector")
    def test_wrap_exec_command_uses_the_container_id_from_the_chain(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="from-data"))

        # The chain resolves the runtime identifier and passes it in: it must be the one used,
        # not a second resolution from the connector data.
        command = connector.wrap_exec_command(StringCommand("echo hi"), "from-chain")

        self.assertIn("from-chain", str(command))
        self.assertNotIn("from-data", str(command))

    @patch("pyinfra_incus_kit.connectors.incus.LocalConnector")
    def test_put_file_pushes_and_cleans_up_its_temporary_file(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))
        mock_local.return_value.run_shell_command.return_value = (True, MagicMock())

        self.assertTrue(connector.put_file(BytesIO(b"content"), "/dest/file"))

        command = mock_local.return_value.run_shell_command.call_args[0][0]
        self.assertEqual([str(bit) for bit in command.bits[:3]], ["incus", "file", "push"])
        self.assertEqual(command.bits[-1].obj, "mycontainer//dest/file")

        # The file staged for `incus file push` is removed, whatever happened.
        self.assertFalse(os.path.exists(command.bits[-2].obj))

    @patch("pyinfra_incus_kit.connectors.incus.LocalConnector")
    def test_put_file_reports_a_failed_push(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))
        mock_local.return_value.run_shell_command.return_value = (False, MagicMock(stderr="boom"))

        with self.assertRaises(IOError) as context:
            connector.put_file(BytesIO(b"content"), "/dest/file")

        self.assertEqual(str(context.exception), "boom")

    @patch("pyinfra_incus_kit.connectors.incus.LocalConnector")
    def test_put_file_streams_an_io_object_instead_of_buffering_it(self, mock_local):
        """
        The payload never has to fit in memory: the copy reads in bounded chunks.
        """
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))
        mock_local.return_value.run_shell_command.return_value = (True, MagicMock())

        class RecordingIO(BytesIO):
            def __init__(self, data):
                super().__init__(data)
                self.read_sizes = []

            def read(self, size=-1):
                self.read_sizes.append(size)
                return super().read(size)

        payload = RecordingIO(b"x" * (256 * 1024))
        self.assertTrue(connector.put_file(payload, "/dest/file"))

        # An unbounded read(), size -1, is what used to hold the whole payload in memory.
        self.assertTrue(payload.read_sizes)
        self.assertNotIn(-1, payload.read_sizes)

    @patch("pyinfra_incus_kit.connectors.incus.LocalConnector")
    def test_put_file_pushes_a_path_without_staging_a_copy(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))
        mock_local.return_value.run_shell_command.return_value = (True, MagicMock())
        source = make_temp_filename()
        with open(source, "wb") as source_f:
            source_f.write(b"content")

        self.assertTrue(connector.put_file(source, "/dest/file"))

        command = mock_local.return_value.run_shell_command.call_args[0][0]
        # The file is pushed from where it already is: nothing was staged, nothing was copied.
        self.assertEqual(command.bits[-2].obj, source)
        self.assertTrue(os.path.exists(source))

        os.remove(source)

    @patch("pyinfra_incus_kit.connectors.incus.LocalConnector")
    def test_get_file_writes_the_pulled_file(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))
        destination = make_temp_filename()

        def pull(command, **kwargs):
            with open(command.bits[-1].obj, "wb") as temp_f:
                temp_f.write(b"pulled content")
            return True, MagicMock()

        mock_local.return_value.run_shell_command.side_effect = pull

        self.assertTrue(connector.get_file("/src/file", destination))

        with open(destination, "rb") as f:
            self.assertEqual(f.read(), b"pulled content")

        os.remove(destination)

    @patch("pyinfra_incus_kit.connectors.incus.LocalConnector")
    def test_a_failed_get_file_leaves_the_destination_alone(self, mock_local):
        connector = IncusConnector(self.state, make_host(incus_name="mycontainer"))
        destination = make_temp_filename()
        with open(destination, "wb") as f:
            f.write(b"previous content")

        mock_local.return_value.run_shell_command.return_value = (False, MagicMock(stderr="boom"))

        with self.assertRaises(IOError):
            connector.get_file("/src/file", destination)

        # A failed pull must not truncate a destination that is still holding its old content.
        with open(destination, "rb") as f:
            self.assertEqual(f.read(), b"previous content")

        os.remove(destination)
