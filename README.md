# MAPS

## 전시 웹 · 반도체 주가 리포트

부스 노트북에서 [시작 파일](exhibition/start.cmd)을 더블클릭한다. 브라우저가 열리면 삼성전자 또는 SK하이닉스를 선택하고 질문을 입력한다. **실시간 분석 시작**은 해당 기업의 2026년 9월 18일 오전 9시 기준 자료로 실제 API를 호출한다. 전문가 단계가 완료되면 카드에서 해석과 인용 자료를 펼칠 수 있다. 마지막에 **리포트 열기**를 누른다.

| 현장 상황 | 사용 방법 |
|---|---|
| 인터넷이 없거나 API가 지연됨 | 종목을 선택하고 **사례 재생**을 누른다. 노트북에 포함된 그 종목의 실제 과거 질문·응답·리포트가 열린다. |
| 다음 관람객이 도착함 | **새 질문**을 누른다. 종목을 바꿔도 이전 질문과 결과가 지워진다. |
| 결과를 다시 확인함 | 라이브 리포트를 열었을 때의 브라우저 주소를 복사해 두면 같은 노트북에서 다시 열 수 있다. 리포트와 사용량 기록은 `outputs/exhibition_runs/`에 실행별 JSON으로 저장된다. |

직접 실행할 때는 프로젝트 폴더에서 다음 명령을 사용한다. 기본 주소는 [로컬 전시 화면](http://127.0.0.1:8765/)이다.

```powershell
python -m exhibition.server --open
```

저장 사례는 Python 3.12 기본 설치로 열 수 있다. 라이브 모드를 새 노트북에 준비할 때는 인터넷이 되는 곳에서 `python -m pip install -r requirements.txt`를 실행하고 `OPENAI_API_KEY`를 설정한다. 서버는 환경변수, 프로젝트의 `.env`, 이 프로젝트가 기존에 사용한 인접 `All_Agent/.env` 순서로 키를 찾는다. 키는 서버에서 사용한다. 기본 분석은 전문가 네 번과 통합 한 번이며, 기간별 설명을 검토할 때 교정 호출이 한 번 추가될 수 있다.

### Docker로 실행

Docker Desktop의 Linux 엔진을 켜고 MAPS 폴더에서 실행한다. 준비되면 같은 노트북에서 [Docker 전시 웹](http://127.0.0.1:8766/)을 연다.

```powershell
docker compose up -d --build --wait
```

저장 사례는 API 키 없이 재생된다. 라이브 분석은 실행 전 셸이나 프로젝트의 `.env`에 `OPENAI_API_KEY`를 설정한다. 이 노트북의 기존 키 파일을 사용할 때는 다음 명령으로 시작한다.

```powershell
docker compose --env-file ../All_Agent/.env up -d --build --wait
```

리포트와 사용량 기록은 호스트의 `outputs/exhibition_runs/`에 저장된다. Linux 호스트에서는 이 폴더에 컨테이너 사용자(UID 1000)의 쓰기 권한이 필요하다. `docker compose ps`로 상태를 확인하고 `docker compose down`으로 종료한다.

