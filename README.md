# MIA — 嘉夢(가몽)

> 누군가들의 아름다운 보시(布施)에 관하여

학교 축제 출품작. 인물 그림 없이 **대사와 소리, 비어 있는 장소**로 이야기하는 공포·심리 노벨 게임입니다.
장면 대신 **몽(夢)** 이라는 단위로 나뉘며, 게임이 끝난 뒤에도 편지 한 통이 컴퓨터에 남습니다.

> ⚠ 공포·상실·강박, 학대와 신체 훼손 묘사 등 트라우마를 자극할 수 있는 장면이 있습니다.

## 실행 (플레이)

배포판(`MIA-x.xx-pc.zip`)의 압축을 풀고 `MIA.exe` 를 실행합니다. 설치할 것은 없습니다.

- Windows 10/11 64비트 또는 64비트 Linux · 메모리 2GB 이상(권장 4GB) · OpenGL 3.0 또는 DirectX 11
- 헤드폰 권장 (입체 음향)
- 화면이 안 뜨면 `MIA 안전 모드 1 (DirectX).bat` → `MIA 안전 모드 2 (GLES).bat`

## 빌드 (개발)

[Ren'Py 8.5.3 SDK](https://www.renpy.org/)와 학교용 메모장을 빌드할 Go가 필요합니다.

```
setx MIA_RENPY "C:\경로\renpy-8.5.3-sdk\renpy.exe"
tools\release.bat
```

편지 검사 → 대사 점검 → Ren'Py 오류 검사 → 배포판 빌드 → 무결성 기준까지 한 번에 하고 `../MIA_배포/MIA_축제.zip` 을 만듭니다.

| 처음 볼 곳 | |
|---|---|
| `START_HERE.md` | 무엇이 어디에 있는지, 자주 쓰는 명령 |
| `docs/유지보수.md` | 원칙, 고치면 돌릴 검사, 시스템별 유지보수 비용 |
| `docs/편지.md` | 편지(언니에게.mia) 형식과 관리 |
| `docs/테스트와오류기록.md` | Go 실제 게임 인수 테스트 · 함수별 SQL 오류 조회 |
| `CHANGELOG.md` | 바뀐 기록 |

## 만든 사람

- 기획·시나리오: 양재원 · 박동현
- 게임 제작 · 음향 · 몽(夢) 엔진: 양재원

## 라이선스

모든 권리 보유 (All Rights Reserved) — `LICENSE`.

**인공지능 사용 금지:** 저작권자가 직접 쓰는 인공지능 도구 외에는, 사람이든 인공지능이든 이 저장소를
인공지능 학습·평가, 데이터 수집·마이닝, RAG 색인, 인공지능을 이용한 분석·요약·모방에 쓸 수 없습니다.
(No AI training, scraping, text/data mining, RAG indexing or AI analysis — see `LICENSE`.)
Ren'Py, 글꼴, CC0 녹음, MIT KEMAR 자료, Go 표준 라이브러리는 각자의 라이선스를 따릅니다 — `THIRD_PARTY_NOTICES.md`.
