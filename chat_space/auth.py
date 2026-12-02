"""로그인: 서하늘 계정은 갱신 토큰만 Windows 자격 증명 관리자에, 챗봇은 서비스 계정 키 파일."""

from __future__ import annotations

import json
from pathlib import Path

import keyring
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials

from .config import BOT_SCOPES, KEYRING_SERVICE, KEYRING_USER, USER_SCOPES
from .ports import LoginRequired
from .settings import Settings


def _client(settings: Settings) -> dict:
    path = Path(settings.oauth_client_file)
    if not settings.oauth_client_file or not path.exists():
        raise LoginRequired("OAuth 클라이언트 파일이 없습니다. 설정 파일의 oauth_client_file을 확인해 주세요.")
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("installed") or data.get("web") or {}


def login(settings: Settings, open_browser: bool = True) -> str:
    """브라우저로 서하늘 계정 로그인을 받고 갱신 토큰을 저장한다. 로그인한 계정 이메일은 돌려주지 않는다."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(settings.oauth_client_file, USER_SCOPES)
    creds = flow.run_local_server(port=0, open_browser=open_browser, prompt="consent",
                                  login_hint=settings.operator_email or None)
    if not creds.refresh_token:
        raise LoginRequired("갱신 토큰을 받지 못했습니다. 로그인을 다시 해 주세요.")
    keyring.set_password(KEYRING_SERVICE, KEYRING_USER, creds.refresh_token)
    email = _account_email(creds)
    if email:
        settings.save_operator(email)  # 글은 로그인한 계정 이름으로 나가므로, 설정도 그 계정으로 맞춘다
    return f"로그인했습니다({email or '계정 확인 못 함'}). 이 PC에서 보내는 글은 이 계정 이름으로 나갑니다."


def _account_email(creds) -> str | None:
    """로그인한 계정 이메일. 이미 받은 드라이브 권한으로 읽는다(권한을 더 받지 않음)."""
    from googleapiclient.discovery import build
    try:
        about = build("drive", "v3", credentials=creds, cache_discovery=False).about().get(fields="user").execute()
        return about.get("user", {}).get("emailAddress")
    except Exception:  # noqa: BLE001 - 이메일을 못 읽어도 로그인 자체는 끝난 것
        return None


def user_credentials(settings: Settings) -> Credentials:
    refresh = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
    if not refresh:
        raise LoginRequired("로그인이 없습니다. `python -m chat_space login`으로 자기 계정에 로그인해 주세요.")
    c = _client(settings)
    return Credentials(None, refresh_token=refresh, token_uri=c.get("token_uri"), client_id=c.get("client_id"),
                       client_secret=c.get("client_secret"), scopes=USER_SCOPES)


def bot_credentials(settings: Settings):
    path = Path(settings.bot_key_file)
    if not settings.bot_key_file or not path.exists():
        return None
    return service_account.Credentials.from_service_account_file(str(path), scopes=BOT_SCOPES)
