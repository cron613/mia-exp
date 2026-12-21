## 배포 빌드에서 개발 전용 파일을 뺀다. 개발 중 실행·검사에는 영향이 없다.
## hrir: 음원 재생성용 측정값 / cue_test: 진단용 WAV / __pycache__: 로컬 바이트코드
init python:
    build.classify("game/audio/hrir/**", None)
    build.classify("game/audio/cue_test/**", None)
    build.classify("game/**/__pycache__/**", None)
    build.classify("game/python-packages/mia_cue/native/mia_controls_win_amd64.dll", "windows")
    build.classify("game/python-packages/mia_cue/native/mia_controls_linux_x86_64.so", "linux")
    build.classify("game/python-packages/mia_native/mia_crypto_win_amd64.dll", "windows")

    ## 라이선스 문서는 반드시 함께 배포
    build.classify("licenses/**", "all")

    ## 게임 폴더 맨 위의 개발용 자료(음향 데모, 문서, 브라우저 도구, 시험, 기록)
    for _pat in ("*.mp3", "*.wav", "START_HERE.md", "CHANGELOG.md", "README.txt", "README.md", ".gitignore", "errors.txt", "log.txt", "traceback.txt",
                 "ai/**", "docs/**", "studio/**", "screen-studio/**", "tests/**", "tools/**",
                 ## 개발 중 생기는 잡다한 산출물(그래프 도구 출력, 테스트 결과 보관본) — 소스가 아니라 실수로라도 배포판에 들어가면 안 됨
                 "graphify-out/**", "test-results*", "DESIGN-IS-*/**"):
        build.classify(_pat, None)

    ## 난독화: 배포판에는 대본 원본(.rpy)을 넣지 않고, 컴파일된 대본(.rpyc)을 mia.rpa 하나로 묶는다.
    ## (편지 열쇠의 봉인과 엔딩 문장을 만드는 코드가 그대로 보이지 않게)
    build.archive("mia", "all")
    build.classify("game/**.rpy", None)
    build.classify("game/**.rpyc", "mia")
