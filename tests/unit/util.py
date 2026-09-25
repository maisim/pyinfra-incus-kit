from unittest.mock import MagicMock

from pyinfra.api import Config, Inventory
from pyinfra.api.state import StateStage


class FakeState:
    active = True
    cwd = "/"
    in_op = True
    in_deploy = True
    pipelining = False
    is_executing = False
    deploy_name = None
    deploy_kwargs = None
    current_stage = StateStage.Prepare

    def __init__(self, owner=None):
        self.inventory = Inventory(([], {}))
        self.config = Config()
        self.pool = MagicMock()
        self.ops = {}
        self.op_meta = {}
        self.meta = {}

    def get_temp_filename(*args):
        return "_tempfile_"

    def to_dict(self):
        return {}

    def should_check_for_changes(self):
        return False

    def get_meta_for_host(self, host):
        if host not in self.meta:
            self.meta[host] = MagicMock(ops=0, ops_change=0, ops_no_change=0)
        return self.meta[host]

    def set_op_data_for_host(self, host, op_hash, op_data):
        if host not in self.ops:
            self.ops[host] = {}
        self.ops[host][op_hash] = op_data


class FakeHost(MagicMock):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "somehost"
        self.data = MagicMock()
        self.data.get = MagicMock(return_value=None)
        self.host_data = {}
        self.groups = []
        self.noop_description = None
        self.in_op = False
        self.current_op_hash = None
        self.current_op_global_kwargs = {}
        self.current_deploy_data = None


def parse_value(value):
    """
    Convert JSON types to more complex Python types.
    """
    if isinstance(value, list):
        if value and value[0] == "set:":
            return set(parse_value(value) for value in value[1:])
        return [parse_value(value) for value in value]

    if isinstance(value, dict):
        return {key: parse_value(value) for key, value in value.items()}

    return value


def create_host(name="somehost"):
    return FakeHost()
