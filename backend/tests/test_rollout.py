import unittest
from pathlib import Path
from unittest.mock import patch

import yaml  # type: ignore[import-untyped]  # PyYAML ships without annotations.

from scripts.rollout import compatible, route


class RolloutTests(unittest.TestCase):
    def test_stages(self):
        for percent in (0, 10, 50, 100):
            with patch("scripts.rollout.probe", return_value=True) as check:
                self.assertEqual(route(None, 1, 2, percent), 2 if percent == 100 else 1)
                self.assertEqual(sum(c.args[1] == 2 for c in check.call_args_list), percent // 10)
        for invalid in (-1, True, 1, 99, 101):
            with self.assertRaises(ValueError):
                route(None, 1, 2, invalid)

    def test_halt_and_rollback(self):
        with patch("scripts.rollout.probe", side_effect=[True, False, True]):
            self.assertEqual(route(None, 1, 2, 100), 1)
        for outcomes in ([False], [True, False, False], [True, False]):
            with patch("scripts.rollout.probe", side_effect=outcomes), self.assertRaises(RuntimeError):
                route(None, 1, 2, 0 if len(outcomes) == 2 else 100)
        with self.assertRaises(ValueError):
            compatible({"lock_sha256": "x"}, {"lock_sha256": "y"})

    def test_infrastructure_boundary(self):
        template = yaml.load(Path("infrastructure/private.yaml").read_text(), Loader=yaml.BaseLoader)
        resources = template["Resources"]
        props = {key: value["Properties"] for key, value in resources.items()}
        self.assertEqual(
            template["Parameters"]["Stage"]["AllowedValues"], ["development", "staging", "production"]
        )
        self.assertEqual(props["Balancer"]["Scheme"], "internal")
        self.assertEqual(props["Listener"]["Protocol"], "HTTPS")
        self.assertEqual(props["Targets"]["HealthCheckPath"], "/api/v1/ready")
        self.assertEqual(props["Availability"]["TreatMissingData"], "breaching")
        self.assertEqual(props["Availability"]["AlarmActions"], ["PagerTopic"])
        self.assertEqual(props["Key"]["EnableKeyRotation"], "true")
        self.assertEqual(props["Database"]["PubliclyAccessible"], "false")
        for key in ("StorageEncrypted", "ManageMasterUserPassword", "DeletionProtection", "MultiAZ"):
            self.assertEqual(props["Database"][key], "true")
        self.assertGreaterEqual(int(props["Database"]["BackupRetentionPeriod"]), 14)
        self.assertEqual(resources["Database"]["DeletionPolicy"], "Snapshot")
        self.assertEqual(props["Cache"]["UserGroupId"], "CacheUsers")
        for name in ("Database", "Cache", "Logs"):
            self.assertEqual(props[name]["KmsKeyId"], "Key.Arn")
        self.assertEqual(props["Association"]["ResourceArn"], "Balancer")
        self.assertNotIn("0.0.0.0/0", str(template))
        self.assertNotIn("::/0", str(template))
        self.assertEqual(props["ReleaseFlags"]["AllowedPattern"], "disabled")
        networks = template["Mappings"]["Networks"]
        self.assertEqual(len({row["Block"] for row in networks.values()}), 3)
        for subnet in ("SubnetA", "SubnetB"):
            self.assertEqual(props[subnet]["MapPublicIpOnLaunch"], "false")
        self.assertEqual(props["PrivateZone"]["VPCs"][0]["VPCId"], "Vpc")
        self.assertEqual(props["Rejections"]["TrafficType"], "REJECT")
        self.assertNotIn("addr", props["Rejections"]["LogFormat"])
        self.assertEqual(props["FlowLogs"]["RetentionInDays"], "7")
        self.assertEqual(props["RollbackAlarm"]["AlarmActions"], ["PagerTopic"])
        for resource in resources.values():
            self.assertNotIn(resource["Type"], {"AWS::EC2::InternetGateway", "AWS::EC2::NatGateway"})
