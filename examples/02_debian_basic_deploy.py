from pyinfra_incus_kit import operations

# 1. Ensure storage pool exists
operations.storage_pool(
    name="Create storage pool",
    pool="default-pool",
    driver="dir",
    source="/var/lib/incus/storage-pools/default-pool",
)

# 2. Ensure network exists
operations.network(
    name="Create network",
    network="incusbr0",
    config={
        "ipv4.address": "auto",
        "ipv4.nat": "true",
        "ipv6.address": "none",
    },
)

# 3. Create a profile with root disk and nic
operations.profile(
    name="Create debian profile",
    profile="debian-profile",
    devices={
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
)

# 4. Launch the container
operations.instance(
    name="Create debian container",
    instance="debian-test",
    image="images:debian/13",
    profiles=["default", "debian-profile"],
    running=True,
)
