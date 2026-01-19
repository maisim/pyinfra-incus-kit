# Inventory for 04_app_full_stack_deploy.py
# Usage: pyinfra examples/04_app_full_stack_inventory.py examples/04_app_full_stack_deploy.py

# This inventory defines two hosts:
# 1. The Incus Server (here, localhost via @local connector)
# 2. The Application Container (nested inside Incus)

hosts = [
    # 1. The Incus Host (where we create the network, storage, container instance)
    (
        "@local",
        {
            "is_incus_host": True,
            # Helper data for the 'instance' operation
            # In a real scenario, you might have a list of instances to manage.
            # Here we map the logical container name "myphpmariadbapp" to its config on the host.
            "app_containers": {
                "myphpmariadbapp": {
                    "profile": "myphpmariadbapp-profile",
                    "image": "images:debian/trixie",
                    "network": "incusbr0",
                    "storage_pool": "default-pool",
                }
            },
            # Infrastructure Config
            "incus_networks": [
                {
                    "name": "incusbr0",
                    "config": {
                        "ipv4.address": "auto",
                        "ipv4.nat": "true",
                        "ipv6.address": "none",
                    },
                }
            ],
            "incus_storage_pools": [
                {
                    "name": "default-pool",
                    "driver": "dir",
                    "source": "/var/lib/incus/storage-pools/default-pool",
                }
            ],
            "incus_profiles": [
                {
                    "name": "myphpmariadbapp-profile",
                    "devices": {
                        "root": {
                            "type": "disk",
                            "pool": "default-pool",
                            "path": "/",
                        },
                        "eth0": {
                            "type": "nic",
                            "network": "incusbr0",
                            "name": "eth0",
                        },
                    },
                }
            ],
        },
    ),
    # 2. The Application Container (where we install LAMP)
    # The connector matches @incus/<remote>:<container>
    # Note: 'images:debian/trixie' is NOT defined here because it's used by the HOST to create the container.
    # However, app-specific config belongs here.
    (
        "@incus/myphpmariadbapp",
        {
            "is_app_container": True,
            # Config for the application provisioning
            "app_packages": [
                "curl",
                "git",
                "unzip",
                "apache2",
                "mariadb-server",
                "php",
                "php-cli",
                "php-common",
                "php-curl",
                "php-gd",
                "php-intl",
                "php-json",
                "php-mbstring",
                "php-mysql",
                "php-xml",
                "php-zip",
                "libapache2-mod-php",
            ],
            "app_db_name": "myphpmariadbapp",
            "app_db_user": "myphpmariadbapp",
            "app_db_pass": "secure_password_123",  # SECRET
        },
    ),
]
