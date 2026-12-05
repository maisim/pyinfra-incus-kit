"""
Addressing another Incus server than the local one.

The incus CLI picks its server from the ``<remote>:`` prefix on the object it is given,
then from ``INCUS_REMOTE``, then from the client's configured default remote. Facts and
operations here emit the prefix, so a deploy file can drive a remote daemon from a machine
that holds nothing but the client — no daemon, no SSH.
"""

from __future__ import annotations

import os
import shlex


def qualify(name: str, remote: str | None) -> str:
    """
    Return ``<remote>:<name>``, or ``name`` unchanged when there is no remote to add.

    A name that already carries a remote (``"lx4:container"``) is left alone: the caller was
    explicit, and prefixing again would address a remote that does not exist.

    + param name: instance, project, pool, profile, network or image name.
    + param remote: remote to address it on, if any.
    """
    if not remote or ":" in name:
        return name

    return f"{remote}:{name}"


def remote_arg(remote: str | None) -> list[str]:
    """
    Return ``["<remote>:"]`` for the commands that take the server as their own argument.

    Listing commands (``incus list``, ``incus network list``, ``incus config trust list``) take a
    bare ``<remote>:`` rather than a prefix on an object name, and so does
    ``incus config trust add-certificate``.

    + param remote: remote to address, if any.
    """
    return [f"{shlex.quote(remote)}:"] if remote else []


def resolve_remote(remote: str | None = None) -> str | None:
    """
    Return the remote a fact or operation should address, or ``None`` for the default one.

    An explicit argument wins. Otherwise ``incus_remote`` from the host data, so a deploy running
    on a machine with only a client can name the server once, in its inventory. ``INCUS_REMOTE``
    comes last: the incus CLI reads it too, but naming the remote in the inventory is what makes
    the emitted commands readable and keeps one fact per remote.

    + param remote: remote given by the caller, if any.
    """
    if remote:
        return remote

    from pyinfra import host

    try:
        from_data = host.data.get("incus_remote")
    except (AttributeError, ValueError):
        # No host context: outside a deploy there is no inventory to read a remote from.
        from_data = None

    if from_data:
        return str(from_data)

    return os.environ.get("INCUS_REMOTE") or None
