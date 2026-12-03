"""76 — 세션이 들어온 길(login_method). 길마다 기록되는지는 각 로그인 시험(auth_api, windows_login_55, workbench_link_18)이 본다."""
import pytest

from app import models, sessions


def _user(db, employee_id="A123456"):
    db.add(models.User(employee_id=employee_id, name="사용자", status="active"))
    db.commit()


def test_create_records_method_and_reads_back(db):
    _user(db)
    for method in sessions.LOGIN_METHODS:
        token = sessions.create(db, "A123456", hours=8, method=method)
        assert sessions.login_method(db, token) == method


def test_unknown_method_is_refused(db):
    _user(db)
    with pytest.raises(ValueError):
        sessions.create(db, "A123456", hours=8, method="password")
    assert db.query(models.UserSession).count() == 0


def test_old_session_without_method_reads_none(db):
    """예전 세션(칸이 빈 값)은 None — 본인 확인을 거친 길로 치지 않는다."""
    _user(db)
    token = sessions.create(db, "A123456", hours=8, method=sessions.LOGIN_WINDOWS)
    db.get(models.UserSession, token).login_method = None
    db.commit()
    assert sessions.resolve(db, token) == "A123456"   # 로그인 자체는 그대로 유효
    assert sessions.login_method(db, token) is None
    assert sessions.login_method(db, "00000000-0000-0000-0000-000000000000") is None


@pytest.mark.fresh_schema   # 스키마를 바꾼다(conftest 'DB 초기화')
def test_ensure_columns_adds_login_method(db):
    """기존 DB(열 없음)에도 시작 때 더해진다."""
    from sqlalchemy import inspect, text

    from app import database

    with database.engine.begin() as conn:
        conn.execute(text("ALTER TABLE user_sessions DROP COLUMN login_method"))
    assert "user_sessions.login_method" in database.ensure_columns()
    assert "login_method" in {c["name"] for c in inspect(database.engine).get_columns("user_sessions")}
