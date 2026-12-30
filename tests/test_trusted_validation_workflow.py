"""The full CI suite may use only the dedicated, protected-main runner."""
from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github/workflows"


class TrustedValidationWorkflowTest(unittest.TestCase):
    def test_full_suite_moves_off_the_public_pull_request_workflow(self):
        workflow = yaml.load(
            (WORKFLOWS / "trusted-validation.yml").read_text(), Loader=yaml.BaseLoader
        )
        job = workflow["jobs"]["validate"]
        commands = "\n".join(step.get("run", "") for step in job["steps"])
        for check in (
            "unittest discover -s tests -p 'test_*.py'",
            "tests/skill_structure_test.py",
            "tests/source_traceability_test.py",
            "tests/public_hygiene_test.sh",
            "git diff --check",
            "scripts/package_skills.py",
            "HOME=%s/home",
            "uv python install --no-bin 3.14",
            "korean-editing-preview.zip",
            "apa7-manuscript-writing-preview.zip",
            "manifest.json",
        ):
            self.assertIn(check, commands)
        self.assertFalse((WORKFLOWS / "skills-validation.yml").exists())
        self.assertNotIn("sudo", commands)

    def test_only_the_dedicated_group_and_protected_main_can_run(self):
        workflow = yaml.load(
            (WORKFLOWS / "trusted-validation.yml").read_text(), Loader=yaml.BaseLoader
        )
        self.assertEqual(set(workflow["on"]), {"push", "workflow_dispatch"})
        self.assertEqual(workflow["on"]["push"]["branches"], ["main"])
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        job = workflow["jobs"]["validate"]
        self.assertEqual(job["runs-on"], {"group": "kws-s1-trusted", "labels": "kws-s1-trusted"})
        self.assertIn("github.ref == 'refs/heads/main'", job["if"])
        self.assertIn("&& github.ref_protected", job["if"])
        self.assertIn("github.repository == 'ContextualWisdomLab/korean-writing-skills'", job["if"])
        checkout = next(step for step in job["steps"] if step.get("uses", "").startswith("actions/checkout@"))
        self.assertEqual(checkout["with"]["persist-credentials"], "false")
        self.assertEqual(checkout["with"]["ref"], '${{ github.sha }}')


if __name__ == "__main__":
    unittest.main()
