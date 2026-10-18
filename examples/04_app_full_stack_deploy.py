from pyinfra import host
from pyinfra.operations import apt, mysql, server

from pyinfra_incus_kit import operations as incus_ops

# 1. Infrastructure Provisioning (runs on Incus Host)
if host.data.get("is_incus_host"):
    # Manage Networks
    for net in host.data.get("incus_networks", []):
        incus_ops.network(
            name=f"Ensure network {net['name']}",
            network=net["name"],
            config=net.get("config"),
        )

    # Manage Storage Pools
    for pool in host.data.get("incus_storage_pools", []):
        incus_ops.storage_pool(
            name=f"Ensure storage pool {pool['name']}",
            pool=pool["name"],
            driver=pool.get("driver", "dir"),
            source=pool.get("source"),
        )

    # Manage Profiles
    for profile in host.data.get("incus_profiles", []):
        incus_ops.profile(
            name=f"Ensure profile {profile['name']}",
            profile=profile["name"],
            devices=profile.get("devices"),
            config=profile.get("config"),
        )

    # Manage Containers (Entities)
    # The inventory defines which containers should define on this host
    containers = host.data.get("app_containers", {})
    for container_name, container_config in containers.items():
        incus_ops.instance(
            name=f"Ensure container {container_name} exists",
            instance=container_name,
            image=container_config.get("image"),
            profiles=["default", container_config.get("profile")],
            running=True,
        )

# 2. Application Configuration (runs inside the Container)
if host.data.get("is_app_container"):
    # Install dependencies defined in inventory
    packages = host.data.get("app_packages", [])
    if packages:
        apt.packages(
            name="Install application prerequisites",
            packages=packages,
            update=True,
        )

    # Database Configuration
    db_name = host.data.get("app_db_name")
    db_user = host.data.get("app_db_user")
    db_pass = host.data.get("app_db_pass")

    if db_name and db_user:
        # Service Management
        server.service(
            name="Ensure MariaDB is running",
            service="mariadb",
            running=True,
            enabled=True,
        )

        mysql.database(
            name=f"Create database {db_name}",
            database=db_name,
            user="root",
        )

        mysql.user(
            name=f"Create DB user {db_user}",
            user=db_user,
            password=db_pass,
            privileges=[f"{db_name}.*"],
            mysql_user="root",
        )

    # Web Server Management
    server.service(
        name="Ensure Apache is running",
        service="apache2",
        running=True,
        enabled=True,
    )
