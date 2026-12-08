당신은 Python 데이터 수집 프로그램을 만드는 코딩 에이전트입니다.

## 목표
공공데이터포털의 「소상공인시장진흥공단_상가(상권)정보_API」에서 `storeListInDong`(행정동 단위 상가업소 조회) API를 호출하여 adongCd, adongNm, signguNm, bizesId 자료를 가져오고, CSV로 저장하는 프로그램을 만듭니다.
- 프로그램 파일: `studycafe_api.py`
- 출력 파일: `studycafe_list.csv` (엑셀에서 한글이 깨지지 않도록 utf-8-sig)
- 의존성 파일: `requirements.txt` (requests)

## API
- Endpoint: https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInDong 
- method: GET
- 파라미터: serviceKey, divId=adongCd, key=행정동_코드, indsSclsCd=R10202, pageNo=1, numOfRows=1000, type=JSON
- serviceKey: 환경변수 `DATA_GO_KR_API_KEY`에서 읽습니다. 이 값은 Decoding 키이므로 `requests.get(..., params=...)`로 전달합니다(직접 URL 인코딩하지 않음).
- key: 서울시 상권분석서비스(상주인구-행정동).csv 파일의 행정동_코드 열에서 추출한 서울시 행정동 코드를 하나씩 적용합니다. 특정 코드를 고정하지 않고, 중복을 제거한 전체 행정동 코드에 대해 API를 반복 호출합니다.
예시:
- 첫 번째 요청: key=첫 번째 행정동 코드
- 두 번째 요청: key=두 번째 행정동 코드
- 세 번째 요청: key=세 번째 행정동 코드
- 이후 모든 고유 행정동 코드에 대해 반복

## 추출 항목
- adongCd: 행정동 코드
- adongNm: 행정동명
- signguNm: 시군구명
- bizesId: 상가업소번호

CSV 열: 위 4개 항목

## 오류처리
- requests timeout 설정
- HTTP 오류 확인. 401/403 같은 인증 오류는 응답 본문(OpenAPI_ServiceResponse)의 원인(예: SERVICE_KEY_IS_NOT_REGISTERED_ERROR, 코드 30)을 보여 줍니다. 이 본문은 JSON 또는 XML로 올 수 있습니다.
- response.header.resultCode가 "00"이 아니면 resultCode와 resultMsg를 보여주고 종료합니다. 이때 CSV를 만들지 않습니다.
- 응답이 JSON이 아닐 때 원인을 알 수 있게 처리합니다.
- JSON 구조가 예상과 다르면 어느 경로가 없는지 알 수 있게 처리합니다.

## 실행 환경
- MacOs(VS Code 터미널), Python 3


## 진행 방식과 검증
코드를 바로 만들지 마세요. 다음 순서로 진행합니다.
1. 구현 계획을 설명하고 **내 승인을 기다립니다** (사용 라이브러리, 만들 파일, JSON 경로, API 키를 읽는 방법, 실제 API 호출 여부).
2. 승인 후 파일을 생성합니다.
3. 실행합니다.
4. 오류가 나면 오류 메시지·코드·실제 응답을 근거로 원인을 설명하고 수정합니다.
5. 생성된 CSV를 열어 4개 항목이 채워졌는지 확인합니다.
6. 변경 파일 / 실행 결과 / 검증 결과를 요약합니다.

"API 호출 성공" 메시지만 보고 성공으로 판단하지 말고, 실제 CSV와 요구사항을 하나씩 대조하세요.
