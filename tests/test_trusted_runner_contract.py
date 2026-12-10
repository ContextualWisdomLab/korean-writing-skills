"""Offline contract for keeping PR validation off the trusted S1 runner."""
from pathlib import Path
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_workflow(path):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


class TrustedRunnerContract(unittest.TestCase):
    def test_public_pull_requests_only_use_github_hosted_runner(self):
        workflow = load_workflow(ROOT / ".github/workflows/skills-validation.yml")
        self.assertIn("pull_request", workflow["on"])
        self.assertEqual("ubuntu-latest", workflow["jobs"]["validate"]["runs-on"])
        self.assertEqual("read", workflow["permissions"]["contents"])
        checkout = next(
            step for step in workflow["jobs"]["validate"]["steps"]
            if step.get("uses", "").startswith("actions/checkout@")
        )
        self.assertEqual("false", checkout["with"]["persist-credentials"])

    def test_trusted_runner_is_manual_and_main_only(self):
        workflow = load_workflow(ROOT / ".github/workflows/trusted-s1.yml")
        self.assertEqual(["workflow_dispatch"], list(workflow["on"]))
        self.assertEqual(
            [
                "github.repository == 'ContextualWisdomLab/korean-writing-skills'",
                "github.ref == 'refs/heads/main'",
                "github.ref_protected",
            ],
            workflow["jobs"]["validate"]["if"].split(" && "),
        )
        runner = workflow["jobs"]["validate"]["runs-on"]
        self.assertEqual("kws-s1-trusted", runner["group"])
        self.assertEqual("kws-s1-trusted", runner["labels"])
        self.assertEqual("read", workflow["permissions"]["contents"])
        checkout = next(
            step for step in workflow["jobs"]["validate"]["steps"]
            if step.get("uses", "").startswith("actions/checkout@")
        )
        self.assertEqual("false", checkout["with"]["persist-credentials"])


if __name__ == "__main__":
    unittest.main()
