"""스터디카페 창업 입지 — Streamlit 화면.

실행:  streamlit run src/app.py        (프로젝트 폴더에서)
API 서버(uvicorn src.api:app)가 켜져 있으면 서버에서 결과를 받고,
꺼져 있으면 같은 계산을 CSV에서 직접 해서 보여 준다.
"""
import os
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import requests
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import service  # noqa: E402

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="스터디카페 창업 입지", page_icon="📚", layout="wide")

def wide(fn, *args, **kwargs):
    """Streamlit 버전에 상관없이 화면 폭에 맞춰 그린다(새 버전: width, 옛 버전: use_container_width)."""
    try:
        return fn(*args, width="stretch", **kwargs)
    except TypeError:
        return fn(*args, use_container_width=True, **kwargs)



# ---------------------------------------------------------------- 데이터 가져오기
def call_api(path, params=None):
    """서버가 켜져 있으면 (응답 JSON, 상태코드), 꺼져 있으면 None."""
    try:
        r = requests.get(f"{API_URL}{path}", params=params, timeout=3)
        return r.json(), r.status_code
    except (requests.RequestException, ValueError):
        return None


@st.cache_data(ttl=5)
def server_alive():
    return call_api("/") is not None


def get_districts():
    res = call_api("/districts") if server_alive() else None
    if res and res[1] == 200:
        return res[0]["items"]
    return service.districts()


def get_rank(gu, top_n, min_stores):
    res = call_api("/rank", {"gu": None if gu == service.ALL else gu,
                             "top_n": top_n, "min_stores": min_stores}) if server_alive() else None
    if res and res[1] == 200:
        return res[0], None
    if res:  # 서버가 404/422 등으로 거절한 경우
        detail = res[0].get("detail")
        return None, detail if isinstance(detail, str) else "입력값을 확인해 주세요."
    if not service.is_valid_gu(gu):
        return None, f"'{gu}' 자치구가 없습니다."
    return service.rank(gu, top_n, min_stores), None


def get_dong(code):
    res = call_api(f"/dong/{code}") if server_alive() else None
    if res and res[1] == 200:
        return res[0]
    if res:
        return None
    return service.dong(code)


# ---------------------------------------------------------------- 화면
st.title("📚 스터디카페를 차린다면 서울 어느 동이 좋을까?")
st.caption("10·20대 상주인구는 많고 스터디카페·독서실은 적은 행정동을 찾아 드립니다. "
           "점포당 인구 = (10대 + 20대 상주인구) ÷ 스터디카페·독서실 점포 수")

try:
    gus = get_districts()
except FileNotFoundError as e:
    st.error(str(e))
    st.stop()

with st.sidebar:
    st.header("조건")
    gu = st.selectbox("자치구", [service.ALL] + [g["gu"] for g in gus])
    top_n = st.slider("보여 줄 동 개수", service.TOP_N_MIN, service.TOP_N_MAX, 10)
    min_stores = st.slider("최소 점포 수", service.MIN_STORES_MIN, service.MIN_STORES_MAX, 3,
                           help="점포가 1\\~2곳뿐인 동은 나눗셈 값이 크게 튀어서, 기준 이상인 동만 순위에 넣습니다.")
    st.divider()
    if server_alive():
        st.success(f"API 서버 연결됨\n\n{API_URL}")
    else:
        st.warning("API 서버에 연결되지 않아 CSV를 직접 읽고 있습니다.")
    st.caption(f"데이터: {service.source_name()}  \n기준: 서울시 상권분석서비스 2026년 2분기, 소상공인 상가정보")

data, err = get_rank(gu, top_n, min_stores)
if err:
    st.error(err)
    st.stop()

items = pd.DataFrame(data["items"])
st.subheader(f"{data['gu']} — 점포당 10·20대 상주인구 순위 (점포 {min_stores}곳 이상)")

if items.empty:
    st.info(data.get("message") or "조건에 맞는 동이 없습니다. 조건을 바꿔 보세요.")
else:
    left, right = st.columns([1.35, 1])
    with left:
        table = items.rename(columns={"rank": "순위", "gu": "자치구", "dong_name": "행정동", "stores": "점포 수",
                                      "pop_10_20": "10·20대 상주인구", "pop_per_store": "점포당 인구"})
        wide(st.dataframe, table[["순위", "자치구", "행정동", "점포 수", "10·20대 상주인구", "점포당 인구"]],
                     hide_index=True,
                     column_config={"10·20대 상주인구": st.column_config.NumberColumn(format="%d"),
                                    "점포당 인구": st.column_config.NumberColumn(format="%.1f")})
    with right:
        chart = alt.Chart(items).mark_bar(color="#4C78A8").encode(
            x=alt.X("pop_per_store:Q", title="점포당 10·20대 상주인구(명)"),
            y=alt.Y("dong_name:N", sort="-x", title=None),
            tooltip=[alt.Tooltip("gu", title="자치구"), alt.Tooltip("dong_name", title="행정동"),
                     alt.Tooltip("stores", title="점포 수"), alt.Tooltip("pop_10_20", title="10·20대 인구", format=","),
                     alt.Tooltip("pop_per_store", title="점포당 인구", format=",.1f")],
        ).properties(height=max(220, 32 * len(items)))
        wide(st.altair_chart, chart)

nc = data.get("no_competition") or []
if nc:
    with st.expander(f"경쟁 점포 없음 — 스터디카페·독서실이 0곳인 동 {len(nc)}곳"):
        st.caption("점포가 0곳이라 나눗셈을 하지 않고 따로 보여 줍니다. 10·20대 상주인구가 많은 순서입니다.")
        wide(st.dataframe, pd.DataFrame(nc).rename(columns={"gu": "자치구", "dong_name": "행정동",
                                                            "pop_10_20": "10·20대 상주인구"})[
                 ["자치구", "행정동", "10·20대 상주인구"]], hide_index=True)

# ---------------------------------------------------------------- 동 상세
st.divider()
st.subheader("동 상세")
choices = {f"{r['gu']} {r['dong_name']}": r["dong_code"] for r in data["items"]}
choices.update({f"{r['gu']} {r['dong_name']} (점포 0)": r["dong_code"] for r in nc})
if not choices:
    st.caption("순위에 동이 있으면 여기서 자세히 볼 수 있습니다.")
else:
    pick = st.selectbox("자세히 볼 동", list(choices))
    d = get_dong(choices[pick])
    if d is None:
        st.error("이 동의 정보를 찾지 못했습니다.")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("스터디카페·독서실", f"{d['stores']}곳")
        c2.metric("10대 상주인구", f"{d['pop_10']:,}명")
        c3.metric("20대 상주인구", f"{d['pop_20']:,}명")
        c4.metric("점포당 인구", "경쟁 점포 없음" if d["pop_per_store"] is None else f"{d['pop_per_store']:,.1f}명")
        if d["stores"]:
            st.caption(f"계산: ({d['pop_10']:,} + {d['pop_20']:,}) ÷ {d['stores']} = {d['pop_per_store']:,.1f}")
        ts = pd.DataFrame(d.get("time_slots") or [])
        if not ts.empty and ts["flpop"].sum() > 0:
            if "per_hour" not in ts:  # 예전 서버 응답과도 호환
                ts["hours"] = [6, 5, 3, 3, 4, 3][:len(ts)]
                ts["per_hour"] = (ts["flpop"] / ts["hours"]).round()
            all_day = int(d.get("flpop_all_day") or ts["flpop"].sum())
            st.markdown("**유동인구** (참고용, 서울시 길단위인구 추정치)")
            m1, m2, m3 = st.columns(3)
            m1.metric("하루 전 시간대 합계", f"{all_day:,}명")
            peak = ts.loc[ts["per_hour"].idxmax()]
            m2.metric("1시간당 평균이 가장 많은 시간대", peak["slot"])
            m3.metric("10·20대 유동인구", f"{d.get('flpop_10', 0) + d.get('flpop_20', 0):,}명")
            st.caption("시간대 구간 길이가 서로 달라서(00\\~06시는 6시간, 11\\~14시는 3시간) "
                       "막대는 **1시간당 평균**(구간 합계 ÷ 구간 시간 수)으로 그렸습니다. "
                       "서울시 분기 데이터의 단위를 그대로 쓰므로, 절대 인원보다는 동끼리·시간대끼리 비교하는 용도로 보세요.")
            g, t = st.columns([1.6, 1])
            with g:
                wide(st.altair_chart, alt.Chart(ts).mark_bar(color="#F58518").encode(
                    x=alt.X("slot:N", title="시간대", sort=None, axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("per_hour:Q", title="1시간당 평균 유동인구(명)"),
                    tooltip=[alt.Tooltip("slot", title="시간대"), alt.Tooltip("hours", title="구간 길이(시간)"),
                             alt.Tooltip("flpop", title="구간 합계", format=","),
                             alt.Tooltip("per_hour", title="1시간당 평균", format=",")],
                ).properties(height=280))
            with t:
                man = lambda v: f"{v / 10000:,.1f}만"
                wide(st.dataframe, pd.DataFrame({
                    "시간대": ts["slot"], "구간 합계": ts["flpop"].map(man), "1시간당 평균": ts["per_hour"].map(man),
                }), hide_index=True)
        else:
            st.caption("시간대별 유동인구 데이터가 없습니다.")
