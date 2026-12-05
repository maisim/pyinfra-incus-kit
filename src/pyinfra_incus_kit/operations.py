from __future__ import annotations

import shlex

from pyinfra import host
from pyinfra.api import QuoteString, StringCommand, operation
from pyinfra.api.exceptions import OperationError

from ._remote import qualify, remote_arg, resolve_remote
from .facts import (
    IncusCertificates,
    IncusInstances,
    IncusNetworks,
    IncusProfiles,
    IncusProjects,
    IncusStoragePools,
    IncusStorageVolumes,
)


@operation()
def network(network: str, config: dict | None = None, present: bool = True, remote: str | None = None):
    """
    Manage Incus networks.

    + network: name of the network
    + config: dictionary of network configuration
    + present: whether the network should exist
    + remote: Incus remote to address, when not the local daemon
    """
    remote = resolve_remote(remote)
    target = qualify(network, remote)

    networks = host.get_fact(IncusNetworks, remote=remote)
    current_network = next((n for n in networks if n["name"] == network), None)

    if present:
        if current_network is None:
            cmd_parts = ["incus", "network", "create", shlex.quote(target)]

            if config:
                for key, value in config.items():
                    cmd_parts.append(f"{shlex.quote(key)}={shlex.quote(str(value))}")

            yield StringCommand(" ".join(cmd_parts))
        else:
            # Update configuration if needed
            if config:
                current_config = current_network.get("config", {})
                for key, value in config.items():
                    if current_config.get(key) != str(value):
                        yield StringCommand(
                            f"incus network set {shlex.quote(target)} {shlex.quote(key)}={shlex.quote(str(value))}"
                        )
    else:
        if current_network:
            yield StringCommand(f"incus network delete {shlex.quote(target)}")
        else:
            host.noop(f"Network {network} does not exist")


@operation()
def project(project: str, config: dict | None = None, present: bool = True, remote: str | None = None):
    """
    Manage Incus projects.

    The whole configuration travels in one call, whether the project is created or updated: a
    project is born restricted, and a change to its restrictions reaches the daemon as a single
    request. This matters because Incus validates a project's restrictions against the containers
    it already holds, so a key-per-call loop validates every intermediate state — turning a
    restriction on and opening an exception for it in two calls is refused, even though the state
    it was aiming for is coherent.

    + project: name of the project
    + config: dictionary of project configuration
    + present: whether the project should exist
    + remote: Incus remote to address, when not the local daemon
    """
    remote = resolve_remote(remote)
    target = qualify(project, remote)

    projects = host.get_fact(IncusProjects, remote=remote)
    current_project = projects.get(project)

    wanted = {key: str(value) for key, value in (config or {}).items()}

    if present:
        if current_project is None:
            command = f"incus project create {shlex.quote(target)}"
            for key, value in wanted.items():
                command += f" --config {shlex.quote(key)}={shlex.quote(value)}"
            yield StringCommand(command)
            return

        current_config = current_project.get("config", {})
        differing = {key: value for key, value in wanted.items() if current_config.get(key) != value}

        if differing:
            pairs = " ".join(f"{shlex.quote(key)}={shlex.quote(value)}" for key, value in differing.items())
            yield StringCommand(f"incus project set {shlex.quote(target)} {pairs}")
        else:
            host.noop(f"Incus project {project} exists and is up to date")
    else:
        if current_project:
            yield StringCommand(f"incus project delete {shlex.quote(target)}")
        else:
            host.noop(f"Incus project {project} does not exist")


@operation()
def storage_pool(
    pool: str,
    driver: str | None = None,
    source: str | None = None,
    present: bool = True,
    remote: str | None = None,
):
    """
    Manage Incus storage pools.

    + pool: name of the storage pool
    + driver: storage driver (dir, zfs, btrfs, lvm)
    + source: path to the storage source (optional)
    + present: whether the storage pool should exist
    + remote: Incus remote to address, when not the local daemon
    """
    remote = resolve_remote(remote)
    target = qualify(pool, remote)

    pools = host.get_fact(IncusStoragePools, remote=remote)
    current_pool = next((p for p in pools if p["name"] == pool), None)

    if present:
        if current_pool is None:
            if not driver:
                raise OperationError("Driver is required to create a storage pool")

            cmd = f"incus storage create {shlex.quote(target)} {shlex.quote(driver)}"
            if source:
                cmd += f" source={shlex.quote(source)}"
            yield StringCommand(cmd)
        else:
            host.noop(f"Incus storage pool {pool} exists")
    else:
        if current_pool:
            yield StringCommand(f"incus storage delete {shlex.quote(target)}")
        else:
            host.noop(f"Incus storage pool {pool} does not exist")


@operation()
def storage_volume(
    volume: str,
    pool: str,
    content_type: str | None = None,
    config: dict | None = None,
    present: bool = True,
    remote: str | None = None,
):
    """
    Manage Incus storage volumes (custom volumes).

    + volume: name of the volume
    + pool: storage pool name
    + content_type: 'filesystem' (default) or 'block'
    + config: dictionary of configuration options
    + present: whether the volume should exist
    + remote: Incus remote to address, when not the local daemon
    """
    remote = resolve_remote(remote)
    # The pool carries the remote: `incus storage volume <verb> [<remote>:]<pool>`.
    target_pool = qualify(pool, remote)

    volumes = host.get_fact(IncusStorageVolumes, pool=pool, remote=remote)
    # We only care about custom volumes
    current_volume = next((v for v in volumes if v["name"] == volume and v.get("type") == "custom"), None)

    if present:
        if current_volume is None:
            cmd_parts = [
                "incus",
                "storage",
                "volume",
                "create",
                shlex.quote(target_pool),
                shlex.quote(volume),
            ]

            if content_type:
                cmd_parts.append(f"--type={shlex.quote(content_type)}")

            if config:
                for key, value in config.items():
                    cmd_parts.append(f"{shlex.quote(key)}={shlex.quote(str(value))}")

            yield StringCommand(" ".join(cmd_parts))
        else:
            # Update configuration if needed
            if config:
                current_config = current_volume.get("config", {})
                for key, value in config.items():
                    if current_config.get(key) != str(value):
                        yield StringCommand(
                            f"incus storage volume set {shlex.quote(target_pool)} "
                            f"{shlex.quote(volume)} {shlex.quote(key)}={shlex.quote(str(value))}"
                        )

            host.noop(f"Incus storage volume {volume} exists in pool {pool}")
    else:
        if current_volume:
            yield StringCommand(f"incus storage volume delete {shlex.quote(target_pool)} {shlex.quote(volume)}")
        else:
            host.noop(f"Incus storage volume {volume} does not exist in pool {pool}")


@operation()
def profile(
    profile: str,
    config: dict | None = None,
    devices: dict | None = None,
    present: bool = True,
    project: str | None = None,
    remote: str | None = None,
):
    """
    Manage Incus profiles.

    + profile: name of the profile
    + config: dictionary of profile configuration
    + devices: dictionary of devices
    + present: whether the profile should exist
    + project: Incus project to scope the profile to (default: Incus default project)
    + remote: Incus remote to address, when not the local daemon
    """
    remote = resolve_remote(remote)
    project_flag = f" --project {shlex.quote(project)}" if project else ""
    target = qualify(profile, remote)

    profiles = host.get_fact(IncusProfiles, project=project, remote=remote)
    current_profile = profiles.get(profile)

    if present:
        if current_profile is None:
            yield StringCommand(f"incus profile create{project_flag} {shlex.quote(target)}")
            if config:
                for key, value in config.items():
                    yield StringCommand(
                        f"incus profile set{project_flag} {shlex.quote(target)} "
                        f"{shlex.quote(key)}={shlex.quote(str(value))}"
                    )
            if devices:
                for dev_name, dev_config in devices.items():
                    dev_config = dict(dev_config)  # avoid mutating caller's dict
                    dev_type = dev_config.pop("type", None)
                    if not dev_type:
                        raise OperationError(f"Device type required to add device {dev_name} to profile {profile}")

                    cmd = (
                        f"incus profile device add{project_flag} {shlex.quote(target)} "
                        f"{shlex.quote(dev_name)} {shlex.quote(dev_type)}"
                    )
                    for k, v in dev_config.items():
                        cmd += f" {shlex.quote(k)}={shlex.quote(str(v))}"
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
                            f"incus profile set{project_flag} {shlex.quote(target)} "
                            f"{shlex.quote(key)}={shlex.quote(str(value))}"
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
                            raise OperationError(f"Device type required to add device {dev_name} to profile {profile}")
                        cmd = (
                            f"incus profile device add{project_flag} {shlex.quote(target)} "
                            f"{shlex.quote(dev_name)} {shlex.quote(dev_type)}"
                        )
                        for k, v in dev_config.items():
                            cmd += f" {shlex.quote(k)}={shlex.quote(str(v))}"
                        changed = True
                        yield StringCommand(cmd)
                    else:
                        # Desired config (without type key)
                        desired = {k: str(v) for k, v in dev_config.items()}
                        # Current config (without type key, Incus always stores it)
                        current_without_type = {k: v for k, v in current_dev.items() if k != "type"}
                        # Remove+re-add if key sets differ (stale keys can conflict)
                        # or any value differs.
                        if desired != current_without_type:
                            changed = True
                            yield StringCommand(
                                f"incus profile device remove{project_flag} "
                                f"{shlex.quote(target)} {shlex.quote(dev_name)}"
                            )
                            effective_type = dev_type or current_dev.get("type", "none")
                            cmd = (
                                f"incus profile device add{project_flag} {shlex.quote(target)} "
                                f"{shlex.quote(dev_name)} {shlex.quote(effective_type)}"
                            )
                            for k, v in dev_config.items():
                                cmd += f" {shlex.quote(k)}={shlex.quote(str(v))}"
                            yield StringCommand(cmd)

            if not changed:
                host.noop(f"Incus profile {profile} exists and is up to date")
    else:
        if current_profile:
            yield StringCommand(f"incus profile delete{project_flag} {shlex.quote(target)}")
        else:
            host.noop(f"Incus profile {profile} does not exist")


@operation()
def instance(
    instance: str,
    image: str = "images:debian/13",
    profiles: list[str] | None = None,
    config: dict | None = None,
    devices: dict | None = None,
    vm: bool = False,
    present: bool = True,
    running: bool = True,
    wait_until_ready: bool = True,
    wait_timeout: int = 60,
    project: str | None = None,
    remote: str | None = None,
):
    """
    Manage Incus instances (containers/VMs).

    + instance: name of the instance
    + image: image to use for creation (e.g. images:debian/13). For VMs,
      use a ``/cloud`` variant (e.g. ``images:debian/13/cloud``) so the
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
      Useful when subsequent operations target the instance via
      ``@ssh/<host>/@incus/<instance>`` and would otherwise race against the boot sequence
      (default: ``True``).
    + wait_timeout: maximum seconds to wait when ``wait_until_ready`` is set (default: ``60``)
    + project: Incus project to scope the instance to (default: Incus default project)
    + remote: Incus remote to address, when not the local daemon. Qualifies the instance, never
      the image: an image prefix names the image server to pull from.
    """
    remote = resolve_remote(remote)
    project_flag = f" --project {shlex.quote(project)}" if project else ""
    target = qualify(instance, remote)

    instances = host.get_fact(IncusInstances, project=project, remote=remote)
    current_instance = instances.get(instance)

    def _wait_cmd() -> StringCommand:
        # Poll `incus exec` until it succeeds. Uses /bin/true so we don't depend on
        # any specific binary being present in the image. Every interpolated value is a shell
        # argument (or quoted text for echo), so a name cannot break out of the command.
        message = shlex.quote(f"timed out waiting for {instance} to become ready")
        # `wait_timeout` is typed int but quoted rather than coerced: a float still worked in
        # `seq`, and a hostile string fails as an argument instead of being truncated.
        timeout = shlex.quote(str(wait_timeout))
        return StringCommand(
            f"for i in $(seq 1 {timeout}); do "
            f"incus exec{project_flag} {shlex.quote(target)} -- true >/dev/null 2>&1 && exit 0; "
            f"sleep 1; "
            f"done; "
            f"echo {message} >&2; exit 1"
        )

    if present:
        if current_instance is None:
            cmd = f"incus launch{project_flag}"
            if vm:
                cmd += " --vm"
            cmd += f" {shlex.quote(image)} {shlex.quote(target)}"
            if profiles:
                for prof in profiles:
                    cmd += f" --profile {shlex.quote(prof)}"

            if config:
                for key, value in config.items():
                    cmd += f" --config {shlex.quote(key)}={shlex.quote(str(value))}"

            if devices:
                for dev_name, dev_config in devices.items():
                    parts = [f"{k}={v}" for k, v in dev_config.items()]
                    # `--device name,key=value,...` is one shell word: quoting protects it from
                    # the shell. Incus still splits the spec on its commas, so a device name or
                    # value cannot contain one; that is the CLI syntax, not a quoting gap.
                    spec = shlex.quote(f"{dev_name},{','.join(parts)}")
                    cmd += f" --device {spec}"

            yield StringCommand(cmd)
            if wait_until_ready and running:
                yield _wait_cmd()

        else:
            # Check state
            status = current_instance.get("status")
            started = False
            if running and status != "Running":
                yield StringCommand(f"incus start{project_flag} {shlex.quote(target)}")
                started = True
            elif not running and status == "Running":
                yield StringCommand(f"incus stop{project_flag} {shlex.quote(target)}")

            if wait_until_ready and running and started:
                yield _wait_cmd()

            # Config updates could be handled here
            host.noop(f"Incus instance {instance} exists")
    else:
        if current_instance:
            if current_instance.get("status") == "Running":
                yield StringCommand(f"incus stop{project_flag} {shlex.quote(target)} --force")
            yield StringCommand(f"incus delete{project_flag} {shlex.quote(target)}")
        else:
            host.noop(f"Incus instance {instance} does not exist")


def _pem_body(certificate: str) -> str:
    """
    Return the base64 payload of a PEM certificate.

    Normalising both sides is what makes the comparison mean "the same certificate": the API
    reports a full PEM document (headers, newlines) and we hold whatever the bundle stored, so the
    payload is the common denominator — and it says nothing about how Incus computes a fingerprint.

    + param certificate: PEM document, header and footer included.
    """
    lines = (line.strip() for line in certificate.strip().splitlines())
    return "".join(line for line in lines if line and not line.startswith("-----"))


def _add_certificate(
    certificate: str,
    name: str,
    restricted: bool,
    projects: tuple[str, ...],
    remote: str | None,
) -> StringCommand:
    """
    Build the ``config trust add-certificate`` command for one certificate.

    The certificate goes in over stdin — ``-`` reads it there — so it never appears in the
    command line, nor in the process list of the target. Every value is quoted: a PEM is
    several lines, and the shell would otherwise read each line as its own command.
    """
    command = StringCommand(
        "printf",
        "%s",
        QuoteString(certificate),
        "|",
        "incus",
        "config",
        "trust",
        "add-certificate",
        *remote_arg(remote),
        "-",
        "--name",
        QuoteString(name),
    )

    if restricted:
        command = StringCommand(command, "--restricted")
        if projects:
            command = StringCommand(command, "--projects", QuoteString(",".join(projects)))

    return command


@operation()
def config_trust(
    certificate: str,
    certificate_name: str,
    restricted: bool = True,
    projects: tuple[str, ...] = (),
    present: bool = True,
    remote: str | None = None,
):
    """
    Manage a trusted client certificate.

    Restricted certificates are confined to the projects they are given, which is how one client
    is kept out of another's instances. A certificate whose content, restriction or project list
    has changed is replaced: ``config trust edit`` wants an editor, and the fingerprint an
    existing entry is removed by changes with its content.

    + certificate: certificate to trust, PEM-encoded
    + certificate_name: name to register it under. Not ``name``, which pyinfra reserves for the
      operation's own label.
    + restricted: whether to confine the certificate to ``projects``
    + projects: projects a restricted certificate may access
    + present: whether the certificate should be trusted
    + remote: Incus remote to register it on, when not the local daemon
    """
    remote = resolve_remote(remote)

    certificates = host.get_fact(IncusCertificates, remote=remote)
    current = next((cert for cert in certificates if cert.get("name") == certificate_name), None)

    if not present:
        if current:
            yield StringCommand(
                "incus",
                "config",
                "trust",
                "remove",
                *remote_arg(remote),
                shlex.quote(str(current["fingerprint"])),
            )
        else:
            host.noop(f"Certificate {certificate_name} is not trusted")
        return

    if current is None:
        yield _add_certificate(certificate, certificate_name, restricted, projects, remote)
        return

    if (
        # Both sides normalised: Incus reports the certificate as a full PEM document, headers
        # and newlines included, while what this module holds is its payload. Comparing them raw
        # is never true, which turned every re-run into a removal followed by an addition.
        _pem_body(current.get("certificate") or "") == _pem_body(certificate)
        and bool(current.get("restricted")) == restricted
        and sorted(current.get("projects") or []) == sorted(projects)
    ):
        host.noop(f"Certificate {certificate_name} is trusted and up to date")
        return

    yield StringCommand(
        "incus",
        "config",
        "trust",
        "remove",
        *remote_arg(remote),
        shlex.quote(str(current["fingerprint"])),
    )
    yield _add_certificate(certificate, certificate_name, restricted, projects, remote)
