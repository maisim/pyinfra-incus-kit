from __future__ import annotations

import json
import os
from tempfile import mkstemp
from typing import TYPE_CHECKING

import click
from pyinfra import local, logger
from pyinfra.api.command import QuoteString, StringCommand
from pyinfra.api.exceptions import ConnectError, InventoryError
from pyinfra.api.util import get_file_io
from pyinfra.connectors.base import BaseConnector, DataMeta
from pyinfra.connectors.local import LocalConnector
from pyinfra.connectors.ssh import SSHConnector
from pyinfra.connectors.util import (
    CommandOutput,
    extract_control_arguments,
    make_unix_command_for_host,
)
from typing_extensions import TypedDict, Unpack, override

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

    command = f"{cmd} list --format=json {name}"
    output = local.shell(command)

    remote_prefix = ""
    if ":" in name:
        remote_prefix = name.split(":", 1)[0] + ":"

    return [f"{remote_prefix}{row['name']}" if remote_prefix else row["name"] for row in json.loads(output)]


class IncusConnector(BaseConnector):
    """
    The Incus connector allows you to target Incus instances as inventory.

    You can use the inventory syntax:

    + ``@incus/<name>``
    + ``@incus/<remote>:<name>``
    + ``@incus/<ssh-host>:<name>``

    Optional inventory data:

    + ``incus_project``: project name for the instance
    + ``incus_remote``: remote name to prefix instance with (if not already set)

    Example:

    .. code:: shell

        # Local instance
        pyinfra @incus/my-instance exec -- echo "hello"

        # Instance on a remote incus server (configured in local incus)
        pyinfra @incus/remote:my-instance exec -- echo "hello"

        # Instance on a remote server via SSH (SSH tunnel)
        pyinfra @incus/user@myserver.net:my-instance exec -- echo "hello"
    """

    cmd = "incus"

    handles_execution = True

    data_cls = ConnectorData
    data_meta = connector_data_meta
    data: ConnectorData

    local: LocalConnector
    ssh: SSHConnector | None

    def __init__(self, state: "State", host: "Host"):
        super().__init__(state, host)
        self.local = LocalConnector(state, host)
        self.ssh = None

        # Check if we are targeting a remote host via SSH
        # We start by checking if we can execute 'incus' locally
        from shutil import which

        has_local_incus = bool(which("incus"))

        name = self.data["incus_name"]

        # Heuristic: if we don't have local incus, OR if the name format implies an SSH host
        # For now, we assume if local incus is missing, we MUST use SSH if a remote is specified.
        # But we need to know WHERE to connect.
        # Syntax: @incus/hostname:container

        target_remote = None
        target_container = name

        if ":" in name:
            target_remote, target_container = name.rsplit(":", 1)

        # logic:
        # If we have a remote part (ssh-host:container), and we assume it's an SSH host because:
        # 1. We wanted to support this feature.
        # 2. Maybe local incus is missing.

        if target_remote and not has_local_incus:
            # We assume target_remote is an SSH host
            self.ssh = SSHConnector(state, host)
            # We force the SSH hostname to be the remote part
            self.ssh.data["ssh_hostname"] = target_remote
            # We update the container name to be just the container part for commands
            self.data["incus_name"] = target_container
            # We clear the remote part from data to avoid double prefixing
            self.data["incus_remote"] = None

    @override
    @staticmethod
    def make_names_data(name: str | None = None):
        """
        Inventory can target a single instance or list all instances when no name is
        provided.

        + None: list all instances from local daemon
        + <remote>: list all instances from a remote
        + <remote>:<name> or <name>: target a single instance
        """
        if name:
            # If a specific name is given, we just yield it.
            # This allows targeting instances even if listing them is not possible locally.
            yield (
                f"@incus/{name}",
                {"incus_name": name},
                ["@incus"],
            )
            return

        for instance_name in _list_instances(IncusConnector.cmd, name):
            yield (
                f"@incus/{instance_name}",
                {"incus_name": instance_name},
                ["@incus"],
            )

    def _get_instance_name(self) -> str:
        name = self.data["incus_name"]
        # If we are using SSH, we have already split the remote part in __init__
        # and updated incus_name to be just the container name.
        # But if we are local, we might depend on incus_remote.

        if self.ssh:
            return name

        remote = self.data.get("incus_remote")
        if remote and ":" not in name:
            return f"{remote}:{name}"
        return name

    def _get_project_args(self) -> list[str]:
        project = self.data.get("incus_project")
        if project:
            return ["--project", project]
        return []

    @override
    def connect(self) -> None:
        if self.ssh:
            self.ssh.connect()
        else:
            self.local.connect()

    @override
    def disconnect(self) -> None:
        if self.ssh:
            self.ssh.disconnect()
        else:
            self.local.disconnect()

    @override
    def get_runtime_id(self) -> str:
        return self._get_instance_name()

    def wrap_exec_command(self, command: StringCommand, container_id: str) -> StringCommand:
        instance = self._get_instance_name()
        project_args = self._get_project_args()
        return StringCommand(
            self.cmd,
            "exec",
            *project_args,
            instance,
            "--",
            "sh",
            "-c",
            QuoteString(command),
        )

    def wrap_copy_into(self, src_on_parent: str, dest: str, container_id: str) -> StringCommand:
        instance = self._get_instance_name()
        project_args = self._get_project_args()
        return StringCommand(
            self.cmd,
            "file",
            "push",
            *project_args,
            QuoteString(src_on_parent),
            QuoteString(f"{instance}/{dest}"),
        )

    def wrap_copy_out(self, src: str, dest_on_parent: str, container_id: str) -> StringCommand:
        instance = self._get_instance_name()
        project_args = self._get_project_args()
        return StringCommand(
            self.cmd,
            "file",
            "pull",
            *project_args,
            QuoteString(f"{instance}/{src}"),
            QuoteString(dest_on_parent),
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

        instance_name = self._get_instance_name()
        project_args = self._get_project_args()

        # When using SSH, we need to generate the command as if it was running on the SSH host
        # The SSH host becomes the "local" machine for the purpose of running incus.

        if self.ssh:
            # We are running ON the ssh host. The command we want to run is `incus exec ...`
            # The command passed to us is meant to run INSIDE the container.

            # 1. Prepare the command for the container (standard unix command inside container)
            # Use the BaseConnector/util logic to format the command (sudo, env, etc)
            # BUT: self.host refers to the container.
            # SSHConnector.run_shell_command will ALSO wrap the command with sudo/env if we pass arguments.
            # We need to be careful not to wrap twice if we pass arguments to ssh.run_shell_command.

            # The structure is:
            # SSH -> incus exec -> sh -c "command"

            # We construct the inner command (sh -c "...")
            # We wrap it in `incus exec ...`
            # We pass THAT to ssh.run_shell_command.

            # To correctly handle sudo inside the container vs sudo for incus command:
            # Typically user wants sudo INSIDE the container? Or sudo to run incus?
            # 'sudo' argument in pyinfra usually applies to the immediate command execution.
            # If we want sudo inside the container, incus handles that (it runs as root by default).
            # If we want sudo to run incus, that's on the host.

            # For now, let's assume the user has access to incus without sudo (group incus-admin).
            # And inside the container, we run as root by default with incus exec.

            inner_command = make_unix_command_for_host(self.state, self.host, command, **arguments)
            inner_command_quoted = QuoteString(inner_command)

            incus_command = StringCommand(
                self.cmd,
                "exec",
                *project_args,
                instance_name,
                "--",
                "sh",
                "-c",
                inner_command_quoted,
            )

            # We run this command via SSH.
            # We pass empty arguments to ssh because we handled inner sudo/env manually above?
            # Or do we want the SSH user to use sudo to run incus?
            # Let's assume no sudo needed for incus command itself for now.
            return self.ssh.run_shell_command(
                incus_command,
                print_output=print_output,
                print_input=print_input,
                # We don't pass **arguments because they were used for inner_command
            )

        command = make_unix_command_for_host(self.state, self.host, command, **arguments)
        command = StringCommand(QuoteString(command))

        incus_command = StringCommand(
            self.cmd,
            "exec",
            *project_args,
            instance_name,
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

        if self.ssh:
            # Strategy: Upload to temp file on SSH host, then push to container
            # We can't easily use mkstemp on the remote host without a command.
            # We'll generate a random name.
            import uuid

            temp_remote_ssh_path = f"/tmp/pyinfra-incus-upload-{uuid.uuid4()}"

            try:
                # 1. Upload to SSH host
                status = self.ssh.put_file(
                    filename_or_io,
                    temp_remote_ssh_path,
                    print_output=print_output,
                    print_input=print_input,
                )
                if not status:
                    raise IOError("Failed to upload file to intermediate SSH host")

                # 2. Push from SSH host to Container
                instance_name = self._get_instance_name()
                project_args = self._get_project_args()
                remote_path = f"{instance_name}/{remote_filename}"

                incus_command = StringCommand(
                    self.cmd,
                    "file",
                    "push",
                    *project_args,
                    temp_remote_ssh_path,
                    remote_path,
                )

                status, output = self.ssh.run_shell_command(
                    incus_command,
                    print_output=print_output,  # Maybe suppress these intermediate outputs?
                    print_input=print_input,
                )

                if not status:
                    raise IOError(output.stderr)

            finally:
                # Cleanup temp file on SSH host
                self.ssh.run_shell_command(StringCommand("rm", "-f", temp_remote_ssh_path))

            if print_output:
                click.echo(
                    "{0}file uploaded to instance: {1}".format(
                        self.host.print_prefix,
                        remote_filename,
                    ),
                    err=True,
                )
            return True

        fd, temp_filename = mkstemp()

        try:
            with get_file_io(filename_or_io) as file_io:
                with open(temp_filename, "wb") as temp_f:
                    data = file_io.read()

                    if isinstance(data, str):
                        data = data.encode()

                    temp_f.write(data)

            instance_name = self._get_instance_name()
            project_args = self._get_project_args()
            remote_path = f"{instance_name}/{remote_filename}"

            incus_command = StringCommand(
                self.cmd,
                "file",
                "push",
                *project_args,
                temp_filename,
                remote_path,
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
            click.echo(
                "{0}file uploaded to instance: {1}".format(
                    self.host.print_prefix,
                    remote_filename,
                ),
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

        if self.ssh:
            # Strategy: Pull from container to temp file on SSH host, then download
            import uuid

            temp_remote_ssh_path = f"/tmp/pyinfra-incus-download-{uuid.uuid4()}"

            try:
                instance_name = self._get_instance_name()
                project_args = self._get_project_args()
                remote_path = f"{instance_name}/{remote_filename}"

                # 1. Pull to SSH host
                incus_command = StringCommand(
                    self.cmd,
                    "file",
                    "pull",
                    *project_args,
                    remote_path,
                    temp_remote_ssh_path,
                )

                status, output = self.ssh.run_shell_command(
                    incus_command,
                    print_output=print_output,
                    print_input=print_input,
                )

                if not status:
                    raise IOError(output.stderr)

                # 2. Download from SSH host
                status = self.ssh.get_file(
                    temp_remote_ssh_path,
                    filename_or_io,
                    print_output=print_output,
                    print_input=print_input,
                )

                if not status:
                    raise IOError("Failed to download file from intermediate SSH host")

            finally:
                # Cleanup temp file on SSH host
                self.ssh.run_shell_command(StringCommand("rm", "-f", temp_remote_ssh_path))

            if print_output:
                click.echo(
                    "{0}file downloaded from instance: {1}".format(
                        self.host.print_prefix,
                        remote_filename,
                    ),
                    err=True,
                )
            return True

        fd, temp_filename = mkstemp()

        try:
            instance_name = self._get_instance_name()
            project_args = self._get_project_args()
            remote_path = f"{instance_name}/{remote_filename}"

            incus_command = StringCommand(
                self.cmd,
                "file",
                "pull",
                *project_args,
                remote_path,
                temp_filename,
            )

            status, output = self.local.run_shell_command(
                incus_command,
                print_output=print_output,
                print_input=print_input,
            )

            with open(temp_filename, "rb") as temp_f:
                with get_file_io(filename_or_io, "wb") as file_io:
                    data = temp_f.read()
                    file_io.write(data)
        finally:
            os.close(fd)
            os.remove(temp_filename)

        if not status:
            raise IOError(output.stderr)

        if print_output:
            click.echo(
                "{0}file downloaded from instance: {1}".format(
                    self.host.print_prefix,
                    remote_filename,
                ),
                err=True,
            )

        return status


class LXCConnector(IncusConnector):
    """
    The LXC connector is compatible with LXC/LXD CLI (same interface as Incus).
    """

    cmd = "lxc"

    @override
    @staticmethod
    def make_names_data(name: str | None = None):
        for instance_name in _list_instances(LXCConnector.cmd, name):
            yield (
                f"@lxc/{instance_name}",
                {"incus_name": instance_name},
                ["@lxc"],
            )


class IncusSSHConnector(BaseConnector):
    """
    The Incus SSH connector allows you to target Incus instances on a remote machine via
    SSH.

    Inventory syntax: ``@incusssh/user@host:instance``
    """

    cmd = "incus"
    handles_execution = True
    ssh: SSHConnector

    data_cls = ConnectorData
    data_meta = connector_data_meta
    data: ConnectorData

    def __init__(self, state: "State", host: "Host"):
        super().__init__(state, host)
        self.ssh = SSHConnector(state, host)

    @override
    @staticmethod
    def make_names_data(name: str | None = None):
        if not name:
            raise InventoryError("No ssh host and incus instance provided!")

        try:
            hostname, instance = name.split(":", 1)
        except ValueError:
            raise InventoryError("Invalid format, expected user@host:instance")

        ssh_user = None
        ssh_hostname = hostname
        if "@" in hostname:
            ssh_user, ssh_hostname = hostname.rsplit("@", 1)

        data: dict = {
            "ssh_hostname": ssh_hostname,
            "incus_name": instance,
        }
        if ssh_user is not None:
            data["ssh_user"] = ssh_user

        yield (
            f"@incusssh/{hostname}:{instance}",
            data,
            ["@incusssh"],
        )

    def _get_instance_name(self) -> str:
        name = self.data["incus_name"]
        return name

    def _get_project_args(self) -> list[str]:
        project = self.data.get("incus_project")
        if project:
            return ["--project", project]
        return []

    @override
    def connect(self) -> None:
        self.ssh.connect()

    @override
    def disconnect(self) -> None:
        self.ssh.disconnect()

    @override
    def run_shell_command(
        self,
        command: StringCommand,
        print_output: bool = False,
        print_input: bool = False,
        **arguments: Unpack["ConnectorArguments"],
    ) -> tuple[bool, CommandOutput]:
        local_arguments = extract_control_arguments(arguments)

        instance_name = self._get_instance_name()
        project_args = self._get_project_args()

        command = make_unix_command_for_host(self.state, self.host, command, **arguments)
        command = StringCommand(QuoteString(command))

        incus_command = StringCommand(
            self.cmd,
            "exec",
            *project_args,
            instance_name,
            "--",
            "sh",
            "-c",
            command,
        )

        return self.ssh.run_shell_command(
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
        fd, local_temp_filename = mkstemp()
        # remote_temp_filename (on ssh host)
        ssh_temp_filename = self.host.get_temp_filename(local_temp_filename)

        try:
            with get_file_io(filename_or_io) as file_io:
                with open(local_temp_filename, "wb") as temp_f:
                    data = file_io.read()
                    if isinstance(data, str):
                        data = data.encode()
                    temp_f.write(data)

            # 1. Upload to SSH host
            if not self.ssh.put_file(local_temp_filename, ssh_temp_filename):
                raise IOError("Failed to upload file to SSH host")

            # 2. Push to container
            instance_name = self._get_instance_name()
            project_args = self._get_project_args()
            container_path = f"{instance_name}/{remote_filename}"

            incus_command = StringCommand(
                self.cmd,
                "file",
                "push",
                *project_args,
                ssh_temp_filename,
                container_path,
            )

            status, output = self.ssh.run_shell_command(
                incus_command,
                print_output=print_output,
                print_input=print_input,
            )

            # Cleanup SSH temp file
            self.ssh.run_shell_command(StringCommand("rm", "-f", ssh_temp_filename))

        finally:
            os.close(fd)
            os.remove(local_temp_filename)

        if not status:
            raise IOError(output.stderr)

        if print_output:
            click.echo(
                "{0}file uploaded to instance: {1}".format(
                    self.host.print_prefix,
                    remote_filename,
                ),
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
        fd, local_temp_filename = mkstemp()
        ssh_temp_filename = self.host.get_temp_filename(local_temp_filename)

        try:
            instance_name = self._get_instance_name()
            project_args = self._get_project_args()
            container_path = f"{instance_name}/{remote_filename}"

            # 1. Pull from container to SSH host
            incus_command = StringCommand(
                self.cmd,
                "file",
                "pull",
                *project_args,
                container_path,
                ssh_temp_filename,
            )

            status, output = self.ssh.run_shell_command(
                incus_command,
                print_output=print_output,
                print_input=print_input,
            )

            if not status:
                raise IOError(output.stderr)

            # 2. Download from SSH host
            if not self.ssh.get_file(ssh_temp_filename, local_temp_filename):
                raise IOError("Failed to download file from SSH host")

            # Cleanup SSH temp file
            self.ssh.run_shell_command(StringCommand("rm", "-f", ssh_temp_filename))

            with open(local_temp_filename, "rb") as temp_f:
                with get_file_io(filename_or_io, "wb") as file_io:
                    data = temp_f.read()
                    file_io.write(data)
        finally:
            os.close(fd)
            os.remove(local_temp_filename)

        if print_output:
            click.echo(
                "{0}file downloaded from instance: {1}".format(
                    self.host.print_prefix,
                    remote_filename,
                ),
                err=True,
            )
        return status


class IncusExecConnector(BaseConnector):
    """Wrap commands with ``incus exec`` — inner connector for chains.

    Used as the inner layer in ``@ssh/host/@incusexec/container``.
    Does not own a connection; it only translates pyinfra commands
    into ``incus exec`` / ``incus file push|pull`` invocations that
    the outer connector executes.
    """

    handles_execution = False
    runtime_id_field = "incus_name"

    def get_runtime_id(self) -> str:
        """Read *incus_name* directly from host data (bypass TypedDict validation)."""
        value = self.host.host_data.get(self.runtime_id_field)
        if not value:
            raise ConnectError(
                f"{self.__class__.__name__} used as inner layer but "
                f"no {self.runtime_id_field} found in host data"
            )
        return str(value)

    @staticmethod
    def make_names_data(name: str | None):
        if not name:
            raise InventoryError("No incus container name provided")
        yield (f"@incusexec/{name}", {"incus_name": name}, ["@incusexec"])

    def wrap_exec_command(
        self, command: "StringCommand", container_id: str
    ) -> "StringCommand":
        parts: list[str | StringCommand] = ["incus", "exec"]
        incus_project = self.host.host_data.get("incus_project")
        if incus_project:
            parts += ["--project", incus_project]
        parts += [container_id, "--", "sh", "-c", command]
        return StringCommand(*parts)

    def wrap_copy_into(
        self, src_on_parent: str, dest: str, container_id: str
    ) -> "StringCommand":
        dest_path = f"{container_id}/{dest.lstrip('/')}"
        parts: list[str | StringCommand] = ["incus", "file", "push"]
        incus_project = self.host.host_data.get("incus_project")
        if incus_project:
            parts += ["--project", incus_project]
        parts += [src_on_parent, dest_path]
        return StringCommand(*parts)

    def wrap_copy_out(
        self, src: str, dest_on_parent: str, container_id: str
    ) -> "StringCommand":
        src_path = f"{container_id}/{src.lstrip('/')}"
        parts: list[str | StringCommand] = ["incus", "file", "pull"]
        incus_project = self.host.host_data.get("incus_project")
        if incus_project:
            parts += ["--project", incus_project]
        parts += [src_path, dest_on_parent]
        return StringCommand(*parts)

    def run_shell_command(self, *args, **kwargs):
        raise NotImplementedError(
            "IncusExecConnector is an inner connector — "
            "use it inside a chain like @ssh/host/@incusexec/container"
        )

    def put_file(self, *args, **kwargs):
        raise NotImplementedError(
            "IncusExecConnector is an inner connector"
        )

    def get_file(self, *args, **kwargs):
        raise NotImplementedError(
            "IncusExecConnector is an inner connector"
        )
