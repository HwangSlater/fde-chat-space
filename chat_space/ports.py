"""도구가 Google에 부탁하는 일의 목록. 실제 Google(google_impl)과 시험용 가짜(tests)가 같은 모양을 따른다."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class GoogleError(Exception):
    """Google 호출 실패. retry가 참이면 잠시 뒤 다시 해 볼 만한 오류(429 · 5xx · 끊김)."""

    def __init__(self, message: str, retry: bool = False, status: int | None = None):
        super().__init__(message)
        self.retry = retry
        self.status = status


class LoginRequired(GoogleError):
    """로그인이 없거나 만료됨."""


@dataclass
class ChatMessage:
    name: str
    thread: str
    sender_id: str
    sender_is_bot: bool
    text: str
    create_time: str
    has_attachment: bool = False


@dataclass
class ClickEvent:
    event_id: str
    time: str
    space: str
    message: str
    user_id: str
    user_email: str
    params: dict
    inputs: dict = field(default_factory=dict)


class ChatUser(Protocol):
    """서하늘 계정으로 하는 일."""

    def setup_space(self, display_name: str, member_emails: list[str]) -> dict: ...
    def list_spaces(self) -> list[dict]: ...
    def get_space(self, space: str) -> dict: ...
    def rename_space(self, space: str, display_name: str) -> None: ...
    def add_app(self, space: str) -> None: ...
    def get_member(self, space: str, email: str) -> str | None: ...
    def add_member(self, space: str, email: str) -> str: ...
    def list_members(self, space: str) -> list[dict]: ...
    def pin(self, message: str) -> None: ...
    def list_messages(self, space: str, thread: str | None = None, since: str | None = None) -> list[ChatMessage]: ...
    def find_dm(self, email: str) -> str | None: ...
    def setup_dm(self, email: str) -> str: ...


class ChatBot(Protocol):
    """챗봇 이름으로 하는 일."""

    def create_message(self, space: str, body: dict, thread_key: str, message_id: str,
                       thread_name: str | None = None) -> dict: ...
    def get_message(self, name: str) -> dict | None: ...
    def update_message(self, name: str, body: dict) -> None: ...


class Drive(Protocol):
    def find_child(self, parent: str, name: str) -> str | None: ...
    def create_folder(self, parent: str, name: str, limited: bool) -> str: ...
    def grant(self, folder: str, email: str, role: str, notify: bool = False) -> None: ...
    def list_files(self, folder: str) -> list[str]: ...
    def list_child_folders(self, parent: str) -> list[tuple[str, str]]: ...
    def read_text(self, folder: str, name: str) -> str | None: ...
    def write_text(self, folder: str, name: str, text: str) -> None: ...


class Clicks(Protocol):
    def pull(self) -> list[ClickEvent]: ...
    def ack(self, event_ids: list[str]) -> None: ...
