import inspect
import unittest
from unittest.mock import patch

from pyinfra.api.arguments import all_global_arguments

from pyinfra_incus import operations as ops

CERTIFICATE = "-----BEGIN CERTIFICATE-----\nQUJD\n-----END CERTIFICATE-----"
CERTIFICATE_BODY = "QUJD"


def commands(operation, *args, **kwargs):
    """
    Return the commands an operation yields.

    The decorator turns the function into an Operation object; its ``__wrapped__`` is the
    generator, which is what the executor iterates over.
    """
    return [str(command) for command in operation.__wrapped__(*args, **kwargs)]


class TestOperationSignatures(unittest.TestCase):
    def test_no_operation_shadows_a_pyinfra_argument(self):
        # pyinfra consumes "name" for the operation's label before calling the function, so a
        # parameter of that name would silently never receive its value.
        reserved = {key for key, _ in all_global_arguments()}

        for attribute, value in vars(ops).items():
            if not hasattr(value, "__wrapped__"):
                continue

            parameters = set(inspect.signature(value.__wrapped__).parameters)
            self.assertEqual(parameters & reserved, set(), f"{attribute} shadows a pyinfra argument")


class OperationTestCase(unittest.TestCase):
    def setUp(self):
        patcher = patch("pyinfra_incus.operations.host")
        self.host = patcher.start()
        self.addCleanup(patcher.stop)

        self.host.get_fact.return_value = []
        self.noops = []
        self.host.noop.side_effect = self.noops.append


class TestInstanceCommands(OperationTestCase):
    def test_a_new_instance_is_launched_on_the_remote_not_its_image(self):
        # The image prefix names the image server; the instance is where it lands.
        self.host.get_fact.return_value = {}

        cmds = commands(
            ops.instance,
            "acme-dev-spike",
            image="images:debian/12",
            remote="lx4",
            wait_until_ready=False,
        )

        self.assertEqual(cmds, ["incus launch images:debian/12 lx4:acme-dev-spike"])

    def test_a_stopped_instance_is_started_on_the_remote(self):
        self.host.get_fact.return_value = {"acme-dev-spike": {"name": "acme-dev-spike", "status": "Stopped"}}

        cmds = commands(ops.instance, "acme-dev-spike", remote="lx4", wait_until_ready=False)

        self.assertEqual(cmds, ["incus start lx4:acme-dev-spike"])

    def test_a_running_instance_is_stopped_before_being_deleted(self):
        self.host.get_fact.return_value = {"acme-dev-spike": {"name": "acme-dev-spike", "status": "Running"}}

        cmds = commands(ops.instance, "acme-dev-spike", present=False, remote="lx4")

        self.assertEqual(cmds, ["incus stop lx4:acme-dev-spike --force", "incus delete lx4:acme-dev-spike"])


class TestProjectAndProfileCommands(OperationTestCase):
    def test_a_project_is_created_and_restricted_on_the_remote(self):
        self.host.get_fact.return_value = {}

        cmds = commands(
            ops.project,
            "acme",
            config={"restricted": "true", "restricted.containers.nesting": "allow"},
            remote="lx4",
        )

        self.assertEqual(
            cmds,
            [
                "incus project create lx4:acme",
                "incus project set lx4:acme restricted=true",
                "incus project set lx4:acme restricted.containers.nesting=allow",
            ],
        )

    def test_a_profile_device_is_added_to_the_qualified_profile(self):
        self.host.get_fact.return_value = {}

        cmds = commands(
            ops.profile,
            "acme-dev",
            devices={"eth0": {"type": "nic", "network": "odoo-foundrybr0"}},
            remote="lx4",
        )

        self.assertEqual(
            cmds,
            [
                "incus profile create lx4:acme-dev",
                "incus profile device add lx4:acme-dev eth0 nic network=odoo-foundrybr0",
            ],
        )


class TestStorageAndNetworkCommands(OperationTestCase):
    def test_a_volume_qualifies_its_pool(self):
        cmds = commands(ops.storage_volume, "acme-data", "zpool1", remote="lx4")

        self.assertEqual(cmds, ["incus storage volume create lx4:zpool1 acme-data"])

    def test_a_network_is_set_on_the_remote(self):
        self.host.get_fact.return_value = [{"name": "odoo-foundrybr0", "config": {}}]

        cmds = commands(ops.network, "odoo-foundrybr0", config={"ipv4.nat": "true"}, remote="lx4")

        self.assertEqual(cmds, ["incus network set lx4:odoo-foundrybr0 ipv4.nat=true"])


class TestConfigTrust(OperationTestCase):
    def test_an_unknown_certificate_is_added_and_restricted(self):
        cmds = commands(
            ops.config_trust,
            certificate=CERTIFICATE,
            certificate_name="acme-ci",
            projects=("acme",),
            remote="lx4",
        )

        self.assertEqual(len(cmds), 1)
        self.assertIn("config trust add-certificate lx4: -", cmds[0])
        self.assertIn("--name acme-ci", cmds[0])
        self.assertIn("--restricted", cmds[0])
        self.assertIn("--projects acme", cmds[0])

    def test_an_up_to_date_certificate_is_left_alone(self):
        self.host.get_fact.return_value = [
            {
                "name": "acme-ci",
                "fingerprint": "aa11",
                "certificate": CERTIFICATE_BODY,
                "restricted": True,
                "projects": ["acme"],
            }
        ]

        cmds = commands(
            ops.config_trust,
            certificate=CERTIFICATE,
            certificate_name="acme-ci",
            projects=("acme",),
            remote="lx4",
        )

        self.assertEqual(cmds, [])
        self.assertEqual(self.noops, ["Certificate acme-ci is trusted and up to date"])

    def test_a_widened_project_list_replaces_the_certificate(self):
        # `config trust edit` wants an editor, and the fingerprint changes with the content, so
        # the entry is removed and added again.
        self.host.get_fact.return_value = [
            {
                "name": "acme-ci",
                "fingerprint": "aa11",
                "certificate": CERTIFICATE_BODY,
                "restricted": True,
                "projects": ["acme"],
            }
        ]

        cmds = commands(
            ops.config_trust,
            certificate=CERTIFICATE,
            certificate_name="acme-ci",
            projects=("acme", "devenvs"),
            remote="lx4",
        )

        self.assertEqual(len(cmds), 2)
        self.assertIn("config trust remove lx4: aa11", cmds[0])
        self.assertIn("--projects acme,devenvs", cmds[1])

    def test_an_unrestricted_certificate_is_not_confined(self):
        cmds = commands(ops.config_trust, certificate=CERTIFICATE, certificate_name="ops", restricted=False)

        self.assertEqual(len(cmds), 1)
        self.assertNotIn("--restricted", cmds[0])
        self.assertNotIn("--projects", cmds[0])
        self.assertNotIn("lx4:", cmds[0])

    def test_a_revoked_certificate_is_removed_by_fingerprint(self):
        self.host.get_fact.return_value = [{"name": "acme-ci", "fingerprint": "aa11", "certificate": CERTIFICATE_BODY}]

        cmds = commands(
            ops.config_trust, certificate=CERTIFICATE, certificate_name="acme-ci", present=False, remote="lx4"
        )

        self.assertEqual(cmds, ["incus config trust remove lx4: aa11"])

    def test_an_absent_certificate_is_not_removed(self):
        cmds = commands(ops.config_trust, certificate=CERTIFICATE, certificate_name="acme-ci", present=False)

        self.assertEqual(cmds, [])
        self.assertEqual(self.noops, ["Certificate acme-ci is not trusted"])
