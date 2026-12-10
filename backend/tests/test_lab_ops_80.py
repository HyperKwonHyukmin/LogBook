"""80 — 연구실 운영: Planner 내보내기 읽기, 올리기(덮어쓰기와 이력), 권한."""
import io
from datetime import date

import pytest

from app import models
from app.lab_ops import access, planner_xlsx, service
from app.routers import portal_auth

HEAD = ["작업 ID", "작업 이름", "버킷", "목표", "상태", "우선 순위", "할당 대상", "작성자", "만든 날짜", "기한", "시작 날짜",
        "되풀이 여부", "지연", "실제 완료 날짜", "작성자", "완료된 체크리스트 항목", "체크리스트 항목", "레이블", "참고"]
P1 = "김윤환(Kim, Yunhwan)/책임연구원/구조시스템연구실/HD현대중공업"
P2 = "권혁민(Kwon, Hyukmin)/책임연구원/구조시스템연구실/HD현대중공업"


def task(task_id, name, bucket, status="진행 중", note="", labels=None, created="2026-11-02", start="2026-11-02",
         due="2026-11-06", done=None, who=P1):
    return [task_id, name, bucket, None, status, "중간", who, P1, created, due, start, None, "false", done, None,
            None, None, labels, note]


def xlsx(tasks, exported="2026-11-06", plan_id="PLAN1", plan_name="시스템솔루션팀", buckets=("김윤환", "권혁민")):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "플랜"
    ws.append(["플랜 ID", "플랜 이름", "내보낸 날짜 "])
    ws.append([plan_id, plan_name, exported])
    ws = wb.create_sheet("통합 데이터")
    ws.append(HEAD)
    for t in tasks:
        ws.append(t)
    ws = wb.create_sheet("버킷")
    ws.append(["버킷 ID", "버킷 이름"])
    for i, b in enumerate(buckets):
        ws.append([f"B{i}", b])
    ws = wb.create_sheet("사용자")
    ws.append(["사용자 ID", "사용자 이름", "이메일"])
    ws.append(["U1", P1, "a@test"])
    ws.append(["U2", P2, "b@test"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_parse_reads_tasks_labels_and_members():
    data = xlsx([task("T1", "풍저항 저감 구조 개발", "김윤환", note="LNGC 검토\r\n2줄", labels="'26 기술개발과제;기장설계부;빨강",
                      who=P1 + ";" + P2, done="2026-11-05"),
                 task("T2", "[연차/출장/기타]", "권혁민", labels="휴가&출장", start=None, due=None)])
    out = planner_xlsx.parse(data)
    assert (out.plan_id, out.plan_name, out.exported_on) == ("PLAN1", "시스템솔루션팀", date(2026, 11, 6))
    assert out.buckets == ["김윤환", "권혁민"]
    assert out.members["권혁민"].title == "책임연구원" and out.members["권혁민"].department == "구조시스템연구실"
    t1, t2 = out.tasks
    assert t1.assignees == ["김윤환", "권혁민"] and t1.category == "'26 기술개발과제" and t1.request_depts == ["기장설계부"]
    assert t1.note == "LNGC 검토\n2줄" and t1.completed_on == date(2026, 11, 5) and t1.due_on == date(2026, 11, 6)
    assert t2.category == "휴가&출장" and t2.start_on is None and t2.due_on is None


def test_parse_rejects_other_files():
    with pytest.raises(planner_xlsx.PlannerFileError) as e:
        planner_xlsx.parse(b"not a zip")
    assert e.value.reason == "not_xlsx"
    import openpyxl

    buf = io.BytesIO()
    openpyxl.Workbook().save(buf)
    with pytest.raises(planner_xlsx.PlannerFileError) as e:
        planner_xlsx.parse(buf.getvalue())
    assert e.value.reason == "not_planner_export"


def test_parse_rejects_missing_columns():
    """참고나 기한 열이 없는 파일을 받으면 덮어쓰기가 기존 글과 기한을 지운다 → 받지 않는다."""
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(xlsx([task("T1", "A", "김윤환", note="글")])))
    ws = wb["통합 데이터"]
    ws.delete_cols(HEAD.index("참고") + 1)
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(planner_xlsx.PlannerFileError) as e:
        planner_xlsx.parse(buf.getvalue())
    assert e.value.reason == "not_planner_export" and "참고" in e.value.detail


def test_split_labels():
    assert planner_xlsx.split_labels("현업지원과제;중형선 배관설계") == ("현업지원과제", ["중형선 배관설계"])
    assert planner_xlsx.split_labels("삼호 설비보전부;'27 기술개발과제") == ("'27 기술개발과제", ["삼호 설비보전부"])
    assert planner_xlsx.split_labels("") == ("", [])


def team(st, name="시스템솔루션팀"):
    return next(t for t in st["teams"] if t["team"] == name)


def test_import_overwrites_by_task_id_and_keeps_history(db, storage):
    first = service.import_file(db, storage, xlsx([task("T1", "A", "김윤환", note="1주"), task("T2", "B", "권혁민", note="x")]),
                                "w1.xlsx", "A476854")
    assert first["import"]["rows_new"] == 2 and first["import"]["rows_changed"] == 0
    st = team(service.status(db))
    assert [m["name"] for m in st["members"]] == ["김윤환", "권혁민"] and st["previous"] is None
    assert not any(t["changed_latest"] or t["new_latest"] or t["note_changed_known"] for t in st["tasks"])   # 처음 올린 파일은 비교할 것이 없다

    second = service.import_file(db, storage, xlsx([task("T1", "A", "김윤환", note="1주\n2주"), task("T3", "C", "김윤환")],
                                                   exported="2026-11-13"), "w2.xlsx", "A476854")
    assert (second["import"]["rows_new"], second["import"]["rows_changed"], second["import"]["rows_missing"]) == (1, 1, 1)
    st = team(service.status(db))
    by = {t["id"]: t for t in st["tasks"]}
    assert set(by) == {"T1", "T3"}                                        # T2 는 파일에서 빠짐(지우지 않고 숨김)
    assert by["T1"]["changed_latest"] and by["T1"]["note_changed_on"] == "2026-11-13" and by["T1"]["history_n"] == 2
    assert by["T1"]["note_changed_known"] and by["T3"]["note_changed_known"]
    assert by["T3"]["new_latest"] and not by["T3"]["changed_latest"]
    assert db.get(models.LabTask, "T2").missing_import_id == second["import"]["id"]
    hist = service.history(db, "T1")
    assert [h["note"] for h in hist] == ["1주\n2주", "1주"]
    assert service.history(db, "nope") is None
    files = list(service.imports_dir(storage).iterdir())
    assert len(files) == 2 and all(f.suffix == ".xlsx" for f in files)


def test_import_same_file_and_older_export(db, storage):
    data = xlsx([task("T1", "A", "김윤환", note="새 글")], exported="2026-11-13")
    service.import_file(db, storage, data, "w2.xlsx", "A1")
    again = service.import_file(db, storage, data, "w2 사본.xlsx", "A1")
    assert again["duplicate"] and db.query(models.LabImport).count() == 1
    with pytest.raises(service.LabImportError) as e:
        service.import_file(db, storage, xlsx([task("T1", "A", "김윤환", note="옛 글")], exported="2026-11-06"), "w1.xlsx", "A1")
    assert e.value.reason == "older_export"
    db.rollback()
    assert db.get(models.LabTask, "T1").note == "새 글"


def test_unchanged_note_keeps_changed_date(db, storage):
    service.import_file(db, storage, xlsx([task("T1", "A", "김윤환", note="같음")], exported="2026-11-06"), "a", "A1")
    service.import_file(db, storage, xlsx([task("T1", "A", "김윤환", note="같음", status="완료")], exported="2026-11-20"), "b", "A1")
    t = team(service.status(db))["tasks"][0]
    assert t["note_changed_on"] == "2026-11-06" and not t["changed_latest"] and t["status"] == "완료"
    assert [h["status"] for h in service.history(db, "T1")] == ["완료", "진행 중"]   # 상태만 바뀌어도 이력은 남긴다


def test_three_teams_by_plan_name(db, storage):
    assert service.team_of("하중구조솔루션팀") == "하중구조솔루션팀"          # '구조솔루션팀' 을 품어도 긴 이름이 먼저
    assert service.team_of("구조 솔루션팀") == "구조솔루션팀" and service.team_of("다른 플랜") == ""
    empty = service.status(db)
    assert [t["team"] for t in empty["teams"]] == list(service.TEAMS) and all(t["plan"] is None for t in empty["teams"])
    service.import_file(db, storage, xlsx([task("T1", "A", "김윤환")], plan_id="P-SYS"), "s", "A1")
    service.import_file(db, storage, xlsx([task("L1", "하중", "권혁민")], plan_id="P-LOAD", plan_name="하중구조솔루션팀"), "l", "A1")
    service.import_file(db, storage, xlsx([task("X1", "기타", "권혁민")], plan_id="P-X", plan_name="연구실 공통"), "x", "A1")
    st = service.status(db)
    assert [t["team"] for t in st["teams"]] == ["구조솔루션팀", "시스템솔루션팀", "하중구조솔루션팀", "연구실 공통"]
    assert st["teams"][0]["plan"] is None
    assert [x["id"] for x in team(st, "하중구조솔루션팀")["tasks"]] == ["L1"]
    assert [x["id"] for x in team(st)["tasks"]] == ["T1"]


def test_week_view_rebuilds_that_week(db, storage):
    service.import_file(db, storage, xlsx([task("T1", "A", "김윤환", note="1주"), task("T2", "B", "권혁민", note="x")],
                                          exported="2026-11-06"), "w1", "A1")
    service.import_file(db, storage, xlsx([task("T1", "A", "김윤환", note="1주\n2주", status="완료", done="2026-11-12"),
                                           task("T3", "C", "김윤환", note="새")], exported="2026-11-13"), "w2", "A1")
    service.import_file(db, storage, xlsx([task("L1", "하중", "권혁민")], plan_id="P-LOAD", plan_name="하중구조솔루션팀",
                                          exported="2026-11-06"), "l1", "A1")
    st = service.status(db)
    assert st["week"] == "2026-11-09" and [w["label"] for w in st["weeks"]] == ["11월 2주", "11월 1주"]
    now = team(st)
    by = {t["id"]: t for t in now["tasks"]}
    assert set(by) == {"T1", "T3"} and by["T1"]["status"] == "완료" and by["T1"]["completed_on"] == "2026-11-12"
    assert by["T1"]["changed_latest"] and now["is_newest"] and not now["stale"]
    assert team(st, "하중구조솔루션팀")["stale"]                              # 이번 주 파일이 없어 지난 파일로 보인다

    past = service.status(db, "2026-11-04")                                # 그 주 아무 날이나
    assert past["week"] == "2026-11-02"
    old = team(past)
    by = {t["id"]: t for t in old["tasks"]}
    assert set(by) == {"T1", "T2"} and by["T1"]["note"] == "1주" and by["T1"]["status"] == "진행 중"
    assert by["T1"]["completed_on"] is None and by["T1"]["history_n"] == 1 and old["previous"] is None
    assert not old["is_newest"] and not any(t["changed_latest"] or t["new_latest"] for t in old["tasks"])
    assert not team(past, "하중구조솔루션팀")["stale"]
    assert [h["note"] for h in service.history(db, "T1", "2026-11-06")] == ["1주"]
    assert service.status(db, "2025-01-01")["week"] == "2026-11-09"        # 파일 없는 주는 최근 주로


# ---- API 와 권한 ----
@pytest.fixture
def lab_cfg(monkeypatch):
    monkeypatch.setattr(access, "lab_config", lambda path=None: {"departments": ("구조시스템연구실",), "editors": frozenset({"A1"})})


def _login(client, employee_id):
    client.cookies.set(portal_auth.COOKIE, portal_auth.sign(employee_id, 1))


def test_api_needs_portal_cookie_and_lab_department(client, wb, lab_cfg, make_user, auth_headers):
    assert client.get("/api/lab-ops/me").status_code == 401
    make_user("A900001", name="연구실", is_admin=True)
    wb("A900001", name="연구실", department="구조시스템연구실")
    assert client.get("/api/lab-ops/me", headers=auth_headers("A900001")).status_code == 401   # LogBook 사번 로그인으로는 안 열린다
    _login(client, "A900001")                       # 사이트 메뉴용 관리자 표시(2026-12-08): LogBook LV3 는 사례, WB 관리자만 협의체
    me = client.get("/api/lab-ops/me").json()
    assert me["is_admin"] is True and me["wb_admin"] is False
    client.cookies.clear()
    wb("A2", name="설계", department="선장설계부")
    _login(client, "A2")
    assert client.get("/api/lab-ops/status").json()["detail"] == "lab_not_lab_member"
    wb("A4", name="파견", department="내업공정부", admin=True)   # 파견으로 소속이 바뀐 WorkBench 관리자(2026-12-10)
    _login(client, "A4")
    me = client.get("/api/lab-ops/me").json()
    assert me["wb_admin"] is True and me["department"] == "내업공정부"
    wb("A3", name="대기", department="구조시스템연구실", active=False)
    _login(client, "A3")
    assert client.get("/api/lab-ops/me").status_code == 403
    client.cookies.set(portal_auth.COOKIE, "A1.9999999999.badmac")
    assert client.get("/api/lab-ops/me").status_code == 401


def test_api_member_views_editor_uploads(client, wb, lab_cfg):
    wb("A1", name="편집자", department="구조시스템연구실")
    wb("A2", name="연구원", department="구조시스템연구실")
    data = xlsx([task("T1", "풍저항", "김윤환", note="검토")])
    _login(client, "A2")
    me = client.get("/api/lab-ops/me").json()
    assert me["name"] == "연구원" and me["can_edit"] is False and me["is_admin"] is False and me["wb_admin"] is False
    r = client.post("/api/lab-ops/imports", files={"file": ("w.xlsx", data)})
    assert r.status_code == 403 and r.json()["detail"] == "lab_editor_only"
    assert client.get("/api/lab-ops/status").json()["week"] is None

    _login(client, "A1")
    assert client.get("/api/lab-ops/me").json()["can_edit"] is True
    r = client.post("/api/lab-ops/imports", files={"file": ("w.xlsx", data)})
    assert r.status_code == 200 and r.json()["import"]["rows_new"] == 1
    bad = client.post("/api/lab-ops/imports", files={"file": ("x.xlsx", b"junk")})
    assert bad.status_code == 400 and bad.json()["detail"]["reason"] == "not_xlsx"

    _login(client, "A2")
    st = client.get("/api/lab-ops/status").json()
    assert team(st)["plan"]["plan_name"] == "시스템솔루션팀" and team(st)["tasks"][0]["note"] == "검토"
    assert client.get("/api/lab-ops/tasks/T1/history").json()["items"][0]["note"] == "검토"
    assert client.get("/api/lab-ops/tasks/T9/history").status_code == 404
    assert client.get("/api/lab-ops/imports").json()["items"][0]["uploaded_by"] == "A1"


def test_spa_serves_lab_ops_entry(tmp_path, storage):
    """/lab-ops/ 는 LogBook 화면(index.html)이 아니라 따로 만든 입구(lab-ops.html)."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    (tmp_path / "index.html").write_text("<p>logbook</p>", encoding="utf-8")
    (tmp_path / "lab-ops.html").write_text("<p>lab-ops</p>", encoding="utf-8")
    c = TestClient(create_app(frontend_dist=tmp_path))
    assert "lab-ops" in c.get("/lab-ops/").text and "lab-ops" in c.get("/lab-ops").text
    assert "logbook" in c.get("/lab-opsx").text and "logbook" in c.get("/search").text
    assert c.get("/api/lab-ops/me").status_code == 401


def test_lab_config_reads_portal_json(tmp_path):
    p = tmp_path / "portal.json"
    p.write_text('{"lab": {"departments": ["구조시스템연구실"], "ops_editors": ["a1", ""]}}', encoding="utf-8")
    assert access.lab_config(p) == {"departments": ("구조시스템연구실",), "editors": frozenset({"A1"})}
    assert access.lab_config(tmp_path / "none.json")["editors"] == frozenset()
    real = access.lab_config()                    # 저장소의 portal.json 에 연구실 운영 설정이 있다
    assert "구조시스템연구실" in real["departments"] and real["editors"]
