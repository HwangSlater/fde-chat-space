"""계획 문서 7장 함정 사례: 방 · 폴더 만들기, 보내기, 권한."""

from datetime import datetime

import pytest
from conftest import BID, DOYUN, EUNJAE, GARAM, HANEUL

from chat_space.ports import GoogleError, LoginRequired
from chat_space.service import ToolError

T1_TEXT = "📂 자료 요청 · 신용평가등급 확인서\n{@eunjae@example.com} 님, 자료 요청드립니다.\n- 올릴 곳: 03_공고별 / R26BK01850754 / 취합_T1 / CERT-005"


def req(asset="CERT-005", owner=EUNJAE, due="2026-12-05T18:00", name="신용평가등급 확인서"):
    return {"asset_ids": [asset], "name": name, "owner": owner, "due": due, "log_link": "https://docs.google.com/x"}


def test_create_space_folders_overview(env, space):
    sv, _, g, _ = env
    bid = sv.store.load("R26BK01850754")
    assert g.spaces[space]["displayName"].startswith("[R26BK01850754] ")
    assert len(g.spaces[space]["displayName"]) <= 128
    assert space in g.app_added and g.pins == [bid["overview"]]
    overview = g.messages[bid["overview"]]["body"]["text"]
    assert overview.startswith("📌 공고 개요") and "원" not in overview.split("예산 구간")[1].split("\n")[0]
    assert g.folders[bid["folders"]["초안·최종본"]]["limited"]


def test_create_twice_returns_same(env, space):
    sv, _, g, _ = env
    assert sv.create_bid_space(dict(BID))["space"] == space
    assert len(g.spaces) == 1 and len(g.pins) == 1


def test_create_resumes_after_failure(env):
    sv, _, g, _ = env
    g.fail_next = [GoogleError("끊김")]  # setup은 되는데 첫 글에서 실패하도록 순서를 맞춤
    g.fail_next = []
    original = g.create_message
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise GoogleError("끊김", retry=False)
        return original(*a, **k)
    g.create_message = flaky
    with pytest.raises(GoogleError):
        sv.create_bid_space(dict(BID))
    space = sv.create_bid_space(dict(BID))["space"]
    assert len(g.spaces) == 1 and len(g.pins) == 1 and space


def test_long_title_and_emoji(env):
    sv, _, g, _ = env
    info = dict(BID, bid_no="R26X1", title="🚀" + "가" * 200)
    name = g.spaces[sv.create_bid_space(info)["space"]]["displayName"]
    assert len(name) <= 128 and name.endswith("(마감 12/10)")


def test_outside_email_never_invited(env, space):
    sv, *_ = env
    with pytest.raises(ToolError):
        sv.invite_member(space, "someone@gmail.com")
    with pytest.raises(ToolError):
        sv.prepare_upload_folder(space, "CERT-005", "T1", "x@evil.com")


def test_not_member_blocks_send(env, space):
    sv, *_ = env
    r = sv.post_message(space, "자료:CUR-003", "📂 자료 요청 · 커리큘럼\n{@garam@example.com} 님", "T3", mention=[GARAM])
    assert r == {"not_members": [GARAM]}


def test_t1_request_needs_folder_and_blocks_values(env, space):
    sv, *_ = env
    sv.invite_member(space, EUNJAE)
    args = dict(grade="T1", mention=[EUNJAE], buttons=["업로드 완료", "보유 없음", "기한 조정 요청"], answerers=[EUNJAE])
    assert sv.post_message(space, "자료:CERT-005", T1_TEXT, request=req(), **args) == {"no_folder": ["CERT-005"]}
    sv.prepare_upload_folder(space, "CERT-005", "T1", EUNJAE)
    bad = sv.post_message(space, "자료:CERT-005", T1_TEXT + "\n등급 B0", request=req(), **args)
    assert "blocked" in bad
    ok = sv.post_message(space, "자료:CERT-005", T1_TEXT, request=req(), private_note="링크: https://drive.google.com/x",
                         private_to=EUNJAE, **args)
    assert "sent" in ok and ok["private_sent"] == EUNJAE


def test_t1_folders_isolated(env, space):
    sv, _, g, _ = env
    for email in (EUNJAE, GARAM):
        sv.invite_member(space, email)
    a = sv.prepare_upload_folder(space, "CERT-005", "T1", EUNJAE)["link"].rsplit("/", 1)[1]
    b = sv.prepare_upload_folder(space, "HR-001", "T2", GARAM)["link"].rsplit("/", 1)[1]
    assert g.can_open(a, EUNJAE) and not g.can_open(a, GARAM)
    assert g.can_open(b, GARAM) and not g.can_open(b, EUNJAE)
    assert g.can_open(a, DOYUN) and g.can_open(b, DOYUN)
    g.perms.setdefault("root03", {})["everyone@example.com"] = "reader"  # 03_공고별이 팀 전체에 공유된 상태
    assert not g.can_open(a, "everyone@example.com")
    assert not g.can_open(sv.store.load("R26BK01850754")["folders"]["초안·최종본"], "everyone@example.com")


def test_existing_member_gets_folder_on_new_request(env, space):
    sv, _, g, _ = env
    sv.invite_member(space, EUNJAE)
    sv.prepare_upload_folder(space, "CERT-001", "T3", EUNJAE)
    link = sv.prepare_upload_folder(space, "CERT-005", "T1", EUNJAE)["link"]
    assert g.perms[link.rsplit("/", 1)[1]][EUNJAE] == "writer"


def test_mention_placement(env, space):
    sv, _, g, _ = env
    sv.invite_member(space, GARAM)
    sent = sv.post_message(space, "자료:CUR-003", "📂 자료 요청 · 커리큘럼\n{@garam@example.com} 님, 부탁드립니다.", "T3", mention=[GARAM])
    text = g.messages[sent["sent"]["message"]]["body"]["text"]
    assert text.count("<users/") == 1 and "{@" not in text
    sent2 = sv.post_message(space, "일정", "🗓 일정\n마감 역산 일정입니다.", "T4", mention=[GARAM])
    text2 = g.messages[sent2["sent"]["message"]]["body"]["text"]
    assert text2.startswith("🗓 일정\n<users/") and text2.count("<users/") == 1


def test_new_thread_needs_header(env, space):
    sv, *_ = env
    with pytest.raises(ToolError):
        sv.post_message(space, "전략", "방향 메모입니다", "T3")


def test_duplicate_request_key(env, space):
    sv, *_ = env
    a = sv.post_message(space, "일정", "🗓 일정\n1차", "T4", request_key="R26BK01850754:일정:1")
    b = sv.post_message(space, "일정", "🗓 일정\n1차", "T4", request_key="R26BK01850754:일정:1")
    c = sv.post_message(space, "일정", "🗓 일정\n2차", "T4", request_key="R26BK01850754:일정:2")
    assert "sent" in a and b == {"duplicate": a["sent"]["message"]} and "sent" in c


def test_failed_returns_paste_text(env, space):
    sv, _, g, _ = env
    sv.invite_member(space, GARAM)
    g.fail_next = [LoginRequired("만료")]
    r = sv.post_message(space, "일정", "🗓 일정\n{@garam@example.com} 님 확인", "T4", mention=[GARAM])
    assert "failed" in r and "@garam" in r["paste"] and "sent" not in r


def test_retry_then_success(env, space):
    sv, _, g, _ = env
    g.fail_next = [GoogleError("429", retry=True), GoogleError("503", retry=True)]
    assert "sent" in sv.post_message(space, "일정", "🗓 일정\n공지", "T4")


def test_ten_requests_paced(env, space, monkeypatch):
    sv, _, g, _ = env
    sv.invite_member(space, GARAM)
    slept = []
    sv.sleep = slept.append
    for i in range(10):
        sv.prepare_upload_folder(space, f"CUR-{i:03d}", "T3", GARAM)
        sv.post_message(space, f"자료:CUR-{i:03d}", f"📂 자료 요청 · 커리큘럼 {i}", "T3",
                        request=req(f"CUR-{i:03d}", GARAM, name=f"커리큘럼 {i}"))
    assert len(slept) >= 9


def test_closed_space_refuses(env, space):
    sv, reader, *_ = env
    reader.close_bid_space(space, "nogo")
    with pytest.raises(ToolError):
        sv.post_message(space, "일정", "🗓 일정\n공지", "T4")
    assert sv.find_bid_space("R26BK01850754")["closed"] == "nogo"


def test_update_bid_renames(env, space):
    sv, _, g, _ = env
    sv.update_bid(space, deadline="2026-12-12T11:00")
    assert g.spaces[space]["displayName"].endswith("(마감 12/12)")
    assert sv.store.load("R26BK01850754")["deadline"] == datetime(2026, 12, 12, 11).isoformat()


def test_thread_id_accepted(env, space):
    sv, *_ = env
    a = sv.post_message(space, "일정", "🗓 일정\n1차", "T4")
    b = sv.post_message(space, a["sent"]["thread"], "2차", "T4")
    assert b["sent"]["thread"] == a["sent"]["thread"]
    assert HANEUL


def test_quant_reason_hidden_and_unknown_deadline(env):
    sv, _, g, _ = env
    info = dict(BID, bid_no="R26Q", ceo_reasons=["정량 감점 예상 5점 · 가격 배점 10점, 가격을 낮춰 메울지 대표 판단", "7억 이상, 대형사와 경쟁"])
    r = sv.create_bid_space(info)
    assert r["ceo_reasons_safe"][0].startswith("정량 감점 확인 필요") and "5점" not in str(r["ceo_reasons_safe"])
    overview = g.messages[sv.store.load("R26Q")["overview"]]["body"]["text"]
    assert "5점" not in overview and "대형사" in overview
    with pytest.raises(ToolError):
        sv.create_bid_space(dict(BID, bid_no="R26U", deadline="미확인"))
    assert "R26U" not in str(g.spaces)


def test_deadline_with_space_separator(env):
    sv, _, g, _ = env
    space = sv.create_bid_space(dict(BID, bid_no="R26S", deadline="2026-11-02 11:00"))["space"]
    assert g.spaces[space]["displayName"].endswith("(마감 11/02)")
