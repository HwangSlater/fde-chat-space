"""읽기와 버튼 반영: 버튼 보관함 비우기, 스레드 읽기, 채팅방 첨부 찾기, 채팅방 닫기."""

from __future__ import annotations

from . import cards, naming, texts
from .ports import ClickEvent
from .service import Service, ToolError


class Reader:
    def __init__(self, service: Service):
        self.sv = service

    # ── 버튼 보관함 ──
    def sync_clicks(self) -> int:
        """보관함의 버튼 누름을 기록 · 글에 반영하고, 반영한 것만 보관함에서 지운다. 잠금 안에서 부른다."""
        sv = self.sv
        if sv.clicks is None:
            return 0
        meta = sv.store.meta()
        seen = set(meta["seen_events"])
        done: list[str] = []
        events = sorted(sv._retry(sv.clicks.pull), key=lambda e: e.time)
        for ev in events:
            if ev.event_id in seen:
                done.append(ev.event_id)
                continue
            bid = sv.store.find_by_space(ev.space)
            if bid is None or ev.message not in bid["messages"]:
                done.append(ev.event_id)  # 우리 글이 아니면 버림
                continue
            self._apply(bid, ev)
            sv.store.save(bid)
            done.append(ev.event_id)
            seen.add(ev.event_id)
        meta["seen_events"] = list(seen)
        sv.store.save_meta(meta)
        if done:
            sv._retry(sv.clicks.ack, done)
        return len(done)

    def _apply(self, bid: dict, ev: ClickEvent) -> None:
        sv = self.sv
        msg = bid["messages"][ev.message]
        button = ev.params.get("btn", "")
        valid = ev.user_id in msg["answerers"]
        email = next((e for e, u in bid["members"].items() if u == ev.user_id), ev.user_email)
        bid["events"].append({"time": ev.time, "kind": "버튼", "who": email, "message": ev.message,
                              "request_key": msg["request_key"], "button": button, "inputs": ev.inputs,
                              "valid": valid, "thread": msg["thread"]})
        if not valid:
            who = "대표님" if msg["answerers"] == [bid["members"].get(sv.s.ceo_email.lower())] else "요청받은 분"
            sv._send(bid, msg["thread"].split(":", 1)[1],
                     {"text": texts.WRONG_CLICKER.format(who=who), "privateMessageViewer": {"name": ev.user_id}},
                     f"{ev.event_id}:wrong")
            return
        final = button in cards.FINAL_BUTTONS
        if msg["final"] and msg["final"]["time"] >= ev.time:
            return  # 늦게 누른 것이 이미 반영됨
        msg.setdefault("status", "")
        msg["status"] += cards.status_line(email.split("@")[0], button, ev.time[5:16].replace("T", " "))
        if final:
            msg["final"] = {"button": button, "time": ev.time}
        body = {"text": msg["text"] + msg["status"]}
        if not final and msg.get("cards"):
            body["cardsV2"] = msg["cards"]
        sv._pace(bid["space"])
        sv._retry(sv.bot.update_message, ev.message, body)
        req = bid["requests"].get(msg["request_key"])
        if req and final:
            req["final_button"] = button

    # ── 읽기 ──
    def read_thread(self, space: str, thread: str, message: str | None = None, since: str | None = None) -> list[dict]:
        sv = self.sv
        with sv.store.locked():
            self.sync_clicks()
            bid = sv._bid(space)
        key = naming.thread_key(bid["bid_no"], sv.logical_thread(bid, thread))
        rows = self.replies(bid, key, since)
        if message:
            rows = [r for r in rows if r.get("reply_to") in (None, message)]
        for e in bid["events"]:
            if e["thread"] != key or (message and e.get("message") != message) or (since and e["time"] < since):
                continue
            rows.append(dict(e))
        return sorted(rows, key=lambda r: r["time"])

    def replies(self, bid: dict, key: str, since: str | None = None) -> list[dict]:
        """스레드의 사람 답장. 도구가 보낸 글(서하늘 이름이어도)은 뺀다.
        버튼 없는 방식이면 그 답장 바로 앞의 요청 글을 찾아, 멘션한 사람의 「1」「업로드 완료」 같은 답을 choice로 읽는다."""
        sv = self.sv
        thread_name = bid["threads"].get(key)
        if not thread_name:
            return []
        ours = {n: m for n, m in bid["messages"].items() if m["thread"] == key}
        id_to_email = {u: e for e, u in bid["members"].items()}
        rows, seen = [], []
        for m in sorted(sv._retry(sv.user.list_messages, bid["space"], thread_name, since), key=lambda x: x.create_time):
            if m.name in ours:
                seen.append(m.name)
                continue
            if m.sender_is_bot or m.name in bid.get("sent", []):   # 도구가 보낸 다시 알림 등은 답장이 아님
                continue
            # 이 사람에게 물은 가장 최근 글(버튼이 있는 글 먼저). 사이에 일반 안내 글이 끼어도 질문에 붙인다
            mine = [n for n in seen if m.sender_id in (ours[n].get("answerers") or ours[n].get("mentions") or [])]
            last = next((n for n in reversed(mine) if ours[n].get("buttons")), mine[-1] if mine else
                        (seen[-1] if seen else None))
            asked = ours.get(last) or {}
            from_target = bool(mine)
            row = {"time": m.create_time, "kind": "답장", "who": id_to_email.get(m.sender_id, m.sender_id),
                   "from_mentioned": from_target, "has_attachment": m.has_attachment,
                   "text": texts.QUOTE.format(text=m.text), "message": m.name, "reply_to": last, "choice": None}
            if sv.clicks is None and from_target and asked.get("buttons"):
                row["choice"] = cards.parse_choice(m.text, asked["buttons"])
                row["request_key"] = asked["request_key"]
            rows.append(row)
        return rows

    def find_attachments(self, space: str, since: str | None = None) -> list[dict]:
        sv = self.sv
        bid = sv._bid(space)
        id_to_email = {u: e for e, u in bid["members"].items()}
        return [{"time": m.create_time, "who": id_to_email.get(m.sender_id, m.sender_id), "thread": m.thread,
                 "message": m.name}
                for m in sv._retry(sv.user.list_messages, bid["space"], None, since)
                if m.has_attachment and not m.sender_is_bot and m.name not in bid["messages"]]

    # ── 닫기 ──
    def close_bid_space(self, space: str, kind: str) -> dict:
        if kind not in naming.CLOSED_SUFFIX:
            raise ToolError("kind는 nogo(참여 안 함) 또는 done(끝)만 됩니다.")
        sv = self.sv
        with sv.store.locked():
            self.sync_clicks()
            bid = sv._bid(space)
            if bid["closed"]:
                return {"closed": bid["closed"], "name": bid["name"]}
            for name, msg in bid["messages"].items():
                if msg.get("cards") and not msg["final"]:
                    sv._pace(bid["space"])
                    sv._retry(sv.bot.update_message, name, {"text": msg["text"] + msg.get("status", "") + texts.CLOSED_STATUS})
                    msg["cards"] = None
            sv._send(bid, "개요", {"text": texts.CLOSE_NOTICE[kind]}, f"{bid['bid_no']}:close")
            new_name = naming.closed_name(bid["name"], kind)
            sv._pace(bid["space"])
            sv._retry(sv.user.rename_space, bid["space"], new_name)
            bid["name"], bid["closed"] = new_name, kind
            sv.store.save(bid)
        return {"closed": kind, "name": bid["name"]}
