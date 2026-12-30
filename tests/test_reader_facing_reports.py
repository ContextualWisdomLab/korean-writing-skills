"""Static guidance contracts; behavioral evaluation is recorded separately."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read_utf8(relative_path):
    """Read a repository text file as UTF-8 regardless of the platform default."""
    return (ROOT / relative_path).read_text(encoding='utf-8')


class ReportGuidanceTests(unittest.TestCase):
    """Check the report guidance wording that routes agents to investigation first."""

    def test_route_and_delivery_scope(self):
        """SKILL.md keeps investigation tasks in agent notes, outside documents."""
        skill = read_utf8('skills/korean-editing/SKILL.md')
        self.assertIn('(references/reader-facing-reports.md)', skill)
        self.assertIn('에이전트가 더 조사할 일은 자신의 작업 노트·할 일 관리', skill)
        self.assertIn('문서 파일과 초안에는 확인 표지나 조사 과제 목록을 넣지 않는다', skill)
        self.assertIn('결과에 내재한 불확실성, 확인된 실패·제한·위험은 사실과 영향으로 보존한다', skill)
        self.assertIn('의미 보존 조건과 표기 점검을 대체하지 않는다', skill)
        self.assertNotIn('작성자용 확인 표지', skill)
        self.assertNotIn('독자용 표에 채워', skill)
        self.assertIn('교정 의뢰', skill)

    def test_inquiry_precedes_report_and_safety_is_preserved(self):
        """The report procedure describes the workflow without a phrase-swap table."""
        relative_path = 'skills/korean-editing/references/reader-facing-reports.md'
        self.assertTrue((ROOT / relative_path).exists(), 'reader-facing report procedure missing')
        text = read_utf8(relative_path)
        for term in ['원자료', '담당자', '접근', '작업 노트', '실적 → 남은 작업 → 조치 계획',
                     '결과에 내재한 불확실성', '문장 수리 절차', '표기 판단', '진척률을 보고할 때']:
            self.assertIn(term, text)
        self.assertNotIn('버릴 표현', text)
        self.assertNotIn('## 4. 문장 전환 예시', text)
        self.assertNotIn('| 주어진 사실 |', text)
        self.assertNotIn('미확인`, `확인 불가`', text)
        self.assertNotIn('완료 아님`', text)
        self.assertIn('조판 검증은 텍스트 추출과 별도로 한다', text)
        self.assertIn('(report-layout-verification.md)', text)
        self.assertIn('불필요한 부정·면책성 해설을 피한다', text)
        self.assertIn('작성자의 자기방어를 덧붙이는 문장을 반복하지 않는다', text)
        self.assertIn('독자 판단에 필요한 적용 범위·한계', text)
        self.assertIn('차단·미완료 상태', text)
        layout = read_utf8('skills/korean-editing/references/report-layout-verification.md')
        for term in ['모든 쪽을 이미지로 본다', '머리행을 반복한다',
                     '캡션은 도식에 실제로 있는 범위를 말한다', '직전 채택본과 대조한다']:
            self.assertIn(term, layout)

    def test_everyday_korean_scope(self):
        """Everyday generation uses the principles without imposing document workflows."""
        skill = read_utf8('skills/korean-editing/SKILL.md')
        for term in ['일상 대화와 짧은 답변', '음성 응답 원고',
                     '짧은 대화에 문서용 조사·퇴고 절차나 학술지 형식을 일괄 적용하지 않는다',
                     '적용 과정을 답변마다 해설하지 않는다']:
            self.assertIn(term, skill)

    def test_change_summary_precedes_details(self):
        """Report entry points surface the existing-baseline comparison first."""
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        for term in ['증감 요약 → 상세 내역', '보고서 상단', '기준값', '예상값',
                     '증감액', '증감률', '약', '추정', 'U1 사용자 선호']:
            with self.subTest(term=term):
                self.assertIn(term, text)
        for path in ['skills/korean-editing/SKILL.md', 'AGENTS.md']:
            with self.subTest(path=path):
                self.assertIn('기존 대비 증감', read_utf8(path))

    def test_change_comparison_preserves_denominator_and_uncertainty(self):
        """A headline must not turn incompatible or missing inputs into a rate."""
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        for term in ['(비교값 - 기준값) / 기준값 × 100', '기준값이 0',
                     '기준값이 없', '음수', '통화', '세금', '일회성',
                     '월 비용', '연 비용', '범위', '%p', '반올림',
                     '맞춤법만 의뢰받았다면']:
            with self.subTest(term=term):
                self.assertIn(term, text)

    def test_zero_baseline_does_not_invent_occurrence(self):
        """Zero-to-zero and projected costs keep their distinct factual status."""
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        for term in ['0 → 0', '변동 없음', '실제 발생과 예상 발생',
                     '증감률은 산출하지 않는다']:
            with self.subTest(term=term):
                self.assertIn(term, text)
        self.assertNotIn('증감액과 신규 발생 사실을 쓰고', text)

    def test_incompatible_scopes_do_not_produce_a_difference(self):
        """Unmatched scopes cannot justify an absolute change either."""
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        self.assertIn('환산 근거가 없으면 차이도 계산하지 않는다', text)
        self.assertNotIn('기준값이 음수이거나 비교 범위가 다르면', text)

    def test_first_year_total_needs_a_total_baseline(self):
        """Recurring-only history cannot establish a total-cost growth rate."""
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        self.assertIn('기존 총비용의 포함 항목도 확인한다', text)
        self.assertIn('총비용 증가율을 단정하지 않는다', text)

    def test_incident_report_contract(self):
        """Guard the applied guidance, not an AI-generated document's quality."""
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        for term in [
            '## 장애 보고서의 필수 대조',
            '첫 독자', '요청자 관점', '다른 고객', '공급자 응답',
            '발생·인지·복구 시작·복구 조치 완료·정상 가동',
            '장애 영향 관측시간', '연속 이용 불가 시간',
            '측정값 0', '시각을 먼저',
            '현상 → 직접 원인 → 최초 촉발 요인',
            '기준 진술문(Criterion)', '등급별 기술문(Descriptors)',
            '단순 감시', '착수일·관리번호·실제 적용·검증 상태',
        ]:
            with self.subTest(term=term):
                self.assertIn(term, text)

    def test_incident_report_route_and_visual_scope(self):
        """Keep incident checks discoverable and distinguish current/target diagrams."""
        skill = read_utf8('skills/korean-editing/SKILL.md')
        layout = read_utf8('skills/korean-editing/references/report-layout-verification.md')
        self.assertIn('장애 보고서의 필수 대조', skill)
        for term in ['현행 구성과 목표 구성', '평가 기준과 등급별 기술문', '시각을 먼저']:
            with self.subTest(term=term):
                self.assertIn(term, layout)
    def test_context_free_reader_can_read_document_alone(self):
        """Undecided items carry their reason, decision condition, owner, and timing."""
        skill = read_utf8('skills/korean-editing/SKILL.md')
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        for term in ['맥락 없는 독자가 단독으로 읽을 수 있게 쓴다',
                     '무엇이 미확정인가', '왜 미확정인가',
                     '무엇이 정해지면 확정되는가', '누가 언제 정하는가',
                     '약어와 영문 머리글자는 첫 등장 때',
                     '대화 맥락이나 작성 시점에 기대는 표현', '수치에는 측정 조건과 기준을 붙인다',
                     '맥락 없는 독자 기준으로 자가 점검한다',
                     '합성 예: 미확정 항목 보완 전후',
                     '맥락을 보완한다는 이유로 사실을 만들지 않는다']:
            with self.subTest(term=term):
                self.assertIn(term, text)
        self.assertIn('앞선 대화와 내부 기록을 모르는 독자가 단독으로 읽어도', skill)
        self.assertIn('#맥락-없는-독자가-단독으로-읽을-수-있게-쓴다', skill)

    def test_defensive_writing_is_corrected(self):
        """Verified facts are stated plainly; only unverified items stay marked."""
        skill = read_utf8('skills/korean-editing/SKILL.md')
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        for term in ['방어적으로 쓰지 않는다',
                     '확인한 사실은 단정해 쓴다',
                     '확인하지 못한 것만 미확인으로 구분한다',
                     '모든 문장에 단서를 붙이는 글',
                     '책임 회피성 표현을 쓰지 않는다',
                     '근거 없는 가능성을 나열하지 않는다',
                     '확정 조건 없는 미확정 표기는 방어적 글쓰기다',
                     '합성 예: 방어적 문장과 교정 문장',
                     '배포가 완료됐습니다']:
            with self.subTest(term=term):
                self.assertIn(term, text)
        self.assertIn('방어적으로 쓰지 않는다', skill)
        self.assertIn('#방어적으로-쓰지-않는다', skill)

    def test_incident_report_required_fields_are_not_omitted(self):
        """Incident reports fill every form field, including duration and grade."""
        skill = read_utf8('skills/korean-editing/SKILL.md')
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        for term in ['장애 보고서는 필수 항목을 빠짐없이 적는다',
                     '발생 시간', '인지 시간', '복구 시작 시간',
                     '정상 가동 시간', '복구 완료 시간', '총 장애시간',
                     '장애 등급', '양식에 있는 항목을 비워 두지 않는다',
                     '미확인 사유', '확정 조건', '담당자', '확정 시점',
                     '양식이 종료 시점을 지정하면 그 시점을 우선하고',
                     '별도 기준이 없을 때만 발생 시간부터 복구 완료 시간까지 계산한다',
                     '등급 기준표와 대조해 적는다',
                     '제출 전 양식 항목을 대조한다',
                     '합성 예: 필수 항목이 빠진 표와 채운 표']:
            with self.subTest(term=term):
                self.assertIn(term, text)
        self.assertIn('장애 보고서는 양식의 항목을 비워 두지 않는다', skill)
        self.assertIn('#장애-보고서는-필수-항목을-빠짐없이-적는다', skill)

    def test_incident_duration_preserves_both_end_points(self):
        """The form's end point wins; completion is only the default."""
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        skill = read_utf8('skills/korean-editing/SKILL.md')
        self.assertIn('발생 16:32, 정상 가동 17:20, 복구 완료 17:30', text)
        self.assertIn('정상 가동 기준 총 장애시간은 48분', text)
        self.assertIn('복구 완료 기준은 58분', text)
        self.assertIn('발생 시간과 양식이 지정한 종료 시점으로 다시 계산한다', text)
        self.assertIn('별도 기준이 없으면 복구 완료 시점을 쓴다', text)
        self.assertIn('총 장애시간 58분(발생부터 복구 완료까지, 양식에 별도 기준 없음)', text)
        self.assertIn('양식이 지정한 종료 시점을 우선해 계산한다', skill)
        self.assertIn('양식에 별도 기준이 없으면 발생부터 복구 완료까지 계산', skill)

    def test_verified_facts_keep_scope_and_conditions(self):
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        skill = read_utf8('skills/korean-editing/SKILL.md')
        for document in [text, skill]:
            self.assertIn('확인한 범위와 조건은 유지하고 불필요한 추정 표현만 뺀다', document)
            self.assertNotIn('조건 없이 단정한다', document)
        self.assertIn('결제 서비스의 서비스 수준 협약', text)
        self.assertNotIn('결제 API', text)

    def test_checklist_does_not_ship_placeholders(self):
        """The drafting checklist never tells agents to write placeholder markers."""
        text = read_utf8('skills/korean-editing/references/drafting-checklist.md')
        self.assertIn('초안과 문서 파일에는 확인 표지·공란·조사 과제를 넣지 않는다', text)
        self.assertNotIn('[확인 필요]', text)
        self.assertIn('reader-facing-reports.md', text)

    def test_instruction_sentences_name_who_and_to_whom(self):
        """Instruction reports name the actor and the recipient."""
        text = read_utf8('skills/korean-editing/references/reader-facing-reports.md')
        skill = read_utf8('skills/korean-editing/SKILL.md')
        for term in ['지시·요구·재촉·전달은 누가 누구에게 했는지 적는다',
                     '행위자(누가)와 받는 사람(누구에게)을 반드시 적는다',
                     '미완성 문장으로 보고 다시 쓴다',
                     '제가 담당 봇에게 적용 뒤 큐 감소를 실측하라고 요구했습니다']:
            with self.subTest(term=term):
                self.assertIn(term, text)
        self.assertIn('누가 누구에게 했는지를 적고', skill)



if __name__ == '__main__':
    unittest.main()
