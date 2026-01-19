from pyinfra.operations import apt, files, server

# This example demonstrates connecting to a container via an SSH tunnel (through the Incus host).
# Usage:
#   pyinfra @incus/ssh-host:container-name test_connection_ssh.py
#
# Prerequisite:
#   'ssh-host' must be accessible via SSH and have 'incus' installed.

# Verify we are running inside the container
server.shell(
    name="Check hostname",
    commands=["hostname"],
)

# Test package installation (verifies root/sudo access inside container)
apt.packages(
    name="Install curl",
    packages=["curl"],
    update=True,
)

# Test file upload through the tunnel
files.put(
    name="Upload this script to container",
    src=__file__,
    dest="/tmp/test_connection_ssh.py",
)

# Verify the file is effectively on the container filesystem
server.shell(
    name="Check uploaded file",
    commands=["ls -l /tmp/test_connection_ssh.py"],
)
