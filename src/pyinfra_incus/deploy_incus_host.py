from __future__ import annotations

import shlex

from pyinfra import host
from pyinfra.api.deploy import deploy
from pyinfra.api.exceptions import DeployError
from pyinfra.facts.server import OsRelease
from pyinfra.operations import apt, server, systemd

from pyinfra_incus import operations as incus_ops

DEFAULT = {
    "incus_config": {
        "networks": {
            "name": "default",
            "type": "bridge",
            "config": {"ipv4.address": "auto", "ipv6.address": "none"},
        }
    },
    # https://linuxcontainers.org/incus/docs/main/reference/server_settings/#etc-security-limits-conf
    "limits_config": [
        {
            "domain": "*",
            "limit_type": "soft",
            "item": "nofile",
            "value": "1048576",
            "description": "Maximum number of open files ( * - soft)",
        },
        {
            "domain": "*",
            "limit_type": "hard",
            "item": "nofile",
            "value": "1048576",
            "description": "Maximum number of open files ( * - hard)",
        },
        {
            "domain": "root",
            "limit_type": "soft",
            "item": "nofile",
            "value": "1048576",
            "description": "Maximum number of open files (root - soft)",
        },
        {
            "domain": "root",
            "limit_type": "hard",
            "item": "nofile",
            "value": "1048576",
            "description": "Maximum number of open files (root - hard)",
        },
        {
            "domain": "*",
            "limit_type": "soft",
            "item": "memlock",
            "value": "unlimited",
            "description": "Maximum locked-in-memory address space (KB) ( * - soft)",
        },
        {
            "domain": "*",
            "limit_type": "hard",
            "item": "memlock",
            "value": "unlimited",
            "description": "Maximum locked-in-memory address space (KB) ( * - hard)",
        },
        {
            "domain": "root",
            "limit_type": "soft",
            "item": "memlock",
            "value": "unlimited",
            "description": (
                "Maximum locked-in-memory address space (KB), "
                "only need with bpf syscall supervision (root - soft)"
            ),
        },
        {
            "domain": "root",
            "limit_type": "hard",
            "item": "memlock",
            "value": "unlimited",
            "description": (
                "Maximum locked-in-memory address space (KB), "
                "only need with bpf syscall supervision (root - hard)"
            ),
        },
    ],
    "sysctl_config": {
        "fs.aio-max-nr": 524288,
        "fs.inotify.max_queued_events": 1048576,
        "fs.inotify.max_user_instances": 1048576,
        "fs.inotify.max_user_watches": 1048576,
        "kernel.dmesg_restrict": 1,
        "kernel.keys.maxbytes": 2000000,
        "kernel.keys.maxkeys": 2000,
        "net.core.bpf_jit_limit": 1000000000,
        "net.ipv4.neigh.default.gc_thresh3": 8192,
        "net.ipv6.neigh.default.gc_thresh3": 8192,
        "vm.max_map_count": 262144,
    },
}


def _ensure_supported_host() -> dict[str, str]:
    os_release = host.get_fact(OsRelease)
    if os_release["id"] != "debian":
        raise DeployError(
            "This Incus deployment is only supported on Debian based systems"
        )

    return os_release


def _apt_install(codename: str):
    """
    Install and configure APT packages required for Incus host deployment.

    This function performs the following operations:
    1. Installs minimal packages (curl, gpg) with APT cache update
    2. Retrieves the Debian codename from the system
    3. Configures the base Debian repository
    4. Installs HTTPS-related APT dependencies if the repository configuration changed
    5. Installs Incus and ZFS-related packages

    The function assumes a Debian-based system and uses pyinfra's APT module
    to manage package installation and repository configuration.
    """
    apt.packages(
        name="Install bare minimum packages",
        packages=["curl", "gpg"],
        update=True,
    )

    add_base_repo = apt.repo(
        name="Configure base apt repo",
        src=f"deb http://deb.debian.org/debian {codename} main contrib non-free",
    )

    apt.packages(
        name="Install apt requirements to use HTTPS",
        packages=["apt-transport-https", "ca-certificates", "curl"],
        update=add_base_repo.changed,
    )

    apt.packages(
        name="Install required Incus packages via apt",
        packages=[
            "incus",
            "zfsutils-linux",
            "zfs-dkms",
            "linux-headers-amd64",
            "gdisk",
            "dnsmasq-base",
        ],
    )


def _configure_locales():
    server.locale(name="Set locale to en_US.UTF-8", locale="en_US.UTF-8")
    server.locale(name="Ensure locale fr_FR.UTF-8 is available", locale="fr_FR.UTF-8")


def _configure_admin_users():
    public_keys = []
    default_ssh_key = host.data.get("default_ssh_key")
    if default_ssh_key:
        public_keys.append(default_ssh_key)

    for user in host.data.get("incus_admin_users", []):
        user_kwargs = {
            "name": f"Create user {user} and add it to incus-admin group",
            "user": user,
            "shell": "/bin/bash",
            "groups": ["incus-admin", "users"],
            "create_home": True,
        }
        if public_keys:
            user_kwargs["public_keys"] = public_keys

        server.user(**user_kwargs)


def _configure_security_limits():
    for limit_config in host.data.get("limits_config", []):
        server.security_limit(
            name=f"Set {limit_config['item']} limit for {limit_config['domain']}",
            domain=limit_config["domain"],
            limit_type=limit_config["limit_type"],
            item=limit_config["item"],
            value=limit_config["value"],
        )


def _configure_sysctl():
    for key, value in host.data.get("sysctl_config", {}).items():
        server.sysctl(
            name=f"Set sysctl value for {key}",
            key=key,
            value=value,
            persist=True,
        )


def _build_zpool_create_command(
    pool_name: str,
    vdev: str,
    pool_options: dict[str, object],
    dataset_options: dict[str, object],
) -> str:
    command_parts = ["zpool", "create", "-f"]

    for key, value in sorted(pool_options.items()):
        command_parts.extend(["-o", shlex.quote(f"{key}={value}")])

    for key, value in sorted(dataset_options.items()):
        command_parts.extend(["-O", shlex.quote(f"{key}={value}")])

    command_parts.extend(
        ["-O", "mountpoint=none", shlex.quote(pool_name), shlex.quote(vdev)]
    )
    return " ".join(command_parts)


@deploy("Configure Incus host base", data_defaults=DEFAULT)
def deploy_incus_host_base():
    os_release = _ensure_supported_host()

    _configure_locales()
    _apt_install(os_release["version_codename"])
    _configure_admin_users()
    _configure_security_limits()
    _configure_sysctl()


@deploy("Configure Incus host storage", data_defaults=DEFAULT)
def deploy_incus_host_storage():
    _ensure_supported_host()

    pool_name = host.data.get("zfs_pool_name")
    vdev = host.data.get("zfs_vdev")
    if not pool_name or not vdev:
        host.noop("No ZFS-backed Incus storage requested")
        return

    server.modprobe(
        name="Load ZFS kernel module",
        module="zfs",
    )

    create_pool_command = _build_zpool_create_command(
        pool_name=pool_name,
        vdev=vdev,
        pool_options=host.data.get("zfs_pool_options", {}),
        dataset_options=host.data.get("zfs_dataset_options", {}),
    )
    server.shell(
        name=f"Create ZFS pool {pool_name} if not exists",
        commands=f"zpool list {shlex.quote(pool_name)} 2>/dev/null || {create_pool_command}",
    )

    incus_ops.storage_pool(
        name=f"Configure Incus storage pool {pool_name} (zfs)",
        pool=pool_name,
        driver="zfs",
        source=pool_name,
    )

    incus_ops.profile(
        name=f"Set default profile root device to pool {pool_name}",
        profile="default",
        devices={
            "root": {"type": "disk", "path": "/", "pool": pool_name},
        },
    )


@deploy("Configure Incus host networks", data_defaults=DEFAULT)
def deploy_incus_host_networks():
    _ensure_supported_host()

    networks = host.data.get("incus_networks", [])
    if not networks:
        host.noop("No additional Incus networks requested")
        return

    for network_config in networks:
        network_name = network_config["name"]
        incus_ops.network(
            name=f"Configure Incus network {network_name}",
            network=network_name,
            config=network_config.get("config", {}),
        )

        if network_config.get("set_as_default_nic"):
            incus_ops.profile(
                name=f"Set default profile eth0 to {network_name}",
                profile="default",
                devices={
                    "eth0": {
                        "type": "nic",
                        "nictype": "bridged",
                        "parent": network_name,
                        "name": "eth0",
                    },
                },
            )


@deploy("Configure Incus service", data_defaults=DEFAULT)
def deploy_incus_service():
    _ensure_supported_host()

    systemd.service(
        name="Enable and start incus service",
        service="incus",
        running=True,
        enabled=True,
    )


@deploy("Install Incus", data_defaults=DEFAULT)
def deploy_incus(config=None):
    deploy_incus_host_base()
    deploy_incus_host_storage()
    deploy_incus_host_networks()
    deploy_incus_service()
