"""여러 PC: 공고별 기록이 드라이브에 있어서, 다른 PC(다른 사람 계정)에서도 같은 채팅방을 찾아 이어 쓴다."""

from datetime import datetime

from conftest import BID, DOYUN, GARAM, HANEUL
from fake_google import FakeGoogle

from chat_space.daily import run_daily_check
from chat_space.drive_store import DriveStore
from chat_space.reading import Reader
from chat_space.service import Service
from chat_space.settings import Settings
from chat_space.store import Store


def pc(g, tmp, operator):
    s = Settings(company_domain="example.com", operator_email=operator, operator_name="",
                 ceo_email=DOYUN, ceo_name="권도윤", bids_root_folder="root03")
    sv = Service(s, DriveStore(g, "root03", Store(tmp)), g, g, g, clicks=None,
                 now=lambda: datetime(2026, 12, 2, 9), sleep=lambda x: None)
    return sv, Reader(sv)


def test_second_pc_continues(tmp_path):
    g = FakeGoogle(as_user=True)
    a, _ = pc(g, tmp_path / "pc1", HANEUL)
    space = a.create_bid_space(dict(BID))["space"]
    a.invite_member(space, GARAM)
    a.prepare_upload_folder(space, "CUR-003", "T3", GARAM)
    first = a.post_message(space, "자료:CUR-003", "📂 자료 요청 · 커리큘럼\n{@garam@example.com} 님", "T3", mention=[GARAM],
                           answerers=[GARAM], buttons=["업로드 완료", "보유 없음"],
                           request={"asset_ids": ["CUR-003"], "name": "커리큘럼", "owner": GARAM,
                                    "due": "2026-12-03T18:00"}, request_key="k1")

    b, rb = pc(g, tmp_path / "pc2", "minsu@example.com")  # 다른 PC, 다른 사람
    found = b.find_bid_space("R26BK01850754")
    assert found["found"] and found["space"] == space
    again = b.post_message(space, "자료:CUR-003", "확인 부탁드립니다", "T3")
    assert again["sent"]["thread"] == first["sent"]["thread"]
    assert b.post_message(space, "자료:CUR-003", "📂 자료 요청 · 커리큘럼\n{@garam@example.com} 님", "T3",
                          mention=[GARAM], request_key="k1") == {"duplicate": first["sent"]["message"]}
    g.human_reply(space, first["sent"]["thread"], GARAM, "1", "2026-12-02T23:00:00")
    assert [r["choice"] for r in rb.read_thread(space, "자료:CUR-003") if r["kind"] == "답장"] == ["업로드 완료"]

    # 매일 알림을 두 번째 PC에서 돌려도 공고 담당자(서하늘)에게 알리고, 기록은 첫 PC도 본다
    assert run_daily_check(b, datetime(2026, 12, 3, 9))["finished"] == 1
    assert a.store.load("R26BK01850754")["requests"]["k1"]["state"] == "done"
    assert a.store.load("R26BK01850754")["owner_email"] == HANEUL


def test_concurrent_saves_merge(tmp_path):
    g = FakeGoogle(as_user=True)
    a, _ = pc(g, tmp_path / "pc1", HANEUL)
    space = a.create_bid_space(dict(BID))["space"]
    b, _ = pc(g, tmp_path / "pc2", HANEUL)
    old = b.store.load("R26BK01850754")                    # 두 번째 PC가 먼저 읽어 둠
    a.post_message(space, "일정", "🗓 일정\n공지", "T4", request_key="sched")
    old["notices"].append("dday:7")
    b.store.save(old)                                       # 낡은 기록으로 저장해도
    merged = a.store.load("R26BK01850754")
    assert any(m["request_key"] == "sched" for m in merged["messages"].values()) and "dday:7" in merged["notices"]
