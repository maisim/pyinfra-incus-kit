from __future__ import annotations

import json
from typing import Iterable

from pyinfra.api import FactBase

from ._remote import qualify, remote_arg, resolve_remote


class IncusNetworks(FactBase):
    """
    Returns a list of incus networks.
    """

    default = list

    def command(self, remote: str | None = None) -> str:
        args = ["incus", "network", "list", *remote_arg(resolve_remote(remote)), "--format json"]
        return " ".join(args)

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))


class IncusStoragePools(FactBase):
    """
    Returns a list of incus storage pools.
    """

    default = list

    def command(self, remote: str | None = None) -> str:
        args = ["incus", "storage", "list", *remote_arg(resolve_remote(remote)), "--format json"]
        return " ".join(args)

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))


class IncusStorageVolumes(FactBase):
    """
    Returns a list of incus storage volumes for a specific pool.
    """

    default = list

    def requires_command(self, pool: str, **kwargs) -> str:
        return "incus"

    def command(self, pool: str, remote: str | None = None):
        # The pool carries the remote: `incus storage volume list [<remote>:]<pool>`.
        args = ["incus", "storage", "volume", "list", qualify(pool, resolve_remote(remote)), "--format json"]
        return " ".join(args)

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))


class IncusProfiles(FactBase):
    """
    Returns a dict of incus profiles.
    """

    default = dict

    def command(self, project: str | None = None, remote: str | None = None) -> str:
        args = ["incus", "profile", "list", *remote_arg(resolve_remote(remote))]
        if project:
            args += ["--project", project]
        args.append("--format json")
        return " ".join(args)

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        profiles_list = json.loads("".join(output))
        return {profile["name"]: profile for profile in profiles_list}


class IncusProjects(FactBase):
    """
    Returns a dict of incus projects.
    """

    default = dict

    def command(self, remote: str | None = None) -> str:
        args = ["incus", "project", "list", *remote_arg(resolve_remote(remote)), "--format json"]
        return " ".join(args)

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        projects_list = json.loads("".join(output))
        return {project["name"]: project for project in projects_list}


class IncusInstances(FactBase):
    """
    Returns a dict of incus instances.
    """

    default = dict

    def command(self, project: str | None = None, remote: str | None = None) -> str:
        args = ["incus", "list", *remote_arg(resolve_remote(remote))]
        if project:
            args += ["--project", project]
        args.append("--format json")
        return " ".join(args)

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        instances_list = json.loads("".join(output))
        return {instance["name"]: instance for instance in instances_list}


class IncusImages(FactBase):
    """
    Returns a list of incus images.
    """

    default = list

    def command(self, remote: str | None = None) -> str:
        args = ["incus", "image", "list", *remote_arg(resolve_remote(remote)), "--format json"]
        return " ".join(args)

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))


class IncusServerInfo(FactBase):
    """
    Returns the server's ``/1.0`` payload: version, environment, API extensions.

    Reads the API directly rather than the CLI's formatted output, which is what lets it
    answer for a remote — including from a machine that runs only the client.
    """

    default = dict

    def command(self, remote: str | None = None) -> str:
        return f"incus query {qualify('/1.0', resolve_remote(remote))}"

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))


class IncusCertificates(FactBase):
    """
    Returns a list of the certificates the server trusts.

    Each entry carries ``fingerprint``, ``name``, ``restricted``, ``projects`` and the
    ``certificate`` itself, base64-encoded, which is what makes a trust relationship comparable
    without a second call.
    """

    default = list

    def command(self, remote: str | None = None) -> str:
        args = ["incus", "config", "trust", "list", *remote_arg(resolve_remote(remote)), "--format json"]
        return " ".join(args)

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))
