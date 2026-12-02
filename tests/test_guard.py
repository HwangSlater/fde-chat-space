"""보안 검사: 막아야 할 글과 막으면 안 되는 글(홍비 님 request-templates.md 문안)."""

import pytest

from chat_space.guard import check_message, check_space_name, is_company_email

# 홍비 님 문안(「@{담당자}」 → 「{@이메일}」, T1 · T2는 폴더명만으로 고친 뒤)
T1_REQUEST = """📂 자료 요청 · 신용평가등급 확인서
{@eunjae@example.com} 님, 제안서 작성용 자료 요청드립니다.
- 자료: 신용평가등급 확인서 (자료 목록 ID: CERT-005)
- 조건: 입찰공고일 기준 유효한 것
- 용도: [R26BK01850754-000] 정량 평가 서류
- 기한: 12/03 18시 (제출 마감 D-5)
- 올릴 곳: 03_공고별 / R26BK01850754 / 취합_T1 / CERT-005
- 취합_T1 폴더는 오은재·서하늘·대표만 열람할 수 있습니다. 스페이스에 파일을 직접 첨부하지 말고 위 폴더에 올려 주세요.
[업로드 완료] [보유 없음] [기한 조정 요청]"""

EXTERNAL = """📂 자료 요청 · 실적증명서(통신 대기업 B)
{@eunjae@example.com} 님, 발급에 시간이 걸리는 자료라 먼저 요청드립니다.
- 자료: 실적증명서 (자료 목록 ID: PERF-001), 입찰참가 기준일로부터 6개월 이내 발급본
- 용도: [R26BK01850754] 유사 실적 증빙
- 기한: 11/28 (발급 소요 7일 반영, 제출 마감 D-12)
- 올릴 곳: 03_공고별 / R26BK01850754 / 취합_T3 / PERF-001"""

REMINDERS = [
    "{@garam@example.com} 님, 커리큘럼 요청 기한이 내일(12/03 18시)입니다. 현재 미회신 상태입니다.",
    "{@haneul@example.com} 이력서(정다솔) 기한(12/03)이 지났고 미회신입니다. 이 공고 미회신 3건",
]

PASS_WORDS = ["교육 인원 25명 내외", "직원 수 확인", "지원 대상", "원본 제출", "A안 · B안 중 고르기",
              "공고번호 R26BK01850754-000", "사업자번호 123-45-67890", "D-3", "6개월 이내", "1회 50분"]


@pytest.mark.parametrize("grade", ["T1", "T2"])
def test_team_templates_pass_for_sensitive(grade):
    for text in [T1_REQUEST, EXTERNAL, *REMINDERS, *PASS_WORDS]:
        assert check_message(grade, [text]) == [], text


def test_t3_link_allowed():
    assert check_message("T3", ["올릴 곳: https://drive.google.com/drive/folders/abc010B0x12345678"]) == []


@pytest.mark.parametrize("text", [
    "신용등급 B0 확인서 올려 주세요",
    "등급 BBB+ 입니다",
    "매출 31억 증빙",
    "사업금액 4,720만 원",
    "47,200,000원",
    "확인서.pdf 를 올려 주세요",
    "링크: https://drive.google.com/drive/folders/abc",
    "docs.google.com/spreadsheets/d/xyz",
])
def test_sensitive_values_blocked(text):
    assert check_message("T1", [text])
    assert check_message("T3", [text]) == []  # T3 · T4 글에는 금액 · 링크가 있어도 됨


@pytest.mark.parametrize("text", [
    "주민번호 900101-1234567",
    "연락처 010-1234-5678",
    "연락처 ０１０ １２３４ ５６７８",
    "01012345678로 전화",
])
def test_personal_blocked_any_grade(text):
    for grade in ["T1", "T2", "T3", "T4"]:
        assert check_message(grade, [text]), (grade, text)


def test_personal_inside_url_ignored():
    assert check_message("T4", ["https://example.com/a/01012345678"]) == []


def test_bad_grade():
    """잘못된 등급은 「보안 검사에 걸림」이 아니라 오류(시험 12/2: 스킬이 보안 문제로 잘못 안내하던 것)."""
    for g in ("T9", "", "t3"):
        with pytest.raises(ValueError, match="등급은"):
            check_message(g, ["안녕하세요"])


def test_buttons_checked_too():
    assert check_message("T1", ["본문", "B0 맞음"])


def test_space_name():
    assert check_space_name("[R26BK01850754] 리빙랩 운영 (마감 12/05)") == []
    assert check_space_name("[R1] 010-1234-5678 문의 (마감 12/05)")


def test_company_email():
    assert is_company_email("Haneul@Example.COM", "example.com")
    assert not is_company_email("x@gmail.com", "example.com")
    assert not is_company_email("x@example.com.evil.com", "example.com")
    assert not is_company_email("a@b@example.com", "example.com")
    assert not is_company_email("x@example.com", "")
