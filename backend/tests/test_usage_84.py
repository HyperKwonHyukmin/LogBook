"""84 — 사용 집계(usage_daily)와 145 안 전용 합계 주소."""
import json
from datetime import date

import pytest


@pytest.fixture(autouse=True)
def _fresh_usage():
    from app import usage

    usage.reset()
    yield
    usage.reset()


def _rows(db):
    from app import models

    db.expire_all()
    return {(r.employee_id, r.kind): r.n for r in db.query(models.UsageDaily).all()}


def test_counts_visit_once_and_actions(client, db, make_user, auth_headers, make_entry_file):
    make_user("A100001")
    h = auth_headers("A100001")
    e = make_entry_file(title="래싱 검토", hulls=("4289",))[0]
    for _ in range(3):
        assert client.get("/api/auth/me", headers=h).status_code == 200
    assert client.get("/api/search", params={"q": "래싱"}, headers=h).status_code == 200
    assert client.get("/api/search", params={"q": "래싱", "offset": 50}, headers=h).status_code == 200   # '더 보기'는 안 센다
    assert client.get("/api/search", headers=h).status_code == 200                                       # 빈 검색도 안 센다
    assert client.get(f"/api/entries/{e.entry_id}", headers=h).status_code == 200
    rows = _rows(db)
    assert rows[("A100001", "visit")] == 1                     # 여러 요청이어도 그날 한 번
    assert rows[("A100001", "search")] == 1
    assert rows[("A100001", "entry_open")] == 1


def test_link_counts_download_and_preview(client, db, make_user, auth_headers, make_entry_file):
    from app import models

    make_user("A100001")
    h = auth_headers("A100001")
    make_entry_file(title="파일", hulls=("4289",))
    fid = db.query(models.File.id).first()[0]
    assert client.post(f"/api/files/{fid}/link", headers=h).status_code == 200
    assert client.post(f"/api/files/{fid}/link", params={"inline": True}, headers=h).status_code == 200
    rows = _rows(db)
    assert rows[("A100001", "download")] == 1 and rows[("A100001", "preview")] == 1


def test_bump_never_breaks_request(monkeypatch):
    from app import usage

    def boom(*_a, **_k):
        raise RuntimeError("db down")

    monkeypatch.setattr(usage, "text", boom)
    usage.bump("A1", "search")                                 # 예외가 올라오지 않는다
    usage.bump("A1", "unknown-kind")


def test_summary_hides_people_and_small_departments(db):
    from app import models, usage
    from app.usage_summary import summary

    for i in range(4):
        db.add(models.User(employee_id=f"B{i}", name=f"사람{i}", status="active", level=2, department="구조시스템연구실"))
    db.add(models.User(employee_id="C0", name="혼자", status="active", level=2, department="선장설계부"))
    db.commit()
    for i in range(4):
        usage.bump(f"B{i}", "visit", today=date(2026, 12, 8))
        usage.bump(f"B{i}", "search", n=2, today=date(2026, 12, 8))
    usage.bump("B0", "visit", today=date(2026, 11, 3))
    usage.bump("C0", "visit", today=date(2026, 12, 7))
    s = summary(db, 90, today=date(2026, 12, 8))
    assert s["active"] == {"d1": 4, "d7": 5, "d30": 5}
    assert s["since"] == "2026-11-03"
    depts = {d["department"]: d for d in s["departments"]}
    assert depts["구조시스템연구실"] == {"department": "구조시스템연구실", "users": 4, "events": 8}
    assert "선장설계부" not in depts and depts["그 밖"]["users"] == 1       # 혼자인 부서는 이름을 감춘다
    dec = next(m for m in s["months"] if m["month"] == "2026-12")
    assert dec == {"month": "2026-12", "active": 5, "new": 4, "returned": 1, "prev_active": 1}
    day = next(r for r in s["series"] if r["day"] == "2026-12-08")
    assert day["active"] == 4 and day["kinds"]["search"] == 8
    text = json.dumps(s, ensure_ascii=False)
    assert "B0" not in text and "C0" not in text and "사람0" not in text   # 사번과 이름은 내보내지 않는다


def test_summary_month_gap_is_not_return(db):
    from app import usage
    from app.usage_summary import summary

    usage.bump("A1", "visit", today=date(2026, 10, 5))
    usage.bump("A1", "visit", today=date(2026, 12, 2))       # 11월이 비어 있으면 12월은 재방문이 아니다
    usage.bump("A1", "visit", today=date(2026, 12, 20))      # 오늘 뒤의 행은 세지 않는다
    s = summary(db, 90, today=date(2026, 12, 8))
    assert s["months"][-1] == {"month": "2026-12", "active": 1, "new": 0, "returned": 0, "prev_active": 0}
    assert [r["day"] for r in s["series"]] == ["2026-10-05", "2026-12-02"]


def test_summary_only_from_this_pc(client, monkeypatch):
    from app.routers import system

    assert client.get("/api/system/usage-summary").status_code == 403
    monkeypatch.setattr(system, "LOCAL_HOSTS", system.LOCAL_HOSTS | {"testclient"})
    body = client.get("/api/system/usage-summary", params={"days": 30}).json()
    assert body["app"] == "logbook" and body["days"] == 30 and body["series"] == []
