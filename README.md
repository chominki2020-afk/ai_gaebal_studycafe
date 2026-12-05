# 에개발 I조 — 스터디카페 창업 입지 데이터 서비스

> **"스터디카페를 차린다면 서울 어느 동이 좋을까?"**
> 서울에서 스터디카페를 차리려는 예비 창업자에게, 10·20대 상주인구는 많고 경쟁 점포는 적은 행정동을 순위로 보여 주는 서비스입니다.

- 팀원: 조민기, 서민재, 김예린
- 핵심 지표: **점포당 인구 = (10대 + 20대 상주인구) ÷ 스터디카페·독서실 점포 수**
  - 예: 동대문구 용신동 (3,880 + 6,996) ÷ 11 = 988.7

## 데이터

| 구분 | 데이터 | 쓰는 항목 |
| --- | --- | --- |
| 수집 API | 소상공인시장진흥공단 상가(상권)정보 API (공공데이터포털) | 서울 '독서실/스터디 카페'(R10202) 점포 2,736곳 |
| 결합 1 (메인) | 서울시 상권분석서비스(상주인구-행정동) Open API | 10·20대 상주인구 → 순위 계산 |
| 결합 2 (보조) | 서울시 상권분석서비스(길단위인구-행정동) Open API | 시간대별 유동인구 → 동 상세 참고 그래프 |

- 행 하나 = 서울 행정동 1개 (425곳, 2026년 2분기 기준)
- 결합 기준: 상가정보 행정동 코드(10자리)의 앞 8자리 = 서울 상권분석 코드(8자리)
- 행정동이 나뉘거나 이름이 바뀐 5개 코드는 서울 데이터의 옛 동으로 묶음: 신설동·용두동 → 용신동, 상일1·2동 → 상일동, 개포3동 → 일원2동
- 건수 검증표: [`reports/count_check.md`](reports/count_check.md)

## 폴더 구조

```
├── src/
│   ├── collect.py     # 1) 공공 API 수집 → data/raw/
│   ├── clean.py       # 2) 정리·결합 → data/processed/, 건수 검증표
│   ├── service.py     # 순위 계산 로직 (서버·화면 공용)
│   ├── api.py         # 3) FastAPI 서버
│   └── app.py         # 4) Streamlit 화면
├── data/sample/       # 인증키 없이 실행하는 샘플 데이터 (dong_master.csv)
├── reports/           # 건수 검증표 (count_check.md)
├── docs/              # 요구사항 1쪽, 프롬프트 기록 (prompts.md)
├── .env.example       # 인증키 자리만 비워 둔 파일
└── requirements.txt
```

## 설치

Python 3.10 이상에서 프로젝트 폴더로 이동한 뒤 실행합니다.

```bash
git clone https://github.com/chominki2020-afk/ai_gaebal_studycafe.git
cd ai_gaebal_studycafe
python -m pip install -r requirements.txt
```

## 실행 A — 인증키가 없을 때 (샘플 데이터)

인증키 없이 바로 실행할 수 있습니다. `data/processed/`가 없으면 서버와 화면이 자동으로 `data/sample/dong_master.csv`를 읽습니다.

터미널 두 개를 열어 각각 실행합니다.

```bash
# 터미널 1: API 서버
python -m uvicorn src.api:app --reload

# 터미널 2: 화면
python -m streamlit run src/app.py
```

- 화면: http://localhost:8501
- API 문서: http://127.0.0.1:8000/docs
- 화면 왼쪽 아래에 **"API 서버 연결됨"**이 보이면 정상입니다.
- 서버 없이 화면만 실행해도 됩니다. 이때는 "API 서버에 연결되지 않아 CSV를 직접 읽고 있습니다"가 표시되고 같은 결과가 나옵니다.

## 실행 B — 인증키가 있을 때 (데이터 직접 수집)

1. 인증키를 발급받습니다.
   - 공공데이터포털: [소상공인시장진흥공단_상가(상권)정보_API](https://www.data.go.kr/data/15012005/openapi.do) 활용신청 → 일반 인증키
   - 서울 열린데이터광장: 일반 인증키
2. `.env.example`을 복사해 `.env`를 만들고 키를 넣습니다. **`.env`는 GitHub에 올리지 않습니다.**
   ```bash
   copy .env.example .env      # Windows
   cp .env.example .env        # macOS / Linux
   ```
   ```
   DATA_GO_KR_KEY=공공데이터포털 키
   SEOUL_API_KEY=서울 열린데이터광장 키
   ```
3. 수집하고 정리합니다.
   ```bash
   python src/collect.py       # 원본 → data/raw/
   python src/clean.py         # 정리·결합 → data/processed/dong_master.csv, reports/count_check.md
   ```
4. 실행 A와 같은 방법으로 서버와 화면을 실행합니다. 이번에는 `data/processed/`의 데이터를 읽습니다.

## API

| 주소 | 설명 | 예시 |
| --- | --- | --- |
| `GET /districts` | 자치구 목록 | `/districts` |
| `GET /rank` | 점포당 인구 순위 | `/rank?gu=강남구&top_n=5&min_stores=3` |
| `GET /dong/{code}` | 행정동 상세 (시간대별 유동인구 포함) | `/dong/11230536` |

`/rank` 조건: `gu` 자치구(비우면 서울 전체), `top_n` 1~20, `min_stores` 1~30

## 예외 처리

| 상황 | 서버 | 화면 |
| --- | --- | --- |
| 없는 자치구 | 404 + 안내 메시지 | 오류 안내 |
| 범위 밖 숫자 (`top_n=0`, `100`, 글자) | 422 | 슬라이더로 범위 안에서만 선택 |
| 조건에 맞는 동 0건 | 200 + 빈 목록 + 안내 | "조건을 바꿔 보세요" 안내 |
| 점포 0곳인 동 | 나누지 않고 `no_competition`으로 분리 | "경쟁 점포 없음"으로 따로 표시 |
| 없는 행정동 코드 | 404 + 안내 메시지 | 오류 안내 |
| API 서버 꺼짐 | — | CSV를 직접 읽어 계속 동작 |
| 인증키 없음 | — | `data/sample/`로 실행 |

## 한계

- 등록된 상가 기준이라 실제 영업 여부는 알 수 없습니다.
- 상가정보 업종 분류상 스터디카페와 독서실이 한 분류(R10202)라 함께 셉니다.
- 유동인구는 서울시 추정치이며, 임대료·매출은 반영하지 않습니다.
