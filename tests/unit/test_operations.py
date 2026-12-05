import importlib
import inspect
import json
import os
from unittest.mock import patch

import pytest
from pyinfra.api.arguments import all_global_arguments

from pyinfra_incus_kit import operations

from .util import FakeHost, FakeState, parse_value


# Helper to locate the test_data directory
def get_operation_tests():
    base_dir = os.path.dirname(__file__)
    data_dir = os.path.abspath(os.path.join(base_dir, "..", "test_data", "operations"))

    tests = []
    if not os.path.exists(data_dir):
        return []

    for op_name in os.listdir(data_dir):
        op_dir = os.path.join(data_dir, op_name)
        if not os.path.isdir(op_dir):
            continue

        for filename in os.listdir(op_dir):
            if filename.endswith(".json"):
                tests.append((op_name, filename, os.path.join(op_dir, filename)))
    return tests


@pytest.mark.parametrize("op_name, filename, data_file", get_operation_tests())
def test_operation_generation(op_name, filename, data_file):
    with open(data_file) as f:
        data = json.load(f)

    # 1. Prepare Fake State & Host
    state = FakeState()
    host = FakeHost()

    # Load facts into a dict for lookup
    # Structure: "FactClassName": data
    facts_db = data.get("facts", {})
    host.facts = facts_db

    # 2. Define the get_fact side effect
    def side_effect_get_fact(name_or_cls, **kwargs):
        # Determine fact name (string)
        if hasattr(name_or_cls, "__name__"):
            fact_name = name_or_cls.__name__
        else:
            fact_name = str(name_or_cls)

        # print(f"DEBUG: get_fact request: {fact_name} | kwargs: {kwargs}")

        if fact_name in host.facts:
            fact_data = host.facts[fact_name]

            # Case A: Simple list/value (no args)
            # JSON: "IncusNetworks": [...]
            if not isinstance(fact_data, dict):
                res = parse_value(fact_data)
                # print(f"DEBUG: Returning list fact: {res}")
                return res

            # Case B: Dict with args mapping
            # JSON: "SomeFact": { "arg=val": ..., None: ... }

            # 1. Try exact kwarg match
            # We construct a key like "arg1=val1" to look up in the dict.
            # This is a naive implementation matching what we put in JSON manually.
            # pyinfra facts usually take *args, **kwargs.

            # If no kwargs provided, look for default
            if not kwargs and None in fact_data:
                return parse_value(fact_data[None])

            if not kwargs and "null" in fact_data:
                return parse_value(fact_data["null"])

            # Try to match kwargs against keys
            if kwargs:
                for key, val in fact_data.items():
                    if key is None or key == "null":
                        continue
                    # key is string "arg=val,arg2=val2"
                    # We check if all kwargs matches
                    # This is a bit weak but sufficient for basic tests
                    match = True
                    for k, v in kwargs.items():
                        if f"{k}={v}" not in key and f"{k}='{v}'" not in key:
                            match = False
                            break
                    if match:
                        return parse_value(val)

            # Case C: Fallback - if the dict itself IS the data (e.g. dict of items)
            # This is ambiguous. Ideally tests should structure facts carefully.
            # For now assume if no arg match found, return the whole dict?
            # Or return None?
            # Let's return the whole dict as fallback, hoping it's what was meant.
            return parse_value(fact_data)

        # print(f"DEBUG: Fact {fact_name} not found in DB keys: {list(host.facts.keys())}")
        return None  # Fact not found

    # Configure the mock
    host.get_fact.side_effect = side_effect_get_fact

    print(f"DEBUG: Host facts DB keys: {list(host.facts.keys())}")

    # Patch the global context (pyinfra.context.state/host)
    # AND patch the 'host' imported in the module we are testing
    with patch("pyinfra.context.state", state), patch("pyinfra.context.host", host):
        # Determine module/func
        try:
            if "." in op_name:
                module_name, func_name = op_name.rsplit(".", 1)
                module = importlib.import_module(module_name)
                op_func = getattr(module, func_name)
            else:
                module = importlib.import_module("pyinfra_incus_kit.operations")
                op_func = getattr(module, op_name)
        except (ImportError, AttributeError):
            pytest.fail(f"Could not import operation {op_name}")

        op_kwargs = data.get("kwargs", {})

        # IMPORTANT: Patch the 'host' object inside the module itself
        # This ensures 'host.get_fact' calls OUR mock, not the global proxy
        with patch.object(module, "host", host):
            op_func(**op_kwargs)

            # 4. Collect Commands
            if host not in state.ops or len(state.ops[host]) == 0:
                commands = []
            else:
                # Get the last operation hash
                op_hash = list(state.ops[host].keys())[-1]
                op_data = state.ops[host][op_hash]
                commands = list(op_data.command_generator())

    # 5. Assertions
    expected_commands = data.get("commands", [])

    # Debug info if assertion fails
    if len(commands) != len(expected_commands):
        print(f"\nCommand count mismatch for {filename}:")
        print(f"Expected: {expected_commands}")
        print(f"Got: {[cmd.get_raw_value() if hasattr(cmd, 'get_raw_value') else str(cmd) for cmd in commands]}")

    assert len(commands) == len(expected_commands)

    for i, cmd in enumerate(commands):
        cmd_str = cmd.get_raw_value() if hasattr(cmd, "get_raw_value") else str(cmd)
        target = expected_commands[i]
        assert cmd_str == target


def test_no_operation_shadows_a_pyinfra_argument():
    # pyinfra consumes "name" for the operation's own label before calling the function, so a
    # parameter of that name would silently never receive its value.
    reserved = {key for key, _ in all_global_arguments()}

    for attribute, value in vars(operations).items():
        if not hasattr(value, "__wrapped__"):
            continue

        parameters = set(inspect.signature(value.__wrapped__).parameters)
        assert not parameters & reserved, f"{attribute} shadows a pyinfra argument"


def test_a_trusted_certificate_is_left_alone():
    """
    The path that matters on a re-run: nothing to do.

    Incus reports the certificate as a full PEM document while this module compares
    payloads, so a raw equality test is never true — the certificate was removed and re-
    added on every run, a window with no trust and a change report that said nothing.
    """
    certificate = "-----BEGIN CERTIFICATE-----\nQUJD\n-----END CERTIFICATE-----"
    host = FakeHost()
    host.get_fact.side_effect = lambda *args, **kwargs: [
        {
            "name": "tenant-ci",
            "fingerprint": "abc",
            "restricted": True,
            "projects": ["tenant"],
            "certificate": certificate,
        }
    ]

    with patch.object(operations, "host", host):
        commands = [
            str(command)
            for command in operations.config_trust.__wrapped__(
                certificate=certificate,
                certificate_name="tenant-ci",
                projects=("tenant",),
            )
        ]

    assert commands == []


def test_a_certificate_reaches_the_shell_as_one_argument():
    # A PEM is several lines: unquoted, the shell would run each of them as its own command.
    certificate = "-----BEGIN CERTIFICATE-----\nQUJD\n-----END CERTIFICATE-----"
    host = FakeHost()
    host.get_fact.side_effect = lambda *args, **kwargs: []

    with patch.object(operations, "host", host):
        commands = [
            str(command)
            for command in operations.config_trust.__wrapped__(certificate=certificate, certificate_name="tenant-ci")
        ]

    assert commands[0].startswith("printf %s '-----BEGIN CERTIFICATE-----\n")
    assert commands[0].endswith("--name tenant-ci --restricted")


# ── Shell quoting ───────────────────────────────────────────────────────


def _commands(operation, **kwargs):
    host = FakeHost()
    host.get_fact.side_effect = lambda *args, **kw: {}

    with patch.object(operations, "host", host):
        return [
            command.get_raw_value() if hasattr(command, "get_raw_value") else str(command)
            for command in operation.__wrapped__(**kwargs)
        ]


def test_an_instance_name_reaches_the_shell_as_one_word():
    assert _commands(operations.instance, instance="acme;id", wait_until_ready=False) == [
        "incus launch images:debian/13 'acme;id'"
    ]


def test_a_remote_qualified_instance_is_quoted_as_one_word():
    assert _commands(operations.instance, instance="acme;id", remote="lx4", wait_until_ready=False) == [
        "incus launch images:debian/13 'lx4:acme;id'"
    ]


def test_instance_stop_and_delete_quote_the_name():
    host = FakeHost()
    host.get_fact.side_effect = lambda *args, **kw: {"acme;id": {"status": "Running"}}

    with patch.object(operations, "host", host):
        commands = [
            command.get_raw_value() for command in operations.instance.__wrapped__(instance="acme;id", present=False)
        ]

    assert commands == ["incus stop 'acme;id' --force", "incus delete 'acme;id'"]


def test_the_wait_message_cannot_execute_the_instance_name():
    commands = _commands(operations.instance, instance="acme$(id)")

    assert commands[0] == "incus launch images:debian/13 'acme$(id)'"
    assert "incus exec 'acme$(id)'" in commands[1]
    assert "echo 'timed out waiting for acme$(id) to become ready'" in commands[1]


def test_project_and_storage_names_are_quoted():
    assert _commands(operations.project, project="acme;id") == ["incus project create 'acme;id'"]
    assert _commands(operations.storage_pool, pool="acme;id", driver="dir") == ["incus storage create 'acme;id' dir"]


def test_network_names_and_config_are_quoted():
    assert _commands(operations.network, network="acme;id", config={"limits;id": "x;y"}) == [
        "incus network create 'acme;id' 'limits;id'='x;y'"
    ]


def test_storage_volume_names_are_quoted():
    assert _commands(operations.storage_volume, volume="vol;id", pool="pool;id") == [
        "incus storage volume create 'pool;id' 'vol;id'"
    ]


def test_profile_and_device_names_are_quoted():
    commands = _commands(
        operations.profile,
        profile="prof;id",
        devices={"dev;id": {"type": "disk", "path": "/mnt;x"}},
    )

    assert commands == [
        "incus profile create 'prof;id'",
        "incus profile device add 'prof;id' 'dev;id' disk path='/mnt;x'",
    ]


def test_instance_config_keys_are_quoted():
    assert _commands(
        operations.instance,
        instance="acme",
        config={"limits;id": "1"},
        wait_until_ready=False,
    ) == ["incus launch images:debian/13 acme --config 'limits;id'=1"]


def test_a_remote_with_metacharacters_is_quoted():
    assert _commands(operations.instance, instance="acme", remote="lx;id", wait_until_ready=False) == [
        "incus launch images:debian/13 'lx;id:acme'"
    ]


def test_the_removed_certificate_fingerprint_is_quoted():
    host = FakeHost()
    host.get_fact.side_effect = lambda *args, **kw: [{"name": "tenant-ci", "fingerprint": "abc;id"}]

    with patch.object(operations, "host", host):
        commands = [
            str(command)
            for command in operations.config_trust.__wrapped__(
                certificate="-----BEGIN CERTIFICATE-----\nQUJD\n-----END CERTIFICATE-----",
                certificate_name="tenant-ci",
                present=False,
            )
        ]

    assert commands == ["incus config trust remove 'abc;id'"]


def test_a_fractional_timeout_keeps_its_value():
    commands = _commands(operations.instance, instance="acme", wait_timeout=1.5)

    assert "$(seq 1 1.5)" in commands[1]
