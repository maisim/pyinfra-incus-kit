# Inventory for 01_manage_resources_deploy.py
# Usage: pyinfra examples/01_manage_resources_inventory.py examples/01_manage_resources_deploy.py

# We target the local machine to manage Incus resources (networks, profiles, etc.)
# because the Incus client CLI is running locally.
hosts = [
    (
        "@local",
        {
            # Network Configuration
            "incus_network": "example-net",
            "incus_network_config": {
                "ipv4.address": "10.20.30.1/24",
                "ipv4.nat": "true",
                "ipv6.address": "none",
            },
            # Storage Configuration
            "incus_storage_pool": "example-pool",
            "incus_storage_driver": "dir",
            "incus_storage_source": "/var/lib/incus/storage-pools/example-pool",
            "incus_storage_volume": "example-vol",
            "incus_storage_vol_size": "1GiB",
            # Profile Configuration
            "incus_profile": "example-profile",
            "incus_profile_desc": "Example profile created by pyinfra (inventory)",
            "incus_profile_config": {"limits.memory": "1GiB"},
            # Instance Configuration
            "incus_instance_name": "example-instance",
            "incus_instance_image": "images:alpine/edge",
        },
    )
]
