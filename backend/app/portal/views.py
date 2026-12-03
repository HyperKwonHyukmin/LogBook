"""Hi-TESS 안내 프로그램의 로그인 뒤 화면들(사용자 게시판, 연구실 전용, 회원 가입, 안내)의 HTML(2026-11-30).

모든 값은 여기서 이스케이프한다(게시판 글은 사람이 쓴 값이다). 디자인은 메인 페이지와 같은 토큰(네이비 위쪽 바, 흰 작업면, 헤어라인).
게시판은 목록(상태 필터, 내 요청, 찾기) → 글(대화: 요청, 개발자 답변, 덧붙임, 상태 변경) → 답변 칸 순서로 읽힌다.
"""
from __future__ import annotations

import html
from urllib.parse import urlencode

from . import board as board_mod

esc = html.escape

COMPANIES = ("HD 현대중공업", "HD 현대삼호", "HD 한국조선해양")          # WorkBench 가입 화면(RegisterModal.jsx)과 같다
DEPARTMENTS = ("구조시스템연구실", "선장설계부", "선체설계부", "기장설계부", "선각기술설계부", "미래기술개발부", "건조기술기획부",
               "운항관제부")
POSITIONS = ("책임연구원", "책임엔지니어", "선임연구원", "선임엔지니어", "연구원", "엔지니어")

STYLE = """
:root{--navy-900:#002554;--navy-800:#0D315F;--navy-700:#1B3E6E;--on-navy:#fff;--on-navy-muted:#B9C9DE;--mint:#6BE8C1;
  --n-0:#fff;--n-25:#FAFCFF;--n-50:#F5F8FD;--n-100:#EEF2F8;--n-150:#E6EBF2;--n-200:#E0E5EC;--n-250:#D3D9E0;--n-300:#BDC3CA;--n-400:#90959C;
  --n-500:#686D74;--n-600:#4E5359;--n-700:#383C42;--n-800:#24282E;--n-900:#13171C;
  --brand:#002554;--brand-hover:#0B2F5E;--brand-subtle:#EDF3FB;--brand-muted:#D9E4F4;--brand-ring:#7F97B8;
  --ok:#007A30;--ok-subtle:#EAF5EE;--warn:#A34A07;--warn-subtle:#FDF1E7;--danger:#B42318;--danger-subtle:#FDEEEC;
  --mono:"JetBrains Mono",Consolas,ui-monospace,monospace}
*{box-sizing:border-box}
html{scrollbar-color:var(--n-300) var(--n-50)}
body{margin:0;font-family:"Pretendard Variable",Pretendard,"Malgun Gothic",sans-serif;font-size:15px;line-height:1.6;color:var(--n-900);background:var(--n-25);
  word-break:keep-all;overflow-wrap:break-word;-webkit-font-smoothing:antialiased}
::selection{background:var(--brand-muted);color:var(--brand)}
a{color:var(--brand);text-underline-offset:.22em;text-decoration-thickness:1px}
h1,h2,h3,p{margin:0}
:focus-visible{outline:2px solid var(--brand-ring);outline-offset:2px;border-radius:4px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}

/* 위쪽 바 */
header.bar{background:var(--navy-900);color:var(--on-navy)}
header.bar .in{max-width:1120px;margin:0 auto;padding:0 32px;height:60px;display:flex;align-items:center;gap:28px}
.home{display:flex;align-items:center;gap:10px;color:var(--on-navy);text-decoration:none;font-size:18px;font-weight:600;white-space:nowrap}
.home img{width:26px;height:26px}
header.bar nav{display:flex;gap:22px;margin-right:auto}
header.bar nav a{white-space:nowrap;color:var(--on-navy-muted);text-decoration:none;font-size:14px;font-weight:500;padding:19px 0;box-shadow:inset 0 -2px 0 transparent}
header.bar nav a:hover{color:var(--on-navy)}
header.bar nav a[aria-current]{color:var(--on-navy);box-shadow:inset 0 -2px 0 var(--mint)}
.me{display:flex;align-items:center;gap:10px;white-space:nowrap;font-size:13.5px;color:var(--on-navy-muted)}
.me b{color:var(--on-navy);font-weight:600}
.me a{color:var(--on-navy-muted);font-size:12.5px}
.me a:hover{color:var(--on-navy)}
.me .dev{display:inline-flex;align-items:center;height:20px;padding:0 7px;border-radius:4px;background:var(--mint);color:var(--navy-900);font-size:11.5px;font-weight:600}

main{max-width:1120px;margin:0 auto;padding:40px 32px 80px}
main.narrow{max-width:800px}
h1{font-size:26px;line-height:1.3;font-weight:600;letter-spacing:-.022em}
h2{font-size:17px;font-weight:600;letter-spacing:-.01em}
.lead{margin-top:6px;font-size:14.5px;line-height:1.65;color:var(--n-600);max-width:46em}
.crumb{display:flex;gap:8px;align-items:center;margin-bottom:14px;font-size:13.5px;color:var(--n-500)}
.crumb a{color:var(--n-600);text-decoration:none}
.crumb a:hover{color:var(--brand);text-decoration:underline}
.page-head{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:16px 32px}

/* 단추와 입력 */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;height:38px;padding:0 16px;border:0;border-radius:6px;background:var(--brand);color:#fff;
  font:inherit;font-size:14px;font-weight:600;text-decoration:none;cursor:pointer;white-space:nowrap;transition:background-color .15s}
.btn:hover{background:var(--brand-hover)}
.btn svg{width:16px;height:16px}
.btn.sub{background:var(--n-0);color:var(--n-800);box-shadow:inset 0 0 0 1px var(--n-250)}
.btn.sub:hover{background:var(--n-50)}
.btn.danger{background:var(--danger);color:#fff}
.btn.danger:hover{background:#9A1D14}
.btn.off{background:var(--n-150);color:var(--n-600)}
label.field{display:grid;gap:6px;font-size:13px;font-weight:600;color:var(--n-700)}
.hint{font-size:12.5px;font-weight:400;color:var(--n-500)}
input,select,textarea{font:inherit;font-size:14.5px;font-weight:400;color:var(--n-900);padding:9px 12px;border:1px solid var(--n-250);border-radius:6px;background:var(--n-0)}
input:hover,select:hover,textarea:hover{border-color:var(--n-300)}
input:focus,select:focus,textarea:focus{outline:none;border-color:var(--brand);box-shadow:0 0 0 3px var(--brand-muted)}
input[readonly]{background:var(--n-50);color:var(--n-600)}
textarea{min-height:120px;line-height:1.7;resize:vertical}
input::placeholder,textarea::placeholder{color:var(--n-500)}
.err{padding:11px 14px;border:1px solid #F4C7C1;border-radius:6px;background:var(--danger-subtle);color:var(--danger);font-size:14px}
.done{padding:11px 14px;border:1px solid #B7DCC3;border-radius:6px;background:var(--ok-subtle);color:#00652A;font-size:14px}
.msg{margin-top:20px;padding:18px 20px;border:1px solid var(--n-200);border-radius:8px;background:var(--n-0);font-size:15.5px;line-height:1.7;color:var(--n-800)}
.msg.ok{border-color:#B7DCC3;background:var(--ok-subtle)}

/* 상태 표시: 점 + 글자(색만으로 뜻을 전하지 않는다) */
.st{display:inline-flex;align-items:center;gap:6px;height:24px;padding:0 9px;border-radius:12px;font-size:12.5px;font-weight:600;white-space:nowrap;
  background:var(--n-100);color:var(--n-700)}
.st i{width:7px;height:7px;border-radius:50%;background:currentColor}
.st.s0{background:var(--brand-subtle);color:#2E507F}
.st.s1{background:var(--warn-subtle);color:var(--warn)}
.st.s2{background:var(--brand-muted);color:var(--navy-900)}
.st.s3{background:var(--ok-subtle);color:var(--ok)}
.st.s4{background:var(--n-100);color:var(--n-600)}

/* 목록 */
.tools{display:flex;flex-wrap:wrap;align-items:center;gap:12px 16px;margin-top:28px;padding-bottom:14px;border-bottom:1px solid var(--n-200)}
.seg{display:flex;flex-wrap:wrap;gap:4px}
.seg a{display:inline-flex;align-items:center;gap:7px;height:32px;padding:0 12px;border-radius:6px;color:var(--n-700);font-size:13.5px;font-weight:500;text-decoration:none}
.seg a:hover{background:var(--n-100)}
.seg a[aria-current]{background:var(--navy-900);color:#fff}
.seg a span{font-family:var(--mono);font-size:12px;font-variant-numeric:tabular-nums;color:var(--n-500)}
.seg a[aria-current] span{color:var(--on-navy-muted)}
.mine{display:inline-flex;align-items:center;gap:7px;font-size:13.5px;color:var(--n-700);cursor:pointer}
.mine input{width:16px;height:16px;margin:0;accent-color:var(--brand)}
.find{display:flex;gap:6px;margin-left:auto}
.find{align-items:center}
.find input[type=search]{width:240px;height:34px;padding:0 12px}
.find .mine{margin-right:8px}
.find .btn{height:34px}
.reqs{list-style:none;margin:0;padding:0;background:var(--n-0);border:1px solid var(--n-200);border-top:0;border-radius:0 0 8px 8px}
.reqs li + li{border-top:1px solid var(--n-200)}
.req{display:grid;grid-template-columns:96px minmax(0,1fr) auto;align-items:center;gap:16px;padding:14px 18px;color:inherit;text-decoration:none}
.req:hover{background:var(--n-50)}
.req:hover .req-title{color:var(--brand);text-decoration:underline}
.req-title{display:block;font-size:15.5px;font-weight:600;line-height:1.45;color:var(--n-900)}
.meta{display:flex;flex-wrap:wrap;align-items:center;gap:2px 0;margin-top:3px;font-size:13px;color:var(--n-500)}
.meta > span + span::before{content:"";display:inline-block;width:1px;height:11px;margin:0 10px;background:var(--n-250);vertical-align:-1px}
.meta .no{font-family:var(--mono);font-size:12px;font-variant-numeric:tabular-nums}
.side-info{display:flex;flex-direction:column;align-items:flex-end;gap:4px;}
.side-info .last{display:inline-flex;align-items:center;gap:6px;font-family:var(--mono);font-size:12px;font-variant-numeric:tabular-nums}
.side-info .last .devmark,.side-info .last .who{font-family:inherit}
.side-info{font-size:12.5px;color:var(--n-500);white-space:nowrap}
.cnt{display:inline-flex;align-items:center;gap:5px;font-family:var(--mono);font-size:12.5px;font-variant-numeric:tabular-nums;color:var(--n-600)}
.cnt svg{width:15px;height:15px;color:var(--n-400)}
.devmark{display:inline-flex;align-items:center;height:20px;padding:0 7px;border-radius:4px;background:var(--brand-subtle);color:var(--brand);font-size:11.5px;font-weight:600}
.empty{padding:48px 20px;text-align:center;color:var(--n-600);background:var(--n-0);border:1px solid var(--n-200);border-top:0;border-radius:0 0 8px 8px}
.empty b{display:block;font-size:16px;color:var(--n-800);margin-bottom:6px}
.empty .btn{margin-top:16px}
.count-line{margin-top:12px;font-size:13px;color:var(--n-500)}

/* 글: 대화 + 옆 정보 */
.detail{display:grid;grid-template-columns:minmax(0,1fr) 280px;gap:32px;align-items:start;margin-top:22px}
.thread{display:grid;gap:14px}
.post{border:1px solid var(--n-200);border-radius:10px;background:var(--n-0);overflow:hidden}
.post > header{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;padding:12px 18px;border-bottom:1px solid var(--n-200);background:var(--n-50);font-size:13.5px;color:var(--n-600)}
.post > header b{font-size:14px;color:var(--n-900);font-weight:600}
.post > header time{margin-left:auto;font-family:var(--mono);font-size:12.5px;font-variant-numeric:tabular-nums;color:var(--n-500)}
.role{display:inline-flex;align-items:center;height:20px;padding:0 7px;border-radius:4px;font-size:11.5px;font-weight:600;background:var(--n-100);color:var(--n-700)}
.role.dev{background:var(--navy-900);color:#fff}
.post .body{padding:16px 18px 18px;font-size:15px;line-height:1.8;white-space:pre-wrap;color:var(--n-800)}
.post.dev{border-color:#C9D6EA}
.post.dev > header{background:var(--brand-subtle);border-bottom-color:#C9D6EA}
.event{display:flex;align-items:center;gap:10px;padding:2px 4px;font-size:13px;color:var(--n-600)}
.event svg{width:15px;height:15px;color:var(--n-400);flex:none}
.event time{margin-left:auto;font-family:var(--mono);font-size:12px;color:var(--n-500)}
.composer{display:grid;gap:12px;margin-top:6px;padding:16px 18px;border:1px solid var(--n-200);border-radius:10px;background:var(--n-0)}
.composer h2{font-size:15px}
.composer .row{display:flex;flex-wrap:wrap;align-items:center;gap:10px}
.composer .row .hint{margin-right:auto}
.composer select{height:38px;padding:0 10px}
/* 그림 붙이기(2026-12-03) */
.pics{display:grid;gap:8px}
.pics .pick{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px}
.pics .pick .btn{height:34px;padding:0 12px;font-size:13.5px;cursor:pointer}
.pics .pick input:focus-visible + .btn{outline:2px solid var(--brand-ring);outline-offset:2px}
.thumbs{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:10px}
.thumbs:empty{display:none}
.thumbs li{position:relative}
.thumbs img{display:block;width:112px;height:80px;object-fit:cover;border:1px solid var(--n-250);border-radius:6px;background:var(--n-50)}
.thumbs button{position:absolute;top:-7px;right:-7px;width:22px;height:22px;border:0;border-radius:50%;background:var(--n-800);color:#fff;
  font-size:13px;line-height:22px;cursor:pointer}
.thumbs button:hover{background:var(--danger)}
form.dropping textarea{border-color:var(--brand);box-shadow:0 0 0 3px var(--brand-muted)}
.pics-err{color:var(--danger);font-size:13px}
.pics-err:empty{display:none}
.post .shots{display:flex;flex-wrap:wrap;gap:10px;padding:0 18px 18px}
.post .body + .shots{margin-top:-4px}
.post > header + .shots{padding-top:16px}
.post .shots a{display:block;max-width:100%}
.post .shots img{display:block;max-width:100%;max-height:420px;border:1px solid var(--n-200);border-radius:6px;background:var(--n-50)}
.readonly{padding:14px 18px;border:1px dashed var(--n-250);border-radius:10px;font-size:13.5px;color:var(--n-600)}
aside.facts{position:sticky;top:20px;display:grid;gap:16px}
.facts dl{margin:0;padding:16px 18px;border:1px solid var(--n-200);border-radius:10px;background:var(--n-0);display:grid;grid-template-columns:76px 1fr;gap:10px 12px;font-size:13.5px}
.facts dt{color:var(--n-500)}
.facts dd{margin:0;color:var(--n-800);min-width:0}
.facts dd.num{font-family:var(--mono);font-size:12.5px;font-variant-numeric:tabular-nums}
.facts details{padding:0 4px;font-size:13.5px}
.facts summary{cursor:pointer;color:var(--danger);list-style:none}
.facts summary::-webkit-details-marker{display:none}
.facts summary:hover{text-decoration:underline}
.facts details p{margin:8px 0 10px;color:var(--n-600);line-height:1.6}

/* 글쓰기 */
form.card{display:grid;gap:20px;margin-top:22px;padding:24px;border:1px solid var(--n-200);border-radius:10px;background:var(--n-0)}
fieldset{margin:0;padding:0;border:0;display:grid;gap:8px}
legend{padding:0;margin-bottom:8px;font-size:13px;font-weight:600;color:var(--n-700)}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chips label{position:relative}
.chips input{position:absolute;opacity:0;width:1px;height:1px}
.chips span{display:inline-flex;align-items:center;height:36px;padding:0 14px;border:1px solid var(--n-250);border-radius:6px;font-size:14px;color:var(--n-700);cursor:pointer;background:var(--n-0)}
.chips span:hover{border-color:var(--n-300);background:var(--n-50)}
.chips input:checked + span{border-color:var(--navy-900);background:var(--navy-900);color:#fff}
.chips input:focus-visible + span{outline:2px solid var(--brand-ring);outline-offset:2px}
form.card textarea{min-height:220px}
.actions{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.rooms{list-style:none;margin:28px 0 0;padding:0;border-top:1px solid var(--n-200)}
.rooms li{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:12px 32px;padding:22px 0;border-bottom:1px solid var(--n-200)}
.rooms b{display:block;font-size:17px;font-weight:600}
.rooms .desc{display:block;margin-top:4px;font-size:14.5px;line-height:1.65;color:var(--n-600)}
.rooms .note{display:block;margin-top:10px;font-size:13px;color:var(--n-600)}
.back{margin-top:40px;font-size:13.5px}

@media (max-width:880px){
  .detail{grid-template-columns:1fr} aside.facts{position:static}
  .find{margin-left:0;width:100%} .find input{flex:1;width:auto}
}
@media (max-width:640px){
  main{padding:28px 18px 64px} header.bar .in{padding:0 16px;gap:14px} header.bar nav{gap:14px;overflow-x:auto} .me{display:none}
  .home{font-size:16px} .find input[type=search]{width:auto;flex:1} .find{flex-wrap:wrap}
  .req{grid-template-columns:1fr;gap:6px} .side-info{flex-direction:row;align-items:center;gap:10px}
  .grid2,.rooms li{grid-template-columns:1fr}
  .post > header time{margin-left:0;width:100%}
}
"""

STATUS_CLASS = {s: f"s{i}" for i, s in enumerate(board_mod.STATUSES)}
ICON_REPLY = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
              'aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/></svg>')
ICON_PLUS = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true">'
             '<path d="M12 5v14M5 12h14"/></svg>')
ICON_FLAG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
             'aria-hidden="true"><path d="M5 21V4h11l-1.5 4L16 12H5"/></svg>')


def shell(title: str, body: str, font: str = "", here: str = "", user: dict | None = None, narrow: bool = False,
          script: str = "") -> bytes:
    def nav(href, label):
        cur = ' aria-current="page"' if here == href else ""
        return f'<a href="{href}"{cur}>{label}</a>'

    me = ""
    if user and user.get("name"):
        dept = f'<span class="dept">{esc(str(user.get("department") or ""))}</span>' if user.get("department") else ""
        dev = '<span class="dev">개발자</span>' if user.get("is_admin") else ""
        me = (f'<div class="me"><b>{esc(str(user["name"]))}</b>{dept}{dev}'
              f'<a href="/lab/logout" title="소속이나 등급이 바뀌었으면 Windows 계정으로 다시 확인합니다">다시 확인</a></div>')
    page = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} - Hi-TESS</title><link rel="icon" href="/favicon.png" type="image/png"><meta name="robots" content="noindex">
<style>{font}{STYLE}</style></head><body>
<header class="bar"><div class="in"><a class="home" href="/"><img src="/mark.png" alt="" width="26" height="26">Hi-TESS</a>
<nav aria-label="Hi-TESS">{nav("/board", "사용자 게시판")}{nav("/lab", "연구실 전용")}{nav("/#download", "다운로드")}</nav>{me}</div></header>
<main{' class="narrow"' if narrow else ""}>{body}</main>{script}
</body></html>"""
    return page.encode("utf-8")


def message(title: str, text: str, user: dict | None = None, font: str = "", ok: bool = False, action: str = "") -> bytes:
    cls = "msg ok" if ok else "msg"
    body = f'<h1>{esc(title)}</h1><p class="{cls}">{esc(text)}</p>{action}<p class="back"><a href="/">Hi-TESS 첫 화면으로</a></p>'
    return shell(title, body, font, user=user, narrow=True)


def status_badge(status: str) -> str:
    return f'<span class="st {STATUS_CLASS.get(status, "s4")}"><i aria-hidden="true"></i>{esc(status)}</span>'


def _short(stamp: str | None) -> str:
    """'2026-11-30 15:10' → '11-30 15:10'(올해면), 아니면 날짜만."""
    stamp = stamp or ""
    return stamp[5:] if stamp[:4] == __import__("time").strftime("%Y") else stamp[:10]


def _board_url(status: str = "", mine: bool = False, q: str = "") -> str:
    query = urlencode([(k, v) for k, v in (("status", status), ("mine", "1" if mine else ""), ("q", q)) if v])
    return "/board" + (f"?{query}" if query else "")


def board_list(rows: list[dict], user: dict, font: str = "", counts: dict | None = None, status: str = "", mine: bool = False,
               q: str = "") -> bytes:
    counts = counts or {}
    tabs = [("", "전체", counts.get("all", len(rows)))] + [(s, s, counts.get(s, 0)) for s in board_mod.STATUSES]
    seg = "".join(f'<a href="{esc(_board_url(key, mine, q))}"{" aria-current=page" if key == status else ""}>{esc(label)}<span>{n}</span></a>'
                  for key, label, n in tabs)
    tools = (f'<div class="tools"><nav class="seg" aria-label="상태로 거르기">{seg}</nav>'
             f'<form class="find" method="get" action="/board" role="search">'
             f'{f"<input type=hidden name=status value={esc(status)!r}>" if status else ""}'
             f'<label class="mine"><input type="checkbox" name="mine" value="1"{" checked" if mine else ""} onchange="this.form.submit()">내 요청만</label>'
             f'<label class="sr" for="board-q">제목과 내용에서 찾기</label>'
             f'<input id="board-q" type="search" name="q" value="{esc(q)}" placeholder="제목과 내용에서 찾기">'
             f'<button class="btn sub" type="submit">찾기</button></form></div>')
    items = []
    for r in rows:
        last = ""
        if r.get("last_reply_at"):
            mark = '<span class="devmark">개발자 답변</span>' if r.get("last_dev") else '<span class="who">덧붙임</span>'
            last = f'{mark}<span>{esc(_short(r["last_reply_at"]))}</span>'
        last = f'<span class="last">{last}</span>' if last else ""
        items.append(
            f'<li><a class="req" href="/board/{r["id"]}">{status_badge(r["status"])}'
            f'<span><span class="req-title">{esc(r["title"])}</span><span class="meta"><span class="no">#{r["id"]}</span>'
            f'<span>{esc(r["target"])}</span><span>{esc(r["author_name"] or "")} {esc(r.get("author_department") or "")}</span>'
            f'<span>{esc(_short(r["created_at"]))}</span></span></span>'
            f'<span class="side-info"><span class="cnt" title="답변 {r.get("reply_count", 0)}개">{ICON_REPLY}{r.get("reply_count", 0)}'
            f'<span class="sr">개 답변</span></span>{last}</span></a></li>')
    filtered = bool(status or mine or q)
    if items:
        listing = f'<ol class="reqs">{"".join(items)}</ol>'
    elif filtered:
        listing = (f'<div class="empty"><b>조건에 맞는 요청이 없습니다</b>거르기를 풀면 모든 요청이 보입니다.'
                   f'<br><a class="btn sub" href="/board">거르기 풀기</a></div>')
    else:
        listing = (f'<div class="empty"><b>아직 등록된 요청이 없습니다</b>WorkBench 나 LogBook 을 쓰다 막힌 곳, 바라는 기능을 처음으로 남겨 주세요.'
                   f'<br><a class="btn" href="/board/new">{ICON_PLUS}요청 등록</a></div>')
    body = (f'<div class="page-head"><div><h1>사용자 게시판</h1>'
            f'<p class="lead">WorkBench 와 LogBook 을 쓰며 겪은 오류와 바라는 기능을 남기면 개발자가 답변하고 처리 상태를 적습니다.</p></div>'
            f'<a class="btn" href="/board/new">{ICON_PLUS}요청 등록</a></div>{tools}{listing}')
    return shell("사용자 게시판", body, font, "/board", user)


def _post_block(name: str, dept: str, stamp: str, content: str, role: str, dev: bool, pics: list[dict] | None = None) -> str:
    who = f'<b>{esc(name)}</b>' + (f'<span>{esc(dept)}</span>' if dept else "")
    tag = f'<span class="role{" dev" if dev else ""}">{esc(role)}</span>' if role else ""
    text = f'<div class="body">{esc(content)}</div>' if content else ""
    shots = ""
    if pics:
        shots = '<div class="shots">' + "".join(
            f'<a href="/board/files/{int(p["id"])}" target="_blank" rel="noopener" title="원래 크기로 보기">'
            f'<img src="/board/files/{int(p["id"])}" alt="{esc(p.get("name") or "붙인 그림")}" loading="lazy"></a>' for p in pics) + "</div>"
    return (f'<article class="post{" dev" if dev else ""}"><header>{who}{tag}<time>{esc(stamp)}</time></header>'
            f'{text}{shots}</article>')


IMAGE_ACCEPT = "image/png,image/jpeg,image/gif,image/webp"


def _picker(uid: str) -> str:
    """그림 붙이기 칸. 파일 고르기는 스크립트 없이도 되고, 붙여넣기(Ctrl+V)와 끌어다 놓기는 PICKER_SCRIPT 가 맡는다."""
    mb = board_mod.IMAGE_MAX // (1024 * 1024)
    return (f'<div class="pics" data-pics><div class="pick">'
            f'<input class="sr" type="file" id="{uid}" name="images" accept="{IMAGE_ACCEPT}" multiple>'
            f'<label class="btn sub" for="{uid}">그림 붙이기</label>'
            f'<span class="hint">화면 캡처는 Ctrl+V 로 바로 붙일 수 있고, 파일을 끌어다 놓아도 됩니다. 한 장 {mb}MB, '
            f'{board_mod.IMAGES_PER_POST}장까지.</span></div>'
            f'<p class="pics-err" role="alert"></p><ul class="thumbs" aria-label="붙인 그림"></ul></div>')


COMPOSER_SCRIPT = """<script>
document.querySelectorAll('textarea[data-submit]').forEach(function (ta) {
  ta.addEventListener('keydown', function (e) {   // Ctrl+Enter 로 등록(한글 조합 중에는 무시)
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing) { e.preventDefault(); ta.form.requestSubmit(); }
  });
});
document.querySelectorAll('form[data-once]').forEach(function (f) {
  f.addEventListener('submit', function () { var b = f.querySelector('button[type=submit]'); if (b) { b.disabled = true; b.textContent = '보내는 중'; } });
});
// 그림 붙이기: 고르기, Ctrl+V, 끌어다 놓기를 한 목록(DataTransfer)으로 모아 file 칸에 넣는다
document.querySelectorAll('[data-pics]').forEach(function (box) {
  var form = box.closest('form'), input = box.querySelector('input[type=file]'), list = box.querySelector('.thumbs'),
      err = box.querySelector('.pics-err'), MAX = __IMAGE_MAX__, COUNT = __IMAGES_PER_POST__,
      OK = ['image/png', 'image/jpeg', 'image/gif', 'image/webp'];
  if (!window.DataTransfer) return;
  var dt = new DataTransfer();
  function stamp() { var d = new Date(); return ('0' + d.getHours()).slice(-2) + ('0' + d.getMinutes()).slice(-2) + ('0' + d.getSeconds()).slice(-2); }
  function add(files) {
    var msg = '';
    Array.prototype.forEach.call(files, function (f) {
      if (OK.indexOf(f.type) < 0) { msg = 'PNG, JPG, GIF, WEBP 그림만 붙일 수 있습니다.'; return; }
      if (f.size > MAX) { msg = '그림 한 장은 ' + Math.round(MAX / 1048576) + 'MB 까지입니다.'; return; }
      if (dt.files.length >= COUNT) { msg = '그림은 ' + COUNT + '장까지 붙일 수 있습니다.'; return; }
      if (!f.name || f.name === 'image.png') { f = new File([f], '캡처-' + stamp() + '.' + (f.type.split('/')[1] || 'png'), { type: f.type }); }
      dt.items.add(f);
    });
    err.textContent = msg;
    sync();
  }
  function sync() {
    input.files = dt.files;
    list.innerHTML = '';
    Array.prototype.forEach.call(dt.files, function (f, i) {
      var li = document.createElement('li'), img = document.createElement('img'), x = document.createElement('button');
      img.src = URL.createObjectURL(f); img.alt = f.name; img.onload = function () { URL.revokeObjectURL(img.src); };
      x.type = 'button'; x.textContent = '×'; x.setAttribute('aria-label', f.name + ' 빼기');
      x.addEventListener('click', function () { dt.items.remove(i); err.textContent = ''; sync(); });
      li.appendChild(img); li.appendChild(x); list.appendChild(li);
    });
  }
  input.addEventListener('change', function () { var picked = Array.prototype.slice.call(input.files); input.files = dt.files; add(picked); });
  form.addEventListener('paste', function (e) {
    var files = Array.prototype.filter.call((e.clipboardData && e.clipboardData.files) || [], function (f) { return f.type.indexOf('image/') === 0; });
    if (files.length) { e.preventDefault(); add(files); }
  });
  form.addEventListener('dragover', function (e) { if (e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types, 'Files') >= 0) { e.preventDefault(); form.classList.add('dropping'); } });
  form.addEventListener('dragleave', function (e) { if (!form.contains(e.relatedTarget)) form.classList.remove('dropping'); });
  form.addEventListener('drop', function (e) { if (e.dataTransfer && e.dataTransfer.files.length) { e.preventDefault(); form.classList.remove('dropping'); add(e.dataTransfer.files); } });
});
</script>""".replace("__IMAGE_MAX__", str(board_mod.IMAGE_MAX)).replace("__IMAGES_PER_POST__", str(board_mod.IMAGES_PER_POST))


def board_post(post: dict, user: dict, font: str = "", note: str = "", replies: list[dict] | None = None, error: str = "",
               draft: str = "", files: list[dict] | None = None) -> bytes:
    replies = replies or []
    by_reply: dict = {}
    for f in files or []:
        by_reply.setdefault(f["reply_id"], []).append(f)
    is_dev = bool(user.get("is_admin"))
    mine = post["author_id"] == user.get("employee_id")
    blocks = [_post_block(post["author_name"], post["author_department"], post["created_at"], post["content"], "작성자", False,
                          by_reply.get(None))]
    answers = 0
    for r in replies:
        if r["kind"] == "status":
            blocks.append(f'<p class="event">{ICON_FLAG}<span>{esc(r["author_name"] or "개발자")} 님이 상태를 {status_badge(r["content"])}'
                          f'(으)로 바꿨습니다</span><time>{esc(r["created_at"])}</time></p>')
            continue
        answers += 1
        same = r["author_id"] == post["author_id"] and not r["is_dev"]
        role = "개발자" if r["is_dev"] else ("작성자" if same else "")
        blocks.append(_post_block(r["author_name"] or ("개발자" if r["is_dev"] else ""), "", r["created_at"], r["content"], role,
                                  bool(r["is_dev"]), by_reply.get(r["id"]) if r["id"] else None))
    flash = f'<p class="done" role="status">{esc(note)}</p>' if note else ""
    err = f'<p class="err" role="alert">{esc(error)}</p>' if error else ""
    if is_dev or mine:
        if is_dev:
            options = "".join(f'<option value="{esc(s)}"{" selected" if s == post["status"] else ""}>{esc(s)}'
                              f'{" (지금)" if s == post["status"] else ""}</option>' for s in board_mod.STATUSES)
            extra = f'<label class="field" style="grid-auto-flow:column;align-items:center;gap:8px">상태<select name="status">{options}</select></label>'
            heading, button, ph = "개발자 답변", "답변 등록", "확인한 내용, 처리 계획, 고친 판 번호를 적어 주세요."
        else:
            extra, heading, button, ph = "", "덧붙이기", "덧붙이기", "더 알게 된 점이나 아직 안 되는 점을 적어 주세요."
        composer = (f'<form class="composer" method="post" action="/board/{post["id"]}/reply" enctype="multipart/form-data" data-once>{err}'
                    f'<h2 id="composer-title">{heading}</h2>'
                    f'<label class="sr" for="reply-body">{heading} 내용</label>'
                    f'<textarea id="reply-body" name="content" maxlength="{board_mod.ANSWER_MAX}" placeholder="{esc(ph)}" data-submit>{esc(draft)}</textarea>'
                    f'{_picker("reply-images")}'
                    f'<div class="row"><span class="hint">Ctrl+Enter 로 바로 등록{"합니다. 상태만 바꿀 때는 내용을 비워 두세요" if is_dev else "합니다"}</span>'
                    f'{extra}<button class="btn" type="submit">{button}</button></div></form>')
    else:
        composer = '<p class="readonly">답변은 개발자와 이 요청을 쓴 사람만 남길 수 있습니다.</p>'
    remove = ""
    if is_dev or mine:
        remove = (f'<details><summary>이 요청 지우기</summary><p>지우면 목록과 이 화면에서 사라집니다. 답변도 함께 숨겨집니다.</p>'
                  f'<form method="post" action="/board/{post["id"]}/delete"><button class="btn danger" type="submit">지우기</button></form></details>')
    last = next((r["created_at"] for r in reversed(replies) if r["kind"] == "reply"), "")
    facts = (f'<aside class="facts" aria-label="요청 정보"><dl>'
             f'<dt>상태</dt><dd>{status_badge(post["status"])}</dd>'
             f'<dt>대상</dt><dd>{esc(post["target"])}</dd>'
             f'<dt>작성자</dt><dd>{esc(post["author_name"])}<br><span class="hint">{esc(post["author_department"])}</span></dd>'
             f'<dt>등록</dt><dd class="num">{esc(post["created_at"])}</dd>'
             f'<dt>답변</dt><dd class="num">{answers}개{f"<br><span class=hint>마지막 {esc(_short(last))}</span>" if last else ""}</dd>'
             f'</dl>{remove}</aside>')
    body = (f'<nav class="crumb" aria-label="위치"><a href="/board">사용자 게시판</a><span aria-hidden="true">/</span><span>#{post["id"]}</span></nav>'
            f'<div class="page-head"><h1>{esc(post["title"])}</h1></div>{flash}'
            f'<div class="detail"><div class="thread">{"".join(blocks)}{composer}</div>{facts}</div>')
    return shell(post["title"], body, font, "/board", user, script=COMPOSER_SCRIPT)


def board_new(user: dict, font: str = "", error: str = "", values: dict | None = None) -> bytes:
    values = values or {}
    chosen = values.get("target") or board_mod.TARGETS[0]
    chips = "".join(f'<label><input type="radio" name="target" value="{esc(t)}"{" checked" if t == chosen else ""}><span>{esc(t)}</span></label>'
                    for t in board_mod.TARGETS)
    err = f'<p class="err" role="alert">{esc(error)}</p>' if error else ""
    ph = "어느 화면에서:\n무엇을 했을 때:\n어떻게 되었는지(오류 문구가 있으면 그대로):\n어떻게 되기를 바라는지:"
    body = (f'<nav class="crumb" aria-label="위치"><a href="/board">사용자 게시판</a><span aria-hidden="true">/</span><span>요청 등록</span></nav>'
            f'<h1>요청 등록</h1><p class="lead">등록하면 개발자가 확인하고 이 글에 답변과 처리 상태를 적습니다.</p>'
            f'<form class="card" method="post" action="/board/new" enctype="multipart/form-data" data-once>{err}'
            f'<fieldset><legend>대상</legend><div class="chips">{chips}</div></fieldset>'
            f'<label class="field">제목<input name="title" required maxlength="{board_mod.TITLE_MAX}" value="{esc(values.get("title", ""))}" '
            f'placeholder="한 줄로, 예: Model Builder 에서 CSV 오류 줄 번호가 안 나옵니다"></label>'
            f'<label class="field">내용<textarea name="content" required maxlength="{board_mod.CONTENT_MAX}" placeholder="{esc(ph)}" data-submit>'
            f'{esc(values.get("content", ""))}</textarea></label>{_picker("new-images")}'
            f'<div class="actions"><button class="btn" type="submit">등록</button><a class="btn sub" href="/board">취소</a></div></form>')
    return shell("요청 등록", body, font, "/board", user, narrow=True, script=COMPOSER_SCRIPT)


def join_form(employee_id: str, font: str = "", error: str = "", values: dict | None = None) -> bytes:
    values = values or {}

    def datalist(name, items):
        return f'<datalist id="{name}">' + "".join(f'<option value="{esc(i)}">' for i in items) + "</datalist>"

    err = f'<p class="err" role="alert">{esc(error)}</p>' if error else ""
    body = (f'<h1>회원 가입</h1><p class="lead">Hi-TESS 는 WorkBench 회원이 씁니다. 아직 가입하지 않은 사번이라 가입 신청을 받습니다. '
            f'관리자가 승인하면 사용자 게시판, 다운로드, WorkBench 를 모두 쓸 수 있습니다.</p>'
            f'<form class="card" method="post" action="/join" data-once>{err}'
            f'<label class="field">사번<span class="hint">Windows 계정으로 확인한 사번입니다. 바꿀 수 없습니다.</span>'
            f'<input name="employee_id" value="{esc(employee_id)}" readonly></label>'
            f'<label class="field">이름<input name="name" required maxlength="50" value="{esc(values.get("name", ""))}" autocomplete="name"></label>'
            f'<div class="grid2"><label class="field">회사<input name="company" required maxlength="50" list="companies" '
            f'value="{esc(values.get("company", COMPANIES[0]))}"></label>'
            f'<label class="field">직급<input name="position" required maxlength="50" list="positions" value="{esc(values.get("position", ""))}"></label></div>'
            f'<label class="field">부서<input name="department" required maxlength="100" list="departments" value="{esc(values.get("department", ""))}">'
            f'<span class="hint">목록에 없으면 직접 적어 주세요.</span></label>'
            f'{datalist("companies", COMPANIES)}{datalist("positions", POSITIONS)}{datalist("departments", DEPARTMENTS)}'
            f'<div class="actions"><button class="btn" type="submit">가입 신청</button></div></form>')
    return shell("회원 가입", body, font, narrow=True, script=COMPOSER_SCRIPT)


def lab_page(user: dict, font: str = "", council: bool = False) -> bytes:
    lock = ('<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:6px"><rect x="5" y="11" width="14" height="9" rx="2"/>'
            '<path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>')
    note = "관리자 등급만 들어갈 수 있습니다" + ("." if council else ". 지금 계정은 관리자가 아닙니다.")
    body = (f'<h1>연구실 전용</h1><p class="lead">구조시스템연구실 구성원만 보는 공간입니다.</p>'
            f'<ul class="rooms"><li><div><b>구조해석 자동화 협의체 과제 관리</b>'
            f'<span class="desc">부서별 자동화 수요 과제와 진행 기록을 과제, 보드, 타임라인으로 봅니다.</span>'
            f'<span class="note">{lock}{note}</span></div>'
            f'<a class="btn{"" if council else " off"}" href="/lab/council">과제 관리 열기</a></li></ul>')
    return shell("연구실 전용", body, font, "/lab", user, narrow=True)
