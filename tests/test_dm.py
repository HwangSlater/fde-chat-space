"""1:1 채팅: 로그인한 사람 이름으로 보내고, 상대 답장을 읽는다."""

from datetime import datetime

import pytest
from conftest import DOYUN, GARAM, HANEUL
from fake_google import FakeGoogle

from chat_space.dm import DirectMessages
from chat_space.service import Service, ToolError
from chat_space.settings import Settings
from chat_space.store import Store


@pytest.fixture
def dm(tmp_path):
    g = FakeGoogle(as_user=True)
    s = Settings(company_domain="example.com", operator_email=HANEUL, operator_name="",
                 ceo_email=DOYUN, ceo_name="", bids_root_folder="root03")
    sv = Service(s, Store(tmp_path), g, g, g, clicks=None, now=lambda: datetime(2026, 12, 2, 9), sleep=lambda x: None)
    return DirectMessages(sv), g


def test_send_opens_dm_once_and_reads_choice(dm):
    d, g = dm
    r = d.send(GARAM, "커리큘럼(AI 실무 18시간) 최신본 갖고 계세요?", "T3", buttons=["있음", "없음"])
    space = r["sent"]["space"]
    assert "답장으로 번호를 적어 주세요: 1 있음 / 2 없음" in g.messages[r["sent"]["message"]]["body"]["text"]
    r2 = d.send(GARAM, "추가로 하나 더 여쭙니다", "T3")
    assert r2["sent"]["space"] == space and len(g.dms) == 1          # 같은 DM을 다시 씀
    assert d.send(GARAM, "추가로 하나 더 여쭙니다", "T3")["duplicate"]  # 같은 글은 한 번만
    g.human_reply(space, "", GARAM, "2 작년 판만 있어요", "2026-12-02T11:00:00")
    rows = d.read(GARAM)
    assert len(rows) == 1 and rows[0]["choice"] is None                 # 바로 앞 내 글에는 번호 안내가 없음


def test_choice_follows_latest_question(dm):
    d, g = dm
    space = d.send(GARAM, "자료 있으세요?", "T3", buttons=["있음", "없음"])["sent"]["space"]
    g.human_reply(space, "", GARAM, "1", "2026-12-02T11:00:00")
    assert d.read(GARAM)[0]["choice"] == "있음"
    assert d.read(GARAM)[0]["text"].startswith("채팅방에서 온 글: «")


def test_guards(dm):
    d, _ = dm
    with pytest.raises(ToolError):
        d.send("x@gmail.com", "안녕하세요", "T4")
    assert "blocked" in d.send(GARAM, "신용등급 B0 확인서 주세요", "T1")
    assert "blocked" in d.send(GARAM, "010-1234-5678로 연락 주세요", "T4")
    assert d.read("nobody@example.com") == []
