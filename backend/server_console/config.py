"""콘솔 설정. 145 의 경로는 git 밖 console.local.json 에 둔다(PC 마다 다른 값).

예시는 console.local.example.json. 파일이 없으면 LogBook(이 저장소)만 보이고 WorkBench 칸은 '경로 설정 필요'.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
LOGBOOK_BACKEND = PACKAGE_DIR.parent
LOCAL_FILE = PACKAGE_DIR / "console.local.json"


@dataclass
class ServerConfig:
    key: str                      # "workbench" | "logbook"
    label: str
    backend_dir: Path | None
    pythonw: Path | None
    health_url: str
    port: int
    jobs_url: str = ""            # 실행 중인 해석 수(로컬 전용 주소). 비면 그 줄을 숨긴다
    local_url: str = ""           # LogBook 작업 대기 수와 연결 상태(로컬 전용 주소, 15초마다). 비면 숨긴다
    portal_url: str = ""          # 이 서버가 맡은 Hi-TESS 웹페이지(80번)의 응답 확인 주소. 비면 웹페이지 칸이 없다
    default_logs: dict = field(default_factory=dict)   # status.json 이 없을 때 쓸 로그 폴더 {key: 하위 폴더}
    problem: str = ""             # 설정이 모자라면 화면에 보일 말

    @property
    def log_dir(self):
        return self.backend_dir / "logs" if self.backend_dir else None

    @property
    def portal_dir(self):
        """Portal 이 남기는 파일(접속 통계, 게시판, 메일 상태) 폴더."""
        return self.log_dir / "portal" if self.log_dir else None

    @property
    def script(self):
        return self.backend_dir / "server_manager.py" if self.backend_dir else None


def _path(value):
    return Path(value) if value else None


def load(path=None):
    """[WorkBench, LogBook] 순서의 ServerConfig 목록."""
    path = Path(path) if path else LOCAL_FILE
    raw = {}
    problem_all = ""
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            problem_all = f"설정 파일을 읽지 못했습니다: {path.name} ({type(exc).__name__})"

    wb = raw.get("workbench") or {}
    wb_dir = _path(wb.get("backend_dir"))
    wb_py = _path(wb.get("pythonw")) or (wb_dir / "WorkBenchEnv" / "Scripts" / "pythonw.exe" if wb_dir else None)
    wb_problem = problem_all
    if not wb_problem:
        if wb_dir is None:
            wb_problem = f"경로 설정 필요: backend/server_console/{LOCAL_FILE.name} 의 workbench.backend_dir"
        elif not (wb_dir / "server_manager.py").exists():
            wb_problem = f"server_manager.py 가 없습니다: {wb_dir}"
        elif wb_py is None or not wb_py.exists():
            wb_problem = f"pythonw.exe 가 없습니다: {wb_py}"
    workbench = ServerConfig(
        key="workbench", label="WorkBench",
        backend_dir=wb_dir, pythonw=wb_py,
        health_url=wb.get("health_url") or "http://127.0.0.1:9091/api/version",
        port=int(wb.get("port") or 9091),
        jobs_url=wb.get("jobs_url", "http://127.0.0.1:9091/api/system/local-status"),
        default_logs={"api": "uvicorn"},
        problem=wb_problem,
    )

    lb = raw.get("logbook") or {}
    lb_dir = _path(lb.get("backend_dir")) or LOGBOOK_BACKEND
    lb_py = _path(lb.get("pythonw")) or lb_dir / ".venv" / "Scripts" / "pythonw.exe"
    lb_problem = problem_all
    if not lb_problem and not lb_py.exists():
        lb_problem = f"pythonw.exe 가 없습니다: {lb_py}"
    logbook = ServerConfig(
        key="logbook", label="LogBook",
        backend_dir=lb_dir, pythonw=lb_py,
        health_url=lb.get("health_url") or "http://127.0.0.1:9095/api/system/health",
        port=int(lb.get("port") or 9095),
        jobs_url=lb.get("jobs_url", ""),
        local_url=lb.get("local_url", "http://127.0.0.1:9095/api/system/local-status"),
        portal_url=lb.get("portal_url", "http://127.0.0.1:80/healthz"),
        default_logs={"api": "uvicorn", "worker": "worker", "index": "report-index", "portal": "portal"},
        problem=lb_problem,
    )
    return [workbench, logbook]
