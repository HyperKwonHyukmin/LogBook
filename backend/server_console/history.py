"""콘솔이 쌓는 기록(계획 81 확장, 2026-12-07). 모두 LogBook backend/logs/console/ 아래.

- 날짜.log           콘솔에서 한 조작과 결과(로그 탭 '콘솔 기록'). 30일 지나면 지운다.
- events.jsonl       같은 내용을 사건 기록 형식으로(두 서버 사건과 섞어 보인다).
- samples/날짜.jsonl  1분마다 상태 표본(응답 시간, 판정, 작업 대기, 방문 수). '오늘 추이' 탭과 가동률의 원천. 30일 보관.
콘솔이 꺼져 있던 동안은 표본이 없다(그 구간은 '기록 없음').
"""
import json
import os
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

KEEP_DAYS = 30
SAMPLE_SEC = 60


def line_level(line):
    """로그 한 줄의 수준: 'error' | 'warning' | ''. 화면 색칠과 오류 수 세기가 같이 쓴다."""
    low = line.lower()
    if "traceback" in low or "error" in low or "exception" in low or "실패" in line:
        return "error"
    if "warning" in low or "경고" in line:
        return "warning"
    return ""


class ConsoleLog:
    def __init__(self, folder):
        self.folder = Path(folder)
        self._lock = threading.Lock()

    def write(self, text, *, bad=False):
        now = datetime.now()
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with self._lock:
                with open(self.folder / f"{now:%Y%m%d}.log", "a", encoding="utf-8") as fh:
                    fh.write(f"{now:%H:%M:%S} [{'error' if bad else 'info'}] {text}\n")
                with open(self.folder / "events.jsonl", "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"ts": now.astimezone().isoformat(timespec="seconds"), "event": "console",
                                         "detail": {"message": text, "bad": bad}}, ensure_ascii=False) + "\n")
        except OSError:
            pass


class Samples:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.last_at = 0.0

    def path(self, day=None):
        return self.folder / f"{(day or date.today()):%Y%m%d}.jsonl"

    def due(self, now=None):
        return (now or time.time()) - self.last_at >= SAMPLE_SEC

    def append(self, rec, now=None):
        now = now or time.time()
        self.last_at = now
        rec = {"t": round(now), **rec}
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with open(self.path(datetime.fromtimestamp(now).date()), "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
        except OSError:
            pass
        return rec

    def load(self, day=None):
        out = []
        try:
            with open(self.path(day), encoding="utf-8") as fh:
                for line in fh:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(rec, dict) and isinstance(rec.get("t"), (int, float)):
                        out.append(rec)
        except OSError:
            pass
        return out


def prune(folder, keep_days=KEEP_DAYS, today=None):
    """이름이 YYYYMMDD 인 .log 와 .jsonl 중 keep_days 보다 오래된 것을 지운다."""
    cutoff = ((today or date.today()) - timedelta(days=keep_days)).strftime("%Y%m%d")
    folder = Path(folder)
    for pattern in ("*.log", "samples/*.jsonl"):
        for p in folder.glob(pattern):
            if p.stem.isdigit() and len(p.stem) == 8 and p.stem < cutoff:
                try:
                    p.unlink()
                except OSError:
                    pass


def availability(samples, key):
    """표본 중 그 서버가 응답한 비율(%)과 응답 없던 표본 수. 표본이 없으면 (None, 0)."""
    rows = [s.get(key) for s in samples if isinstance(s.get(key), dict)]
    if not rows:
        return None, 0
    bad = sum(1 for r in rows if not r.get("ok"))
    return round(100 * (len(rows) - bad) / len(rows), 1), bad


class ErrorCounter:
    """로그 파일마다 오늘 오류와 경고 줄 수. 새로 붙은 부분만 읽는다(큰 로그도 매번 다 읽지 않게)."""

    def __init__(self):
        self._state = {}           # 경로 → [읽은 위치, 오류, 경고, 남은 반 줄]

    def count(self, path):
        if path is None:
            return 0, 0
        key = str(path)
        try:
            size = os.path.getsize(path)
        except OSError:
            return 0, 0
        st = self._state.get(key)
        if st is None or size < st[0]:
            st = [0, 0, 0, b""]
            self._state[key] = st
        if size > st[0]:
            try:
                with open(path, "rb") as fh:
                    fh.seek(st[0])
                    data = st[3] + fh.read(size - st[0])
            except OSError:
                return st[1], st[2]
            st[0] = size
            lines = data.split(b"\n")
            st[3] = lines.pop()               # 끝의 반 줄은 다음에
            for raw in lines:
                lvl = line_level(raw.decode("utf-8", errors="replace"))
                if lvl == "error":
                    st[1] += 1
                elif lvl == "warning":
                    st[2] += 1
        return st[1], st[2]
