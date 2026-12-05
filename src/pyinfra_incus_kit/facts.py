from __future__ import annotations

import json
import shlex
from typing import Iterable

from pyinfra.api import FactBase

from ._remote import qualify, remote_arg, resolve_remote

# A fact is gathered before any operation runs, so a project or a pool that an earlier operation of
# the same deploy creates does not exist yet at that point. The listing would fail, pyinfra would
# drop the host, and no deploy could ever create a container in a project it is creating itself.
#
# `check_preconditions` is what says so: pyinfra returns the fact's empty default instead of
# running the command, which lets change detection proceed. The fact is fetched again when its own
# operation runs — nothing is cached — by which time the parent is there. A parent still missing at
# that point raises, naming what was asked for rather than what was being read.


def _missing_project(host, project: str | None, remote: str | None) -> str | None:
    """
    Return why *project* cannot be listed, or ``None`` when it can.

    + param host: host to read the project list from.
    + param project: project the caller asked about, if any.
    + param remote: Incus remote to address, when not the local daemon.
    """
    if not project:
        return None

    if project in host.get_fact(IncusProjects, remote=remote):
        return None

    return f"incus project {project!r} does not exist"


def _missing_pool(host, pool: str | None, remote: str | None) -> str | None:
    """
    Return why *pool* cannot be listed, or ``None`` when it can.

    + param host: host to read the pool list from.
    + param pool: storage pool the caller asked about, if any.
    + param remote: Incus remote to address, when not the local daemon.
    """
    if not pool:
        return None

    pools = host.get_fact(IncusStoragePools, remote=remote)
    if any(entry["name"] == pool for entry in pools):
        return None

    return f"incus storage pool {pool!r} does not exist"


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
        args = [
            "incus",
            "storage",
            "volume",
            "list",
            shlex.quote(qualify(pool, resolve_remote(remote))),
            "--format json",
        ]
        return " ".join(args)

    def check_preconditions(self, state, host, pool=None, remote=None) -> str | None:
        return _missing_pool(host, pool, remote)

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
            args += ["--project", shlex.quote(project)]
        args.append("--format json")
        return " ".join(args)

    def check_preconditions(self, state, host, project=None, remote=None) -> str | None:
        return _missing_project(host, project, remote)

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
            args += ["--project", shlex.quote(project)]
        args.append("--format json")
        return " ".join(args)

    def check_preconditions(self, state, host, project=None, remote=None) -> str | None:
        return _missing_project(host, project, remote)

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
        return f"incus query {shlex.quote(qualify('/1.0', resolve_remote(remote)))}"

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))


class IncusCertificates(FactBase):
    """
    Returns a list of the certificates the server trusts.

    Each entry carries ``fingerprint``, ``name``, ``restricted``, ``projects`` and the
    ``certificate`` itself, base64-encoded, which is what makes a trust relationship
    comparable without a second call.
    """

    default = list

    def command(self, remote: str | None = None) -> str:
        args = ["incus", "config", "trust", "list", *remote_arg(resolve_remote(remote)), "--format json"]
        return " ".join(args)

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))
