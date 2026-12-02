"""실제처럼 쓴 글 · 답장으로 찾은 것(정답 먼저 가상 시험 155건, 12/2)."""
import pytest

from chat_space.cards import parse_choice
from chat_space.guard import check_message, check_space_name

BTN = ["업로드 완료", "보유 없음", "기한 조정 요청"]


@pytest.mark.parametrize("text", ["+82 10-1234-5678", "+82-10-1234-5678", "82 10 1234 5678", "+82 (0)10-1234-5678", "＋８２ １０－１２３４－５６７８"])
def test_국제_꼴_휴대전화도_막음(text):
    assert check_message("T3", [f"연락처 {text}"])


@pytest.mark.parametrize("text", ["계약금액 ₩30,000,000", "KRW 30,000,000", "금액은 30,000,000입니다", "일억 오천만 원", "사억 규모"])
def test_T1_금액_여러_꼴(text):
    assert check_message("T1", [text])


@pytest.mark.parametrize("text", ["천만에요, 올려 주셔서 감사합니다", "공고번호 R26BK01850754", "사업자번호 123-45-67890", "D-5까지", "인원 30명"])
def test_T1_금액이_아닌_것은_통과(text):
    assert check_message("T1", [text]) == []


def test_국내_꼴_그대로():
    assert check_message("T4", ["010-1234-5678"]) and check_space_name("홍길동 010 1234 5678")


@pytest.mark.parametrize("reply, want", [
    ("1", "업로드 완료"), ("1번", "업로드 완료"), ("1. 업로드 완료", "업로드 완료"), (" 1 업로드 완료", "업로드 완료"),
    ("1 올렸어요", "업로드 완료"), ("2) 없어요", "보유 없음"), ("３", "기한 조정 요청"), ("업로드 완료했습니다", "업로드 완료"),
    ("보유없음", "보유 없음"),
    ("1시간 뒤에 올릴게요", None), ("1차본만 있어요", None), ("1부 올렸습니다", None), ("2주 정도 걸려요", None),
    ("1 시간 뒤에요", None), ("1,2", None), ("1번째 파일은요", None), ("잠시만요", None), ("4", None),
])
def test_숫자로_시작하는_평범한_답장은_결정이_아님(reply, want):
    assert parse_choice(reply, BTN) == want


from chat_space.service import ToolError  # noqa: E402

from conftest import GARAM  # noqa: E402


def test_공고명을_바꿀_때도_주민번호_검사(env, space):
    sv, _, g, _ = env
    before = g.spaces[space]["displayName"]
    with pytest.raises(ToolError, match="개인정보"):
        sv.update_bid(space, title="리빙랩 900101-1234567")
    assert g.spaces[space]["displayName"] == before


def test_마감_날짜를_못_읽으면_한국어_오류(env, space):
    sv, *_ = env
    with pytest.raises(ToolError, match="입찰마감"):
        sv.update_bid(space, deadline="2026/12/10 오후 6시")


def test_닫힌_방은_이름을_바꿔도_종료_표시를_지킴(env, space):
    sv, reader, g, _ = env
    reader.close_bid_space(space, "done")
    sv.update_bid(space, deadline="2026-12-12T11:00")
    assert g.spaces[space]["displayName"].endswith(" · 종료")


def test_본문의_멘션_자리만_써도_멘션(env, space):
    """시험(12/2): mention 칸 없이 {@이메일}만 쓰면 그 글자가 그대로 나가고 알림도 안 가던 것."""
    sv, _, g, _ = env
    sv.invite_member(space, GARAM)
    r = sv.post_message(space, "일정", "🗓 일정\n{@" + GARAM + "} 확인 부탁드립니다", "T4")
    text = g.messages[r["sent"]["message"]]["body"]["text"]
    assert "{@" not in text and "<users/" in text


def test_멘션_자리의_회사_밖_이메일은_막음(env, space):
    sv, *_ = env
    with pytest.raises(ToolError, match="회사 밖"):
        sv.post_message(space, "일정", "🗓 일정\n{@someone@gmail.com} 확인", "T4")
