"""서버(api.py)와 화면(app.py)이 함께 쓰는 데이터 로직.

데이터: data/processed/dong_master.csv (인증키로 직접 수집·정리한 경우)
        없으면 data/sample/dong_master.csv (저장소에 포함된 샘플)
행 하나 = 서울 행정동 1개.
점포당 인구 = (10대 + 20대 상주인구) ÷ 스터디카페·독서실 점포 수
"""
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed" / "dong_master.csv"
SAMPLE = ROOT / "data" / "sample" / "dong_master.csv"

ALL = "서울 전체"
TOP_N_MIN, TOP_N_MAX = 1, 20
MIN_STORES_MIN, MIN_STORES_MAX = 1, 30

TIME_SLOTS = {  # 길단위인구 시간대 컬럼 -> (화면 표시 이름, 구간 길이(시간))
    "TMZON_00_06_FLPOP_CO": ("00~06시", 6),
    "TMZON_06_11_FLPOP_CO": ("06~11시", 5),
    "TMZON_11_14_FLPOP_CO": ("11~14시", 3),
    "TMZON_14_17_FLPOP_CO": ("14~17시", 3),
    "TMZON_17_21_FLPOP_CO": ("17~21시", 4),
    "TMZON_21_24_FLPOP_CO": ("21~24시", 3),
}


def data_path() -> Path:
    return PROCESSED if PROCESSED.exists() else SAMPLE


@lru_cache(maxsize=1)
def load() -> pd.DataFrame:
    path = data_path()
    if not path.exists():
        raise FileNotFoundError("dong_master.csv 가 없습니다. data/sample/ 을 확인하세요.")
    df = pd.read_csv(path, dtype={"dong_code": str}, encoding="utf-8-sig")
    df["stores"] = df["stores"].fillna(0).astype(int)
    df["pop_10_20"] = df["pop_10_20"].fillna(0)
    return df


def source_name() -> str:
    return "직접 수집한 데이터(data/processed)" if data_path() == PROCESSED else "샘플 데이터(data/sample)"


def districts() -> list[dict]:
    df = load()
    g = df.groupby("gu").agg(dongs=("dong_code", "size"), stores=("stores", "sum")).reset_index()
    return [{"gu": r.gu, "dongs": int(r.dongs), "stores": int(r.stores)}
            for r in g.sort_values("gu").itertuples(index=False)]


def is_valid_gu(gu: str | None) -> bool:
    return gu in (None, "", ALL) or gu in set(load()["gu"])


def _row(r) -> dict:
    return {
        "gu": r["gu"], "dong_code": r["dong_code"], "dong_name": r["dong_name"],
        "stores": int(r["stores"]), "pop_10_20": int(r["pop_10_20"]),
        "pop_per_store": None if r["stores"] == 0 else round(float(r["pop_10_20"]) / int(r["stores"]), 1),
    }


def rank(gu: str | None = None, top_n: int = 10, min_stores: int = 3) -> dict:
    """점포당 인구가 큰 순서. 점포 0곳인 동은 나누지 않고 '경쟁 점포 없음'으로 따로 돌려준다."""
    df = load()
    if gu not in (None, "", ALL):
        df = df[df["gu"] == gu]
    no_comp = df[df["stores"] == 0].sort_values("pop_10_20", ascending=False)
    cand = df[df["stores"] >= min_stores].copy()
    cand["pop_per_store"] = cand["pop_10_20"] / cand["stores"]
    cand = cand.sort_values("pop_per_store", ascending=False).head(top_n)
    items = [dict(_row(r), rank=i + 1) for i, (_, r) in enumerate(cand.iterrows())]
    msg = None
    if not items:
        msg = f"점포가 {min_stores}곳 이상인 동이 없습니다. 최소 점포 수를 줄이거나 다른 자치구를 골라 보세요."
    return {
        "gu": gu or ALL, "top_n": top_n, "min_stores": min_stores,
        "count": len(items), "items": items, "message": msg,
        "no_competition": [_row(r) for _, r in no_comp.iterrows()],
    }


def dong(code: str) -> dict | None:
    df = load()
    hit = df[df["dong_code"] == str(code)]
    if hit.empty:
        return None
    r = hit.iloc[0]
    out = _row(r)
    out["pop_10"] = int(r.get("AGRDE_10_REPOP_CO", 0) or 0)
    out["pop_20"] = int(r.get("AGRDE_20_REPOP_CO", 0) or 0)
    out["flpop_10"] = int(r.get("AGRDE_10_FLPOP_CO", 0) or 0)
    out["flpop_20"] = int(r.get("AGRDE_20_FLPOP_CO", 0) or 0)
    slots = []
    for col, (label, hours) in TIME_SLOTS.items():
        if col in r.index:
            total = int(r[col]) if pd.notna(r[col]) else 0
            # 구간 길이가 달라 그대로는 비교가 어려우므로 1시간당 평균도 함께 준다
            slots.append({"slot": label, "hours": hours, "flpop": total, "per_hour": round(total / hours)})
    out["time_slots"] = slots
    out["flpop_all_day"] = sum(x["flpop"] for x in slots)  # 6개 시간대(24시간) 합계
    return out
