import base64
import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import deploy_rulesets as deployment


class RulesetDeploymentTests(unittest.TestCase):
    def setUp(self):
        _, self.configurations = deployment.load_configuration()

    def preflight(self, endpoint, method="GET", body=None, paginate=False):
        if "/contents/" in endpoint:
            return {"content": base64.b64encode(b"* @LittleBoxOfSunshine\n").decode()}
        if "/collaborators/" in endpoint:
            return {"permission": "admin"}
        self.fail(f"Unexpected preflight request: {endpoint}")

    def test_create_and_verify_missing_rulesets(self):
        stored = {}

        def api(endpoint, method="GET", body=None, paginate=False):
            if "/contents/" in endpoint or "/collaborators/" in endpoint:
                return self.preflight(endpoint)
            if paginate:
                return [[], []]
            if method == "POST":
                identifier = len(stored) + 1
                stored[str(identifier)] = {**body, "id": identifier}
                return stored[str(identifier)]
            return stored[endpoint.rsplit("/", 1)[1]]

        with patch.object(deployment, "api", side_effect=api) as mock:
            deployment.deploy("LittleBoxOfSunshine/json-mask", self.configurations)
        writes = [call for call in mock.call_args_list if len(call.args) > 1]
        self.assertEqual([call.args[1] for call in writes], ["POST", "POST"])

    def test_repeat_deployment_updates_existing_rulesets_in_later_pages(self):
        stored = {str(i): {**c, "id": i} for i, c in enumerate(self.configurations, 1)}

        def api(endpoint, method="GET", body=None, paginate=False):
            if "/contents/" in endpoint or "/collaborators/" in endpoint:
                return self.preflight(endpoint)
            if paginate:
                return [[], list(stored.values())]
            identifier = endpoint.rsplit("/", 1)[1]
            if method == "PUT":
                stored[identifier] = {**body, "id": int(identifier)}
            return stored[identifier]

        with patch.object(deployment, "api", side_effect=api) as mock:
            deployment.deploy("LittleBoxOfSunshine/json-mask", self.configurations)
        writes = [call for call in mock.call_args_list if len(call.args) > 1]
        self.assertEqual([call.args[1] for call in writes], ["PUT", "PUT"])
        self.assertFalse(any("/protection" in call.args[0] for call in mock.call_args_list))

    def test_invalid_codeowners_prevents_all_writes(self):
        with patch.object(deployment, "api", return_value={"content": ""}) as mock:
            with self.assertRaisesRegex(ValueError, "CODEOWNERS must have one wildcard rule"):
                deployment.deploy("LittleBoxOfSunshine/json-mask", self.configurations)
        self.assertEqual(mock.call_count, 1)

    def test_additional_owner_without_write_access_prevents_all_writes(self):
        ownership = base64.b64encode(b"* @LittleBoxOfSunshine @reviewer\n").decode()
        with patch.object(deployment, "api", side_effect=[
            {"content": ownership}, {"permission": "admin"}, {"permission": "read"},
        ]) as mock:
            with self.assertRaisesRegex(ValueError, "@reviewer must have write access"):
                deployment.deploy("LittleBoxOfSunshine/json-mask", self.configurations)
        self.assertTrue(all(len(call.args) == 1 for call in mock.call_args_list))

    def test_missing_codeowners_propagates_api_failure(self):
        with patch.object(
            deployment, "api", side_effect=subprocess.CalledProcessError(1, ["gh", "api"])
        ) as mock:
            with self.assertRaises(subprocess.CalledProcessError):
                deployment.deploy("LittleBoxOfSunshine/json-mask", self.configurations)
        self.assertEqual(mock.call_count, 1)

    def test_readback_drift_fails_deployment(self):
        config = self.configurations[0]
        with patch.object(deployment, "api", side_effect=[
            [[]], {"id": 1}, {**config, "enforcement": "disabled"},
        ]):
            with self.assertRaisesRegex(ValueError, "verification failed"):
                deployment.deploy("LittleBoxOfSunshine/json-mask", [config])

    def test_duplicate_live_name_fails_instead_of_guessing(self):
        config = self.configurations[0]
        with patch.object(deployment, "api", return_value=[[
            {"id": 1, "name": config["name"]},
            {"id": 2, "name": config["name"]},
        ]]) as mock:
            with self.assertRaisesRegex(ValueError, "duplicate live ruleset"):
                deployment.deploy("LittleBoxOfSunshine/json-mask", [config])
        self.assertEqual(mock.call_count, 1)

    def test_validation_rejects_bypass_and_duplicate_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "rulesets").mkdir()
            (root / ".github/rulesets").mkdir(parents=True)
            targets = root / "rulesets/targets.json"
            targets.write_text(json.dumps({"repositories": ["LittleBoxOfSunshine/json-mask"]}))
            config = copy.deepcopy(self.configurations[0])
            config["bypass_actors"] = [{"actor_type": "RepositoryRole", "actor_id": 5}]
            (root / ".github/rulesets/main.json").write_text(json.dumps(config))
            with self.assertRaisesRegex(ValueError, "does not permit bypass"):
                deployment.load_configuration(root)
            targets.write_text(json.dumps({"repositories": [
                "LittleBoxOfSunshine/json-mask", "LittleBoxOfSunshine/json-mask",
            ]}))
            with self.assertRaisesRegex(ValueError, "nonempty and unique"):
                deployment.load_configuration(root)


if __name__ == "__main__":
    unittest.main()
