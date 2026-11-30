"""Hi-TESS LogBook 설정 — backend/.env 를 읽어 한곳에서 제공한다. 다른 모듈은 os.getenv 를 직접 쓰지 않는다."""
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

DEFAULT_STORAGE_ROOT = r"\\storage.hpc.hd.com\a476854\00_PROJECT\AA_300_CF44\999_LogBook"
APP_VERSION = "0.1.0"
DEFAULT_NASTRAN_EXE = r"C:\MSC.Software\MSC_Nastran\20131\bin\nastran.exe"


@dataclass(frozen=True)
class Settings:
    db_user: str
    db_password: str
    db_host: str
    db_port: int
    db_name: str
    storage_root: str
    session_hours: int
    frontend_dist: Path
    # 05 운영 — 백업(mysqldump)·바로가기 주소·보관 개수·휴지통 보관일·일일 작업 시각
    mysqldump_path: str
    public_url: str
    backup_keep: int
    trash_days: int
    daily_hour: int
    # 06 해석 검증 — Nastran 실행 파일·제한 시간(초)
    nastran_exe: str
    solve_timeout: int
    # 15 — WorkBench 사용자 표(읽기 전용, `스키마.표`)와 활성 여부 캐시(초)
    wb_users_table: str
    wb_cache_seconds: int
    # 17 — 업로드 마무리 때 동기로 하는 '완전 동일 BDF' 검사 상한(모델 바이트 합·경과 초). 넘으면 워커가 검사한다
    dup_sync_max_bytes: int
    dup_sync_seconds: float
    # 18 — HiTESS WorkBench 연동. 서버 간 공유 비밀키(빈 값 = 연동 꺼짐, 경로를 404 로 숨긴다)와
    # LogBook 서버가 WorkBench 서버를 부르는 주소(일회 코드 교환 /api/logbook/redeem)
    wb_integration_secret: str
    wb_api_url: str
    # 리뷰 9 — 파일 하나의 본문 추출·BDF 변환 제한 시간(초). 자식 프로세스에서 돌리고 넘으면 끝낸다(0 = 제한 없이 워커 안에서)
    extract_timeout: int
    convert_timeout: int
    # 39 — WorkBench 해석 출처를 자료 화면·검색에 보인다(Hi-TESS Core 1단계). 기본 꺼짐 — 저장·entry.json 보존은 늘 한다
    wb_origin_show: bool = False
    # 55 — 로그인 방식. employee_id = 사번만 로그인도 연다(개발 PC·테스트 기본), windows = 사번만 로그인을 닫고
    # Windows 계정 자동 로그인(/auth/windows)과 WorkBench 자동 로그인(/sso)만 받는다(145)
    auth_mode: str = "employee_id"
    # 55 — Windows 계정 자동 로그인을 켤지(pywin32 sspi 가 없으면 이 값과 상관없이 꺼진다)와 받는 도메인(NetBIOS 이름)
    windows_login: bool = True
    ad_domain: str = "HHI"
    # 2026-12-01 — 자동 로그인이 더 받는 도메인. VMDC(가상 PC)는 계정이 VMDC\<사번> 이다(WorkBench AD_WINDOWS_DOMAINS 와 같음)
    ad_extra_domains: tuple[str, ...] = ("VMDC",)
    # 2026-11-19 — 이 부서(WorkBench 부서 이름과 글자 그대로) 사람은 로그인할 때 LV1 이면 LV2 로 올린다(내리지는 않는다).
    # 쉼표로 여러 개, 빈 값이면 끈다. 구조시스템연구실 설명회와 LogBook 오픈(31 의 '모델은 관리자만'을 이 부서에만 연다)
    lv2_departments: tuple[str, ...] = ("구조시스템연구실",)
    # 2026-11-24 — API 가 9095 말고 함께 여는 포트(app/serve.py). 쉼표로 여러 개, 빈 값이면 끈다. 못 열면 경고만 남기고 9095 로 계속 뜬다.
    # 2026-11-30 — 기본은 끔. 사내 DNS 가 hitess.hd.com 으로 바뀌어 80번은 Hi-TESS 안내 페이지(app/portal)가 받고,
    # LogBook 은 hitess.hd.com/logbook 에서 9095 로 넘어온다. 여기에 80 을 넣으면 안내 페이지와 80번을 다툰다
    extra_ports: tuple[int, ...] = ()


def load_settings() -> Settings:
    return Settings(
        db_user=os.getenv("LOGBOOK_DB_USER", "logbook_app"),
        db_password=os.getenv("LOGBOOK_DB_PASSWORD", ""),
        db_host=os.getenv("LOGBOOK_DB_HOST", "localhost"),
        db_port=int(os.getenv("LOGBOOK_DB_PORT", "3306")),
        db_name=os.getenv("LOGBOOK_DB_NAME", "logbook"),
        storage_root=os.getenv("LOGBOOK_STORAGE_ROOT", DEFAULT_STORAGE_ROOT),
        session_hours=int(os.getenv("LOGBOOK_SESSION_HOURS", "8")),
        frontend_dist=Path(
            os.getenv("LOGBOOK_FRONTEND_DIST", str(BACKEND_DIR.parent / "frontend" / "dist"))
        ),
        mysqldump_path=os.getenv("LOGBOOK_MYSQLDUMP",
                                 r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe"),
        public_url=os.getenv("LOGBOOK_PUBLIC_URL", "http://10.14.42.145:9095"),
        backup_keep=int(os.getenv("LOGBOOK_BACKUP_KEEP", "30")),
        trash_days=int(os.getenv("LOGBOOK_TRASH_DAYS", "90")),
        daily_hour=int(os.getenv("LOGBOOK_DAILY_HOUR", "2")),
        # 기본: PATH 의 nastran → 없으면 MSC Nastran 2013.1 기본 설치 경로
        nastran_exe=os.getenv("LOGBOOK_NASTRAN_EXE") or shutil.which("nastran") or DEFAULT_NASTRAN_EXE,
        solve_timeout=int(os.getenv("LOGBOOK_SOLVE_TIMEOUT", "1800")),
        wb_users_table=os.getenv("LOGBOOK_WB_USERS_TABLE", "hitessworkbench.users"),
        wb_cache_seconds=int(os.getenv("LOGBOOK_WB_CACHE_SECONDS", "60")),
        dup_sync_max_bytes=int(os.getenv("LOGBOOK_DUP_SYNC_MAX_BYTES", str(32 * 1024 ** 2))),
        dup_sync_seconds=float(os.getenv("LOGBOOK_DUP_SYNC_SECONDS", "15")),
        wb_integration_secret=os.getenv("LOGBOOK_WB_INTEGRATION_SECRET", "").strip(),
        wb_api_url=os.getenv("LOGBOOK_WB_API_URL", "http://127.0.0.1:9091").strip().rstrip("/"),
        extract_timeout=int(os.getenv("LOGBOOK_EXTRACT_TIMEOUT", "600")),
        convert_timeout=int(os.getenv("LOGBOOK_CONVERT_TIMEOUT", "1800")),
        wb_origin_show=os.getenv("LOGBOOK_WB_ORIGIN_SHOW", "").strip().lower() in ("1", "true", "yes", "on"),
        auth_mode="windows" if os.getenv("LOGBOOK_AUTH_MODE", "").strip().lower() == "windows" else "employee_id",
        windows_login=os.getenv("LOGBOOK_WINDOWS_LOGIN", "").strip() != "0",
        ad_domain=(os.getenv("LOGBOOK_AD_DOMAIN", "").strip() or "HHI").upper(),
        ad_extra_domains=tuple(d.strip().upper() for d in os.getenv("LOGBOOK_AD_WINDOWS_DOMAINS", "VMDC").split(",") if d.strip()),
        lv2_departments=tuple(d.strip() for d in os.getenv("LOGBOOK_LV2_DEPARTMENTS", "구조시스템연구실").split(",")
                              if d.strip()),
        extra_ports=tuple(int(p) for p in (x.strip() for x in os.getenv("LOGBOOK_EXTRA_PORTS", "").split(","))
                          if p.isdigit() and 0 < int(p) < 65536 and int(p) != 9095),
    )


settings = load_settings()
