"""Hi-TESS 안내 프로그램의 로그인 뒤 화면들(연구실 전용, 사용자 게시판, 회원 가입, 안내)의 HTML(2026-11-30).

모든 값은 여기서 이스케이프한다(게시판 글은 사람이 쓴 값이다). 디자인은 메인 페이지와 같은 토큰(네이비, 헤어라인).
"""
from __future__ import annotations

import html

from . import board as board_mod

esc = html.escape

COMPANIES = ("HD 현대중공업", "HD 현대삼호", "HD 한국조선해양")          # WorkBench 가입 화면(RegisterModal.jsx)과 같다
DEPARTMENTS = ("구조시스템연구실", "선장설계부", "선체설계부", "기장설계부", "선각기술설계부", "미래기술개발부", "건조기술기획부",
               "운항관제부")
POSITIONS = ("책임연구원", "책임엔지니어", "선임연구원", "선임엔지니어", "연구원", "엔지니어")

STYLE = """
*{box-sizing:border-box}
body{margin:0;font-family:"Pretendard Variable",Pretendard,"Malgun Gothic",sans-serif;color:#13171C;background:#FAFCFF;word-break:keep-all;overflow-wrap:break-word}
a{color:#002554}
header{background:#002554;color:#fff}
header .in{max-width:1040px;margin:0 auto;padding:0 32px;height:64px;display:flex;align-items:center;gap:24px}
header .home{display:flex;align-items:center;gap:11px;color:#fff;text-decoration:none;font-size:19px;font-weight:600;margin-right:auto}
header .home img{width:28px;height:28px}
header nav{display:flex;gap:22px}
header nav a{color:#B9C9DE;text-decoration:none;font-size:14px;font-weight:500}
header nav a:hover,header nav a[aria-current]{color:#fff}
main{max-width:1040px;margin:0 auto;padding:48px 32px 80px}
h1{margin:0;font-size:30px;font-weight:600;letter-spacing:-.025em}
h2{margin:0;font-size:22px;font-weight:600;letter-spacing:-.02em}
.lead{margin:10px 0 0;font-size:15.5px;line-height:1.7;color:#4E5359;max-width:44em}
.msg{margin:20px 0 0;padding:18px 20px;border:1px solid #E0E5EC;border-radius:8px;background:#fff;font-size:16px;line-height:1.7;color:#24282E}
.msg.ok{border-color:#B7DCC3;background:#EAF5EE}
.err{margin:16px 0 0;padding:12px 16px;border:1px solid #F4C7C1;border-radius:6px;background:#FDEEEC;color:#B42318;font-size:14.5px}
.who{display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px;margin:22px 0 0;font-size:14px;color:#4E5359}
.who b{color:#13171C;font-weight:600}
.head{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:16px}
.btn{display:inline-flex;align-items:center;justify-content:center;height:42px;padding:0 18px;border:0;border-radius:7px;background:#002554;color:#fff;
  font:inherit;font-size:15px;font-weight:600;text-decoration:none;cursor:pointer;white-space:nowrap}
.btn:hover{background:#0B2F5E}
.btn.sub{background:#fff;color:#002554;box-shadow:inset 0 0 0 1px #BDC3CA}
.btn.sub:hover{background:#EDF3FB}
.btn.danger{background:#fff;color:#B42318;box-shadow:inset 0 0 0 1px #F4C7C1}
.btn.danger:hover{background:#FDEEEC}
.btn.off{background:#E6EBF2;color:#4E5359}
.tbl{margin-top:24px;border:1px solid #E0E5EC;border-radius:8px;overflow:hidden;background:#fff}
table{width:100%;border-collapse:collapse;font-size:14.5px}
thead th{padding:11px 16px;background:#F5F8FD;border-bottom:1px solid #E0E5EC;text-align:left;font-size:12.5px;font-weight:500;color:#4E5359;white-space:nowrap}
tbody td{padding:14px 16px;border-bottom:1px solid #E0E5EC;vertical-align:middle}
tbody tr:last-child td{border-bottom:0}
tbody tr:hover{background:#FAFCFF}
td.no,td.date{font-family:"JetBrains Mono",Consolas,monospace;font-variant-numeric:tabular-nums;font-size:13px;color:#4E5359;white-space:nowrap}
td.title a{font-weight:600;color:#13171C;text-decoration:none}
td.title a:hover{color:#002554;text-decoration:underline}
td.title .ans{margin-left:8px;font-size:12px;font-weight:500;color:#007A30}
td.target,td.author{white-space:nowrap;color:#383C42}
.st{display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:500;white-space:nowrap;color:#383C42}
.st i{width:7px;height:7px;border-radius:50%;background:#90959C}
.st.s1 i{background:#4A6A97} .st.s2 i{background:#A34A07} .st.s3 i{background:#007A30} .st.s4 i{background:#686D74}
.empty{padding:36px 16px;text-align:center;color:#686D74}
.post{margin-top:24px;padding:24px 26px;border:1px solid #E0E5EC;border-radius:10px;background:#fff}
.post .meta{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13.5px;color:#4E5359}
.post .body{margin-top:18px;font-size:15.5px;line-height:1.8;white-space:pre-wrap}
.answer{margin-top:18px;padding:18px 22px;border-radius:8px;background:#EDF3FB}
.answer b{display:block;font-size:13px;color:#002554}
.answer .body{margin-top:6px;font-size:15px}
form.card{margin-top:24px;padding:24px 26px;border:1px solid #E0E5EC;border-radius:10px;background:#fff;display:grid;gap:18px;max-width:760px}
label{display:grid;gap:6px;font-size:13px;font-weight:500;color:#4E5359}
input,select,textarea{font:inherit;font-size:15px;color:#13171C;padding:10px 12px;border:1px solid #D3D9E0;border-radius:6px;background:#fff}
input:hover,select:hover,textarea:hover{border-color:#BDC3CA}
input:focus,select:focus,textarea:focus{outline:none;border-color:#002554;box-shadow:0 0 0 3px #D9E4F4}
input[readonly]{background:#F5F8FD;color:#4E5359}
textarea{min-height:200px;line-height:1.7;resize:vertical}
.hint{font-size:12.5px;font-weight:400;color:#686D74}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.rooms{list-style:none;margin:32px 0 0;padding:0;border-top:1px solid #E0E5EC}
.rooms li{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:12px 32px;padding:24px 0;border-bottom:1px solid #E0E5EC}
.rooms b{display:block;font-size:18px;font-weight:600}
.rooms .desc{display:block;margin-top:4px;font-size:14.5px;line-height:1.65;color:#4E5359}
.rooms .note{display:block;margin-top:10px;font-size:13px;color:#4E5359}
.back{margin-top:40px;font-size:14px}
:focus-visible{outline:2px solid #7F97B8;outline-offset:3px;border-radius:4px}
@media (max-width:720px){
  main{padding:36px 20px 64px} header .in{padding:0 20px;gap:14px} header nav{gap:14px}
  .grid2{grid-template-columns:1fr} .rooms li{grid-template-columns:1fr}
  table,tbody,tr,td{display:block} thead{display:none} tbody tr{padding:12px 16px;border-bottom:1px solid #E0E5EC} tbody td{padding:2px 0;border:0}
}
"""

STATUS_CLASS = {s: f"s{i}" for i, s in enumerate(board_mod.STATUSES)}


def shell(title: str, body: str, font: str = "", here: str = "") -> bytes:
    def nav(href, label):
        cur = ' aria-current="page"' if here == href else ""
        return f'<a href="{href}"{cur}>{label}</a>'

    page = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} - Hi-TESS</title><link rel="icon" href="/favicon.png" type="image/png"><meta name="robots" content="noindex">
<style>{font}{STYLE}</style></head><body>
<header><div class="in"><a class="home" href="/"><img src="/mark.png" alt="" width="28" height="28">Hi-TESS</a>
<nav aria-label="Hi-TESS">{nav("/board", "사용자 게시판")}{nav("/lab", "연구실 전용")}{nav("/#download", "Download")}</nav></div></header>
<main>{body}<p class="back"><a href="/">Hi-TESS 첫 화면으로</a></p></main>
</body></html>"""
    return page.encode("utf-8")


def who_line(user: dict | None) -> str:
    if not user or not user.get("name"):
        return ""
    dept = f' {esc(str(user.get("department") or ""))}' if user.get("department") else ""
    return (f'<p class="who"><b>{esc(str(user["name"]))}</b>{dept}'
            f'<a href="/lab/logout" title="소속이나 등급이 바뀌었으면 다시 확인합니다">다시 확인</a></p>')


def message(title: str, text: str, user: dict | None = None, font: str = "", ok: bool = False, action: str = "") -> bytes:
    cls = "msg ok" if ok else "msg"
    return shell(title, f'<h1>{esc(title)}</h1><p class="{cls}">{esc(text)}</p>{action}{who_line(user)}', font)


def status_badge(status: str) -> str:
    return f'<span class="st {STATUS_CLASS.get(status, "s0")}"><i aria-hidden="true"></i>{esc(status)}</span>'


def board_list(rows: list[dict], user: dict, font: str = "") -> bytes:
    body_rows = "".join(
        f'<tr><td class="no">{r["id"]}</td><td class="target">{esc(r["target"])}</td>'
        f'<td class="title"><a href="/board/{r["id"]}">{esc(r["title"])}</a>{"<span class=ans>답변</span>" if r["answered"] else ""}</td>'
        f'<td>{status_badge(r["status"])}</td><td class="author">{esc(r["author_name"] or "")}</td>'
        f'<td class="date">{esc(r["created_at"][:10])}</td></tr>' for r in rows)
    if not rows:
        body_rows = '<tr><td colspan="6" class="empty">아직 등록된 요청이 없습니다. 첫 요청을 남겨 주세요.</td></tr>'
    body = (f'<div class="head"><div><h1>사용자 게시판</h1>'
            f'<p class="lead">WorkBench 와 LogBook 을 쓰며 불편한 점, 바라는 기능, 오류를 남겨 주세요. 담당자가 확인하고 상태와 답변을 적습니다.</p></div>'
            f'<a class="btn" href="/board/new">요청 등록</a></div>{who_line(user)}'
            f'<div class="tbl"><table><thead><tr><th scope="col">번호</th><th scope="col">대상</th><th scope="col">제목</th>'
            f'<th scope="col">상태</th><th scope="col">작성자</th><th scope="col">날짜</th></tr></thead><tbody>{body_rows}</tbody></table></div>')
    return shell("사용자 게시판", body, font, "/board")


def board_post(post: dict, user: dict, font: str = "", note: str = "") -> bytes:
    is_admin = bool(user.get("is_admin"))
    mine = post["author_id"] == user.get("employee_id")
    answer = ""
    if post["answer"]:
        answer = (f'<div class="answer"><b>답변 {esc(post["answered_at"] or "")}</b>'
                  f'<div class="body">{esc(post["answer"])}</div></div>')
    admin = ""
    if is_admin:
        options = "".join(f'<option{" selected" if s == post["status"] else ""}>{esc(s)}</option>' for s in board_mod.STATUSES)
        admin = (f'<form class="card" method="post" action="/board/{post["id"]}/answer"><h2>관리자 답변</h2>'
                 f'<label>상태<select name="status">{options}</select></label>'
                 f'<label>답변<textarea name="answer" maxlength="{board_mod.ANSWER_MAX}">{esc(post["answer"])}</textarea></label>'
                 f'<div class="row"><button class="btn" type="submit">저장</button></div></form>')
    remove = ""
    if is_admin or mine:
        remove = (f'<form method="post" action="/board/{post["id"]}/delete" style="margin-top:16px">'
                  f'<button class="btn danger" type="submit">이 요청 지우기</button></form>')
    done = f'<p class="msg ok">{esc(note)}</p>' if note else ""
    body = (f'<p><a href="/board">사용자 게시판</a></p><h1>{esc(post["title"])}</h1>{done}'
            f'<div class="post"><div class="meta"><span>{status_badge(post["status"])}</span><span>대상 {esc(post["target"])}</span>'
            f'<span>{esc(post["author_name"])} {esc(post["author_department"])}</span><span>{esc(post["created_at"])}</span></div>'
            f'<div class="body">{esc(post["content"])}</div>{answer}</div>{admin}{remove}')
    return shell(post["title"], body, font, "/board")


def board_new(user: dict, font: str = "", error: str = "", values: dict | None = None) -> bytes:
    values = values or {}
    options = "".join(f'<option{" selected" if t == values.get("target") else ""}>{esc(t)}</option>' for t in board_mod.TARGETS)
    err = f'<p class="err" role="alert">{esc(error)}</p>' if error else ""
    body = (f'<p><a href="/board">사용자 게시판</a></p><h1>요청 등록</h1>{who_line(user)}{err}'
            f'<form class="card" method="post" action="/board/new">'
            f'<label>대상<select name="target">{options}</select></label>'
            f'<label>제목<input name="title" required maxlength="{board_mod.TITLE_MAX}" value="{esc(values.get("title", ""))}"></label>'
            f'<label>내용<span class="hint">어느 화면에서, 무엇을 했을 때, 어떻게 되기를 바라는지 적어 주세요.</span>'
            f'<textarea name="content" required maxlength="{board_mod.CONTENT_MAX}">{esc(values.get("content", ""))}</textarea></label>'
            f'<div class="row"><button class="btn" type="submit">등록</button><a class="btn sub" href="/board">취소</a></div></form>')
    return shell("요청 등록", body, font, "/board")


def join_form(employee_id: str, font: str = "", error: str = "", values: dict | None = None) -> bytes:
    values = values or {}

    def datalist(name, items):
        return f'<datalist id="{name}">' + "".join(f'<option value="{esc(i)}">' for i in items) + "</datalist>"

    err = f'<p class="err" role="alert">{esc(error)}</p>' if error else ""
    body = (f'<h1>회원 가입</h1><p class="lead">Hi-TESS 는 WorkBench 회원이 씁니다. 아직 가입하지 않은 사번이라 가입 신청을 받습니다. '
            f'관리자가 승인하면 사용자 게시판, Download, WorkBench 를 모두 쓸 수 있습니다.</p>{err}'
            f'<form class="card" method="post" action="/join">'
            f'<label>사번<span class="hint">Windows 계정으로 확인한 사번입니다. 바꿀 수 없습니다.</span>'
            f'<input name="employee_id" value="{esc(employee_id)}" readonly></label>'
            f'<label>이름<input name="name" required maxlength="50" value="{esc(values.get("name", ""))}" autocomplete="name"></label>'
            f'<div class="grid2"><label>회사<input name="company" required maxlength="50" list="companies" '
            f'value="{esc(values.get("company", COMPANIES[0]))}"></label>'
            f'<label>직급<input name="position" required maxlength="50" list="positions" value="{esc(values.get("position", ""))}"></label></div>'
            f'<label>부서<input name="department" required maxlength="100" list="departments" value="{esc(values.get("department", ""))}">'
            f'<span class="hint">목록에 없으면 직접 적어 주세요.</span></label>'
            f'{datalist("companies", COMPANIES)}{datalist("positions", POSITIONS)}{datalist("departments", DEPARTMENTS)}'
            f'<div class="row"><button class="btn" type="submit">가입 신청</button></div></form>')
    return shell("회원 가입", body, font)


def lab_page(user: dict, font: str = "", council: bool = False) -> bytes:
    lock = ('<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:6px"><rect x="5" y="11" width="14" height="9" rx="2"/>'
            '<path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>')
    note = "관리자 등급만 들어갈 수 있습니다" + ("." if council else ". 지금 계정은 관리자가 아닙니다.")
    body = (f'<h1>연구실 전용</h1><p class="lead">구조시스템연구실 구성원만 보는 공간입니다.</p>{who_line(user)}'
            f'<ul class="rooms"><li><div><b>구조해석 자동화 협의체 과제 관리</b>'
            f'<span class="desc">부서별 자동화 수요 과제와 진행 기록을 과제, 보드, 타임라인으로 봅니다.</span>'
            f'<span class="note">{lock}{note}</span></div>'
            f'<a class="btn{"" if council else " off"}" href="/lab/council">과제 관리 열기</a></li></ul>')
    return shell("연구실 전용", body, font, "/lab")
