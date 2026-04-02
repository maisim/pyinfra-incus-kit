from __future__ import annotations

import shlex

from pyinfra import host
from pyinfra.api import StringCommand, operation
from pyinfra.api.exceptions import OperationError

from .facts import (
    IncusInstances,
    IncusNetworks,
    IncusProfiles,
    IncusProjects,
    IncusStoragePools,
    IncusStorageVolumes,
)


@operation()
def network(network: str, config: dict | None = None, present: bool = True):
    """
    Manage Incus networks.

    + network: name of the network
    + config: dictionary of network configuration
    + present: whether the network should exist
    """
    networks = host.get_fact(IncusNetworks)
    current_network = next((n for n in networks if n["name"] == network), None)

    if present:
        if current_network is None:
            cmd_parts = ["incus", "network", "create", network]

            if config:
                for key, value in config.items():
                    cmd_parts.append(f"{key}={shlex.quote(str(value))}")

            yield StringCommand(" ".join(cmd_parts))
        else:
            # Update configuration if needed
            if config:
                current_config = current_network.get("config", {})
                for key, value in config.items():
                    if current_config.get(key) != str(value):
                        yield StringCommand(
                            f"incus network set {network} {key}={shlex.quote(str(value))}"
                        )
    else:
        if current_network:
            yield StringCommand(f"incus network delete {network}")
        else:
            host.noop(f"Network {network} does not exist")


@operation()
def project(project: str, config: dict | None = None, present: bool = True):
    """
    Manage Incus projects.

    + project: name of the project
    + config: dictionary of project configuration
    + present: whether the project should exist
    """
    projects = host.get_fact(IncusProjects)
    current_project = projects.get(project)

    if present:
        changed = current_project is None
        project_config = {}

        if current_project is None:
            yield StringCommand(f"incus project create {project}")
        else:
            project_config = current_project.get("config", {})

        if config:
            for key, value in config.items():
                if project_config.get(key) != str(value):
                    changed = True
                    yield StringCommand(
                        f"incus project set {project} {key}={shlex.quote(str(value))}"
                    )

        if not changed:
            host.noop(f"Incus project {project} exists and is up to date")
    else:
        if current_project:
            yield StringCommand(f"incus project delete {project}")
        else:
            host.noop(f"Incus project {project} does not exist")


@operation()
def storage_pool(
    pool: str,
    driver: str | None = None,
    source: str | None = None,
    present: bool = True,
):
    """
    Manage Incus storage pools.

    + pool: name of the storage pool
    + driver: storage driver (dir, zfs, btrfs, lvm)
    + source: path to the storage source (optional)
    + present: whether the storage pool should exist
    """
    pools = host.get_fact(IncusStoragePools)
    current_pool = next((p for p in pools if p["name"] == pool), None)

    if present:
        if current_pool is None:
            if not driver:
                raise OperationError("Driver is required to create a storage pool")

            cmd = f"incus storage create {pool} {driver}"
            if source:
                cmd += f" source={shlex.quote(source)}"
            yield StringCommand(cmd)
        else:
            host.noop(f"Incus storage pool {pool} exists")
    else:
        if current_pool:
            yield StringCommand(f"incus storage delete {pool}")
        else:
            host.noop(f"Incus storage pool {pool} does not exist")


@operation()
def storage_volume(
    volume: str,
    pool: str,
    content_type: str | None = None,
    config: dict | None = None,
    present: bool = True,
):
    """
    Manage Incus storage volumes (custom volumes).

    + volume: name of the volume
    + pool: storage pool name
    + content_type: 'filesystem' (default) or 'block'
    + config: dictionary of configuration options
    + present: whether the volume should exist
    """
    volumes = host.get_fact(IncusStorageVolumes, pool=pool)
    # We only care about custom volumes
    current_volume = next(
        (v for v in volumes if v["name"] == volume and v.get("type") == "custom"), None
    )

    if present:
        if current_volume is None:
            cmd_parts = ["incus", "storage", "volume", "create", pool, volume]

            if content_type:
                cmd_parts.append(f"--type={content_type}")

            if config:
                for key, value in config.items():
                    cmd_parts.append(f"{key}={shlex.quote(str(value))}")

            yield StringCommand(" ".join(cmd_parts))
        else:
            # Update configuration if needed
            if config:
                current_config = current_volume.get("config", {})
                for key, value in config.items():
                    if current_config.get(key) != str(value):
                        yield StringCommand(
                            f"incus storage volume set {pool} {volume} {key}={shlex.quote(str(value))}"
                        )

            host.noop(f"Incus storage volume {volume} exists in pool {pool}")
    else:
        if current_volume:
            yield StringCommand(f"incus storage volume delete {pool} {volume}")
        else:
            host.noop(f"Incus storage volume {volume} does not exist in pool {pool}")


@operation()
def profile(
    profile: str,
    config: dict | None = None,
    devices: dict | None = None,
    present: bool = True,
):
    """
    Manage Incus profiles.

    + profile: name of the profile
    + config: dictionary of profile configuration
    + devices: dictionary of devices
    + present: whether the profile should exist
    """
    profiles = host.get_fact(IncusProfiles)
    current_profile = profiles.get(profile)

    if present:
        if current_profile is None:
            yield StringCommand(f"incus profile create {profile}")
            if config:
                for key, value in config.items():
                    yield StringCommand(
                        f"incus profile set {profile} {key}={shlex.quote(str(value))}"
                    )
            if devices:
                for dev_name, dev_config in devices.items():
                    dev_config = dict(dev_config)  # avoid mutating caller's dict
                    dev_type = dev_config.pop("type", None)
                    if not dev_type:
                        raise OperationError(
                            f"Device type required to add device {dev_name} to profile {profile}"
                        )

                    cmd = f"incus profile device add {profile} {dev_name} {dev_type}"
                    for k, v in dev_config.items():
                        cmd += f" {k}={shlex.quote(str(v))}"
                    yield StringCommand(cmd)
        else:
            changed = False

            # Update config keys that differ
            if config:
                profile_config = current_profile.get("config", {})
                for key, value in config.items():
                    if profile_config.get(key) != str(value):
                        changed = True
                        yield StringCommand(
                            f"incus profile set {profile} {key}={shlex.quote(str(value))}"
                        )

            # Update devices: add missing ones, set differing keys on existing ones
            if devices:
                current_devices = current_profile.get("devices", {})
                for dev_name, dev_config in devices.items():
                    dev_config = dict(dev_config)  # avoid mutating caller's dict
                    dev_type = dev_config.pop("type", None)
                    current_dev = current_devices.get(dev_name)
                    if current_dev is None:
                        if not dev_type:
                            raise OperationError(
                                f"Device type required to add device {dev_name} to profile {profile}"
                            )
                        cmd = (
                            f"incus profile device add {profile} {dev_name} {dev_type}"
                        )
                        for k, v in dev_config.items():
                            cmd += f" {k}={shlex.quote(str(v))}"
                        changed = True
                        yield StringCommand(cmd)
                    else:
                        for k, v in dev_config.items():
                            if current_dev.get(k) != str(v):
                                changed = True
                                yield StringCommand(
                                    f"incus profile device set {profile} {dev_name}"
                                    f" {k}={shlex.quote(str(v))}"
                                )

            if not changed:
                host.noop(f"Incus profile {profile} exists and is up to date")
    else:
        if current_profile:
            yield StringCommand(f"incus profile delete {profile}")
        else:
            host.noop(f"Incus profile {profile} does not exist")


@operation()
def instance(
    instance: str,
    image: str = "images:debian/12",
    profiles: list[str] | None = None,
    config: dict | None = None,
    present: bool = True,
    running: bool = True,
):
    """
    Manage Incus instances (containers/VMs).

    + instance: name of the instance
    + image: image to use for creation (e.g. images:debian/12)
    + profiles: list of profiles to apply
    + config: dictionary of instance configuration
    + present: whether the instance should exist
    + running: whether the instance should be running (if present)
    """
    instances = host.get_fact(IncusInstances)
    current_instance = instances.get(instance)

    if present:
        if current_instance is None:
            cmd = f"incus launch {image} {instance}"
            if profiles:
                for prof in profiles:
                    cmd += f" --profile {prof}"

            if config:
                for key, value in config.items():
                    cmd += f" --config {key}={shlex.quote(str(value))}"

            yield StringCommand(cmd)

            # After launch it should be running, but we can ensure it if needed
        else:
            # Check state
            status = current_instance.get("status")
            if running and status != "Running":
                yield StringCommand(f"incus start {instance}")
            elif not running and status == "Running":
                yield StringCommand(f"incus stop {instance}")

            # Config updates could be handled here
            host.noop(f"Incus instance {instance} exists")
    else:
        if current_instance:
            if current_instance.get("status") == "Running":
                yield StringCommand(f"incus stop {instance} --force")
            yield StringCommand(f"incus delete {instance}")
        else:
            host.noop(f"Incus instance {instance} does not exist")
