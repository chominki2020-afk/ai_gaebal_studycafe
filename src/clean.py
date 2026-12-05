"""data/raw 의 원본을 정리·결합하고 건수 검증표(reports/count_check.md)를 만든다.

행 하나 = 서울 행정동 1개 (서울 상권분석 기준 최신 공통 분기)
  정리 단계: 원본 - 제거 = 정리 후        (데이터마다)
  결합 단계: 전체 = 매칭 성공 + 매칭 실패  (결합 1: 상가정보 x 상주인구, 결합 2: 상주인구 x 길단위인구)

실행:  python src/clean.py
"""
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
REPORT = ROOT / "reports" / "count_check.md"

GU = {
    "11110": "종로구", "11140": "중구", "11170": "용산구", "11200": "성동구", "11215": "광진구",
    "11230": "동대문구", "11260": "중랑구", "11290": "성북구", "11305": "강북구", "11320": "도봉구",
    "11350": "노원구", "11380": "은평구", "11410": "서대문구", "11440": "마포구", "11470": "양천구",
    "11500": "강서구", "11530": "구로구", "11545": "금천구", "11560": "영등포구", "11590": "동작구",
    "11620": "관악구", "11650": "서초구", "11680": "강남구", "11710": "송파구", "11740": "강동구",
}

# 행정동 코드 변환: 상가정보는 행정동이 나뉜 뒤의 새 코드, 서울 상권분석(2026년 2분기)은 나뉘기 전 옛 코드를 쓴다.
# 새 코드를 옛 동으로 묶어서 결합한다. (2026-11-24 실제 데이터로 확인)
CODE_REMAP = {
    "11230515": ("11230536", "신설동 → 용신동"),
    "11230533": ("11230536", "용두동 → 용신동"),
    "11740525": ("11740520", "상일1동 → 상일동"),
    "11740526": ("11740520", "상일2동 → 상일동"),
    # 일원2동이 2022년 12월 '개포3동'으로 이름만 바뀜(강남구청 발표). 상권분석은 옛 이름 일원2동을 씀
    "11680675": ("11680740", "개포3동 → 일원2동 (이름 변경)"),
}
# 변환으로도 해결되지 않는 매칭 실패의 원인
FAIL_REASON = {}

lines = []  # 보고서 본문


def md(s=""):
    lines.append(s)


def read_raw(name):
    p = RAW / name
    if not p.exists():
        return None
    return pd.read_csv(p, dtype=str, encoding="utf-8-sig")


def blank(s):
    return s.isna() | (s.astype(str).str.strip() == "")


def pick(df, *patterns):
    """여러 패턴을 모두 포함하는 컬럼 하나를 찾는다."""
    for c in df.columns:
        if all(re.search(p, c) for p in patterns):
            return c
    raise KeyError(f"컬럼을 찾지 못함 {patterns}. 실제 컬럼: {list(df.columns)}")


def count_table(title, rows, result_label, how):
    """rows: [(라벨, 건수)] 첫 행은 원본, 이후는 제거 항목."""
    md(f"### {title}")
    md()
    md("| 단계 | 건수 | 0건·제거 확인 방법 |")
    md("| --- | ---: | --- |")
    base = rows[0][1]
    md(f"| 원본 행 | {base:,} | {how.get('원본', '')} |")
    left = base
    for label, n in rows[1:]:
        md(f"| − {label} | {n:,} | {how.get(label, '')} |")
        left -= n
    md(f"| = {result_label} | {left:,} | 원본 − 제거 합계로 계산 |")
    md()
    return left


# ---------------------------------------------------------------- 1. 상가정보
def clean_stores():
    raw = read_raw("stores_raw.csv")
    if raw is None:
        raise SystemExit("data/raw/stores_raw.csv 가 없습니다. 먼저 python src/collect.py 를 실행하세요.")
    log = read_raw("stores_collect_log.csv")
    n0 = len(raw)
    api_total = int(log["api_totalCount"].astype(int).sum()) if log is not None else None

    dup_mask = raw.duplicated("bizesId", keep="first")
    df = raw[~dup_mask]
    miss_mask = blank(df["adongCd"])
    df = df[~miss_mask]
    out_mask = df["ctprvnCd"].astype(str) != "11"
    df = df[~out_mask].copy()
    df["dong8_orig"] = df["adongCd"].astype(str).str[:8]
    df["dong8"] = df["dong8_orig"].map(lambda c: CODE_REMAP.get(c, (c,))[0])

    upjong = ", ".join(f"{c} {n}" for c, n in
                       raw[["indsSclsCd", "indsSclsNm"]].drop_duplicates().itertuples(index=False))
    md("## 1. 정리 단계")
    md()
    md(f"수집 업종(상권업종 소분류): {upjong}")
    md()
    if api_total is not None:
        md(f"수집 확인: API가 알려준 totalCount 합계 {api_total:,}건 / 실제로 받은 행 {n0:,}건 "
           f"→ {'일치' if api_total == n0 else '불일치(재수집 필요)'}")
        md()
    left = count_table(
        "1-1. 상가정보 (행 = 점포 1곳)",
        [("원본", n0), ("중복 점포(상가업소번호 bizesId 같음)", int(dup_mask.sum())),
         ("행정동 코드 결측", int(miss_mask.sum())), ("서울 외 점포", int(out_mask.sum()))],
        "정리 후 점포", {
            "원본": "data/raw/stores_raw.csv 행 수",
            "중복 점포(상가업소번호 bizesId 같음)": "`duplicated('bizesId')` 합계",
            "행정동 코드 결측": "adongCd 가 비어 있는 행 수",
            "서울 외 점포": "ctprvnCd ≠ 11 인 행 수 (서울만 요청했으므로 0이 정상)",
        })
    assert left == len(df)
    return df


# ---------------------------------------------------------------- 2. 서울 상권분석
def seoul_quarter(repop, flpop):
    q1 = set(repop["STDR_YYQU_CD"])
    q = q1 & set(flpop["STDR_YYQU_CD"]) if flpop is not None else q1
    if not q:
        raise SystemExit("상주인구와 길단위인구에 공통 분기가 없습니다.")
    return max(q)


def clean_seoul(raw, title, quarter, value_cols, log_name):
    old_mask = raw["STDR_YYQU_CD"] != quarter
    df = raw[~old_mask]
    dup_mask = df.duplicated("ADSTRD_CD", keep="first")
    df = df[~dup_mask]
    miss_mask = blank(df["ADSTRD_CD"])
    for c in value_cols:
        miss_mask |= blank(df[c])
    df = df[~miss_mask].copy()
    left = count_table(
        title,
        [("원본", len(raw)), (f"이전 분기 행({quarter} 외)", int(old_mask.sum())),
         ("중복 행정동", int(dup_mask.sum())), ("결측 행", int(miss_mask.sum()))],
        f"정리 후 행정동 ({quarter})", {
            "원본": "data/raw 의 CSV 행 수",
            f"이전 분기 행({quarter} 외)": "STDR_YYQU_CD ≠ 기준 분기",
            "중복 행정동": "기준 분기 안에서 `duplicated('ADSTRD_CD')` 합계",
            "결측 행": "행정동 코드 또는 사용하는 인구 컬럼이 빈 행",
        })
    assert left == len(df)
    log = read_raw(log_name)
    if log is not None:
        t = int(log["list_total_count"].iloc[0])
        md(f"수집 확인({log['service'].iloc[0]}): API list_total_count {t:,}건 / 받은 행 {len(raw):,}건 "
           f"→ {'일치' if t == len(raw) else '불일치(재수집 필요)'}")
        md()
    return df


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)

    md("# 건수 검증표 — 에개발 I조 (스터디카페 창업 입지)")
    md()
    md("**행 하나 = 서울 행정동 1개.** 상가정보는 점포 단위로 정리한 뒤 행정동별로 세고, "
       "서울 상권분석 두 데이터는 같은 기준 분기의 행정동 단위로 맞춘다.")
    md()

    stores = clean_stores()

    repop_raw = read_raw("repop_raw.csv")
    flpop_raw = read_raw("flpop_raw.csv")
    if repop_raw is None:
        raise SystemExit("data/raw/repop_raw.csv 가 없습니다.")
    q = seoul_quarter(repop_raw, flpop_raw)

    r10, r20 = pick(repop_raw, r"AGRDE_10", r"REPOP"), pick(repop_raw, r"AGRDE_20", r"REPOP")
    repop = clean_seoul(repop_raw, "1-2. 상주인구 (행 = 행정동 × 분기)", q, [r10, r20], "repop_collect_log.csv")
    flpop = None
    if flpop_raw is not None:
        f10, f20 = pick(flpop_raw, r"AGRDE_10", r"FLPOP"), pick(flpop_raw, r"AGRDE_20", r"FLPOP")
        tm = [c for c in flpop_raw.columns if c.startswith("TMZON_")]
        flpop = clean_seoul(flpop_raw, "1-3. 길단위인구 (행 = 행정동 × 분기)", q, [f10, f20], "flpop_collect_log.csv")

    # ------------------------------------------------ 결합 1: 상가정보 x 상주인구
    md("## 2. 결합 단계")
    md()
    md("행정동 코드 맞추기: 상가정보 adongCd(10자리)의 앞 8자리 = 서울 상권분석 ADSTRD_CD(8자리).")
    md()
    repop_codes = set(repop["ADSTRD_CD"])
    orig = stores.groupby("dong8_orig").agg(n=("bizesId", "size"), name=("adongNm", "first"))
    by_dong = stores.groupby("dong8").agg(n=("bizesId", "size"), name=("adongNm", "first"))
    ok = by_dong[by_dong.index.isin(repop_codes)]
    fail = by_dong[~by_dong.index.isin(repop_codes)]
    remapped = orig[orig.index.isin(CODE_REMAP.keys())]
    md("### 2-1. 결합 1 (메인): 상가정보 → 상주인구")
    md()
    md("| 단계 | 건수 |")
    md("| --- | ---: |")
    md(f"| 점포가 있는 행정동 (상가정보 원래 코드) | {len(orig):,} |")
    md(f"| − 옛 행정동으로 묶여 줄어든 수 (새 코드 {len(remapped)}개 → 옛 동 "
       f"{len({CODE_REMAP[c][0] for c in remapped.index})}개) | {len(orig) - len(by_dong):,} |")
    md(f"| = 결합에 쓰는 행정동 | {len(by_dong):,} |")
    md(f"| = 매칭 성공 + 매칭 실패 | {len(ok):,} + {len(fail):,} |")
    md(f"| 점포 기준: 정리 후 점포 = 성공 동 점포 + 실패 동 점포 | {len(stores):,} = {int(ok.n.sum()):,} + {int(fail.n.sum()):,} |")
    md()
    if len(remapped):
        md("행정동 코드 변환 (상권분석은 행정동이 나뉘거나 이름이 바뀌기 전의 옛 기준이라, 새 코드를 옛 동으로 묶음):")
        md()
        for new_code, (old_code, label) in CODE_REMAP.items():
            if new_code in remapped.index:
                md(f"- {label}: {remapped.loc[new_code, 'name']}({new_code}) {remapped.loc[new_code, 'n']}곳 → {old_code}")
        md()
        md("한눈에 보기:")
        md()
        for old_code in sorted({CODE_REMAP[c][0] for c in remapped.index}):
            nm = repop.loc[repop["ADSTRD_CD"] == old_code, "ADSTRD_CD_NM"]
            nm = nm.iloc[0] if len(nm) else old_code
            parts = [c for c in remapped.index if CODE_REMAP[c][0] == old_code]
            names = " + ".join(remapped.loc[c, "name"] for c in parts)
            counts = " + ".join(str(remapped.loc[c, "n"]) for c in parts)
            total = int(by_dong.loc[old_code, "n"])
            if len(parts) > 1:
                md(f"- **{nm}({names})**: {counts} = {total}곳")
            else:
                md(f"- **{nm}({names}, 이름만 바뀜)**: {total}곳")
        md()
    if len(fail):
        md("매칭 실패 행정동 (이름 · 코드 · 점포 수):")
        md()
        for code, r in fail.iterrows():
            why = FAIL_REASON.get(code, "상권분석 기준 분기 행정동 목록에 이 코드가 없음 (행정동 변경 여부 확인 필요)")
            md(f"- {r['name']} ({code}) · {r.n}곳 — 원인: {why}")
    else:
        md("매칭 실패 0건. 확인 방법: 상가정보 행정동 코드 집합에서 상주인구 코드 집합을 뺀 차집합 크기 = 0.")
    md()
    no_store = repop_codes - set(by_dong.index)
    md(f"참고: 상주인구 행정동 {len(repop_codes):,}곳 중 스터디카페·독서실이 0곳인 동은 {len(no_store):,}곳이다. "
       "매칭 실패가 아니라 실제 점포가 없는 동이며, 결과표에서는 점포 0으로 둔다.")
    md()

    # ------------------------------------------------ 결합 2: 상주인구 x 길단위인구
    if flpop is not None:
        fl_codes = set(flpop["ADSTRD_CD"])
        ok2 = repop[repop["ADSTRD_CD"].isin(fl_codes)]
        fail2 = repop[~repop["ADSTRD_CD"].isin(fl_codes)]
        md("### 2-2. 결합 2 (보조): 상주인구 → 길단위인구")
        md()
        md("| 단계 | 건수 |")
        md("| --- | ---: |")
        md(f"| 상주인구 행정동 ({q}) | {len(repop):,} |")
        md(f"| = 매칭 성공 + 매칭 실패 | {len(ok2):,} + {len(fail2):,} |")
        md()
        if len(fail2):
            md("매칭 실패 행정동: " + ", ".join(f"{a} ({b})" for a, b in
                                         fail2[["ADSTRD_CD_NM", "ADSTRD_CD"]].itertuples(index=False)))
        else:
            md("매칭 실패 0건. 확인 방법: 두 데이터 모두 서울 상권분석서비스의 같은 행정동 코드 체계이며, "
               "상주인구 코드 집합 − 길단위인구 코드 집합 = 공집합.")
        md()

    # ------------------------------------------------ 최종 결과표
    m = repop[["ADSTRD_CD", "ADSTRD_CD_NM", r10, r20]].copy()
    m["gu"] = m["ADSTRD_CD"].str[:5].map(GU)
    m["pop_10_20"] = m[r10].astype(float) + m[r20].astype(float)
    m["stores"] = m["ADSTRD_CD"].map(by_dong["n"]).fillna(0).astype(int)
    m["pop_per_store"] = (m["pop_10_20"] / m["stores"].where(m["stores"] > 0)).round(1)
    if flpop is not None:
        fcols = ["ADSTRD_CD", f10, f20] + tm
        m = m.merge(flpop[fcols], on="ADSTRD_CD", how="left")
    m = m.rename(columns={"ADSTRD_CD": "dong_code", "ADSTRD_CD_NM": "dong_name"})
    m.to_csv(OUT / "dong_master.csv", index=False, encoding="utf-8-sig")

    md("## 3. 최종 결과표 확인")
    md()
    md(f"- 결과표 행 수 = 상주인구 정리 후 행정동 수: {len(m):,} = {len(repop):,} "
       f"→ {'OK' if len(m) == len(repop) else '불일치'}")
    md(f"- 결과표 점포 합계 = 결합 1 매칭 성공 점포: {int(m.stores.sum()):,} = {int(ok.n.sum()):,} "
       f"→ {'OK' if int(m.stores.sum()) == int(ok.n.sum()) else '불일치'}")
    md(f"- 자치구 이름이 비는 동: {int(m.gu.isna().sum())}곳 (0이 정상)")
    md()
    # ------------------------------------------------ 손 검산 예시
    ex_codes = [m.loc[m["stores"].idxmax(), "dong_code"]]
    ex_codes += sorted({CODE_REMAP[c][0] for c in remapped.index})
    ex_codes = list(dict.fromkeys(ex_codes))  # 겹치면 한 번만
    md("## 4. 손 검산: 점포당 인구")
    md()
    md("계산식: **점포당 인구 = (10대 상주인구 + 20대 상주인구) ÷ 스터디카페·독서실 점포 수** (소수 첫째 자리 반올림)")
    md()
    md("| 행정동 | 10대 | 20대 | 10·20대 합 | 점포 수 | 계산 | 점포당 인구 |")
    md("| --- | ---: | ---: | ---: | ---: | --- | ---: |")
    for code in ex_codes:
        r = m[m["dong_code"] == code].iloc[0]
        a, b = float(r[r10]), float(r[r20])
        md(f"| {r['gu']} {r['dong_name']} | {a:,.0f} | {b:,.0f} | {a + b:,.0f} | {r['stores']} | "
           f"({a:,.0f} + {b:,.0f}) ÷ {r['stores']} | {r['pop_per_store']:,.1f} |")
    md()
    md("예시는 점포가 가장 많은 동과, 행정동 코드를 묶어 점포 수가 바뀐 동이다. "
       "원본 CSV(repop_raw.csv, stores_raw.csv)에서 같은 동을 찾아 계산기로 다시 계산해 결과표 값과 같은지 확인한다.")
    md()
    md("저장: data/processed/stores_clean.csv, data/processed/dong_master.csv")

    stores.to_csv(OUT / "stores_clean.csv", index=False, encoding="utf-8-sig")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n-> {REPORT.relative_to(ROOT)} 저장 완료")


if __name__ == "__main__":
    main()
