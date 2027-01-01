import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills" / "korean-editing" / "SKILL.md"


class ProposalTitleGuidanceTest(unittest.TestCase):
    def test_draft_check_marks_unadopted_plans_as_proposals(self):
        section = SKILL.read_text(encoding="utf-8").split("## 초안 작성 전·중 점검")[1].split("\n## ")[0]
        first = next(line for line in section.splitlines() if line.startswith("1. "))
        for phrase in ("채택 전", "제목에 ‘제안’", "검증 방법", "되풀이하지 않는다"):
            self.assertIn(phrase, first)


if __name__ == "__main__":
    unittest.main()
