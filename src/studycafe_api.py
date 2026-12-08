"""서울시 행정동별 독서실/스터디카페 목록을 API로 받아 studycafe_list.csv로 저장합니다.

실행: python3 studycafe_api.py
API 키: 환경변수 DATA_GO_KR_API_KEY (Decoding 키)
"""

import csv
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, quote_plus

import requests

BASE_DIR = Path(__file__).resolve().parent
INPUT_CSV = BASE_DIR / "서울시 상권분석서비스(상주인구-행정동).csv"
OUTPUT_CSV = BASE_DIR / "studycafe_list.csv"
CODE_COLUMN = "행정동_코드"

ENDPOINT = "https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInDong"
INDUSTRY_CODE = "R10202"  # 독서실/스터디 카페
DIV_NAMES = {"adongCd": "행정동", "signguCd": "시군구"}
FIELDS = ["adongCd", "adongNm", "signguNm", "bizesId"]

ROWS_PER_PAGE = 1000
TIMEOUT = (5, 30)  # (연결, 응답) 대기 시간(초)
MAX_TRIES = 3  # 일시적 오류일 때 최대 시도 횟수
DELAY = 0.1  # 호출 사이 간격(초)

OK = "00"
NO_DATA = "03"  # 해당 동에 업소가 없음: 오류가 아니라 0건으로 처리


class ApiError(Exception):
    """사용자에게 원인을 보여 주고 종료해야 하는 오류."""


def mask(text, api_key):
    """본문을 출력하기 전에 혹시 들어 있을 API 키를 가립니다."""
    for secret in {api_key, quote(api_key, safe=""), quote_plus(api_key)}:
        text = text.replace(secret, "***")
    return text


def read_dong_codes(path):
    """CSV의 행정동_코드 열을 순서를 유지한 채 중복 없이 읽습니다."""
    if not path.exists():
        raise ApiError(f"입력 파일이 없습니다: {path.name}")
    try:
        with open(path, encoding="cp949", newline="") as f:
            reader = csv.DictReader(f)
            if CODE_COLUMN not in (reader.fieldnames or []):
                raise ApiError(f"입력 파일에 '{CODE_COLUMN}' 열이 없습니다: {reader.fieldnames}")
            codes = [(row[CODE_COLUMN] or "").strip() for row in reader]
    except UnicodeDecodeError:
        raise ApiError(f"입력 파일을 CP949로 읽을 수 없습니다: {path.name}") from None
    codes = list(dict.fromkeys(c for c in codes if c))
    if not codes:
        raise ApiError("입력 파일에서 행정동 코드를 찾지 못했습니다.")
    return codes


def find_gateway_error(text):
    """OpenAPI_ServiceResponse(XML 또는 JSON) 본문에서 오류 원인을 찾습니다. 없으면 None."""
    names = ("returnReasonCode", "returnAuthMsg", "errMsg")
    if "OpenAPI_ServiceResponse" not in text and "returnReasonCode" not in text:
        return None
    found = {}
    try:
        for element in ET.fromstring(text).iter():
            tag = element.tag.split("}")[-1]
            if tag in names and element.text:
                found[tag] = element.text.strip()
    except ET.ParseError:
        try:
            stack = [json.loads(text)]
        except ValueError:
            return None
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                for key, value in node.items():
                    if key in names and value not in (None, ""):
                        found[key] = str(value)
                    else:
                        stack.append(value)
            elif isinstance(node, list):
                stack.extend(node)
    if not found:
        return None
    return ", ".join(f"{name}={found[name]}" for name in names if name in found)


def request_page(session, api_key, div_id, area, page):
    """한 페이지를 호출해 응답 객체를 돌려줍니다. 일시적 오류만 다시 시도합니다."""
    params = {
        "serviceKey": api_key,
        "divId": div_id,
        "key": area,
        "indsSclsCd": INDUSTRY_CODE,
        "pageNo": page,
        "numOfRows": ROWS_PER_PAGE,
        "type": "json",  # 대문자 "JSON"으로 보내면 XML이 옵니다(실제 호출로 확인).
    }
    problem = ""
    for attempt in range(1, MAX_TRIES + 1):
        try:
            response = session.get(ENDPOINT, params=params, timeout=TIMEOUT)
        except requests.RequestException as error:
            # 원래 메시지에는 키가 든 URL이 있으므로 오류 종류만 남깁니다.
            problem = f"통신 오류: {type(error).__name__}"
        else:
            if response.status_code < 500:
                return response
            problem = f"HTTP {response.status_code}"
            cause = find_gateway_error(response.text)
            if cause:
                problem += f" ({mask(cause, api_key)})"
        if attempt < MAX_TRIES:
            time.sleep(attempt)
    raise ApiError(f"[{DIV_NAMES[div_id]} {area}] {problem} ({MAX_TRIES}번 시도했지만 실패)")


def need(data, key, path, kind):
    """data[key]를 꺼냅니다. 없거나 형식이 다르면 어느 경로인지 알려 줍니다."""
    full = f"{path}.{key}" if path else key
    if not isinstance(data, dict) or key not in data:
        raise ApiError(f"JSON 구조가 예상과 다릅니다. 없는 경로: {full}")
    if not isinstance(data[key], kind):
        raise ApiError(f"JSON 구조가 예상과 다릅니다. {full}의 형식: {type(data[key]).__name__}")
    return data[key]


def parse_page(response, api_key):
    """응답을 검사해 (업소 목록, totalCount)를 돌려줍니다."""
    gateway_error = find_gateway_error(response.text)
    if response.status_code != 200 or gateway_error:
        detail = gateway_error or response.text[:300].strip() or "(본문 없음)"
        raise ApiError(f"HTTP {response.status_code}, 원인: {mask(detail, api_key)}")

    try:
        data = response.json()
    except ValueError:
        kind = response.headers.get("Content-Type", "알 수 없음")
        body = mask(response.text[:300].strip(), api_key) or "(본문 없음)"
        raise ApiError(f"응답이 JSON이 아닙니다. Content-Type: {kind}\n본문 앞부분: {body}") from None

    # 미니 PRD에는 response.header로 적혀 있지만 실제 응답은 header부터 시작합니다.
    header = need(data, "header", "", dict)
    code = need(header, "resultCode", "header", str)
    if code == NO_DATA:
        return [], 0
    if code != OK:
        message = mask(str(header.get("resultMsg", "")), api_key)
        raise ApiError(f"API 오류 resultCode={code}, resultMsg={message}")

    body = need(data, "body", "", dict)
    items = need(body, "items", "body", list)
    total = need(body, "totalCount", "body", int)
    return items, total


def fetch_area(session, api_key, div_id, area):
    """한 지역(행정동 또는 시군구)의 업소를 모두 받아 CSV 행 목록으로 돌려줍니다."""
    label = f"[{DIV_NAMES[div_id]} {area}]"
    rows = []
    page = 1
    while True:
        response = request_page(session, api_key, div_id, area, page)
        try:
            items, total = parse_page(response, api_key)
            for index, item in enumerate(items):
                path = f"body.items[{index}]"
                rows.append({field: need(item, field, path, str) for field in FIELDS})
        except ApiError as error:
            raise ApiError(f"{label} {error}") from None
        if len(rows) >= total or not items:
            break
        page += 1
        time.sleep(DELAY)
    if len(rows) != total:
        raise ApiError(f"{label} 받은 {len(rows)}건이 totalCount {total}건과 다릅니다.")
    return rows


def fetch_dong(session, api_key, dong):
    """한 행정동의 업소를 받고, 다른 동의 업소가 섞이지 않았는지 확인합니다."""
    rows = fetch_area(session, api_key, "adongCd", dong)
    for row in rows:
        if row["adongCd"] != dong:
            raise ApiError(f"[행정동 {dong}] 다른 행정동({row['adongCd']})의 업소가 섞여 있습니다.")
    return rows


def fetch_districts(session, api_key, codes):
    """입력 코드의 앞 5자리(시군구)로 조회해, 빠진 동을 찾고 결과를 대조할 기준을 만듭니다."""
    rows = []
    for district in dict.fromkeys(code[:5] for code in codes):
        rows.extend(fetch_area(session, api_key, "signguCd", district))
        time.sleep(DELAY)
    return rows


def save_csv(rows, path):
    """임시 파일에 다 쓴 뒤 이름을 바꿔, 쓰다 만 CSV가 남지 않게 합니다."""
    temp = path.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temp, path)


def main():
    api_key = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
    if not api_key:
        raise ApiError("환경변수 DATA_GO_KR_API_KEY가 설정되어 있지 않습니다.")

    codes = read_dong_codes(INPUT_CSV)
    print(f"입력 파일의 행정동 코드: {len(codes)}개")

    rows = []
    empty = []
    with requests.Session() as session:
        # 입력 파일에는 없지만 API에는 있는 동(동 이름 변경, 분동 등)을 찾아 추가합니다.
        expected = fetch_districts(session, api_key, codes)
        known = set(codes)
        extra = {r["adongCd"]: r for r in expected if r["adongCd"] not in known}
        for code, row in sorted(extra.items()):
            print(f"  입력 파일에 없는 동 추가: {row['signguNm']} {row['adongNm']} ({code})")
        codes += sorted(extra)
        print(f"행정동 {len(codes)}개를 조회합니다.")

        for number, dong in enumerate(codes, start=1):
            found = fetch_dong(session, api_key, dong)
            rows.extend(found)
            if not found:
                empty.append(dong)
            if number % 25 == 0 or number == len(codes):
                print(f"  {number}/{len(codes)}개 동 완료, 누적 {len(rows)}건", flush=True)
            time.sleep(DELAY)

    if {r["bizesId"] for r in rows} != {r["bizesId"] for r in expected}:
        raise ApiError("동별로 모은 업소와 시군구별로 조회한 업소가 다릅니다.")

    save_csv(rows, OUTPUT_CSV)
    print(f"저장: {OUTPUT_CSV.name} ({len(rows)}건)")
    print(f"업소가 있는 동 {len(codes) - len(empty)}개, 0건인 동 {len(empty)}개")
    if empty:
        print("0건인 동 코드:", ", ".join(empty))


if __name__ == "__main__":
    try:
        main()
    except ApiError as error:
        sys.exit(f"오류: {error}\nCSV를 새로 만들지 않았습니다.")
