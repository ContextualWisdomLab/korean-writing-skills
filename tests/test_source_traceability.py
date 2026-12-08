"""RED/GREEN contracts for the rule-to-source traceability gate."""
from __future__ import annotations

import importlib.util
import tempfile
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("source_traceability", ROOT / "tests/source_traceability_test.py")
trace = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trace)

KOREAN_LEDGER = """# 출처 장부

## K2 · 어문 규정
이 셋을 N41·N42·N43으로 예문에서 표시한다.

## E1 · 편집 판단과 U1 · 사용자 선호

## H1 · 설치본 참고

## N-Q1 · 상담
## N-Q2 · 상담
## N-Q3 · 상담
## M-HANI1 · 신문
## M-HANI2 · 신문
## M-HEO1 · 신문
## U-KHU2 · 대학
## U-KHU3 · 대학
## P-SONG2008 · 학술
## P-SONG2013 · 학술
## G1 · 저자
## G2 · 저자
"""

APA_LEDGER = """# 근거 장부

| ID | 자료 |
| --- | --- |
| S1 | 안내 |
| S2 | 안내 |
| A-BIAS-WEB | 웹 |

- A-REF: 안내
- A-NUM: 안내

## U-KHU · 대학 교육 자료
"""


class TraceabilityContracts(unittest.TestCase):
    def check(self, korean_text="", apa_text="", korean_ledger=KOREAN_LEDGER, apa_ledger=APA_LEDGER):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for skill, ledger, text in (
                ("korean-editing", korean_ledger, korean_text),
                ("apa7-manuscript-writing", apa_ledger, apa_text),
            ):
                references = root / "skills" / skill / "references"
                references.mkdir(parents=True)
                (references / "source-ledger.md").write_text(ledger, encoding="utf-8")
                (root / "skills" / skill / "SKILL.md").write_text(
                    "---\nname: sample\ndescription: valid\n---\n" + text, encoding="utf-8"
                )
            return trace.validate_repository(root)

    def assertRejected(self, **documents):
        self.assertTrue(self.check(**documents), documents)

    def assertAccepted(self, **documents):
        self.assertEqual([], self.check(**documents))

    # RED: an undefined source ID must fail.
    def test_undefined_korean_ids_are_rejected(self):
        for text in ("규정(N44)", "N-Q4", "U-KHU5", "E-AKS2", "N-Q1–4", "M-HANI2·5"):
            with self.subTest(text=text):
                self.assertRejected(korean_text=text)

    def test_undefined_apa_ids_are_rejected(self):
        for text in ("S10", "A-FOO", "A-STU"):
            with self.subTest(text=text):
                self.assertRejected(apa_text=text)

    def test_unqualified_cross_skill_id_is_rejected(self):
        for text in ("M-HANI1", "| G1 | 저자 |"):
            with self.subTest(text=text):
                self.assertRejected(apa_text=text)

    def test_qualified_cross_skill_id_must_exist_in_owner_ledger(self):
        self.assertRejected(apa_text="korean-editing G3")

    def test_alias_drift_is_rejected(self):
        ledger = KOREAN_LEDGER.replace("이 셋을 N41·N42·N43으로 예문에서 표시한다.", "")
        self.assertRejected(korean_text="N41", korean_ledger=ledger)

    def test_field_labels_are_not_definitions(self):
        ledger = KOREAN_LEDGER + "\n- URL: https://example.org\n- SHA-256: `abc`\n- SHA-256: `def`\n"
        self.assertAccepted(korean_ledger=ledger)
        self.assertNotIn("SHA-256", trace.ledger_definitions(ledger)[0])

    def test_duplicate_definition_is_rejected(self):
        self.assertRejected(korean_ledger=KOREAN_LEDGER + "\n## G1 · 다른 저자\n")

    def test_duplicate_qna_sequence_is_rejected(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "- URL: https://www.korean.go.kr/front/onlineQna/onlineQnaView.do?qna_seq=322400\n"
            "## N-Q5 · 상담\n"
            "- URL: https://www.korean.go.kr/front/onlineQna/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=ledger)

    def test_qna_sequence_repeated_within_one_source_is_not_a_duplicate(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "- URL: https://www.korean.go.kr/front/onlineQna/onlineQnaView.do?qna_seq=322400\n"
            "- 재열람: qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=ledger)

    def test_qna_sequence_reference_links_keep_document_level_definitions(self):
        duplicate = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "- URL: [원문][q]\n"
            "\n## N-Q5 · 상담\n"
            "- URL: [원문][q]\n"
            "\n[q]: https://example.org/front/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=duplicate)

        repeated = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "- URL: [원문][q]\n"
            "- 재열람: [같은 원문][q]\n"
            "\n[q]: https://example.org/front/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=repeated)

    def test_qna_sequence_reference_links_after_html_comment_keep_document_definitions(self):
        duplicate = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "<div><!--\n\n"
            "--></div> [원문][q]\n"
            "\n## N-Q5 · 상담\n"
            "- URL: [원문][q]\n"
            "\n[q]: https://example.org/front/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=duplicate)

    def test_qna_sequence_preserves_visible_text_before_inline_html_anchor(self):
        duplicate = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            '- URL: https://example.org/onlineQnaView.do?qna_seq=322400 <a href="https://example.org/onlineQnaView.do?qna_seq=322401">관련</a>\n'
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=duplicate)

    def test_qna_sequence_ignores_inline_html_code_and_pre_text_in_token_order(self):
        for tag in ("code", "pre"):
            with self.subTest(tag=tag):
                ledger = KOREAN_LEDGER + (
                    "\n## N-Q4 · 상담\n"
                    f"- 예시: <{tag}>qna_seq=322400</{tag}>\n"
                    "- URL: ?qna_seq=322401\n"
                    "\n## N-Q5 · 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
                )
                self.assertAccepted(korean_ledger=ledger)

    def test_qna_sequence_ignores_style_and_script_data(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "- 예시: <style>/* qna_seq=322400 */</style>"
            "<script>const example = 'qna_seq=322401';</script>\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322402\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=ledger)

        for tag, hidden_sequence in (("style", "322400"), ("script", "322401")):
            with self.subTest(tag=tag):
                hidden = KOREAN_LEDGER + (
                    "\n## N-Q4 · 상담\n"
                    f"<{tag}>qna_seq={hidden_sequence}</{tag}>\n"
                    "\n## N-Q6 · 상담\n"
                    f"- URL: https://example.org/onlineQnaView.do?qna_seq={hidden_sequence}\n"
                )
                self.assertAccepted(korean_ledger=hidden)
                self.assertEqual([], trace.qna_sequence_errors(hidden))

    def test_qna_sequence_scans_visible_text_and_links_after_style_and_script(self):
        visible_text = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "<style>qna_seq=322400</style> visible https://example.org/onlineQnaView.do?qna_seq=322401\n"
            "<script>qna_seq=322402</script>\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322401\n"
        )
        self.assertRejected(korean_ledger=visible_text)

        linked = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "<style>qna_seq=322400</style><script>qna_seq=322401</script>"
            '<a href="https://example.org/onlineQnaView.do?qna_seq=322402">원문</a>\n'
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322402\n"
        )
        self.assertRejected(korean_ledger=linked)

    def test_qna_sequence_examples_in_code_blocks_and_html_comments_are_ignored(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "- URL: [원문](https://www.korean.go.kr/front/onlineQna/onlineQnaView.do?qna_seq=322400)\n"
            "\n```markdown\n"
            "## N-Q5 · 예시\n"
            "- URL: https://example.org/front/onlineQnaView.do?qna_seq=322400\n"
            "```\n"
            "\n<!--\n"
            "## N-Q6 · 예시\n"
            "- URL: https://example.org/front/onlineQnaView.do?qna_seq=322400\n"
            "-->\n"
        )
        self.assertAccepted(korean_ledger=ledger)

    def test_qna_sequence_ignores_html_comments_split_across_markdown_blocks(self):
        comment_cases = (
            ("blank lines", "<div><!--\n\nqna_seq=322400\n\n--></div>\n"),
            ("no blank lines", "<div><!--\nqna_seq=322400\n--></div>\n"),
            ("entity-encoded closer", "<div><!--\n\n--&gt;\n\nqna_seq=322400\n\n--></div>\n"),
        )
        for label, comment in comment_cases:
            with self.subTest(label=label):
                ledger = KOREAN_LEDGER + (
                    "\n## N-Q4 · 상담\n\n"
                    f"{comment}"
                    "\n- URL: https://example.org/onlineQnaView.do?qna_seq=322401\n"
                    "\n## N-Q5 · 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
                )
                self.assertAccepted(korean_ledger=ledger)

    def test_qna_sequence_preserves_source_linebreaks_between_block_tokens(self):
        hidden = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "<div><!--\n"
            "\n--\n"
            "\n### >\n"
            "\nqna_seq=322400\n"
            "\n--></div>\n"
            "\n- URL: ?qna_seq=322401\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=hidden)

        duplicate_after_close = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "<div><!--\n"
            "\n--\n"
            "\n### >\n"
            "\nqna_seq=322400\n"
            "\n--></div>\n"
            "\n- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=duplicate_after_close)

    def test_qna_sequence_ignores_inline_code_after_html_comment_closes_in_same_token(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 실제 상담\n"
            "<div><!--\n\n--></div> `qna_seq=322400`\n\n"
            "- URL: ?qna_seq=322401\n"
            "\n## N-Q5 · 실제 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=ledger)

        linked = KOREAN_LEDGER + (
            "\n## N-Q4 · 실제 상담\n"
            "<div><!--\n\n--></div> "
            "<a href=\"https://example.org/onlineQnaView.do?qna_seq=322401\">원문</a> "
            " `qna_seq=322400`\n"
            "\n## N-Q5 · 실제 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=linked)

    def test_qna_sequence_ignores_headings_inside_html_comments(self):
        comment_cases = (
            ("blank lines", "<div><!--\n\n## N-Q5 · 주석 안의 가짜 항목\n- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n\n--></div>\n"),
            ("no blank lines", "<div><!--\n## N-Q5 · 주석 안의 가짜 항목\n- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n--></div>\n"),
        )
        for label, comment in comment_cases:
            with self.subTest(label=label):
                unique = KOREAN_LEDGER + (
                    "\n## N-Q4 · 실제 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322401\n"
                    f"{comment}"
                    "\n## N-Q6 · 실제 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
                )
                self.assertAccepted(korean_ledger=unique)
                self.assertEqual([], trace.qna_sequence_errors(unique))

                duplicate = KOREAN_LEDGER + (
                    "\n## N-Q4 · 실제 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
                    f"{comment}"
                    "\n## N-Q6 · 실제 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
                )
                self.assertRejected(korean_ledger=duplicate)
                errors = trace.qna_sequence_errors(duplicate)
                self.assertEqual(1, len(errors))
                self.assertIn("duplicate qna_seq 322400 in N-Q6", errors[0])
                self.assertIn("first defined in N-Q4", errors[0])

    def test_qna_sequence_flushes_pending_style_close_before_next_markdown_token(self):
        css = "body{" + "x" * 8192 + "}"
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "<div><style>" + css + "\n\n"
            "</style> [원문][q]\n\n"
            "## N-Q5 · 상담\n"
            "[원문][q]\n\n"
            "[q]: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        errors = trace.qna_sequence_errors(ledger)
        self.assertEqual(1, len(errors))
        self.assertIn("duplicate qna_seq 322400 in N-Q5", errors[0])
        self.assertIn("first defined in N-Q4", errors[0])

        unclosed = ledger.replace("</style> [원문][q]", "[원문][q]", 1)
        self.assertEqual([], trace.qna_sequence_errors(unclosed))

    def test_qna_sequence_flushes_pending_comment_close_before_suffix_events(self):
        cases = (
            (
                "short-comment-reference-link",
                "ignored",
                "[원문][q]",
                "\n[q]: https://example.org/onlineQnaView.do?qna_seq=322400\n",
            ),
            (
                "long-comment-html-anchor",
                "x" * 8192,
                '<a href="https://example.org/onlineQnaView.do?qna_seq=322400">원문</a>',
                "",
            ),
        )
        for name, comment_body, suffix_link, definition in cases:
            with self.subTest(name=name):
                ledger = KOREAN_LEDGER + (
                    "\n## N-Q4 · 상담\n"
                    "<div><!--\n" + comment_body + "\n\n"
                    "--></div> " + suffix_link + " qna_seq=322401\n"
                    "\n## N-Q5 · 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
                    + definition
                )
                errors = trace.qna_sequence_errors(ledger)
                self.assertEqual(1, len(errors))
                self.assertIn("duplicate qna_seq 322400 in N-Q5", errors[0])
                self.assertIn("first defined in N-Q4", errors[0])

    def test_qna_sequence_preserves_same_line_table_cell_delimiters_in_html_comment(self):
        comment = (
            "<div><!--\n\n"
            "## N-Q5 · 주석 안의 가짜 항목\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n\n"
            "| -- | >a\\|b |\n"
            "| --- | --- |\n"
            "| qna_seq=322400 | hidden |\n"
            "| --> | close |\n"
            "</div>\n"
        )
        duplicate = KOREAN_LEDGER + (
            "\n## N-Q4 · 실제 상담\n"
            f"{comment}"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
            "\n## N-Q6 · 실제 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        parsed = trace.MarkdownIt("commonmark").enable("table").parse(duplicate)
        self.assertIn("table_open", [token.type for token in parsed])
        errors = trace.qna_sequence_errors(duplicate)
        self.assertEqual(1, len(errors))
        self.assertIn("duplicate qna_seq 322400 in N-Q6", errors[0])
        self.assertIn("first defined in N-Q4", errors[0])

        control = KOREAN_LEDGER + (
            "\n## N-Q4 · 실제 상담\n"
            f"{comment}"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322401\n"
            "\n## N-Q6 · 실제 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=control)
        self.assertEqual([], trace.qna_sequence_errors(control))

    def test_qna_sequence_scans_entity_decoded_suffix_after_open_comment_block(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 실제 상담\n"
            "<div><!--\n\n--></div> https://example.org/onlineQnaView.do?qna_seq&#61;322400\n"
            "\n## N-Q5 · 실제 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        errors = trace.qna_sequence_errors(ledger)
        self.assertEqual(1, len(errors))
        self.assertIn("duplicate qna_seq 322400 in N-Q5", errors[0])
        self.assertIn("first defined in N-Q4", errors[0])

    def test_qna_sequence_treats_http_scheme_as_ascii_case_insensitive(self):
        for first_scheme, second_scheme in (
            ("https", "HTTPS"),
            ("HTTP", "http"),
            ("HtTpS", "hTtPs"),
        ):
            with self.subTest(first_scheme=first_scheme, second_scheme=second_scheme):
                first_url = f"{first_scheme}://example.org/onlineQnaView.do?qna_seq=322400"
                second_url = f"{second_scheme}://example.org/onlineQnaView.do?qna_seq=322400"

                visible_urls = KOREAN_LEDGER + (
                    "\n## N-Q4 · 상담\n"
                    f"- URL: {first_url}\n"
                    "\n## N-Q5 · 상담\n"
                    f"- URL: {second_url}\n"
                )
                self.assertRejected(korean_ledger=visible_urls)

                href_urls = KOREAN_LEDGER + (
                    "\n## N-Q4 · 상담\n"
                    f'- URL: <a href="{first_url}">원문</a>\n'
                    "\n## N-Q5 · 상담\n"
                    f"- URL: {second_url}\n"
                )
                self.assertRejected(korean_ledger=href_urls)

    def test_qna_sequence_keeps_unicode_whitespace_as_url_separator(self):
        for separator in (" ", "\u00a0"):
            with self.subTest(separator=repr(separator)):
                first_pdf = (
                    "https://example.org/manual.pdf"
                    f"{separator}https://example.org/onlineQnaView.do?qna_seq=322400"
                )
                ledger = KOREAN_LEDGER + (
                    "\n## N-Q4 · 문장 부호 부분 개정안 PDF\n"
                    f"- URL: {first_pdf}\n"
                    "\n## N-Q5 · 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
                )
                self.assertAccepted(korean_ledger=ledger)
                self.assertEqual([], trace.qna_sequence_errors(ledger))

    def test_inline_comment_suffix_uses_normalized_markdown_text(self):
        parser = trace._AnchorHrefParser()
        token = SimpleNamespace(
            content="<!-- hidden --> qna_seq&#61;322400",
            children=[SimpleNamespace(type="html_inline", content="<!-- hidden")],
        )
        events = trace._advance_inline_html_state(parser, token, {})
        visible = "".join(value for kind, value in events if kind == "text")
        self.assertIn("qna_seq=322400", visible)

    def test_incomplete_html_comment_tracks_pending_queue_and_close_discards_it(self):
        parser = trace._AnchorHrefParser()
        has_pending_queue = hasattr(parser, "_pending")
        if has_pending_queue:
            parser._parse_threshold = 100
        parser.feed("<!-- hidden qna_seq=322400")
        if has_pending_queue:
            self.assertEqual("", parser.rawdata)
            self.assertTrue(parser._pending)
        else:
            self.assertTrue(parser.rawdata)
        self.assertTrue(parser.in_comment)

        parser.close()
        self.assertEqual("", parser.rawdata)
        if has_pending_queue:
            self.assertEqual([], parser._pending)
            self.assertEqual(0, parser._pending_len)
        self.assertFalse(parser.in_comment)
        self.assertFalse(any("qna_seq=322400" in value for kind, value in parser.events))

    def test_comment_detector_respects_current_script_style_rawtext_state(self):
        self.assertFalse(trace._has_unclosed_html_comment("script text <!-- hidden", "script"))
        self.assertFalse(trace._has_unclosed_html_comment("style text <!-- hidden", "style"))
        self.assertTrue(trace._has_unclosed_html_comment("</script><!-- visible comment"))
        self.assertTrue(trace._has_unclosed_html_comment("</style><!-- visible comment"))

    def test_parser_fork_copies_python_314_pending_queue_independently(self):
        parser = trace._AnchorHrefParser()
        if not hasattr(parser, "_pending"):
            self.skipTest("CPython 3.14 runtime has no deferred HTMLParser pending queue")
        parser.feed("<style>")
        parser.feed("<span><strong>")
        parser.feed("</sty")
        self.assertTrue(parser._pending)

        snapshot = parser.fork()
        self.assertIsNot(parser._pending, snapshot._pending)
        pending_snapshot = list(snapshot._pending)

        parser.feed("le><div>qna_seq=322400</div>")
        self.assertEqual(pending_snapshot, snapshot._pending)

        snapshot.feed("le><div>qna_seq=322400</div>")
        snapshot.close()
        self.assertTrue(
            any(kind == "text" and "qna_seq=322400" in value for kind, value in snapshot.events)
        )

    def test_qna_sequence_uses_commonmark_line_endings_not_unicode_separators(self):
        ledger = KOREAN_LEDGER + (
            "\r\n## N-Q4 · 상담\u2028제목 이어짐\r\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\r\n"
            "\r\n## N-Q5 · 상담\r\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\r\n"
        )
        errors = trace.qna_sequence_errors(ledger)
        self.assertEqual(1, len(errors))
        self.assertIn("duplicate qna_seq 322400 in N-Q5", errors[0])
        self.assertIn("first defined in N-Q4", errors[0])

    def test_nq12_is_not_classified_as_an_online_ganada_consultation(self):
        skill = (ROOT / "skills/korean-editing/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("N-Q12는 온라인가나다 상담 항목이 아니며", skill)

    def test_html_comment_detector_requires_exact_rawtext_closing_tag(self):
        for tag in ("script", "style"):
            with self.subTest(tag=tag):
                self.assertFalse(
                    trace._has_unclosed_html_comment(f"</{tag}-x><!-- hidden", tag)
                )
                self.assertFalse(
                    trace._has_unclosed_html_comment(f"<{tag}>raw </ {tag}><!-- hidden", tag)
                )
                self.assertTrue(
                    trace._has_unclosed_html_comment(f"<{tag}-x><!-- visible", None)
                )
                self.assertTrue(
                    trace._has_unclosed_html_comment(f"</{tag}><!-- visible", tag)
                )

        parser = trace._AnchorHrefParser()
        parser.feed("<style>raw </ style><!-- hidden")
        if sys.implementation.name == "cpython" and sys.version_info < (3, 11):
            # CPython 3.10 HTMLParser treats the spaced end tag as a style end tag.
            self.assertFalse(parser.in_non_visible)
            self.assertTrue(parser.in_comment)
        else:
            self.assertTrue(parser.in_non_visible)
            self.assertFalse(parser.in_comment)
            parser.feed("</style><!-- visible")
            self.assertFalse(parser.in_non_visible)
            self.assertTrue(parser.in_comment)

    def test_rawtext_closing_tag_rejects_nonbreaking_space_delimiter(self):
        for tag in ("script", "style"):
            with self.subTest(tag=tag):
                self.assertFalse(
                    trace._has_unclosed_html_comment(f"</{tag}\u00a0><!-- hidden", tag)
                )

        parser = trace._AnchorHrefParser()
        if hasattr(parser, "_parse_threshold"):
            parser._parse_threshold = 1
        parser.feed("<style>raw </style\u00a0><!-- hidden -->")
        if sys.implementation.name == "cpython" and sys.version_info < (3, 11):
            # CPython 3.10 HTMLParser accepts NBSP after the tag name.
            self.assertFalse(parser.in_non_visible)
            self.assertFalse(parser.in_comment)
        else:
            self.assertTrue(parser.in_non_visible)
            self.assertFalse(parser.in_comment)
            parser.feed("</style> [원문][q]")
            self.assertFalse(parser.in_non_visible)
            self.assertFalse(parser.in_comment)

    def test_qna_sequence_recognizes_reference_after_fake_rawtext_close(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "<style>body{content:'</style\u00a0><!-- hidden -->'}\n"
            "</style>\n\n"
            "[원문][q]\n"
            "\n## N-Q5 · 상담\n"
            "[원문][q]\n\n"
            "[q]: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        errors = trace.qna_sequence_errors(ledger)
        self.assertEqual(1, len(errors))
        self.assertIn("duplicate qna_seq 322400 in N-Q5", errors[0])

    def test_successful_pending_comment_close_keeps_cpython_parse_threshold(self):
        parser = trace._AnchorHrefParser()
        if not hasattr(parser, "_pending") or not hasattr(parser, "_parse_threshold"):
            self.skipTest("CPython 3.14 runtime has no deferred HTMLParser pending queue")
        parser._parse_threshold = 100
        parser.feed("<!-- hidden comment")
        self.assertTrue(parser._pending)
        self.assertTrue(parser.in_comment)

        parser.feed(
            '--> <a href="https://example.org/onlineQnaView.do?qna_seq=322400">원문</a>'
        )
        self.assertEqual(1, parser._parse_threshold)
        self.assertTrue(
            any(kind == "href" and "qna_seq=322400" in value for kind, value in parser.events)
        )

    def test_failed_pending_comment_flush_restores_cpython_parse_threshold(self):
        parser = trace._AnchorHrefParser()
        if not hasattr(parser, "_pending") or not hasattr(parser, "_parse_threshold"):
            self.skipTest("CPython 3.14 runtime has no deferred HTMLParser pending queue")
        parser._parse_threshold = 100
        parser.feed("<!-- hidden comment")
        previous_threshold = parser._parse_threshold
        self.assertTrue(parser.in_comment)

        with patch.object(trace.HTMLParser, "feed", side_effect=RuntimeError("forced feed failure")):
            with self.assertRaisesRegex(RuntimeError, "forced feed failure"):
                parser.feed("-->")
        self.assertEqual(previous_threshold, parser._parse_threshold)

    def test_qna_sequence_ignores_h2_inside_html_code_block(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "<div><code>\n\n"
            "## N-Q5 · 예시\n\n"
            "qna_seq=322400\n\n"
            "</code></div>\n\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
            "\n## N-Q6 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        errors = trace.qna_sequence_errors(ledger)
        self.assertEqual(1, len(errors))
        self.assertIn("duplicate qna_seq 322400 in N-Q6", errors[0])
        self.assertIn("first defined in N-Q4", errors[0])

        control = ledger.replace(
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n\n## N-Q6",
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322401\n\n## N-Q6",
        )
        self.assertAccepted(korean_ledger=control)
        self.assertEqual([], trace.qna_sequence_errors(control))

    def test_qna_sequence_ignores_inline_code_and_html_comment_examples(self):
        first_source = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "- 예시: `qna_seq=322399` <!-- qna_seq=322398 -->\n"
            "- URL: [원문](https://www.korean.go.kr/front/onlineQna/onlineQnaView.do?qna_seq=322400)\n"
        )
        for example_sequence in ("322399", "322398"):
            with self.subTest(example_sequence=example_sequence):
                other = first_source + (
                    "\n## N-Q5 · 상담\n"
                    f"- URL: https://example.org/onlineQnaView.do?qna_seq={example_sequence}\n"
                )
                self.assertAccepted(korean_ledger=other)

        duplicate = first_source + (
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=duplicate)

    def test_rawtext_tag_names_use_ascii_case_insensitive_matching(self):
        self.assertTrue(trace._has_unclosed_html_comment("<ſtyle><!-- hidden", None))
        self.assertFalse(trace._has_unclosed_html_comment("</ſtyle><!-- hidden", "style"))
        self.assertTrue(trace._has_unclosed_html_comment("</STYLE><!-- visible", "style"))

    def test_qna_sequence_uses_first_source_url_not_later_related_links(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q10 · 상담\n"
            "- URL: [원문](https://example.org/onlineQnaView.do?qna_seq=323925)\n"
            "\n## N-Q12 · 문장 부호 부분 개정안 PDF\n"
            "- URL: [문장 부호 부분 개정안](https://example.org/2014_4/24_0413.pdf)\n"
            "- 확인 내용: PDF의 인용 부호 범위.\n"
            "- 관련 상담: [되/돼](https://example.org/onlineQnaView.do?qna_seq=323925)\n"
        )
        self.assertEqual([], trace.qna_sequence_errors(ledger))

    def test_qna_sequence_detects_block_html_and_markdown_links(self):
        duplicate = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n\n"
            '<div><a href="https://www.korean.go.kr/front/onlineQna/onlineQnaView.do?qna_seq=322400">원문</a></div>\n'
            "\n## N-Q5 · 상담\n"
            "- URL: [같은 원문](https://www.korean.go.kr/front/onlineQna/onlineQnaView.do?qna_seq=322400)\n"
        )
        self.assertRejected(korean_ledger=duplicate)

        ignored = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n\n"
            '<div><!-- <a href="https://example.org/onlineQnaView.do?qna_seq=322400">원문</a> -->'
            '<code><a href="https://example.org/onlineQnaView.do?qna_seq=322400">예시</a></code></div>\n'
            "\n## N-Q5 · 상담\n"
            "- URL: [다른 원문](https://example.org/onlineQnaView.do?qna_seq=322400)\n"
        )
        self.assertAccepted(korean_ledger=ignored)

    def test_qna_sequence_keeps_html_code_state_across_markdown_blocks(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n\n"
            "<div><code>\n\n"
            '<a href="https://example.org/onlineQnaView.do?qna_seq=322400">예시</a>\n'
            "</code></div>\n\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322401\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=ledger)

    def test_qna_sequence_ignores_naked_sequence_text_and_query_only_fragments(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "qna_seq=322400\n"
            "- URL: ?qna_seq=322401\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=ledger)

    def test_qna_sequence_merges_tag_split_visible_html_text(self):
        duplicate = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n\n"
            "<div>https://example.org/onlineQnaView.do?qna_seq=<span>322400</span></div>\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=duplicate)

        inline_duplicate = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=<span>322400</span>\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=inline_duplicate)

    def test_qna_sequence_keeps_details_and_summary_boundaries(self):
        markup_cases = (
            ("details start", "<div>qna_seq=<details open>322400</details></div>"),
            ("details end", "<div><details open>qna_seq=</details>322400</div>"),
            ("summary start", "<div><details open>qna_seq=<summary>322400</summary></details></div>"),
            ("summary end", "<div><details open><summary>qna_seq=</summary>322400</details></div>"),
        )
        for boundary, markup in markup_cases:
            with self.subTest(boundary=boundary):
                ledger = KOREAN_LEDGER + (
                    "\n## N-Q4 · 상담\n\n"
                    f"{markup}\n"
                    "\n## N-Q5 · 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
                )
                self.assertAccepted(korean_ledger=ledger)

    def test_qna_sequence_does_not_join_code_text_across_inline_html(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n\n"
            "<div>qna_seq=<code>ignored</code>322400</div>\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=ledger)
        self.assertEqual([], trace.qna_sequence_errors(ledger))

    def test_qna_sequence_does_not_join_comment_text_across_inline_html(self):
        ledger = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n\n"
            "<div>qna_seq=<!-- ignored -->322401</div>\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322401\n"
        )
        self.assertAccepted(korean_ledger=ledger)
        self.assertEqual([], trace.qna_sequence_errors(ledger))

    def test_qna_sequence_keeps_block_text_boundaries(self):
        block_split = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n\n"
            "<div>qna_seq=</div>\n"
            "322400\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertAccepted(korean_ledger=block_split)

    def test_qna_sequence_preserves_html_href_and_visible_text_order(self):
        text_before_href = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n\n"
            '<div>https://example.org/onlineQnaView.do?qna_seq=322400 <a href="https://example.org/onlineQnaView.do?qna_seq=322401">다른 원문</a></div>\n'
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=text_before_href)

        href_before_text = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n\n"
            '<div><a href="https://example.org/onlineQnaView.do?qna_seq=322400">qna_seq=322401</a></div>\n'
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=href_before_text)

    def test_qna_sequence_ignores_inline_html_code_and_pre_tokens_across_boundaries(self):
        inline_html = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            '- 예시: <code><a href="https://example.org/onlineQnaView.do?qna_seq=322400">예시</a></code> '
            '<pre>qna_seq=322400</pre>\n'
            '- URL: <a href="https://example.org/onlineQnaView.do?qna_seq=322401">실제 원문</a>\n'
            "\n## N-Q5 · 상담\n"
            "- URL: [다른 원문](https://example.org/onlineQnaView.do?qna_seq=322400)\n"
        )
        self.assertAccepted(korean_ledger=inline_html)

    def test_qna_sequence_preserves_inline_html_anchor_order_before_text_and_markdown_links(self):
        anchor_before_text = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            '- URL: <a href="https://example.org/onlineQnaView.do?qna_seq=322400">원문</a>; 관련 qna_seq=322401\n'
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=anchor_before_text)

        anchor_before_markdown = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            '- URL: <a href="https://example.org/onlineQnaView.do?qna_seq=322400">원문</a> '
            "[관련](https://example.org/onlineQnaView.do?qna_seq=322401)\n"
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=anchor_before_markdown)

    def test_qna_sequence_detects_duplicate_from_single_inline_html_anchor(self):
        single_anchor = KOREAN_LEDGER + (
            "\n## N-Q4 · 상담\n"
            '- URL: <a href="https://example.org/onlineQnaView.do?qna_seq=322400">원문</a>\n'
            "\n## N-Q5 · 상담\n"
            "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
        )
        self.assertRejected(korean_ledger=single_anchor)

    def test_qna_sequence_carries_open_html_state_from_heading_into_body(self):
        for tag in ("style", "script", "code", "pre"):
            with self.subTest(tag=tag):
                hidden_sequence = KOREAN_LEDGER + (
                    f"\n## N-Q4 · 상담 <{tag}>\n"
                    "qna_seq=322400\n"
                    f"</{tag}>\n"
                    "- URL: ?qna_seq=322401\n"
                    "\n## N-Q5 · 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
                )
                self.assertAccepted(korean_ledger=hidden_sequence)

                visible_sequence = KOREAN_LEDGER + (
                    f"\n## N-Q4 · 상담 <{tag}>\n"
                    "qna_seq=322400\n"
                    f"</{tag}>\n"
                    "https://example.org/onlineQnaView.do?qna_seq=322400\n"
                    "- URL: ?qna_seq=322401\n"
                    "\n## N-Q5 · 상담\n"
                    "- URL: https://example.org/onlineQnaView.do?qna_seq=322400\n"
                )
                self.assertRejected(korean_ledger=visible_sequence)

    # GREEN controls.
    def test_ranges_lists_and_aliases_are_accepted(self):
        self.assertAccepted(
            korean_text="N41–43, N41·N42, N-Q1–3, G1–G2, U-KHU2·3, P-SONG2008·2013, E1, U1, 출처 장부의 H1",
            apa_text="S1-S2, S1–2, A-REF·A-NUM, A-BIAS-WEB, U-KHU",
        )

    def test_qualified_cross_skill_ids_are_accepted(self):
        self.assertAccepted(apa_text="| korean-editing G1 | 저자 |\nkorean-editing N-Q1·N-Q2, korean-editing U-KHU2·3")

    def test_non_source_tokens_are_ignored(self):
        self.assertAccepted(
            korean_text="2.18–2.24, 7.17, Table 2–8, A4, SHA-256, `#2091은`, `W2091`, `d54ac2805e`, *N*, *SD*, "
            "[원문](https://example.org/a%B3%A0K9.pdf), https://doi.org/10.1037/amp0000191\n\n```\nN-Q9\n```\n",
            apa_text="H1: 가설 예시. H5도 가설이다.",
        )

    def test_bare_family_name_is_accepted_when_a_member_exists(self):
        self.assertAccepted(korean_text="M-HANI·M-HEO 권고")

    # Review 94385d6 D1: a qualifier must not leak past a line, blank line,
    # link, URL or code span, nor onto another skill's family.
    def test_qualifier_does_not_leak(self):
        for text in (
            "korean-editing G1\n\nE1 규칙을 적용한다.",
            "korean-editing G1\nE1 규칙",
            "[korean-editing G1](https://example.org) E1",
            "korean-editing G1 https://example.org E1",
            "korean-editing G1 `x`, E1",
            "korean-editing G1 그리고 E1",
        ):
            with self.subTest(text=text):
                self.assertRejected(apa_text=text)

    def test_qualifier_does_not_capture_own_family(self):
        self.assertAccepted(apa_text="korean-editing G1, S2")
        self.assertAccepted(apa_text="korean-editing M-HANI1–2, M-HEO1")

    # D2: sentence-final ranges and lists must keep their end.
    def test_sentence_final_ranges_and_lists_are_checked(self):
        for text in ("상담 N-Q1–5.", "칼럼 M-HANI1·5.", "근거는 N-Q1–N-Q4. 끝"):
            with self.subTest(text=text):
                self.assertRejected(korean_text=text)
        for text in ("근거는 S1-S12.", "S1–S3. 끝"):
            with self.subTest(text=text):
                self.assertRejected(apa_text=text)
        self.assertAccepted(korean_text="상담 N-Q1–3. 칼럼 M-HANI1·2.")

    # D3: other range separators, and malformed descending ranges.
    def test_other_range_separators_and_descending_ranges(self):
        for text in ("S1~12", "S1—12", "S1 – 12", "S1/S12", "S2–S1"):
            with self.subTest(text=text):
                self.assertRejected(apa_text=text)
        self.assertAccepted(apa_text="S1~2, S1 – 2, S1/S2")

    # D4: families come from the ledgers; qualified tokens use the owner's families.
    def test_families_are_derived_from_ledgers(self):
        ledger = KOREAN_LEDGER + "\n## R-NIKL1 · 새 자료\n"
        self.assertRejected(korean_text="R-NIKL9 근거", korean_ledger=ledger)
        self.assertAccepted(korean_text="R-NIKL1 근거", korean_ledger=ledger)

    def test_unregistered_hyphenated_ids_are_rejected(self):
        for text in ("B-NEW1 근거", "M-KBS1 근거"):
            with self.subTest(text=text):
                self.assertRejected(korean_text=text)
        self.assertAccepted(korean_text="SHA-256, UTF-8, COVID-19, K-ANX")

    def test_qualified_hypothesis_family_uses_owner_ledger(self):
        self.assertRejected(apa_text="korean-editing H7 참고")
        self.assertAccepted(apa_text="korean-editing H1 참고")

    # D5: heading definitions are anchored, with an explicit 과/와 joiner.
    def test_heading_definitions_are_anchored(self):
        self.assertEqual({"K3"}, set(trace.ledger_definitions("## K3 · 자료 (K9 · 메모)\n")[0]))
        self.assertEqual({"E1", "U1"}, set(trace.ledger_definitions("## E1 · 편집 판단과 U1 · 사용자 선호\n")[0]))

    # D6: heading and table labels are not definitions either.
    def test_heading_and_table_labels_are_not_definitions(self):
        self.assertEqual({}, trace.ledger_definitions("## URL · x\n## SHA-256 · y\n| URL | z |\n| SHA-256 | w |\n- DOI: v\n")[0])

    # D7: CommonMark code spans, comments and invalid link destinations.
    def test_code_comments_and_invalid_link_destinations(self):
        self.assertAccepted(apa_text="``S99`` and <!-- S98 -->")
        self.assertRejected(apa_text="[주의](S12 참조)")
        self.assertAccepted(korean_text="A-B 비교")

    # D8: bounded expansion and year-like IDs.
    def test_large_ranges_are_rejected_and_year_ids_are_endpoints(self):
        self.assertRejected(apa_text="S1–10000000")
        self.assertAccepted(korean_text="P-SONG2008–2013")

    # Review 7e3c8a4 code N1: deleting a whole family from a ledger must not
    # make its citations invisible.
    def test_deleting_a_baseline_family_keeps_its_citations_checked(self):
        self.assertRejected(apa_text="근거 S1", apa_ledger="# 근거 장부\n- A-REF: 안내\n")
        no_g = KOREAN_LEDGER.replace("## G1 · 저자\n## G2 · 저자\n", "")
        self.assertRejected(korean_text="저자 G1 참고", korean_ledger=no_g)

    # N2: qualifier lookup must not rescan the whole run for every token.
    # Measure the scanned span, not wall-clock time, so CI load cannot flake it.
    def test_qualifier_lookup_scans_a_bounded_window(self):
        spans = []
        original = trace.QUALIFIER_BEFORE

        class Recorder:
            def search(self, text, start, end):
                spans.append(end - start)
                return original.search(text, start, end)

        trace.QUALIFIER_BEFORE = Recorder()
        try:
            self.assertAccepted(apa_text="가나다라마 S1 " * 4000)
        finally:
            trace.QUALIFIER_BEFORE = original
        self.assertGreaterEqual(len(spans), 4000)
        self.assertLessEqual(max(spans), trace.QUALIFIER_WINDOW)

    def test_qualifier_accepts_no_break_space(self):
        self.assertAccepted(apa_text="korean-editing\u00a0G1 참고")

    # N3: a bare number after a comma continues the list.
    def test_comma_number_lists_are_checked(self):
        for text in ("S1, 12", "S1,12"):
            with self.subTest(text=text):
                self.assertRejected(apa_text=text)
        self.assertRejected(korean_text="N-Q1, 9")
        self.assertAccepted(apa_text="S1, 2")

    # N4: endpoint-only expansion is limited to ascending year pairs.
    def test_four_digit_ranges_are_endpoints_only_when_both_are_years(self):
        self.assertRejected(korean_text="P-SONG2013–2008")
        self.assertRejected(apa_text="S1–S1000")

    # N5: a spaced dash followed by an ordinary word is prose, not a range.
    def test_spaced_dash_before_a_word_is_not_a_range(self):
        self.assertAccepted(korean_text="K2 – 9개 조항, G1 - 2023년 개정")
        self.assertRejected(apa_text="S1 – 12.")

    # N6 / content N2: image alt text is prose and is checked.
    def test_image_alt_text_is_checked(self):
        self.assertRejected(apa_text="![S99 그림](x.png)")
        self.assertAccepted(apa_text="![S2 그림](x.png)")

    # Review 95710f4 N1: a range that follows a list must still be expanded.
    def test_ranges_after_lists_are_expanded(self):
        self.assertRejected(apa_text="S1·S2-S12 참고")
        self.assertRejected(apa_text="S1·2–12 참고")
        self.assertRejected(korean_text="N-Q1·N-Q2-N-Q9 참고")
        self.assertAccepted(apa_text="S1·2 참고")

    # Review 8363a6a (A): a descending range after a list is malformed even
    # when every endpoint is defined, and the reported span is the actual
    # last step, not the list's first item.
    def test_descending_range_after_a_list_is_malformed(self):
        for text in ("S1·S2–1 참고", "S1·2–1 참고"):
            with self.subTest(text=text):
                errors = self.check(apa_text=text)
                self.assertTrue(errors)
                self.assertTrue(any("descending range S2–1" in error for error in errors), errors)

    # Review 4a7d82a R1: a range after a range is judged against the end of
    # the first range, not against its start.
    def test_range_after_a_range_is_judged_against_its_end(self):
        errors = self.check(apa_text="S1–S4-1 참고")
        self.assertTrue(errors)
        self.assertTrue(any("descending range S4–1" in error for error in errors), errors)

    # R2: a range after a list expands every ID between its ends.
    def test_range_after_a_list_expands_its_middle(self):
        self.assertRejected(apa_text="S1·S2-S9 참고")
        korean = self.check(korean_text="G1·G2-G5")
        self.assertTrue(any("G3" in error and "G4" in error and "G5" in error for error in korean) or
                        {"G3", "G4", "G5"} <= {token for error in korean for token in error.split()}, korean)
        self.assertEqual(3, sum("source ID G" in error for error in korean), korean)

    # R3: a four-digit list end is checked for order too.
    def test_year_list_end_is_checked_for_order(self):
        errors = self.check(korean_text="P-SONG2013·2008")
        self.assertTrue(any("descending range P-SONG2013–2008" in error for error in errors), errors)
        self.assertRejected(apa_text="korean-editing P-SONG2013·2008")
        self.assertAccepted(apa_text="korean-editing P-SONG2008·2013")

    # Review 8026892: after a descending year step, the next step is judged
    # against that step's end, not against the first year.
    def test_year_step_updates_the_previous_end(self):
        text = "P-SONG2013·2008–2010"
        identifiers, end, malformed = trace._expand(text, len("P-SONG2013"), "P-SONG", "2013")
        self.assertEqual(len(text), end)
        self.assertEqual(["P-SONG2013", "P-SONG2008", "P-SONG2010"], identifiers)
        self.assertEqual("descending range P-SONG2013–2008", malformed)
        identifiers, end, malformed = trace._expand("P-SONG2013·2008·2009", len("P-SONG2013"), "P-SONG", "2013")
        self.assertEqual("descending range P-SONG2013–2008", malformed)

    # Review 28a5fd7: a zero-padded end keeps its width, so the next step is
    # not expanded through the unpadded numbers.
    def test_zero_padded_steps_keep_their_width(self):
        for text in ("S100·0001–0051", "S50·0040–0090"):
            with self.subTest(text=text):
                head = text[:text.index("·")]
                identifiers, end, malformed = trace._expand(text, len(head), head.rstrip("0123456789"), head[len(head.rstrip("0123456789")):])
                self.assertLessEqual(len(identifiers), 3, (identifiers, malformed))

    # Review 811551c (high): the next range uses the list item's own width,
    # not the width of the first ID.
    def test_list_item_keeps_its_own_width(self):
        for text in ("S12·5678–5680", "S1000·100–0102"):
            with self.subTest(text=text):
                head = text[:text.index("·")]
                identifiers, end, malformed = trace._expand(text, len(head), head.rstrip("0123456789"), head[len(head.rstrip("0123456789")):])
                self.assertEqual(3, len(identifiers), (identifiers, malformed))

    # Review adbe4bd: a four-digit chained range end is endpoint-only only
    # when the previous endpoint is also four digits.
    def test_mixed_width_range_after_list_is_still_range_checked(self):
        ledger = APA_LEDGER + "\n- S1000: endpoint\n"
        errors = self.check(apa_text="S1·S2–S1000", apa_ledger=ledger)
        self.assertTrue(any("range S2–1000 is longer than 50" in error for error in errors), errors)
        self.assertAccepted(apa_text="S1·S2008–S2013", apa_ledger=APA_LEDGER + "\n- S2008: first year\n- S2013: second year\n")

    # (medium): a range end equal to the ID before it is still recorded.
    def test_repeated_range_end_is_kept(self):
        text = "S12·1000–1000"
        identifiers, end, malformed = trace._expand(text, len("S12"), "S", "12")
        self.assertEqual(["S12", "S1000", "S1000"], identifiers, malformed)

    # Review 8363a6a (B): an ID defined only by a heading must be recognized
    # in its own skill's prose, not only by the other skill's cross-check.
    def test_heading_defined_ids_are_recognized_in_their_own_prose(self):
        self.assertAccepted(korean_text="E1 규칙.")
        self.assertAccepted(korean_text="E1·U1 참고")
        self.assertRejected(apa_text="E1 규칙.")

    # Regression 95710f4: checking a year range must not change who owns it,
    # so a valid year range qualified to another skill's ledger stays valid.
    def test_qualified_year_ranges_keep_their_owner(self):
        self.assertAccepted(apa_text="korean-editing P-SONG2008–2013 참고")

    def test_unqualified_cross_skill_ids_are_still_rejected(self):
        self.assertRejected(apa_text="E1 규칙.")
        self.assertRejected(apa_text="P-SONG2008–2013 참고")

    # Whole-candidate review F1: padded literal endpoints must not turn into
    # unpadded, defined IDs merely because they occur in an initial range.
    def test_initial_padded_range_preserves_literal_endpoints(self):
        for text in ("S01–S02", "S01–02", "S01 – S02"):
            with self.subTest(text=text):
                errors = self.check(apa_text=text)
                self.assertTrue(any("source ID S01 " in error for error in errors), errors)
                self.assertTrue(any("source ID S02 " in error for error in errors), errors)
                identifiers, end, malformed = trace._expand(text, 3, "S", "01")
                self.assertEqual(["S01", "S02"], identifiers)
                self.assertEqual(len(text), end)
                self.assertIsNone(malformed)
        self.assertAccepted(apa_text="S1–S2")
        self.assertRejected(apa_text="S01, S02")

    # Whole-candidate review F2: breaks inside image alt text separate IDs
    # and owner scopes just as ordinary inline soft/hard breaks do.
    def test_multiline_image_alt_preserves_breaks(self):
        for text in ("![S10\nS11](image.png)", "![S10  \nS11](image.png)"):
            with self.subTest(text=text):
                errors = self.check(apa_text=text)
                self.assertTrue(any("source ID S10 " in error for error in errors), errors)
                self.assertTrue(any("source ID S11 " in error for error in errors), errors)
        self.assertAccepted(apa_text="![S1\nS2](image.png)")
        self.assertRejected(apa_text="![korean-editing G1\nE1](image.png)")

    # Whole-candidate review F3: example blocks and comments cannot define
    # sources; real heading, table-first-cell and bullet definitions still do.
    def test_examples_cannot_manufacture_ledger_definitions(self):
        for example in (
            "\n```markdown\n## S99 · 예시\n```\n",
            "\n~~~\n| S99 | 예시 |\n- S98: 예시\n~~~\n",
            "\n<!--\n## S99 · 예시\n| S98 | 예시 |\n- S97: 예시\n-->\n",
            "\n    ## S99 · 들여쓴 코드\n",
        ):
            with self.subTest(example=example):
                self.assertRejected(apa_text="S99 근거", apa_ledger=APA_LEDGER + example)
                defined, errors = trace.ledger_definitions(APA_LEDGER + example)
                self.assertNotIn("S99", defined)
                self.assertNotIn("S98", defined)
                self.assertNotIn("S97", defined)
                self.assertEqual([], errors)
        for entry in (
            "\n## S99 · 실제 항목\n",
            "\n| ID | 자료 |\n| --- | --- |\n| S99 | 실제 항목 |\n",
            "\n- S99: 실제 항목\n",
        ):
            with self.subTest(entry=entry):
                self.assertAccepted(apa_text="S99 근거", apa_ledger=APA_LEDGER + entry)
        self.assertRejected(apa_text="S99 근거")

    # PR5 F-SKILLS-1: a complete ID cannot borrow a defined numeric prefix.
    def test_complete_ids_do_not_resolve_to_numbered_prefixes(self):
        for identifier in ("U-KHU2-UNKNOWN", "U-KHU2-UNKNOWN9", "N-Q3-UNKNOWN", "N-Q3-UNKNOWN9"):
            for documents in ({"korean_text": identifier}, {"apa_text": "korean-editing " + identifier}):
                with self.subTest(identifier=identifier, documents=documents):
                    errors = self.check(**documents)
                    self.assertTrue(any(f"source ID {identifier} is not defined in korean-editing ledger" in error
                                        for error in errors), errors)
        self.assertAccepted(korean_text="U-KHU2, N-Q1-3, G1-G2")

    def test_defined_compound_ids_keep_their_complete_names(self):
        identifiers = ("U-KHU2-UNKNOWN", "U-KHU2-UNKNOWN9", "N-Q3-UNKNOWN", "R2-NIKL1")
        ledger = KOREAN_LEDGER + "\n" + "\n".join(f"- {identifier}: 실제 항목" for identifier in identifiers) + "\n"
        text = ", ".join(identifiers)
        self.assertAccepted(korean_text=text, korean_ledger=ledger)
        self.assertAccepted(apa_text="korean-editing " + text, korean_ledger=ledger)
        self.assertRejected(apa_text="R2-NIKL1", korean_ledger=ledger)

    def test_range_and_list_ends_do_not_truncate_compound_ids(self):
        for text in ("N-Q1–N-Q3-UNKNOWN9", "N-Q1·N-Q3-UNKNOWN9", "N-Q1, N-Q3-UNKNOWN9"):
            with self.subTest(text=text):
                errors = self.check(korean_text=text)
                self.assertTrue(any("source ID N-Q3-UNKNOWN9 " in error for error in errors), errors)
        ledger = KOREAN_LEDGER + "\n- N-Q3-UNKNOWN9: 실제 항목\n"
        self.assertAccepted(korean_text="N-Q1, N-Q3-UNKNOWN9", korean_ledger=ledger)
        self.assertAccepted(korean_text="N-Q1-N-Q2-N-Q3")

    # F-FINAL-TRACE-1: a slash-list endpoint is a whole ID, not its prefix.
    def test_slash_lists_check_complete_compound_endpoints(self):
        for identifier in ("N-Q3-UNKNOWN", "N-Q3-UNKNOWN9"):
            for head in ("N-Q1/", "N-Q1/N-Q2/"):
                for documents in (
                    {"korean_text": head + identifier},
                    {"apa_text": "korean-editing " + head + identifier},
                ):
                    with self.subTest(identifier=identifier, documents=documents):
                        errors = self.check(**documents)
                        self.assertTrue(any(f"source ID {identifier} is not defined in korean-editing ledger" in error
                                            for error in errors), errors)

    def test_slash_list_controls_preserve_whole_ids_and_qualified_owner(self):
        for text in ("N-Q1/N-Q3", "N-Q1/3", "N-Q1/N-Q2/N-Q3"):
            with self.subTest(text=text):
                self.assertAccepted(korean_text=text)
                self.assertAccepted(apa_text="korean-editing " + text)
        for identifier in ("N-Q4", "N-Q3-UNKNOWN", "N-Q3-UNKNOWN9"):
            for text in (identifier, "N-Q1/" + identifier):
                for documents in ({"korean_text": text}, {"apa_text": "korean-editing " + text}):
                    with self.subTest(documents=documents):
                        errors = self.check(**documents)
                        self.assertTrue(any(f"source ID {identifier} is not defined in korean-editing ledger" in error
                                            for error in errors), errors)
        for identifier in ("N-Q3-UNKNOWN", "N-Q3-UNKNOWN9"):
            ledger = KOREAN_LEDGER + f"\n- {identifier}: 실제 항목\n"
            for text in (identifier, "N-Q1/" + identifier):
                with self.subTest(text=text):
                    self.assertAccepted(korean_text=text, korean_ledger=ledger)
                    self.assertAccepted(apa_text="korean-editing " + text, korean_ledger=ledger)
            errors = self.check(apa_text="N-Q1/" + identifier, korean_ledger=ledger,
                                apa_ledger=APA_LEDGER + "\n- N-Q1: 자체 문헌\n")
            self.assertTrue(any(f"{identifier} belongs to another skill ledger" in error for error in errors), errors)

    def test_slash_endpoint_recheck_does_not_scan_urls_paths_or_nonprose(self):
        for text in (
            "https://example.org/N-Q1/N-Q3-UNKNOWN9",
            "[원문](https://example.org/N-Q1/N-Q3-UNKNOWN9)",
            "[자료](references/N-Q1/N-Q3-UNKNOWN9.md)",
            "/N-Q1/N-Q3-UNKNOWN9", "references/N-Q1/N-Q3-UNKNOWN9",
            "./N-Q1/N-Q3-UNKNOWN9", "../N-Q1/N-Q3-UNKNOWN9",
            "`N-Q1/N-Q3-UNKNOWN9`", "<!-- N-Q1/N-Q3-UNKNOWN9 -->",
        ):
            with self.subTest(text=text):
                self.assertAccepted(korean_text=text)
                self.assertAccepted(apa_text=text)

    # PR5 F-SKILLS-2: only visible inline text can define a joined source.
    def test_inline_examples_cannot_define_joined_sources(self):
        for suffix in (
            "`과 S99 · 예시`",
            "<!-- 과 S99 · 예시 -->",
            "[원문](<https://example.org/과 S99 · 예시>)",
            "과 `예시` S99 · 메모",
            "과 <!-- 예시 --> S99 · 메모",
        ):
            with self.subTest(suffix=suffix):
                ledger = "# 근거 장부\n\n## S1 · 실제 문헌 " + suffix + "\n"
                self.assertEqual(({"S1": 3}, []), trace.ledger_definitions(ledger))
                errors = self.check(apa_text="S99 근거", apa_ledger=ledger)
                self.assertTrue(any("source ID S99 is not defined" in error for error in errors), errors)
        for heading in ("## S1 · 실제 문헌과 S99 · 다른 문헌", "## S1 · 실제 문헌과 **S99** · 다른 문헌"):
            with self.subTest(heading=heading):
                ledger = "# 근거 장부\n\n" + heading + "\n"
                self.assertEqual(({"S1": 3, "S99": 3}, []), trace.ledger_definitions(ledger))
                self.assertAccepted(apa_text="S1, S99 근거", apa_ledger=ledger)
        self.assertAccepted(korean_text="E1·U1")

    def test_inline_boundaries_cannot_manufacture_primary_heading_ids(self):
        for heading in (
            "## S99`예시` · 메모", "## S99<!-- 예시 --> · 메모", "## `S99` · 메모",
            "## `예시` S99 · 메모", "## <!-- 예시 --> S99 · 메모", "## [S99](https://example.org) · 메모",
        ):
            with self.subTest(heading=heading):
                self.assertEqual(({}, []), trace.ledger_definitions(heading + "\n"))
                self.assertRejected(apa_text="S99 근거", apa_ledger=heading + "\n")

    # PR5 F-SKILLS-3: five or more digits do not receive the year exception.
    def test_non_year_ranges_check_missing_interior_ids(self):
        ledger = APA_LEDGER + "\n- S10000: 시작\n- S10002: 끝\n- S100000: 시작\n- S100002: 끝\n"
        for text, missing in (
            ("S10000–S10002", "S10001"), ("S1·S10000–S10002", "S10001"),
            ("S1·10000–10002", "S10001"), ("S100000–S100002", "S100001"),
        ):
            with self.subTest(text=text):
                errors = self.check(apa_text=text, apa_ledger=ledger)
                self.assertTrue(any(f"source ID {missing} is not defined" in error for error in errors), errors)
        complete = ledger + "\n- S10001: 중간\n- S100001: 중간\n"
        self.assertAccepted(apa_text="S10000–S10002, S1·10000–10002, S100000–S100002", apa_ledger=complete)

    def test_non_year_ranges_still_obey_the_size_limit(self):
        ledger = APA_LEDGER + "\n- S9999: 시작\n- S10000: 시작\n- S20000: 끝\n"
        for text, span in (
            ("S10000–S20000", "S10000–20000"), ("S1·S10000–S20000", "S10000–20000"),
            ("S1·10000–20000", "S10000–20000"), ("S9999–S20000", "S9999–20000"),
            ("S1·9999–20000", "S9999–20000"),
        ):
            with self.subTest(text=text):
                errors = self.check(apa_text=text, apa_ledger=ledger)
                self.assertTrue(any(f"range {span} is longer than 50" in error for error in errors), errors)
        self.assertAccepted(korean_text="P-SONG2008–2013")
        self.assertAccepted(apa_text="korean-editing P-SONG2008–2013")
        self.assertAccepted(apa_text="S1·2008–2013", apa_ledger=APA_LEDGER + "\n- S2008: 시작\n- S2013: 끝\n")

    # OBS-SKILLS-1: a particle's first syllable is not a whole Hangul word.
    def test_bare_numeric_prose_does_not_start_with_a_particle(self):
        for word in ("가지", "가정", "이상", "의견", "도로", "만큼"):
            for separator in (" – ", ", "):
                with self.subTest(word=word, separator=separator):
                    self.assertAccepted(korean_text="K2" + separator + "3" + word + " 조항")
        for particle in ("은", "에서", "으로"):
            for separator in (" – ", ", "):
                with self.subTest(particle=particle, separator=separator):
                    errors = self.check(korean_text="K2" + separator + "3" + particle + " 근거 ID다")
                    self.assertTrue(any("source ID K3 is not defined" in error for error in errors), errors)

    def test_shipped_skills_are_traceable(self):
        self.assertEqual([], trace.validate_repository(ROOT))


if __name__ == "__main__":
    unittest.main()
