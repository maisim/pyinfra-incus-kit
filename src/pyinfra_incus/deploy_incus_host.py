from pyinfra import host
from pyinfra.api.deploy import deploy
from pyinfra.api.exceptions import DeployError
from pyinfra.facts.server import OsRelease
from pyinfra.operations import apt, server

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


def _apt_install():
    apt.packages(
        name="Install bare minimum packages",
        packages=["curl", "gpg"],
        update=True,
    )

    codename = host.get_fact(OsRelease)["version_codename"]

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
        name="Install Incus via apt",
        packages=["incus", "zfsutils-linux", "gdisk", "dnsmasq-base"],
    )


@deploy("Install Incus", data_defaults=DEFAULT)
def deploy_incus(config=None):
    if host.get_fact(OsRelease)["id"] != "debian":
        raise DeployError(
            "This Incus deployment is only supported on Debian based systems"
        )

    server.locale(name="Set locale to en_US.UTF-8", locale="en_US.UTF-8")
    server.locale(name="Ensure locale fr_FR.UTF-8 is available", locale="fr_FR.UTF-8")
    _apt_install()
    for user in host.data.incus_admin_users:
        server.user(
            name=f"Create user {user} and add it to incus-admin group",
            user=user,
            shell="/bin/bash",
            groups=["incus-admin", "users"],
            public_keys=[host.data.default_ssh_key],
            create_home=True,
        )

    # Set security limits
    for config in host.data.limits_config:
        server.security_limit(
            name=f"Set {config['item']} limit for {config['domain']}",
            domain=config["domain"],
            limit_type=config["limit_type"],
            item=config["item"],
            value=config["value"],
        )

    # Set sysctl values
    for key, value in host.data.sysctl_config.items():
        server.sysctl(
            name=f"Set sysctl value for {key}", key=key, value=value, persist=True
        )
