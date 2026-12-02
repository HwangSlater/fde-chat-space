"""공고별 기록을 드라이브에 둔다(`03_공고별/{공고번호}/_채팅방기록.json`). 어느 PC에서 열어도 같은 기록을 본다.

- 잠금과 「처리한 버튼 누름 · 마지막 알림 작업」 같은 PC 몫의 값은 그 PC의 Store가 맡는다.
- 두 PC가 같은 공고를 같은 순간에 고치면 나중에 쓴 쪽이 남는다. 쓰기 직전에 다시 읽어 그 사이 바뀐
  요청 · 글 · 기록을 합쳐서 줄인다.
"""

from __future__ import annotations

import json
import re

from .ports import Drive
from .store import Store

STATE_FILE = "_채팅방기록.json"
_MERGE_KEYS = ("requests", "messages", "materials", "members", "threads")


class DriveStore:
    def __init__(self, drive: Drive, root_folder: str, local: Store):
        self.drive, self.root, self.local = drive, root_folder, local
        self._folders: dict[str, str] = {}

    # 잠금 · PC 몫 값은 로컬
    def locked(self, wait_sec: float = 30.0):
        return self.local.locked(wait_sec)

    def meta(self) -> dict:
        return self.local.meta()

    def save_meta(self, meta: dict) -> None:
        self.local.save_meta(meta)

    # 공고 기록은 드라이브
    def _folder(self, bid_no: str, create: bool) -> str | None:
        if bid_no in self._folders:
            return self._folders[bid_no]
        fid = self.drive.find_child(self.root, bid_no)
        if not fid and create:
            fid = self.drive.create_folder(self.root, bid_no, False)
        if fid:
            self._folders[bid_no] = fid
        return fid

    def load(self, bid_no: str) -> dict | None:
        if not bid_no or bid_no.startswith("spaces/") or re.search(r"[\\/]", bid_no):
            return None
        fid = self._folder(bid_no, create=False)
        text = self.drive.read_text(fid, STATE_FILE) if fid else None
        return json.loads(text) if text else None

    def save(self, bid: dict) -> None:
        fid = self._folder(bid["bid_no"], create=True)
        current = self.drive.read_text(fid, STATE_FILE)
        if current:
            theirs = json.loads(current)
            for key in _MERGE_KEYS:  # 다른 PC가 그 사이 더한 것을 잃지 않게
                bid[key] = {**theirs.get(key, {}), **bid.get(key, {})}
            seen = {json.dumps(e, sort_keys=True, ensure_ascii=False) for e in bid.get("events", [])}
            bid["events"] = bid.get("events", []) + [e for e in theirs.get("events", [])
                                                     if json.dumps(e, sort_keys=True, ensure_ascii=False) not in seen]
            bid["events"].sort(key=lambda e: e.get("time", ""))
            bid["notices"] = sorted(set(bid.get("notices", [])) | set(theirs.get("notices", [])))
        self.drive.write_text(fid, STATE_FILE, json.dumps(bid, ensure_ascii=False, indent=1))

    def all_bids(self) -> list[dict]:
        out = []
        for fid, name in self.drive.list_child_folders(self.root):
            self._folders[name] = fid
            text = self.drive.read_text(fid, STATE_FILE)
            if text:
                out.append(json.loads(text))
        return out

    def find_by_space(self, space: str) -> dict | None:
        return next((b for b in self.all_bids() if b.get("space") == space), None)
