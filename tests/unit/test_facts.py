import importlib
import json
import os

import pytest

from pyinfra_incus_kit import facts as facts_module

from .util import FakeHost, FakeState, parse_value


def get_fact_tests():
    # Helper to locate the test_data directory relative to this file
    base_dir = os.path.dirname(__file__)
    data_dir = os.path.abspath(os.path.join(base_dir, "..", "test_data", "facts"))

    tests = []
    if not os.path.exists(data_dir):
        return []

    for fact_name in os.listdir(data_dir):
        fact_dir = os.path.join(data_dir, fact_name)
        if not os.path.isdir(fact_dir):
            continue

        for filename in os.listdir(fact_dir):
            if filename.endswith(".json"):
                tests.append((fact_name, filename, os.path.join(fact_dir, filename)))
    return tests


@pytest.mark.parametrize("fact_name, filename, data_file", get_fact_tests())
def test_fact_lifecycle(fact_name, filename, data_file):
    with open(data_file) as f:
        data = json.load(f)

    # Import factory
    module = importlib.import_module("pyinfra_incus_kit.facts")
    fact_cls = getattr(module, fact_name)
    fact = fact_cls()

    # 1. Test Command Generation
    # If the JSON specifies 'arg' or 'args'/'kwargs', pass them to command()
    args = data.get("args", [])
    kwargs = data.get("kwargs", {})

    # Verify strict matching of the command string
    if "command" in data:
        command_result = fact.command(*args, **kwargs)
        assert command_result == data["command"]

    # 2. Test Output Processing
    if "output" in data and "fact" in data:
        output = data["output"]
        expected_fact = parse_value(data["fact"])
        result = fact.process(output)
        assert result == expected_fact


def host_reading(value, calls=None):
    """
    A host whose fact read answers *value*, recording each read in *calls*.
    """
    host = FakeHost()

    def get_fact(cls, **kwargs):
        if calls is not None:
            calls.append((cls, kwargs))
        return value

    host.get_fact = get_fact
    return host


# The preconditions say whether the project or pool a fact lists is there. A missing one makes
# pyinfra answer the fact's empty default instead of running a command that would fail, which is
# what lets change detection run before the operation that creates it. See the note in
# `pyinfra_incus_kit.facts`.


@pytest.mark.parametrize("fact_name", ["IncusInstances", "IncusProfiles"])
def test_project_precondition_reports_a_missing_project(fact_name):
    fact = getattr(facts_module, fact_name)()
    reason = fact.check_preconditions(FakeState(), host_reading({}), project="runboat")

    assert reason == "incus project 'runboat' does not exist"


@pytest.mark.parametrize("fact_name", ["IncusInstances", "IncusProfiles"])
def test_project_precondition_accepts_an_existing_project(fact_name):
    fact = getattr(facts_module, fact_name)()
    host = host_reading({"runboat": {"name": "runboat"}})

    assert fact.check_preconditions(FakeState(), host, project="runboat") is None


def test_storage_volume_precondition_reports_a_missing_pool():
    fact = facts_module.IncusStorageVolumes()
    reason = fact.check_preconditions(FakeState(), host_reading([]), pool="zpool1")

    assert reason == "incus storage pool 'zpool1' does not exist"


def test_storage_volume_precondition_accepts_an_existing_pool():
    fact = facts_module.IncusStorageVolumes()
    host = host_reading([{"name": "zpool1"}])

    assert fact.check_preconditions(FakeState(), host, pool="zpool1") is None


@pytest.mark.parametrize("fact_name", ["IncusInstances", "IncusProfiles", "IncusStorageVolumes"])
def test_preconditions_read_nothing_without_a_parent(fact_name):
    """
    No project, no pool: nothing to check, and no fact to read for it.
    """
    fact = getattr(facts_module, fact_name)()

    def unexpected(*args, **kwargs):
        raise AssertionError("no fact should be read")

    host = FakeHost()
    host.get_fact = unexpected

    assert fact.check_preconditions(FakeState(), host) is None


@pytest.mark.parametrize(
    "fact_name, parent_cls",
    [("IncusInstances", "IncusProjects"), ("IncusProfiles", "IncusProjects")],
)
def test_project_precondition_reads_the_named_remote(fact_name, parent_cls):
    """
    The check must read the projects of the remote about to be listed: one that exists on
    the local daemon but not on the named server would otherwise pass.
    """
    fact = getattr(facts_module, fact_name)()
    calls = []

    fact.check_preconditions(FakeState(), host_reading({}, calls), project="runboat", remote="my-remote")

    assert calls == [(getattr(facts_module, parent_cls), {"remote": "my-remote"})]


def test_pool_precondition_reads_the_named_remote():
    fact = facts_module.IncusStorageVolumes()
    calls = []

    fact.check_preconditions(FakeState(), host_reading([], calls), pool="zpool1", remote="my-remote")

    assert calls == [(facts_module.IncusStoragePools, {"remote": "my-remote"})]


# ── Shell quoting ───────────────────────────────────────────────────────


def test_fact_commands_quote_project_and_pool():
    assert facts_module.IncusInstances().command(project="acme;id") == ("incus list --project 'acme;id' --format json")
    assert facts_module.IncusProfiles().command(project="acme;id") == (
        "incus profile list --project 'acme;id' --format json"
    )
    assert facts_module.IncusStorageVolumes().command(pool="acme;id") == (
        "incus storage volume list 'acme;id' --format json"
    )
