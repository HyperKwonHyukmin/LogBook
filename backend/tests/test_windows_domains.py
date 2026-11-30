"""자동 로그인이 받는 도메인(2026-12-01): HHI 에 더해 VMDC(가상 PC) 계정도 사번으로 받는다."""
from dataclasses import replace

from app import windows_auth


def test_vmdc_account_is_employee():
    assert windows_auth.employee_id_from_account("VMDC\\a553262") == "A553262"
    assert windows_auth.employee_id_from_account("vmdc\\A553262") == "A553262"
    assert windows_auth.employee_id_from_account("HHI\\a476854") == "A476854"
    assert windows_auth.employee_id_from_account("OTHER\\A476854") is None
    assert windows_auth.employee_id_from_account("VMDC\\admin01") is None          # 사번 모양이 아니면 그대로 거절
    assert windows_auth.employee_id_from_account("a590063\\a590063") is None       # 계열사 로컬 계정


def test_domains_setting(monkeypatch):
    # 목록을 비워도 기본 도메인(HHI)은 늘 받는다
    monkeypatch.setattr(windows_auth, "settings", replace(windows_auth.settings, ad_extra_domains=()))
    assert windows_auth.windows_domains() == frozenset({"HHI"})
    assert windows_auth.employee_id_from_account("VMDC\\a553262") is None
    # 도메인을 직접 주면 그 도메인만
    assert windows_auth.employee_id_from_account("HHI\\a476854", domain="VMDC") is None
