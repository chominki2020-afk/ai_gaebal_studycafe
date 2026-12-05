"""공공 API에서 원본 데이터를 받아 data/raw/에 CSV로 저장한다.

받는 데이터
  1) 소상공인시장진흥공단 상가(상권)정보 API  -> data/raw/stores_raw.csv
     서울(시도코드 11) 안의 스터디카페·독서실 업종만 받는다.
  2) 서울시 상권분석서비스(상주인구-행정동)   -> data/raw/repop_raw.csv
  3) 서울시 상권분석서비스(길단위인구-행정동) -> data/raw/flpop_raw.csv

실행:  python src/collect.py            (세 개 모두)
       python src/collect.py stores     (하나만)
인증키는 .env 에서 읽는다. 코드에 직접 적지 않는다.
"""
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import unquote

import pandas as pd
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
load_dotenv(ROOT / ".env")

SBIZ_KEY = os.getenv("DATA_GO_KR_KEY", "").strip()
SEOUL_KEY = os.getenv("SEOUL_API_KEY", "").strip()
# 길단위인구 서비스명은 서울 열린데이터광장 'Open API' 탭에서 확인해 .env 에 적는다.
REPOP_SERVICE = os.getenv("SEOUL_REPOP_SERVICE", "VwsmAdstrdRepopW")
FLPOP_SERVICE = os.getenv("SEOUL_FLPOP_SERVICE", "VwsmAdstrdFlpopW")
# 업종 소분류 코드를 직접 지정하고 싶으면 .env 에 쉼표로 적는다(비우면 이름으로 자동 탐색).
SCLS_OVERRIDE = [c.strip() for c in os.getenv("UPJONG_SCLS_CODES", "").split(",") if c.strip()]
UPJONG_KEYWORDS = ("독서실", "스터디")

SBIZ_BASE = "https://apis.data.go.kr/B553077/api/open/sdsc2"
SEOUL_BASE = "http://openapi.seoul.go.kr:8088"
SEOUL_PAGE = 1000  # 서울 Open API는 한 번에 최대 1,000건


# ---------------------------------------------------------------- 공통
def get_json(url, params=None, tries=3):
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=30)
            r.raise_for_status()
            try:
                return r.json()
            except json.JSONDecodeError:
                # 인증키 오류 등은 XML로 돌아오는 경우가 많다.
                raise RuntimeError(f"JSON이 아닌 응답(인증키 확인): {r.text[:300]}")
        except Exception as e:  # 네트워크 일시 오류는 다시 시도
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"요청 실패: {url}\n{last}")


def find_items(obj):
    """응답 JSON 어디에 있든 items 리스트를 찾아 돌려준다."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "items":
                if isinstance(v, dict) and "item" in v:
                    v = v["item"]
                if isinstance(v, dict):
                    v = [v]
                return v if isinstance(v, list) else []
            found = find_items(v)
            if found is not None:
                return found
    return None


def find_key(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = find_key(v, key)
            if r is not None:
                return r
    return None


# ---------------------------------------------------------------- 상가정보
def sbiz(path, **params):
    key = unquote(SBIZ_KEY)  # Encoding 키를 넣어도 이중 인코딩되지 않게
    data = get_json(f"{SBIZ_BASE}/{path}", {"serviceKey": key, "type": "json", **params})
    code = find_key(data, "resultCode")
    if code not in (None, "00", "0", 0):
        msg = find_key(data, "resultMsg")
        if str(code) == "03":  # NODATA
            return data, []
        raise RuntimeError(f"상가정보 API 오류 {code}: {msg}")
    return data, find_items(data) or []


def find_upjong_codes():
    if SCLS_OVERRIDE:
        print(f"[업종] .env 지정 코드 사용: {SCLS_OVERRIDE}")
        return SCLS_OVERRIDE
    _, small = sbiz("smallUpjongList")
    if not small:  # 파라미터 없이 안 주면 대분류 -> 중분류 -> 소분류 순으로 찾는다
        _, large = sbiz("largeUpjongList")
        for L in large:
            _, mids = sbiz("middleUpjongList", indsLclsCd=L["indsLclsCd"])
            for M in mids:
                _, s = sbiz("smallUpjongList", indsLclsCd=L["indsLclsCd"], indsMclsCd=M["indsMclsCd"])
                small.extend(s)
    pd.DataFrame(small).to_csv(RAW / "upjong_small_list.csv", index=False, encoding="utf-8-sig")
    hits = [s for s in small if any(k in str(s.get("indsSclsNm", "")) for k in UPJONG_KEYWORDS)]
    if not hits:
        raise RuntimeError("업종 소분류에서 '독서실/스터디'를 못 찾음. data/raw/upjong_small_list.csv 를 보고 "
                           ".env 의 UPJONG_SCLS_CODES 에 코드를 적어 주세요.")
    for h in hits:
        print(f"[업종] {h.get('indsSclsCd')} {h.get('indsSclsNm')}")
    return [h["indsSclsCd"] for h in hits]


def collect_stores():
    if not SBIZ_KEY:
        raise RuntimeError(".env 에 DATA_GO_KR_KEY 가 없습니다.")
    rows, log = [], []
    for code in find_upjong_codes():
        page, total = 1, None
        while True:
            data, items = sbiz("storeListInDong", divId="ctprvnCd", key="11",
                               indsSclsCd=code, numOfRows=1000, pageNo=page)
            if total is None:
                total = int(find_key(data, "totalCount") or 0)
            rows.extend(items)
            if not items or page * 1000 >= total:
                break
            page += 1
            time.sleep(0.2)
        got = sum(1 for r in rows if r.get("indsSclsCd") == code)
        log.append({"indsSclsCd": code, "api_totalCount": total, "received": got})
        print(f"[상가] 업종 {code}: API totalCount {total}, 받은 건수 {got}")
    df = pd.DataFrame(rows)
    df.to_csv(RAW / "stores_raw.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(log).to_csv(RAW / "stores_collect_log.csv", index=False, encoding="utf-8-sig")
    print(f"[상가] 저장: data/raw/stores_raw.csv ({len(df)}행)")


# ---------------------------------------------------------------- 서울 상권분석
def collect_seoul(service, out_name):
    if not SEOUL_KEY:
        raise RuntimeError(".env 에 SEOUL_API_KEY 가 없습니다.")
    rows, start, total = [], 1, None
    while True:
        end = start + SEOUL_PAGE - 1
        data = get_json(f"{SEOUL_BASE}/{SEOUL_KEY}/json/{service}/{start}/{end}/")
        body = data.get(service)
        if body is None:
            raise RuntimeError(f"서울 API 오류({service}): {json.dumps(data, ensure_ascii=False)[:300]}")
        total = int(body.get("list_total_count", 0))
        rows.extend(body.get("row", []))
        if end >= total:
            break
        start = end + 1
        time.sleep(0.2)
    df = pd.DataFrame(rows)
    df.to_csv(RAW / out_name, index=False, encoding="utf-8-sig")
    pd.DataFrame([{"service": service, "list_total_count": total, "received": len(df)}]).to_csv(
        RAW / out_name.replace("_raw.csv", "_collect_log.csv"), index=False, encoding="utf-8-sig")
    print(f"[서울] {service}: list_total_count {total}, 받은 건수 {len(df)} -> data/raw/{out_name}")


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1:] or ["stores", "repop", "flpop"]
    if "stores" in which:
        collect_stores()
    if "repop" in which:
        collect_seoul(REPOP_SERVICE, "repop_raw.csv")
    if "flpop" in which:
        collect_seoul(FLPOP_SERVICE, "flpop_raw.csv")


if __name__ == "__main__":
    main()
