"""채팅방 도구가 쓰는 고정값. 코드 곳곳에 직접 적지 않고 여기서만 정한다."""

# 서하늘 계정(사용자 로그인)에 요청하는 권한. 계획 문서 7장 「계정 준비」와 같다.
USER_SCOPES = [
    "https://www.googleapis.com/auth/chat.spaces",
    "https://www.googleapis.com/auth/chat.memberships",
    "https://www.googleapis.com/auth/chat.messages.readonly",
    "https://www.googleapis.com/auth/chat.messages.create",
    "https://www.googleapis.com/auth/drive",
]

# 챗봇(Chat 앱) 권한. 관리자 승인이 필요 없는 것 하나만 쓴다.
BOT_SCOPES = ["https://www.googleapis.com/auth/chat.bot"]

# 링크를 만들 때 쓰는 주소 앞부분.
DRIVE_FOLDER_URL = "https://drive.google.com/drive/folders/"
CHAT_SPACE_URL = "https://mail.google.com/chat/u/0/#chat/space/"

# 설정 · 기록 파일이 놓이는 폴더 이름(%LOCALAPPDATA% 아래).
APP_DIR_NAME = "proposal-chat"

# Google Chat 제한(계획 문서 2장).
SPACE_NAME_MAX = 128
MESSAGE_ID_MAX = 63
SPACE_WRITE_INTERVAL_SEC = 1.0
RETRY_COUNT = 2

# 잠금 파일이 이 시간보다 오래되면 앞 작업이 죽은 것으로 보고 푼다.
LOCK_STALE_SEC = 600

# 알림 작업이 D-day 공지를 올리는 날.
DDAY_NOTICE_DAYS = (7, 3, 1)

# Windows 자격 증명 관리자에 갱신 토큰을 둘 때 쓰는 이름.
KEYRING_SERVICE = "proposal-chat"
KEYRING_USER = "operator-refresh-token"
