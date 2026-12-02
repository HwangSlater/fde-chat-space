# 채팅방 도구 (chat-space MCP)

공고 1건마다 Google Chat 채팅방과 드라이브 폴더를 만들고, 대표 확인 · 자료 요청 · 승인을 채팅방에서 주고받게 하는 Claude용 MCP 서버입니다. 한 사람에게 1:1 채팅으로 묻거나, 이미 있는 스페이스(팀 방 등)에 링크만 주고 글을 쓰고 읽을 수도 있습니다. 팀 커밋먼트 제안 업무 자동화의 한 부분입니다(공고 추천: [fde-bid-recommend](https://github.com/HwangSlater/fde-bid-recommend)).

- **보내는 사람은 로그인한 사람입니다.** 각자 자기 계정으로 로그인하면 글이 그 사람 이름으로 나갑니다. 챗봇 계정은 없습니다.
- **응답은 답장 번호로 받습니다.** 글 끝에 「이 글에 답장으로 번호를 적어 주세요: 1 업로드 완료 / 2 보유 없음」이 붙고, 멘션한 사람의 답장만 결정으로 읽습니다.
- **어느 PC에서나 같은 채팅방을 이어 씁니다.** 공고별 기록은 드라이브 `03_공고별/{공고번호}/_채팅방기록.json`에 있습니다.
- **보안 검사:** T1 · T2 자료(신용등급 · 재무 · 이력서) 글에 금액 · 등급 값 · 파일 이름 · 드라이브 링크가 있거나, 어떤 글에든 주민번호 · 휴대전화 번호가 있으면 보내지 않습니다.

**사용 설명서(도구별 요청 · 응답): [docs/API.md](docs/API.md)**

**시험 결과: [docs/시험.md](docs/시험.md)** — 실제처럼 쓴 글 · 답장 155건(정답 먼저) 불일치 0, 무작위 입력 3,600번 멈춤 0, 단위 시험 109개

## 설치

1. Google Workspace(Business 이상) 조직에 Google Cloud 프로젝트를 만들고 **Google Chat API · Google Drive API**를 켭니다.
   - OAuth 동의 화면: 「내부」
   - 사용자 인증 정보: 「데스크톱 앱」 OAuth 클라이언트 → JSON 내려받기(저장소 밖에 둠)
   - Google Chat API → 구성: 앱 이름 · 설명만 넣고 「양방향 기능」은 끔(사람 계정으로 API를 부를 때도 필요)
2. 드라이브에 `03_공고별` 폴더를 만들고, 이 도구를 쓰는 사람에게 편집 권한으로 공유합니다.
3. 이 폴더에서
   ```
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```
4. `%LOCALAPPDATA%\proposal-chat\settings.json`을 만듭니다(모양: `settings.example.json`).

   | 칸 | 값 |
   |---|---|
   | `company_domain` | 회사 도메인. 이 밖의 이메일은 초대 · 멘션하지 않음 |
   | `ceo_email` · `ceo_name` | 대표 |
   | `bids_root_folder` | `03_공고별` 폴더 ID(모두 같은 값) |
   | `oauth_client_file` | 1번에서 받은 JSON 위치 |
   | `operator_email` | 비워 둠. 로그인하면 자동으로 들어감 |
   | `bot_key_file` · `pubsub_subscription` | 비워 둠(챗봇 · 버튼 방식은 쓰지 않음) |

5. 자기 계정으로 로그인(PC마다 한 번):
   ```
   .venv\Scripts\python -m chat_space login
   ```
   갱신 토큰은 Windows 자격 증명 관리자에 저장됩니다. 브라우저를 직접 고르려면 `login --no-browser`(주소가 출력됨).
6. Claude Desktop 설정(`claude_desktop_config.json`)의 `mcpServers`에 추가하고 Claude Desktop을 다시 켭니다.
   ```json
   "chat-space": {
     "command": "<이 폴더>\\.venv\\Scripts\\python.exe",
     "args": ["-m", "chat_space", "serve"],
     "cwd": "<이 폴더>",
     "env": { "PYTHONPATH": "<이 폴더>", "PYTHONIOENCODING": "utf-8" }
   }
   ```
   Claude Desktop은 `cwd`를 따르지 않을 때가 있어(12/2 Microsoft Store판에서 「No module named chat_space」) `PYTHONPATH`에도 같은 폴더를 넣습니다. Microsoft Store판의 설정 파일은 `%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json`, 설치판은 `%APPDATA%\Claude\claude_desktop_config.json`입니다. 고친 뒤 Claude Desktop을 완전히 껐다 켭니다.

## 쓰는 법

Claude에게 말로 시키면 Claude가 도구를 부릅니다. 예:

| 이렇게 말하면 | 부르는 도구 |
|---|---|
| 「R26BK… 채팅방 만들어 줘」 | `create_bid_space` |
| 「대표님께 참여 여부 물어봐 줘」 | `post_message`(승인 스레드, 1 Go / 2 No-go) |
| 「대표님 답 왔어?」 | `read_thread` |
| 「문가람님께 커리큘럼 요청해 줘」 | `invite_member` → `prepare_upload_folder` → `post_message` |
| 「문가람님께 1:1로 커리큘럼 있는지 물어봐 줘」 | `send_direct_message` |
| 「문가람님 답장 왔어?」 | `read_direct_messages` |
| 「경영지원팀 방(링크)에 '신용평가등급 확인서 발급 가능하세요?' 올려 줘」 | `send_space_message` |
| 「경영지원팀 방에 답 달렸어?」 | `read_space_messages` |
| 「오늘 알림 돌려 줘」 | `run_daily` |

매일 아침 알림(기한 하루 전 · 지남 · D-day · 채팅방 첨부)은 `python -m chat_space daily`를 예약해 돌립니다.

## 시험

```
.venv\Scripts\python -m pytest -q tests
```
가짜 Google로 109개 사례(보안 검사, 멘션, 중복, 여러 PC, 답장 읽기, 매일 알림 등)를 돌립니다.

## 알려진 점

- 이 조직에서는 채팅방 목록 읽기(`spaces.list`)가 거절돼서, 같은 공고의 채팅방은 드라이브 기록으로만 찾습니다. 드라이브 기록 없이 손으로 만든 같은 이름의 방이 있으면 만들기가 멈추고 알려 줍니다.
- 두 사람이 같은 공고를 같은 순간에 고치면, 서로 더한 요청 · 글은 합쳐서 저장합니다.
- 「담당자에게만 보이는 글」은 챗봇만 보낼 수 있어서 쓰지 않습니다. T1 · T2 폴더 링크는 드라이브 공유 메일로 담당자에게 갑니다.
