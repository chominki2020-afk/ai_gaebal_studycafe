"""스터디카페 창업 입지 API 서버 (FastAPI).

실행:  uvicorn src.api:app --reload      (프로젝트 폴더에서)
문서:  http://127.0.0.1:8000/docs
"""
from fastapi import FastAPI, HTTPException, Query

from src import service

app = FastAPI(title="에개발 I조 — 스터디카페 창업 입지 API",
              description="서울 행정동별 스터디카페·독서실 점포 수와 10·20대 상주인구로 입지 순위를 돌려줍니다.")


@app.get("/")
def root():
    return {"service": "studycafe-location", "data": service.source_name(),
            "endpoints": ["/districts", "/rank", "/dong/{code}"]}


@app.get("/districts")
def get_districts():
    """자치구 목록과 자치구별 행정동 수·점포 수."""
    return {"items": service.districts()}


@app.get("/rank")
def get_rank(
    gu: str | None = Query(None, description="자치구 이름. 비우면 서울 전체"),
    top_n: int = Query(10, ge=service.TOP_N_MIN, le=service.TOP_N_MAX, description="보여 줄 개수(1~20)"),
    min_stores: int = Query(3, ge=service.MIN_STORES_MIN, le=service.MIN_STORES_MAX,
                            description="순위에 넣을 최소 점포 수(1~30)"),
):
    """점포당 10·20대 상주인구 순위. 범위 밖 숫자는 422, 없는 자치구는 404, 결과 0건은 200 + 빈 목록."""
    if not service.is_valid_gu(gu):
        raise HTTPException(status_code=404, detail=f"'{gu}' 자치구가 없습니다. /districts 에서 이름을 확인하세요.")
    return service.rank(gu, top_n, min_stores)


@app.get("/dong/{code}")
def get_dong(code: str):
    """행정동 상세: 연령대 인구, 점포 수, 시간대별 유동인구."""
    d = service.dong(code)
    if d is None:
        raise HTTPException(status_code=404, detail=f"행정동 코드 '{code}'가 없습니다. 8자리 코드를 확인하세요.")
    return d
