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
    project: str | None = None,
):
    """
    Manage Incus profiles.

    + profile: name of the profile
    + config: dictionary of profile configuration
    + devices: dictionary of devices
    + present: whether the profile should exist
    + project: Incus project to scope the profile to (default: Incus default project)
    """
    project_flag = f" --project {shlex.quote(project)}" if project else ""

    profiles = host.get_fact(IncusProfiles, project=project)
    current_profile = profiles.get(profile)

    if present:
        if current_profile is None:
            yield StringCommand(f"incus profile create{project_flag} {profile}")
            if config:
                for key, value in config.items():
                    yield StringCommand(
                        f"incus profile set{project_flag} {profile} {key}={shlex.quote(str(value))}"
                    )
            if devices:
                for dev_name, dev_config in devices.items():
                    dev_config = dict(dev_config)  # avoid mutating caller's dict
                    dev_type = dev_config.pop("type", None)
                    if not dev_type:
                        raise OperationError(
                            f"Device type required to add device {dev_name} to profile {profile}"
                        )

                    cmd = f"incus profile device add{project_flag} {profile} {dev_name} {dev_type}"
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
                            f"incus profile set{project_flag} {profile} {key}={shlex.quote(str(value))}"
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
                        cmd = f"incus profile device add{project_flag} {profile} {dev_name} {dev_type}"
                        for k, v in dev_config.items():
                            cmd += f" {k}={shlex.quote(str(v))}"
                        changed = True
                        yield StringCommand(cmd)
                    else:
                        # Desired config (without type key)
                        desired = {k: str(v) for k, v in dev_config.items()}
                        # Current config (without type key, Incus always stores it)
                        current_without_type = {
                            k: v for k, v in current_dev.items() if k != "type"
                        }
                        # Remove+re-add if key sets differ (stale keys can conflict)
                        # or any value differs.
                        if desired != current_without_type:
                            changed = True
                            yield StringCommand(
                                f"incus profile device remove{project_flag} {profile} {dev_name}"
                            )
                            effective_type = dev_type or current_dev.get("type", "none")
                            cmd = (
                                f"incus profile device add{project_flag} {profile}"
                                f" {dev_name} {effective_type}"
                            )
                            for k, v in dev_config.items():
                                cmd += f" {k}={shlex.quote(str(v))}"
                            yield StringCommand(cmd)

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
    devices: dict | None = None,
    vm: bool = False,
    present: bool = True,
    running: bool = True,
    wait_until_ready: bool = True,
    wait_timeout: int = 60,
    project: str | None = None,
):
    """
    Manage Incus instances (containers/VMs).

    + instance: name of the instance
    + image: image to use for creation (e.g. images:debian/12). For VMs,
      use a ``/cloud`` variant (e.g. ``images:debian/12/cloud``) so the
      Incus agent is preinstalled and ``incus exec`` works.
    + profiles: list of profiles to apply
    + config: dictionary of instance configuration (passed via ``--config``)
    + devices: dictionary of device overrides at launch time (passed via
      ``--device <name>,k=v,k=v``). Useful to size the root disk on a VM
      (e.g. ``{"root": {"path": "/", "pool": "zpool1", "size": "30GiB"}}``).
    + vm: when ``True``, launch as a virtual machine (``incus launch --vm``)
      instead of a system container. Pick this for nested Docker, kernel
      modules, or anything that fights LXC's restrictions.
    + present: whether the instance should exist
    + running: whether the instance should be running (if present)
    + wait_until_ready: after launch/start, poll the instance until ``incus exec`` succeeds.
      Useful when subsequent operations target the instance via ``@incusssh`` and would
      otherwise race against the boot sequence (default: ``True``).
    + wait_timeout: maximum seconds to wait when ``wait_until_ready`` is set (default: ``60``)
    + project: Incus project to scope the instance to (default: Incus default project)
    """
    project_flag = f" --project {shlex.quote(project)}" if project else ""

    instances = host.get_fact(IncusInstances, project=project)
    current_instance = instances.get(instance)

    def _wait_cmd() -> StringCommand:
        # Poll `incus exec` until it succeeds. Uses /bin/true so we don't depend on
        # any specific binary being present in the image.
        return StringCommand(
            f"for i in $(seq 1 {wait_timeout}); do "
            f"incus exec{project_flag} {shlex.quote(instance)} -- true >/dev/null 2>&1 && exit 0; "
            f"sleep 1; "
            f"done; "
            f'echo "timed out waiting for {instance} to become ready" >&2; exit 1'
        )

    if present:
        if current_instance is None:
            cmd = f"incus launch{project_flag}"
            if vm:
                cmd += " --vm"
            cmd += f" {image} {instance}"
            if profiles:
                for prof in profiles:
                    cmd += f" --profile {prof}"

            if config:
                for key, value in config.items():
                    cmd += f" --config {key}={shlex.quote(str(value))}"

            if devices:
                for dev_name, dev_config in devices.items():
                    parts = [f"{k}={v}" for k, v in dev_config.items()]
                    cmd += f" --device {shlex.quote(dev_name)},{','.join(parts)}"

            yield StringCommand(cmd)
            if wait_until_ready and running:
                yield _wait_cmd()

        else:
            # Check state
            status = current_instance.get("status")
            started = False
            if running and status != "Running":
                yield StringCommand(f"incus start{project_flag} {instance}")
                started = True
            elif not running and status == "Running":
                yield StringCommand(f"incus stop{project_flag} {instance}")

            if wait_until_ready and running and started:
                yield _wait_cmd()

            # Config updates could be handled here
            host.noop(f"Incus instance {instance} exists")
    else:
        if current_instance:
            if current_instance.get("status") == "Running":
                yield StringCommand(f"incus stop{project_flag} {instance} --force")
            yield StringCommand(f"incus delete{project_flag} {instance}")
        else:
            host.noop(f"Incus instance {instance} does not exist")
