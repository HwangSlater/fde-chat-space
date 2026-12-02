"""기존 스페이스(도구가 만들지 않은 방)에 바로 쓰고 읽기."""

from datetime import datetime

import pytest
from conftest import DOYUN, GARAM, HANEUL
from fake_google import FakeGoogle

from chat_space.service import Service, ToolError
from chat_space.settings import Settings
from chat_space.spaces import OpenSpaces, space_name
from chat_space.store import Store


@pytest.fixture
def os_(tmp_path):
    g = FakeGoogle(as_user=True)
    s = Settings(company_domain="example.com", operator_email=HANEUL, operator_name="",
                 ceo_email=DOYUN, ceo_name="", bids_root_folder="root03")
    sv = Service(s, Store(tmp_path), g, g, g, clicks=None, now=lambda: datetime(2026, 12, 2, 9), sleep=lambda x: None)
    team = g.setup_space("경영지원팀", [GARAM])["name"]   # 사람이 손으로 만든 방
    return OpenSpaces(sv), g, team


def test_links_accepted():
    assert space_name("https://mail.google.com/chat/u/0/#chat/space/AAQAxyz") == "spaces/AAQAxyz"
    assert space_name("https://chat.google.com/room/AAQAxyz?cls=7") == "spaces/AAQAxyz"
    assert space_name("spaces/AAQAxyz") == "spaces/AAQAxyz"
    with pytest.raises(ToolError):
        space_name("경영지원팀")


def test_send_mention_and_read_choice(os_):
    o, g, team = os_
    r = o.send(team, "{@garam@example.com} 님, 커리큘럼 최신본 있으세요?", "T3", mention=[GARAM], buttons=["있음", "없음"])
    text = g.messages[r["sent"]["message"]]["body"]["text"]
    assert text.startswith("<users/") and "1 있음 / 2 없음" in text
    g.human_reply(team, r["sent"]["thread"], GARAM, "2", "2026-12-02T11:00:00")
    rows = o.read(team)
    assert len(rows) == 1 and rows[0]["choice"] == "없음" and rows[0]["who"] == GARAM
    again = o.send(team, "추가 질문입니다", "T3", thread=r["sent"]["thread"])
    assert again["sent"]["thread"] == r["sent"]["thread"]


def test_guards(os_):
    o, _, team = os_
    assert o.send(team, "{@eunjae@example.com} 님", "T3", mention=["eunjae@example.com"]) == {"not_members": ["eunjae@example.com"]}
    assert "blocked" in o.send(team, "매출 31억 증빙", "T1")
    with pytest.raises(ToolError):
        o.send(team, "안녕", "T4", mention=["x@gmail.com"])
    assert o.send(team, "같은 글", "T4")["sent"] and o.send(team, "같은 글", "T4")["duplicate"]
