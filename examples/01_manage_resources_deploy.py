from pyinfra import host
from pyinfra_incus import operations

# Fetch configuration from inventory data (see 01_manage_resources_inventory.py)
# Fallback strings are provided just in case, but best practice is to define them in inventory.

net_name = host.data.get("incus_network", "example-net")
net_config = host.data.get(
    "incus_network_config",
    {
        "ipv4.address": "10.20.30.1/24",
        "ipv4.nat": "true",
        "ipv6.address": "none",
    },
)

# 1. Create a network
operations.network(
    name=f"Create network {net_name}",
    network=net_name,
    config=net_config,
)

pool_name = host.data.get("incus_storage_pool", "example-pool")
pool_driver = host.data.get("incus_storage_driver", "dir")
pool_source = host.data.get(
    "incus_storage_source", f"/var/lib/incus/storage-pools/{pool_name}"
)

# 2. Create a storage pool
operations.storage_pool(
    name=f"Create storage pool {pool_name}",
    pool=pool_name,
    driver=pool_driver,
    source=pool_source,
)

vol_name = host.data.get("incus_storage_volume", "example-vol")
vol_size = host.data.get("incus_storage_vol_size", "1GiB")

# 3. Create a custom storage volume
operations.storage_volume(
    name=f"Create storage volume {vol_name}",
    volume=vol_name,
    pool=pool_name,
    config={"size": vol_size},
)

profile_name = host.data.get("incus_profile", "example-profile")
profile_desc = host.data.get("incus_profile_desc", "Example profile created by pyinfra")
profile_config = host.data.get("incus_profile_config", {"limits.memory": "1GiB"})

# 4. Create a profile
operations.profile(
    name=f"Create profile {profile_name}",
    profile=profile_name,
    description=profile_desc,
    config=profile_config,
    devices={
        "eth0": {
            "type": "nic",
            "network": net_name,
            "name": "eth0",
        },
        "root": {
            "type": "disk",
            "pool": pool_name,
            "path": "/",
        },
    },
)

instance_name = host.data.get("incus_instance_name", "example-instance")
instance_image = host.data.get("incus_instance_image", "images:alpine/edge")

# 5. Launch an instance
operations.instance(
    name=f"Launch instance {instance_name}",
    instance=instance_name,
    image=instance_image,
    profiles=["default", profile_name],
    running=True,
)
