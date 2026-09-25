import importlib
import json
import os

import pytest

from .util import parse_value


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
    module = importlib.import_module("pyinfra_incus.facts")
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
