"""버튼 없는 방식(서하늘 이름으로 보내고 답장으로 받음, 12/2 결정)."""

from datetime import datetime

import pytest
from conftest import BID, DOYUN, EUNJAE, GARAM, HANEUL
from fake_google import FakeGoogle

from chat_space.daily import run_daily_check
from chat_space.reading import Reader
from chat_space.service import Service
from chat_space.settings import Settings
from chat_space.store import Store


@pytest.fixture
def renv(tmp_path):
    g = FakeGoogle(as_user=True)
    settings = Settings(company_domain="example.com", operator_email=HANEUL, operator_name="서하늘",
                        ceo_email=DOYUN, ceo_name="권도윤", bids_root_folder="root03")
    sv = Service(settings, Store(tmp_path), g, g, g, clicks=None, now=lambda: datetime(2026, 12, 2, 9),
                 sleep=lambda s: None)
    space = sv.create_bid_space(dict(BID))["space"]
    return sv, Reader(sv), g, space


def ask_ceo(sv, space):
    return sv.post_message(space, "승인", "✅ 참여 결정\n{@doyun@example.com} 대표님, 참여 여부를 정해 주세요.", "T3",
                           mention=[DOYUN], answerers=[DOYUN], buttons=["Go", "No-go"],
                           request_key="R26BK01850754:승인:go:1")


def test_buttons_become_reply_hint(renv):
    sv, _, g, space = renv
    r = ask_ceo(sv, space)
    body = g.messages[r["sent"]["message"]]["body"]
    assert "cardsV2" not in body and "답장으로 번호를 적어 주세요: 1 Go / 2 No-go" in body["text"]
    assert sv.find_bid_space("R26BK01850754")["buttons"] is False


def test_ceo_reply_read_as_choice_only_from_ceo(renv):
    sv, reader, g, space = renv
    sv.invite_member(space, EUNJAE)
    thread = g.messages[ask_ceo(sv, space)["sent"]["message"]]["thread"]
    g.human_reply(space, thread, EUNJAE, "1", "2026-12-02T11:00:00")
    g.human_reply(space, thread, DOYUN, "2 인력 부족", "2026-12-02T11:05:00")
    rows = [r for r in reader.read_thread(space, "승인") if r["kind"] == "답장"]
    assert rows[0]["from_mentioned"] is False and rows[0]["choice"] is None
    assert rows[1]["from_mentioned"] and rows[1]["choice"] == "No-go"
    assert all(r["message"] not in sv.store.load("R26BK01850754")["messages"] for r in rows)  # 내 글은 답장이 아님


def test_t1_link_goes_by_share_mail(renv):
    sv, _, g, space = renv
    sv.invite_member(space, EUNJAE)
    link = sv.prepare_upload_folder(space, "CERT-005", "T1", EUNJAE)["link"]
    assert (link.rsplit("/", 1)[1], EUNJAE) in g.notified
    sv.prepare_upload_folder(space, "CUR-003", "T3", EUNJAE)
    assert len(g.notified) == 1  # T3는 채팅방 글에 링크를 써도 되니 메일 없음
    r = sv.post_message(space, "자료:CERT-005", "📂 자료 요청 · 신용평가등급 확인서\n{@eunjae@example.com} 님", "T1",
                        mention=[EUNJAE], private_note="https://drive.google.com/x", private_to=EUNJAE,
                        request={"asset_ids": ["CERT-005"], "name": "신용평가등급 확인서", "owner": EUNJAE,
                                 "due": "2026-12-03T18:00"})
    assert "sent" in r and r["private_note"].startswith("보내지 않음")


def test_daily_uses_reply_choice(renv):
    sv, _, g, space = renv
    sv.invite_member(space, GARAM)
    sv.prepare_upload_folder(space, "CUR-003", "T3", GARAM)
    r = sv.post_message(space, "자료:CUR-003", "📂 자료 요청 · 커리큘럼\n{@garam@example.com} 님", "T3", mention=[GARAM],
                        answerers=[GARAM], buttons=["업로드 완료", "보유 없음", "기한 조정 요청"],
                        request={"asset_ids": ["CUR-003"], "name": "커리큘럼", "owner": GARAM, "due": "2026-12-03T18:00"})
    thread = r["sent"]["thread"]
    g.human_reply(space, thread, GARAM, "3 다음 주 월요일 가능", "2026-12-02T10:00:00")
    assert run_daily_check(sv, datetime(2026, 12, 2, 11))["reminded"] == 1  # 기한 조정은 끝이 아님
    g.human_reply(space, thread, GARAM, "보유 없음", "2026-12-02T12:00:00")
    rep = run_daily_check(sv, datetime(2026, 12, 3, 9))
    assert rep["negative"] == 1 and rep["finished"] == 1 and rep["escalated"] == 0


def test_overdue_without_private_note(renv):
    """시험(12/2): 사람 계정 방식에서 기한 지남 알림이 요청 기록 링크를 비공개 글로 보내려다 Google에 거절당해 매일 알림이 멈추던 것."""
    sv, _, g, space = renv
    sv.invite_member(space, GARAM)
    sv.prepare_upload_folder(space, "CUR-003", "T3", GARAM)
    sv.post_message(space, "자료:CUR-003", "📂 자료 요청 · CUR-003\n{@garam@example.com} 님, 부탁드립니다.", "T3",
                    mention=[GARAM], buttons=["업로드 완료", "보유 없음", "기한 조정 요청"], answerers=[GARAM],
                    request={"asset_ids": ["CUR-003"], "name": "CUR-003", "owner": GARAM, "due": "2026-12-03T18:00",
                             "log_link": "https://docs.google.com/x"}, request_key="R26BK01850754:자료:CUR-003:요청:1")
    report = run_daily_check(sv, now=datetime(2026, 12, 5, 9))
    assert report["escalated"] == 1
    texts_ = [m["body"]["text"] for m in g.messages.values()]
    assert any("기한" in t and "미회신" in t for t in texts_)
    assert not any("privateMessageViewer" in m["body"] for m in g.messages.values())


def test_다시_알림은_답장으로_읽지_않는다(renv):
    """시험(12/2 Desktop E2E): 사람 계정 방식에서 도구가 보낸 다시 알림이 스레드를 읽을 때 「답장」으로 나오던 것."""
    sv, reader, g, space = renv
    sv.invite_member(space, GARAM)
    sv.prepare_upload_folder(space, "CUR-003", "T3", GARAM)
    sv.post_message(space, "자료:CUR-003", "📂 자료 요청 · CUR-003\n{@garam@example.com} 님, 부탁드립니다.", "T3",
                    mention=[GARAM], buttons=["업로드 완료", "보유 없음", "기한 조정 요청"], answerers=[GARAM],
                    request={"asset_ids": ["CUR-003"], "name": "CUR-003", "owner": GARAM, "due": "2026-12-03T18:00",
                             "log_link": "https://docs.google.com/x"}, request_key="R26BK01850754:자료:CUR-003:요청:1")
    assert run_daily_check(sv, now=datetime(2026, 12, 2, 9))["reminded"] == 1
    assert [r for r in reader.read_thread(space, "자료:CUR-003") if r["kind"] == "답장"] == []
