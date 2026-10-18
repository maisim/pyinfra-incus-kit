from __future__ import annotations

import json
import os
import shlex
from tempfile import mkstemp
from typing import TYPE_CHECKING

from pyinfra import local, logger
from pyinfra.api.command import QuoteString, StringCommand
from pyinfra.api.output import echo
from pyinfra.api.util import get_file_io
from pyinfra.connectors.base import BaseConnector, DataMeta
from pyinfra.connectors.local import LocalConnector
from pyinfra.connectors.util import (
    CommandOutput,
    extract_control_arguments,
    make_unix_command_for_host,
)
from typing_extensions import TypedDict, Unpack, override

from .._remote import qualify

if TYPE_CHECKING:
    from pyinfra.api.arguments import ConnectorArguments
    from pyinfra.api.host import Host
    from pyinfra.api.state import State


class ConnectorData(TypedDict):
    incus_name: str
    incus_project: str
    incus_remote: str | None


connector_data_meta: dict[str, DataMeta] = {
    "incus_name": DataMeta("Incus instance name"),
    "incus_project": DataMeta("Incus project name", None),
    "incus_remote": DataMeta("Incus remote name", None),
}


def _list_instances(cmd: str, name: str | None) -> list[str]:
    if not name:
        command = f"{cmd} list --format=json"
        output = local.shell(command)
        return [row["name"] for row in json.loads(output)]

    # A bare remote (`remote:`) filters the listing to that remote: its instances have to be
    # yielded qualified, or they cannot be targeted afterwards.
    remote_prefix = ""
    if ":" in name:
        remote_prefix = name.split(":", 1)[0] + ":"

    command = f"{cmd} list --format=json {shlex.quote(name)}"
    output = local.shell(command)

    return [f"{remote_prefix}{row['name']}" for row in json.loads(output)]


def _make_names_data(cmd: str, prefix: str, name: str | None):
    # A name ending in `:` is a remote and nothing else, so it lists that remote's instances, as
    # the incus CLI does. Any other name is a single instance, targeted without listing - which is
    # also what lets a chain layer expand to exactly one host, without a local incus binary.
    if name and not name.endswith(":"):
        yield (f"{prefix}/{name}", {"incus_name": name}, [prefix])
        return

    for instance_name in _list_instances(cmd, name):
        yield (f"{prefix}/{instance_name}", {"incus_name": instance_name}, [prefix])


class IncusConnector(BaseConnector):
    """
    Target Incus instances as inventory, running the ``incus`` CLI locally.

    To run it on a remote host instead - without exposing the Incus API or installing the client
    locally - use it as a layer of the ``@chain`` connector: ``@ssh/<host>/@incus/<instance>``.

    You can use the inventory syntax:

    + ``@incus``: every instance of the local daemon
    + ``@incus/<remote>:``: every instance of a remote
    + ``@incus/<name>``: a single instance
    + ``@incus/<remote>:<name>``: a single instance of a remote

    Optional inventory data:

    + ``incus_project``: project name for the instance
    + ``incus_remote``: remote name to prefix instance with (if not already set)

    A chain segment is a host rather than a URL, and the layers share that host's data: the SSH
    user goes through ``--data ssh_user=<user>``, not through a ``user@`` prefix.

    Example:

    .. code:: shell

        # Local instance
        pyinfra @incus/my-instance exec -- echo "hello"

        # Instance on a remote incus server (configured in local incus)
        pyinfra @incus/remote:my-instance exec -- echo "hello"

        # Same instance, with `incus` running on the other end of an SSH connection
        pyinfra @ssh/myserver.net/@incus/remote:my-instance exec -- echo "hello"
    """

    cmd = "incus"
    name_prefix = "@incus"

    handles_execution = True

    data_cls = ConnectorData
    data_meta = connector_data_meta
    data: ConnectorData

    local: LocalConnector

    def __init__(self, state: "State", host: "Host"):
        super().__init__(state, host)
        self.local = LocalConnector(state, host)

    @override
    @staticmethod
    def make_names_data(name: str | None = None):
        """
        Inventory can target a single instance, or list instances.

        + None: list every instance of the local daemon
        + <remote>: list every instance of a remote
        + <name> or <remote>:<name>: target a single instance
        """
        yield from _make_names_data(IncusConnector.cmd, IncusConnector.name_prefix, name)

    def _get_instance_name(self) -> str:
        """
        The instance as the incus CLI expects it: ``<remote>:<name>`` when the remote was given as
        connector data rather than as part of the name.

        Only the connector's own data is consulted. Host data and ``INCUS_REMOTE`` are deliberately
        ignored here: as a chain layer this connector already runs against the server it is meant
        to, and honouring a remote from the inventory would send its commands to a second one.
        """
        return qualify(self.data["incus_name"], self.data.get("incus_remote"))

    def _get_project_args(self) -> list[str | QuoteString]:
        project = self.data.get("incus_project")

        if project:
            return ["--project", QuoteString(project)]

        return []

    @override
    def connect(self) -> None:
        self.local.connect()

    @override
    def disconnect(self) -> None:
        self.local.disconnect()

    @override
    def get_runtime_id(self) -> str:
        return self._get_instance_name()

    @override
    def wrap_exec_command(self, command: StringCommand, container_id: str) -> StringCommand:
        # `container_id` is this layer's runtime identifier, resolved by the chain through
        # get_runtime_id(): use it rather than resolving the instance name a second time.
        # Instances inherit stdin from the parent process, so a file uploaded through a chain
        # (streamed into a `cat` in the target) needs no extra flag.
        return StringCommand(
            self.cmd,
            "exec",
            *self._get_project_args(),
            QuoteString(container_id),
            "--",
            "sh",
            "-c",
            QuoteString(command),
        )

    @override
    def run_shell_command(
        self,
        command: StringCommand,
        print_output: bool = False,
        print_input: bool = False,
        **arguments: Unpack["ConnectorArguments"],
    ) -> tuple[bool, CommandOutput]:
        local_arguments = extract_control_arguments(arguments)

        command = make_unix_command_for_host(self.state, self.host, command, **arguments)
        command = StringCommand(QuoteString(command))

        incus_command = StringCommand(
            self.cmd,
            "exec",
            *self._get_project_args(),
            QuoteString(self._get_instance_name()),
            "--",
            "sh",
            "-c",
            command,
        )

        logger.debug("--> Running command via incus: %s", incus_command)

        return self.local.run_shell_command(
            incus_command,
            print_output=print_output,
            print_input=print_input,
            **local_arguments,
        )

    @override
    def put_file(
        self,
        filename_or_io,
        remote_filename,
        remote_temp_filename=None,  # ignored
        print_output=False,
        print_input=False,
        **kwargs,  # ignored (sudo/etc)
    ) -> bool:
        """
        Upload a file/IO object to the target instance using ``incus file push``.
        """

        fd, temp_filename = mkstemp()

        try:
            with get_file_io(filename_or_io) as file_io:
                with open(temp_filename, "wb") as temp_f:
                    data = file_io.read()

                    if isinstance(data, str):
                        data = data.encode()

                    temp_f.write(data)

            remote_path = f"{self._get_instance_name()}/{remote_filename}"

            incus_command = StringCommand(
                self.cmd,
                "file",
                "push",
                *self._get_project_args(),
                QuoteString(temp_filename),
                QuoteString(remote_path),
            )

            status, output = self.local.run_shell_command(
                incus_command,
                print_output=print_output,
                print_input=print_input,
            )
        finally:
            os.close(fd)
            os.remove(temp_filename)

        if not status:
            raise IOError(output.stderr)

        if print_output:
            echo(
                f"{self.host.print_prefix}file uploaded to instance: {remote_filename}",
                err=True,
            )

        return status

    @override
    def get_file(
        self,
        remote_filename,
        filename_or_io,
        remote_temp_filename=None,  # ignored
        print_output=False,
        print_input=False,
        **kwargs,  # ignored (sudo/etc)
    ) -> bool:
        """
        Download a file from the target instance using ``incus file pull``.
        """

        fd, temp_filename = mkstemp()
        data = b""

        try:
            remote_path = f"{self._get_instance_name()}/{remote_filename}"

            incus_command = StringCommand(
                self.cmd,
                "file",
                "pull",
                *self._get_project_args(),
                QuoteString(remote_path),
                QuoteString(temp_filename),
            )

            status, output = self.local.run_shell_command(
                incus_command,
                print_output=print_output,
                print_input=print_input,
            )

            # Read the pulled file while it is still there, but write the destination only once
            # the pull is known to have succeeded: a failed pull must not truncate it.
            if status:
                with open(temp_filename, "rb") as temp_f:
                    data = temp_f.read()
        finally:
            os.close(fd)
            os.remove(temp_filename)

        if not status:
            raise IOError(output.stderr)

        with get_file_io(filename_or_io, "wb") as file_io:
            file_io.write(data)

        if print_output:
            echo(
                f"{self.host.print_prefix}file downloaded from instance: {remote_filename}",
                err=True,
            )

        return status


class LXCConnector(IncusConnector):
    """
    The LXC connector is compatible with LXC/LXD CLI (same interface as Incus).
    """

    cmd = "lxc"
    name_prefix = "@lxc"

    @override
    @staticmethod
    def make_names_data(name: str | None = None):
        yield from _make_names_data(LXCConnector.cmd, LXCConnector.name_prefix, name)
