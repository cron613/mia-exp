# MIA — 嘉夢(가몽) 소스

처음 여는 사람을 위한 한 장. 바뀐 기록은 `CHANGELOG.md`, 유지보수 원칙은 `docs/유지보수.md`.

## 무엇이 어디에

| 하는 일 | 파일 |
|---|---|
| 본편 대본 13몽 | `game/mia_story.rpy` |
| 폐막 · 둘만 아는 말 · 마지막 목소리 | `game/mia_closing.rpy` |
| 쿠키 이야기 제???몽 | `game/mia_bap.rpy` |
| 읽기 흐름(붙는 지문 `dn` · 저절로 이어지는 짧은 대답) | `game/mia_flow.rpy` |
| 배경 그림(장소) | `game/mia_place.rpy`, 그리는 코드 `tools/art/make_scenes.py` |
| 편지 · 종료 거부 · 창 제목 · 오류 연출 | `game/mia_meta.rpy` |
| 편지 형식(잠금·인장) — **기준** | `game/python-packages/mia_letter.py` |
| 게임 자체 메모장 · 메모장 띄우기 | `game/mia_memo.rpy` |
| 소리 엔진 | `game/mia_cue.rpy`, `game/python-packages/mia_cue/` |
| 기록(관찰 오류.txt) | `game/mia_log.rpy` |
| 퓨즈(고장 나도 이야기는 끝까지) | `game/mia_guard.rpy`, `game/python-packages/mia_guard.py` |
| 대체물(무엇을 못 불러와도 켜짐) | `game/mia_fallback.rpy` |
| 의존성 관리자(게임이 기대는 것 25개) | `game/mia_deps.rpy` · 표 `python tools/mia_deps.py` |
| 켤 때 자체 수리 | `game/mia_repair.rpy` |
| 파일 검사(게임 안) | `game/mia_integrity.rpy` |
| MIA 메모장(Go) | `tools/mia_memo_go/` |
| MIA 수리기사 (.mia 진단·수리) | `tools/mia_memo_go/repair.go`, 말투 `repair_text.go`, `MIA 수리기사.bat` |

플레이어가 보는 안내는 `읽어주세요.txt`(배포판에 들어감). 예전 음향 개발실 메모는 `docs/음향_개발실.md`.

## 자주 쓰는 명령 (Windows)

| 할 일 | 명령 | 필요한 것 |
|---|---|---|
| 축제용 배포판 만들기 | `tools\release.bat` | Go 및 Ren'Py SDK (경로: 환경 변수 `MIA_RENPY` 또는 `-RenPy`) |
| 개발용 편지 도구 | `python tools/mia_letter_cli.py --help` | 파이썬 |
| 메모장 다시 빌드 | `tools\memo_build.bat` | Go |
| 무결성 기준 만들기·검사 | `tools\integrity.bat make|check <폴더>` | 없음 |
| 처음 상태로 되돌리기 | `tools\clean.bat` | 없음 |
| 편지 검사 | `python tools/check_letter.py` | 파이썬 (+ Go 있으면 교차 검사) |
| 전체 시험 (명세 · 장애 주입 · C 장애 주입) | `python -m unittest discover -s tests` | 파이썬 (+ Linux·C 컴파일러면 C 시험도) |
| 대사 점검·대본·통계·찾기 | `python tools/mia_dialogue.py check|script|stats|find` | 파이썬 |
| 시험 전체 | `python -m unittest discover -s tests` | 파이썬 |
| 미아 목소리 다시 뽑기 | `python tools/mia_rule_voice.py "대사" 출력.wav` | 파이썬 + numpy |

## 실행 조건 (축제 컴퓨터)

Windows 10/11 64비트 또는 64비트 Linux. 설치할 것 없음(파이썬·Go·Ren'Py 모두 필요 없음).
화면이 안 뜨면 `MIA 안전 모드 1 (DirectX).bat` → `MIA 안전 모드 2 (GLES).bat`.
무슨 일이 있었는지는 저장 폴더(`%APPDATA%\RenPy\MIA-gamong`)의 `관찰 오류.txt`.
