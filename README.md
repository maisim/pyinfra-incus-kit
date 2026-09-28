# pyinfra-incus

> **⚠️ ALPHA RELEASE**: This project is currently in the **Alpha** stage. The API, operation arguments, and features are subject to change at any time without backward compatibility. Do not use in production environments.

**pyinfra-incus** provides connectors, operations, and facts to manage **Linux Containers (Incus / LXC)** using [pyinfra](https://pyinfra.com/).

It also includes a deploy script to **install and configure the Incus server** itself on Debian-based hosts.

## Features

- **Connectors**:
  - `@incus/instance`: Connect to local or remote Incus instances via `incus exec`.
  - `@ssh/host/@incus/instance`: Chain through a remote host, running `incus` there instead of locally.
  - `@lxc/instance`: Legacy LXC support.
- **Operations**: Manage Incus resources idempotently:
  - Networks
  - Storage Pools & Volumes
  - Profiles
  - Instances (Containers/VMs)
- **Facts**: Query the state of Incus resources.
- **Deploy**: Install Incus server on a Debian host.

## Installation

```bash
pip install pyinfra-incus
# or
uv add pyinfra-incus
```

## Usage

### 1. Connectors

#### Local Incus Client

If you have the `incus` CLI installed locally and configured (remotes, certificates):

```bash
# Connect to a local instance
pyinfra @incus/my-container exec -- hostname

# Connect to a remote instance (configured in `incus remote list`)
pyinfra @incus/my-remote:my-container exec -- hostname

# Run on ALL instances of the local daemon
pyinfra @incus --limit 5 exec -- hostname

# Run on ALL instances of one remote
pyinfra @incus/my-remote: --limit 5 exec -- hostname
```

#### Remote instances over SSH

If you want to manage containers on a remote server **without** exposing the Incus API or installing the client locally, use `@incus` as an inner layer of the `@chain` connector - it then runs on the remote host rather than locally:

```bash
# Syntax: @ssh/<ssh-host>/@incus/<instance-name>
# pyinfra will SSH to <ssh-host> and run `incus exec <instance-name>` there.
pyinfra @ssh/192.168.1.50/@incus/my-container exec -- hostname
```

A chain segment is a host, not a URL, and both layers share that host's data - so the SSH user
and the project are passed as data rather than written into the target:

```bash
pyinfra \
  --data ssh_user=myuser \
  --data incus_project=myproject \
  @ssh/192.168.1.50/@incus/my-container exec -- hostname
```

An `~/.ssh/config` entry for the host works too, and keeps the command short:

```bash
pyinfra @ssh/myserver/@incus/my-container exec -- hostname
```

### 2. Operations (Manage Resources)

You can define your infrastructure (Networks, Profiles, Containers) using Python operations.

```python
from pyinfra_incus import operations

# Create a network
operations.network(
    name="Ensure network incusbr0",
    network="incusbr0",
    config={
        "ipv4.address": "auto",
        "ipv4.nat": "true",
    },
)

# Create a profile
operations.profile(
    name="Ensure web-profile",
    profile="web-profile",
    devices={
        "root": {
            "type": "disk",
            "pool": "default",
            "path": "/",
        },
        "eth0": {
            "type": "nic",
            "network": "incusbr0",
            "name": "eth0",
        },
    },
)

# Launch a container
operations.instance(
    name="Ensure my-container exists",
    instance="my-container",
    image="images:debian/13",
    profiles=["default", "web-profile"],
    running=True,
)
```

See [examples/](examples/) for complete scenarios.

### 3. Deploy (Install Incus Server)

To install the Incus server on a host (Debian only supported currently):

```python
from pyinfra import host
from pyinfra_incus.deploy_incus_host import deploy_incus

# This will install Incus, configure users, limits, and basic sysctl
deploy_incus()
```

## Inventory Data

You can configure the behavior via host data (in `inventory.py` or group data):

```python
# For the Install Deploy
incus_config = {
    "networks": {...},  # Default network config
}
limits_config = [...]  # Security limits
sysctl_config = {...}  # Kernel parameters

# For Connectors
incus_project = "myproject"  # Target a specific Incus project (default: the daemon's default)
incus_remote = "my-remote"  # Remote to prefix the instance with, when it is not in its name
```

## Development

See [examples/](examples/) for test scripts and use cases.

```bash
# Run tests
uv run pytest

# Run type checking
uv run mypy src/
```
