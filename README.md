# pyinfra-incus-kit

> **⚠️ ALPHA RELEASE**: This project is currently in the **Alpha** stage. The API, operation arguments, and features are subject to change at any time without backward compatibility. Do not use in production environments.

> **Packaging status**: this repository is the source of truth and is public. Install the latest
> release from PyPI; while the project is alpha, pin the version you use.

[![CI](https://github.com/maisim/pyinfra-incus-kit/actions/workflows/python-publish.yml/badge.svg)](https://github.com/maisim/pyinfra-incus-kit/actions/workflows/python-publish.yml)
[![PyPI](https://img.shields.io/pypi/v/pyinfra-incus-kit)](https://pypi.org/project/pyinfra-incus-kit/)
[![Python versions](https://img.shields.io/pypi/pyversions/pyinfra-incus-kit)](https://pypi.org/project/pyinfra-incus-kit/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**pyinfra-incus-kit** provides connectors, operations, and facts to manage **Linux Containers (Incus / LXC)** using [pyinfra](https://pyinfra.com/).

It also includes a deploy script to **install and configure the Incus server** itself on Debian-based hosts.

## Features

- **Connectors**:
  - `@incus/instance`: Connect to local or remote Incus instances via `incus exec`.
  - `@ssh/host/@incus/instance`: Chain through a remote host, running `incus` there instead of locally (requires the pyinfra fork; see below).
  - `@lxc/instance`: Legacy LXC support.
- **Operations**: Manage Incus resources idempotently:
  - Networks
  - Storage Pools & Volumes
  - Profiles
  - Instances (Containers/VMs)
  - Trusted client certificates, restricted to projects
- **Facts**: Query the state of Incus resources, and of the server itself.
- **Deploy**: Install Incus server on a Debian host.

## Requirements

- Python 3.11–3.14 on the controller, and `pyinfra>=3.11,<4`.
- The `incus` CLI configured on the controller for `@incus` and `@lxc`.
- For `deploy_incus`: a Debian 13 host with root or sudo access.
- For `@ssh/.../@incus/...` chaining: the interim pyinfra fork (see below); public pyinfra 3.11
  has no `@chain` connector yet.

## Installation

```bash
pip install pyinfra-incus-kit
# or
uv add pyinfra-incus-kit
```

The PyPI name `pyinfra-incus` belongs to an unrelated project; install `pyinfra-incus-kit`.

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

#### Remote instances over SSH (requires the pyinfra fork)

Public pyinfra 3.11 has no `@chain` connector, so this syntax is not available out of the box. The
package itself runs on public pyinfra; only this feature needs the interim fork
([pyinfra-dev/pyinfra#1780](https://github.com/pyinfra-dev/pyinfra/pull/1780)).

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

> **Before pyinfra releases the chain connector**: upstream pyinfra has no `@chain` yet
> ([pyinfra-dev/pyinfra#1780](https://github.com/pyinfra-dev/pyinfra/pull/1780)). Until it does,
> install the fork wheel before this project:
>
> ```bash
> pip install https://github.com/maisim/pyinfra/releases/download/v3.11.2.post1/pyinfra-3.11.2.post1-py3-none-any.whl
> ```
>
> The wheel carries the same distribution name as pyinfra, so it replaces the upstream package.
> Remove it and install upstream pyinfra normally once #1780 ships. `uv` users can add the same
> URL as the `pyinfra` source in their project.

#### A remote daemon without SSH

Facts and operations address another server too, taking the remote from the host data - or from
`INCUS_REMOTE`, which the incus CLI reads as well. A deploy file then runs unchanged on a machine
that holds nothing but the client, with no daemon and no SSH:

```bash
pyinfra --data incus_remote=my-remote --data incus_project=myproject @local deploy.py
```

Every command is emitted as `incus ... my-remote:...`, so the remote is visible in the log. The
connector is the one exception: it reads the remote from its own data and never from the
inventory, so a chain layer cannot be redirected at a second server by host data.

### 2. Operations (Manage Resources)

You can define your infrastructure (Networks, Profiles, Containers) using Python operations.

```python
from pyinfra_incus_kit import operations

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

# Trust a client certificate, confined to one project
operations.config_trust(
    name="Trust the tenant certificate",
    certificate=open("tenant.crt").read(),
    certificate_name="myproject-ci",
    restricted=True,
    projects=("myproject",),
)
```

`config_trust` replaces an entry whose certificate, restriction or project list has changed,
since `config trust edit` wants an editor and the fingerprint an entry is removed by changes with
its content. The certificate goes in over stdin, so it never appears in a process list.

See [examples/](examples/) for complete scenarios.

### 3. Deploy (Install Incus Server)

To install the Incus server on a host (Debian only supported currently):

```python
from pyinfra import host
from pyinfra_incus_kit.deploy_incus_host import deploy_incus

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

# For Connectors, Facts and Operations
incus_project = "myproject"  # Target a specific Incus project (default: the daemon's default)
incus_remote = "my-remote"  # Server to address, when it is not the local daemon
```

`incus_remote` reaches a connector only through the target name (`@incus/my-remote:my-container`)
or its connector data; facts and operations read it from the host data, then from `INCUS_REMOTE`.

## Development

See [examples/](examples/) for test scripts and use cases.

```bash
uv sync --group dev
uv run pytest -q
uv run mypy --config-file=pyproject.toml src
uv run prek run --all-files
uv build
uvx twine check dist/*
```

The integration tests (real `incus` daemon) skip when the CLI is absent; run them with
`uv run pytest -m integration` on a host that has it.

## Links

- [Repository](https://github.com/maisim/pyinfra-incus-kit)
- [Issues](https://github.com/maisim/pyinfra-incus-kit/issues)
- [PyPI](https://pypi.org/project/pyinfra-incus-kit/)

## License

MIT. See [LICENSE](LICENSE).
