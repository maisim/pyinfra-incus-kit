from pyinfra.operations import server

# This example demonstrates how to run a command inside a local Incus container.
# Usage:
#   pyinfra @incus/my-container test_connection_local.py

server.shell(
    name="Check hostname inside container",
    commands=["hostname"],
)
