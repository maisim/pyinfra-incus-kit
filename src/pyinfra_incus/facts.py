from __future__ import annotations

import json
from typing import Iterable

from pyinfra.api import FactBase


class IncusNetworks(FactBase):
    """
    Returns a list of incus networks.
    """

    default = list

    def command(self) -> str:
        return "incus network list --format json"

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))


class IncusStoragePools(FactBase):
    """
    Returns a list of incus storage pools.
    """

    default = list

    def command(self) -> str:
        return "incus storage list --format json"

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

    def command(self, pool: str):
        return f"incus storage volume list {pool} --format json"

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))


class IncusProfiles(FactBase):
    """
    Returns a dict of incus profiles.
    """

    default = dict

    def command(self, project: str | None = None) -> str:
        if project:
            return f"incus profile list --format json --project {project}"
        return "incus profile list --format json"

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

    def command(self) -> str:
        return "incus project list --format json"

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

    def command(self, project: str | None = None) -> str:
        if project:
            return f"incus list --format json --project {project}"
        return "incus list --format json"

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

    def command(self) -> str:
        return "incus image list --format json"

    def requires_command(self, **kwargs) -> str:
        return "incus"

    def process(self, output: Iterable[str]):
        return json.loads("".join(output))
