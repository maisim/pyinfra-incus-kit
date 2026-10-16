import json

from pyinfra import host

from pyinfra_incus_kit import operations

# usage: pyinfra @local deploy_op.py --data op=network --data args='{"network": "name"}'

op_name = host.data.get("op")
raw_args = host.data.get("args")

if op_name and raw_args:
    try:
        # If passed via command line, it might need parsing
        if isinstance(raw_args, str):
            op_args = json.loads(raw_args)
        else:
            op_args = raw_args

        # Get the operation function
        func = getattr(operations, op_name)

        # Execute it
        # We assume a 'name' is usually required for pyinfra ops description
        if "name" not in op_args:
            op_args["name"] = f"Test {op_name}"

        func(**op_args)

    except Exception as e:
        host.fail(f"Operation failed: {e}")
else:
    print("No operation specified. Pass data 'op' and 'args'.")
