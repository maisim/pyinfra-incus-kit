import os
import unittest
from unittest.mock import patch

from pyinfra_incus.facts import (
    IncusCertificates,
    IncusImages,
    IncusInstances,
    IncusNetworks,
    IncusProfiles,
    IncusProjects,
    IncusServerInfo,
    IncusStoragePools,
    IncusStorageVolumes,
)


class TestCommandsWithoutARemote(unittest.TestCase):
    def test_every_fact_targets_the_default_remote(self):
        self.assertEqual(IncusNetworks().command(), "incus network list --format json")
        self.assertEqual(IncusStoragePools().command(), "incus storage list --format json")
        self.assertEqual(IncusStorageVolumes().command(pool="zpool1"), "incus storage volume list zpool1 --format json")
        self.assertEqual(IncusProfiles().command(), "incus profile list --format json")
        self.assertEqual(IncusProjects().command(), "incus project list --format json")
        self.assertEqual(IncusInstances().command(), "incus list --format json")
        self.assertEqual(IncusImages().command(), "incus image list --format json")
        self.assertEqual(IncusServerInfo().command(), "incus query /1.0")
        self.assertEqual(IncusCertificates().command(), "incus config trust list --format json")

    def test_a_project_is_still_passed_through(self):
        self.assertEqual(
            IncusInstances().command(project="acme"),
            "incus list --project acme --format json",
        )
        self.assertEqual(
            IncusProfiles().command(project="acme"),
            "incus profile list --project acme --format json",
        )


class TestCommandsWithARemote(unittest.TestCase):
    def test_listing_commands_take_a_bare_remote(self):
        # `incus network list [<remote>:]`, not a prefixed object.
        self.assertEqual(IncusNetworks().command(remote="lx4"), "incus network list lx4: --format json")
        self.assertEqual(IncusProjects().command(remote="lx4"), "incus project list lx4: --format json")
        self.assertEqual(IncusImages().command(remote="lx4"), "incus image list lx4: --format json")
        self.assertEqual(IncusCertificates().command(remote="lx4"), "incus config trust list lx4: --format json")
        self.assertEqual(
            IncusInstances().command(project="acme", remote="lx4"),
            "incus list lx4: --project acme --format json",
        )

    def test_a_volume_list_qualifies_its_pool(self):
        # `incus storage volume list [<remote>:]<pool>`: the pool carries the remote.
        self.assertEqual(
            IncusStorageVolumes().command(pool="zpool1", remote="lx4"),
            "incus storage volume list lx4:zpool1 --format json",
        )

    def test_the_server_info_qualifies_the_api_path(self):
        self.assertEqual(IncusServerInfo().command(remote="lx4"), "incus query lx4:/1.0")


class TestRemoteFromTheEnvironment(unittest.TestCase):
    def test_incus_remote_is_honoured(self):
        with patch.dict(os.environ, {"INCUS_REMOTE": "lx4"}):
            self.assertEqual(IncusNetworks().command(), "incus network list lx4: --format json")
