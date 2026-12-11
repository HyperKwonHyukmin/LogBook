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
  --brand:#002554;--brand-hover:#0B2F5E;--brand-subtle:#EDF3FB;--brand-muted:#D9E4F4;--brand-ring:#6683AD;
  --ok:#007A30;--ok-subtle:#EAF5EE;--warn:#A34A07;--warn-subtle:#FDF1E7;--danger:#B42318;--danger-subtle:#FDEEEC;
  --mono:"JetBrains Mono",Consolas,ui-monospace,monospace;--sans:"Pretendard Variable",Pretendard,"Malgun Gothic",sans-serif}
*{box-sizing:border-box}
html{scrollbar-color:var(--n-300) var(--n-50)}
body{margin:0;font-family:var(--sans);font-size:15px;line-height:1.6;color:var(--n-900);background:var(--n-25);
  word-break:keep-all;overflow-wrap:break-word;-webkit-font-smoothing:antialiased}
::selection{background:var(--brand-muted);color:var(--brand)}
a{color:var(--brand);text-underline-offset:.22em;text-decoration-thickness:1px}
h1,h2,h3,p{margin:0}
:focus-visible{outline:2px solid var(--brand-ring);outline-offset:2px;border-radius:4px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.skip{position:absolute;left:12px;top:-60px;z-index:10;padding:8px 14px;border-radius:6px;background:var(--n-0);color:var(--brand);font-size:14px;font-weight:600}
.skip:focus{top:12px}
header.bar :focus-visible{outline-color:var(--mint)}

/* 위쪽 바 */
header.bar{background:var(--navy-900);color:var(--on-navy)}
header.bar .in{max-width:1120px;margin:0 auto;padding:0 32px;height:60px;display:flex;align-items:center;gap:28px}
.home{display:flex;align-items:center;gap:10px;color:var(--on-navy);text-decoration:none;font-size:18px;font-weight:600;white-space:nowrap}
.home img{width:26px;height:26px}
.me{display:flex;align-items:center;gap:10px;white-space:nowrap;font-size:13.5px;color:var(--on-navy-muted)}
.me b{color:var(--on-navy);font-weight:600}
.me a{display:inline-flex;align-items:center;min-height:28px;color:var(--on-navy-muted);font-size:12.5px}
.me a:hover{color:var(--on-navy)}
.me .dev{display:inline-flex;align-items:center;height:20px;padding:0 7px;border-radius:4px;background:var(--mint);color:var(--navy-900);font-size:11.5px;font-weight:600}

main{max-width:1120px;margin:0 auto;padding:40px 32px 80px}
main.narrow{max-width:800px}
main.frame{max-width:none;padding:0;height:calc(100vh - 60px)}   /* 다른 화면 한 장을 사이트 메뉴 아래에 끼워 보인다(frame_page) */
main.frame iframe{display:block;width:100%;height:100%;border:0}
h1{font-size:26px;line-height:1.3;font-weight:600;letter-spacing:-.022em}
h2{font-size:17px;font-weight:600;letter-spacing:-.01em}
.lead{margin-top:6px;font-size:14.5px;line-height:1.65;color:var(--n-600);max-width:46em}
.crumb{display:flex;gap:8px;align-items:center;margin-bottom:14px;font-size:13.5px;color:var(--n-500)}
.crumb a{display:inline-flex;align-items:center;min-height:28px;color:var(--n-600);text-decoration:none}
.crumb a:hover{color:var(--brand);text-decoration:underline}
.page-head{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:16px 32px}
.post-head{display:block}
.post-head h1{max-width:34em;text-wrap:balance}
.post-sub{display:flex;flex-wrap:wrap;align-items:center;gap:6px 0;margin-top:12px;font-size:13.5px;color:var(--n-600)}
.post-sub > span:not(.st) + span::before,.post-sub .st + span::before{content:"";display:inline-block;width:1px;height:11px;margin:0 12px;background:var(--n-250);vertical-align:-1px}
.post-sub .no{font-family:var(--mono);font-size:12.5px;font-variant-numeric:tabular-nums;color:var(--n-500)}
.page-head + .done,.page-head + .err{margin-top:20px}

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
input:not([type=checkbox]):not([type=radio]):focus,select:focus,textarea:focus{outline:none;border-color:var(--brand);box-shadow:0 0 0 3px var(--brand-muted)}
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
.st.s4{background:var(--n-0);color:var(--n-600);border:1px dashed var(--n-300)}   /* 보류: 접수(옅은 파랑)와 모양으로도 가른다 */

/* 목록 */
.tools{display:flex;flex-wrap:wrap;align-items:center;gap:12px 16px;margin-top:28px;padding-bottom:14px;border-bottom:1px solid var(--n-200)}
.seg{display:flex;flex-wrap:wrap;gap:4px}
.seg a{display:inline-flex;align-items:center;gap:7px;height:32px;padding:0 12px;border-radius:6px;color:var(--n-700);font-size:13.5px;font-weight:500;text-decoration:none}
.seg a:hover{background:var(--n-100)}
.seg a[aria-current]{background:var(--navy-900);color:#fff}
.seg a span{font-family:var(--mono);font-size:12px;font-variant-numeric:tabular-nums;color:var(--n-500)}
.seg a[aria-current] span{color:var(--on-navy-muted)}
/* 답변 기다림(관리자만): 상태 탭과 선으로 떼어 둔다 */
.seg .wait,.seg .mytab{margin-right:6px;color:var(--warn)}
.seg .mytab{color:var(--brand)}
.seg .wait::after,.seg .mytab::after{content:"";width:1px;height:18px;margin-left:12px;margin-right:-12px;background:var(--n-250)}
.seg .wait[aria-current]{background:var(--warn);color:#fff}
.seg .wait[aria-current]::after{display:none}
.seg .mytab[aria-current]{background:var(--brand-subtle);color:var(--brand);box-shadow:inset 0 0 0 1px var(--brand)}
.seg .mytab[aria-current] span{color:var(--brand)}
.seg .wait[aria-current] span{color:#FCE3CF}
.found{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;padding:10px 18px;background:var(--n-50);border:1px solid var(--n-200);border-top:0;font-size:13.5px;color:var(--n-700)}
.found b{font-weight:600;color:var(--n-900)}
.found + .reqs,.found + .empty{border-top:0}
.mine{display:inline-flex;align-items:center;gap:7px;min-height:32px;font-size:13.5px;color:var(--n-700);cursor:pointer}
.mine input{width:16px;height:16px;margin:0;accent-color:var(--brand)}
.find{display:flex;gap:6px;margin-left:auto}
.find{align-items:center}
.find input[type=search]{width:240px;height:34px;padding:0 12px}
.find .mine{margin-right:8px}
.find .btn{height:34px}
.reqs{list-style:none;margin:0;padding:0;background:var(--n-0);border:1px solid var(--n-200);border-top:0;border-radius:0 0 8px 8px}
.reqs li + li{border-top:1px solid var(--n-200)}
.req{display:grid;grid-template-columns:96px minmax(0,1fr) auto;align-items:center;gap:16px;padding:14px 18px;color:inherit;text-decoration:none}
.req > .st{justify-self:start}
.req:hover{background:var(--n-50)}
.req:hover .req-title{color:var(--brand);text-decoration:underline}
.req-title{display:block;font-size:15.5px;font-weight:600;line-height:1.45;color:var(--n-900)}
/* 처리 완료 글: 제목만 흐리게(2026-12-11, 회색 바탕은 뺐다: 완료 글이 쌓이면 목록 전체가 꺼져 보였다) */
.reqs li.closed .req-title{font-weight:500;color:var(--n-600)}
.meta{display:flex;flex-wrap:wrap;align-items:center;gap:2px 0;margin-top:3px;font-size:13px;color:var(--n-500)}
.meta > span + span::before{content:"";display:inline-block;width:1px;height:11px;margin:0 10px;background:var(--n-250);vertical-align:-1px}
.meta .no,.meta .d{font-family:var(--mono);font-size:12px;font-variant-numeric:tabular-nums}
.side-info{display:flex;flex-direction:column;align-items:flex-end;gap:4px;}
.side-info .last{display:inline-flex;align-items:center;gap:6px;font-family:var(--mono);font-size:12px;font-variant-numeric:tabular-nums}
.side-info .last .devmark,.side-info .last .who{font-family:var(--sans)}
.side-info{font-size:12.5px;color:var(--n-500);white-space:nowrap}
.cnt{display:inline-flex;align-items:center;gap:5px;font-family:var(--mono);font-size:12.5px;font-variant-numeric:tabular-nums;color:var(--n-600)}
.cnt svg{width:15px;height:15px;color:var(--n-400)}
.devmark{display:inline-flex;align-items:center;height:20px;padding:0 7px;border-radius:4px;background:var(--brand-subtle);color:var(--brand);font-size:11.5px;font-weight:600}
.empty{padding:48px 20px;text-align:center;color:var(--n-600);background:var(--n-0);border:1px solid var(--n-200);border-top:0;border-radius:0 0 8px 8px}
.empty b{display:block;font-size:16px;color:var(--n-800);margin-bottom:6px}
.empty .btn{margin-top:16px}
.count-line{margin-top:12px;font-size:13px;color:var(--n-500)}
/* 메일 알림 상태(관리자만, 2026-12-03) */
.mailstate{margin-top:10px;font-size:12.5px;color:var(--n-500)}
.mailstate i{display:inline-block;width:7px;height:7px;margin-right:8px;border-radius:50%;background:var(--ok);vertical-align:1px}
.mailstate.off i{background:var(--n-400)}
.mailstate .when,.mailwarn .when{font-family:var(--mono);font-size:12px;font-variant-numeric:tabular-nums}
.mailstate code,.mailwarn code{font-family:var(--mono);font-size:12px}
.mailwarn{margin-top:20px;padding:14px 18px;border:1px solid #F4C7C1;border-radius:8px;background:var(--danger-subtle);font-size:14px;line-height:1.65;color:var(--n-800)}
.mailwarn b{display:block;color:var(--danger);font-weight:600}
.mailwarn p{margin:4px 0 0}
.mailwarn .fix{color:var(--n-700)}
.page-head + .mailwarn{margin-top:20px}
.list-foot{display:flex;flex-wrap:wrap;align-items:center;gap:4px 20px;margin-top:14px}
.list-foot .mailstate{margin:0}
.list-foot a{display:inline-flex;align-items:center;min-height:28px}

/* 글: 대화 + 옆 정보 */
.detail{display:grid;grid-template-columns:minmax(0,1fr) 280px;gap:32px;align-items:start;margin-top:22px}
.thread{display:grid;gap:22px;min-width:0}
/* 대화: 동그라미를 세로선으로 잇는다(누가 말했는지 한눈에, 개발자는 네이비) */
.turns{position:relative;display:grid;gap:16px}
.turns::before{content:"";position:absolute;left:17px;top:20px;bottom:20px;width:2px;border-radius:1px;background:var(--n-200)}
.turn{position:relative;display:grid;grid-template-columns:36px minmax(0,1fr);gap:14px;align-items:start}
.av{position:relative;z-index:1;display:grid;place-items:center;width:36px;height:36px;margin-top:4px;border-radius:50%;
  background:var(--n-150);color:var(--n-700);font-size:14px;font-weight:600;box-shadow:0 0 0 4px var(--n-25)}
.turn.dev .av{background:var(--navy-900);color:#fff}
.turn.ev{align-items:center}
.turn.ev .av{width:36px;height:28px;margin:0;background:var(--n-25);box-shadow:none;color:var(--n-500)}
.turn.ev .av svg{width:15px;height:15px}
.post{min-width:0;border:1px solid var(--n-200);border-radius:10px;background:var(--n-0);overflow:hidden}
.post > header{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;padding:12px 18px;border-bottom:1px solid var(--n-200);background:var(--n-50);font-size:13.5px;color:var(--n-600)}
.post > header b{font-size:14px;color:var(--n-900);font-weight:600}
.post > header .dept{color:var(--n-500)}
.post > header time{margin-left:auto;font-family:var(--mono);font-size:12.5px;font-variant-numeric:tabular-nums;color:var(--n-500)}
.post > header .real{font-size:12.5px;color:var(--n-500)}            /* 관리자에게만: Hi-TESS 답변의 실제 답변자 */
.edited{font-size:12px;color:var(--n-500)}
.role{display:inline-flex;align-items:center;height:20px;padding:0 7px;border-radius:4px;font-size:11.5px;font-weight:600;background:var(--n-100);color:var(--n-700)}
.role.dev{background:var(--navy-900);color:#fff}
.post .body{max-width:72ch;padding:16px 20px 18px;font-size:15px;line-height:1.8;white-space:pre-wrap;color:var(--n-800)}
.post .body a{color:var(--brand);text-decoration:underline;text-underline-offset:2px;word-break:break-all}
.post.dev{border-color:#C9D6EA}
.post.dev > header{background:var(--brand-subtle);border-bottom-color:#C9D6EA}
.event{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;margin:0;font-size:13px;color:var(--n-600)}
.event time{margin-left:auto;padding-right:4px;font-family:var(--mono);font-size:12px;color:var(--n-500)}
.composer{display:grid;gap:12px;margin-left:50px;padding:18px 20px;border:1px solid var(--n-250);border-radius:10px;background:var(--n-0);
  box-shadow:0 1px 2px rgb(0 37 84 / .05)}
.composer:focus-within{border-color:var(--brand-ring)}
.c-head{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 16px}
.composer h2{font-size:15px}
.state{display:inline-flex;align-items:center;gap:8px;font-size:13px;font-weight:600;color:var(--n-700)}
.state select{height:34px;padding:0 10px;font-size:14px}
/* 처리 상태 단추(2026-12-11): 상태 알약과 같은 색. 고른 것만 색을 채운다 */
.state-pick{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.sp-label{margin-right:6px;font-size:13px;font-weight:600;color:var(--n-700)}
.sp{position:relative;cursor:pointer}
.sp input{position:absolute;width:1px;height:1px;opacity:0}
.sp span{display:inline-flex;align-items:center;gap:6px;height:32px;padding:0 12px;border:1px solid var(--n-250);border-radius:16px;background:var(--n-0);font-size:13.5px;font-weight:500;color:var(--n-700)}
.sp span i{width:7px;height:7px;border-radius:50%;background:var(--n-400)}
.sp small{font-size:11px;font-weight:500;color:var(--n-500)}
.sp:hover span{border-color:var(--n-400)}
.sp input:focus-visible + span{outline:2px solid var(--brand-ring);outline-offset:2px}
.sp input:checked + span{font-weight:600;border-color:currentColor}
.sp input:checked + span small{color:inherit}
.sp.s0 i{background:#2E507F} .sp.s0 input:checked + span{background:var(--brand-subtle);color:#2E507F}
.sp.s1 i{background:var(--warn)} .sp.s1 input:checked + span{background:var(--warn-subtle);color:var(--warn)}
.sp.s2 i{background:var(--navy-900)} .sp.s2 input:checked + span{background:var(--brand-muted);color:var(--navy-900)}
.sp.s3 i{background:var(--ok)} .sp.s3 input:checked + span{background:var(--ok-subtle);color:var(--ok)}
.sp.s4 i{background:var(--n-500)} .sp.s4 input:checked + span{border-style:dashed;color:var(--n-700)}
.composer textarea{min-height:180px}
.c-foot{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px}
.c-foot .hint{flex:1 1 100%;order:-1}
.c-foot .btn[type=submit]{margin-left:auto}
/* 답변 참조(2026-12-09, 관리자 답변 칸): 고른 회원은 칩, 찾은 회원은 입력 칸 아래 목록 */
.cc{position:relative;display:grid;grid-template-columns:auto 1fr;align-items:start;gap:6px 12px}
.cc-label{padding-top:8px;font-size:13px;font-weight:600;color:var(--n-700)}
.cc-box{display:flex;flex-wrap:wrap;align-items:center;gap:6px;min-height:38px;padding:4px 8px;border:1px solid var(--n-250);border-radius:8px;background:var(--n-0);cursor:text}
.cc-box:focus-within{border-color:var(--brand-ring);box-shadow:0 0 0 3px var(--brand-subtle)}
.cc-chips{display:contents;list-style:none;margin:0;padding:0}
.cc-chips li{display:inline-flex;align-items:center;gap:4px;height:28px;padding:0 4px 0 10px;border-radius:999px;background:var(--brand-subtle);color:var(--brand);font-size:13px;font-weight:500}
.cc-chips small{margin-left:5px;font-size:12px;font-weight:400;color:var(--n-600)}
.cc-chips button{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;padding:0;border:0;border-radius:50%;background:none;color:var(--n-500);cursor:pointer}
.cc-chips button:hover{background:var(--brand-muted);color:var(--brand)}
.cc-chips button svg{width:12px;height:12px}
.cc-box input{flex:1;min-width:160px;height:28px;padding:0 2px;border:0;outline:0;background:none;font-size:14px;box-shadow:none}
.cc-box input:disabled{background:none}
#cc-input,#cc-input:hover,#cc-input:focus,#cc-input:focus-visible,#author-input,#author-input:hover,#author-input:focus,#author-input:focus-visible{border:0;outline:none;box-shadow:none}   /* 테두리는 바깥 상자(.cc-box:focus-within)가 그린다 */
.cc .hint{grid-column:2}
.cc-chips li.mail{background:var(--n-100);color:var(--n-800)}                 /* 회원이 아닌 사람(직접 적은 메일 주소) */
.cc-list li.mail .eid{color:var(--brand)}
.post-sub .real{font-size:12.5px;color:var(--n-500)}                           /* 관리자에게만: 대신 등록한 관리자 */
.author-pick{margin-bottom:4px}
.cc-list{position:absolute;left:calc(var(--cc-label, 40px) + 12px);right:0;top:calc(100% - 22px);z-index:20;max-height:264px;overflow-y:auto;margin:0;padding:4px;list-style:none;border-radius:8px;background:var(--n-0);box-shadow:0 12px 28px rgba(0,22,51,.16),0 0 0 1px rgba(0,22,51,.08)}
.cc-list li{display:flex;align-items:baseline;gap:8px;padding:8px 10px;border-radius:6px;font-size:14px;cursor:pointer}
.cc-list li small{font-size:12.5px;color:var(--n-500)}
.cc-list li .eid{margin-left:auto;font-size:12px;color:var(--n-500);font-variant-numeric:tabular-nums}
.cc-list li[aria-selected="true"],.cc-list li:hover{background:var(--n-50)}
.cc-list li.empty{cursor:default;color:var(--n-500)}
.cc-list li.empty:hover{background:none}
.draft-note{display:flex;align-items:center;gap:12px;margin:0 0 10px 50px;padding:12px 16px;border:1px solid var(--brand-muted);border-radius:10px;background:var(--brand-subtle);color:var(--n-800);font-size:13.5px;line-height:1.6}
.draft-note > svg{width:20px;height:20px;flex:none;color:var(--brand)}
.draft-note p{flex:1;margin:0}
.draft-note .hint{margin-left:8px}
.draft-note form{flex:none}
.draftmark{display:inline-flex;align-items:center;height:20px;padding:0 8px;border-radius:999px;background:var(--brand-subtle);color:var(--brand);font-size:12px;font-weight:600}
.post .cc-note{display:flex;align-items:center;gap:6px;margin:-4px 0 0;padding:0 20px 14px;font-size:12.5px;color:var(--n-500)}
.post > header + .cc-note{padding-top:14px;margin:0}
.cc-note svg{width:14px;height:14px;flex:none}
.keys{display:inline-flex;align-items:center;gap:4px;font-size:12px;color:var(--n-500);white-space:nowrap}
kbd{display:inline-block;min-width:22px;padding:1px 6px;border:1px solid var(--n-250);border-bottom-width:2px;border-radius:5px;background:var(--n-50);
  font-family:var(--mono);font-size:11px;line-height:16px;color:var(--n-700);text-align:center}
.btn.ghost{height:34px;padding:0 12px;background:var(--n-0);color:var(--n-800);box-shadow:inset 0 0 0 1px var(--n-250);font-size:13.5px;font-weight:500}
.btn.ghost:hover{background:var(--n-50);color:var(--brand)}
.btn.ghost svg{width:16px;height:16px;color:var(--n-500)}
input[type=file].sr:focus-visible + .btn{outline:2px solid var(--brand-ring);outline-offset:2px}
.field-group{display:grid;gap:8px}
/* 그림 붙이기(2026-12-03) */
.thumbs{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:10px}
.thumbs:empty{display:none}
.thumbs li{position:relative}
.thumbs img{display:block;width:112px;height:80px;object-fit:cover;border:1px solid var(--n-250);border-radius:6px;background:var(--n-50)}
.thumbs button{position:absolute;top:-7px;right:-7px;display:grid;place-items:center;width:22px;height:22px;padding:0;border:2px solid var(--n-0);
  border-radius:50%;background:var(--n-800);color:#fff;cursor:pointer}
.thumbs button svg{width:11px;height:11px}
.thumbs button:hover{background:var(--danger)}
form.dropping{border-color:var(--brand);box-shadow:0 0 0 3px var(--brand-muted)}
form.dropping textarea{border-color:var(--brand)}
.pics-err{color:var(--danger);font-size:13px}
.pics-err:empty{display:none}
.post .shots{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;padding:0 20px 20px}
.post > header + .shots{padding-top:16px}
.post .shots a{display:block;overflow:hidden;border:1px solid var(--n-200);border-radius:8px;background:var(--n-50);transition:border-color .15s}
.post .shots a:hover{border-color:var(--brand-ring)}
.post .shots img{display:block;width:100%;height:170px;object-fit:cover;object-position:top left}
.post .shots.one{display:block}
.post .shots.one a{display:inline-block;max-width:100%}
.post .shots.one img{width:auto;max-width:100%;height:auto;max-height:460px;object-fit:contain}
/* PDF, CSV 첨부(2026-12-11): 글 안 파일 줄, PDF 는 눌러서 화면 위 창(dialog)으로 */
.post .files{list-style:none;margin:0;padding:0 20px 20px;display:flex;flex-wrap:wrap;gap:8px}
.post > header + .files{padding-top:16px}
.post .files a{display:inline-flex;align-items:center;gap:10px;max-width:100%;padding:8px 14px 8px 9px;border:1px solid var(--n-200);border-radius:8px;
  background:var(--n-0);color:var(--n-800);text-decoration:none;transition:border-color .15s,background .15s}
.post .files a:hover{border-color:var(--brand-ring);background:var(--n-50)}
.ftype{display:inline-grid;place-items:center;min-width:38px;height:22px;padding:0 6px;border-radius:4px;font-size:11px;font-weight:700;letter-spacing:.03em}
.ftype.pdf{background:var(--danger-subtle);color:var(--danger)}
.ftype.csv{background:var(--ok-subtle);color:var(--ok)}
.fname{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:420px;font-size:13.5px;font-weight:500}
.fmeta{flex:none;font-size:12px;color:var(--n-500)}
.thumbs li.doc{display:flex;align-items:center;gap:8px;height:80px;max-width:240px;padding:0 14px 0 10px;border:1px solid var(--n-250);border-radius:6px;background:var(--n-50)}
.thumbs li.doc .fname{max-width:170px;font-size:12.5px}
dialog.pdfv{width:min(1100px,94vw);height:92vh;max-width:none;max-height:none;padding:0;border:0;border-radius:10px;box-shadow:0 24px 64px rgba(0,0,0,.28);overflow:hidden}
dialog.pdfv[open]{display:flex;flex-direction:column}
dialog.pdfv::backdrop{background:rgba(19,23,28,.55)}
.pdfv .pv-head{display:flex;align-items:center;gap:8px;padding:10px 12px 10px 18px;border-bottom:1px solid var(--n-200);background:var(--n-0)}
.pdfv h2{flex:1;min-width:0;margin:0;font-size:14.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pdfv .pv-x{width:34px;padding:0}
.pdfv iframe{flex:1;width:100%;border:0;background:var(--n-150)}
/* 답변 하나 지우기(2026-12-03): 휴지통은 머리 오른쪽, 펼치면 머리 아래 확인 띠 */
.post{position:relative}
.post.can-rm > header time{margin-right:34px}
.post.can-ed > header time{margin-right:34px}
.post.can-rm.can-ed > header time{margin-right:66px}
.ed{position:absolute;top:9px;right:10px;display:grid;place-items:center;width:28px;height:28px;border-radius:6px;color:var(--n-500)}
.post.can-rm .ed{right:42px}
.ed svg{width:16px;height:16px}
.ed:hover{background:var(--brand-subtle);color:var(--brand)}
.rm > summary{position:absolute;top:9px;right:10px;display:grid;place-items:center;width:28px;height:28px;border-radius:6px;
  color:var(--n-500);cursor:pointer;list-style:none}
.rm > summary::-webkit-details-marker{display:none}
.rm > summary svg{width:16px;height:16px}
.rm > summary:hover,.rm[open] > summary{background:var(--danger-subtle);color:var(--danger)}
.rm > summary:focus-visible{outline:2px solid var(--brand-ring);outline-offset:1px}
.rm-ask{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;padding:10px 20px;border-bottom:1px solid #F4C7C1;
  background:var(--danger-subtle);font-size:13.5px;color:var(--n-800)}
.rm-ask span{flex:1;min-width:200px}
.rm-ask .btn{height:32px;padding:0 14px;font-size:13.5px}
.readonly{margin-left:50px;padding:14px 18px;border:1px dashed var(--n-250);border-radius:10px;font-size:13.5px;color:var(--n-600)}
aside.facts{position:sticky;top:20px}
.facts .box{border:1px solid var(--n-200);border-radius:10px;background:var(--n-0)}
.facts dl{margin:0;padding:16px 18px;display:grid;grid-template-columns:64px 1fr;gap:12px 12px;font-size:13.5px;align-items:baseline}
.facts dt{color:var(--n-500)}
.facts dd{margin:0;color:var(--n-800);min-width:0}
.facts dd .hint{display:block;margin-top:1px}
.facts dd.num{font-family:var(--mono);font-size:12.5px;font-variant-numeric:tabular-nums}
.facts dd.num .hint{font-family:inherit}
.remove{padding:10px 18px 12px;border-top:1px solid var(--n-200);font-size:13px}
.remove summary{display:inline-flex;align-items:center;gap:6px;min-height:28px;cursor:pointer;list-style:none;color:var(--n-600)}
.remove summary svg{width:15px;height:15px;color:var(--n-500)}
.remove summary::-webkit-details-marker{display:none}
.remove summary:hover,.remove[open] summary{color:var(--danger)}
.remove summary:hover svg,.remove[open] summary svg{color:var(--danger)}
.remove p{margin:8px 0 10px;color:var(--n-600);line-height:1.6}
.remove .btn{height:34px}
.facts .tool{padding:10px 18px;border-top:1px solid var(--n-200);font-size:13px}
.facts .tool a{display:inline-flex;align-items:center;gap:6px;min-height:28px;color:var(--n-600);text-decoration:none}
.facts .tool a:hover{color:var(--brand);text-decoration:underline}
.facts .tool svg{width:15px;height:15px;color:var(--n-500)}
/* 같은 문제(2026-12-03) */
.votes{padding:14px 18px;border-top:1px solid var(--n-200)}
.votes p{font-size:13px;color:var(--n-600)}
.votes p b{font-family:var(--mono);font-variant-numeric:tabular-nums;color:var(--n-900)}
.votes form{margin-top:10px}
.votes .btn{width:100%;height:36px;font-size:13.5px}
.votes .btn[aria-pressed=true]{background:var(--brand-subtle);color:var(--brand);box-shadow:inset 0 0 0 1px #C9D6EA}
/* 옆 칸: 관리자 상태 바꾸기, 업데이트 안내 연결(2026-12-04) */
.facts .side{padding:14px 18px;border-top:1px solid var(--n-200)}
.facts .side:first-child{border-top:0}
.facts .side h2{font-size:13px;font-weight:600;color:var(--n-700)}
.facts .side label{display:block;font-size:13px;font-weight:600;color:var(--n-700)}
.facts .side .row{display:flex;gap:8px;margin-top:8px}
.facts .side select{flex:1;min-width:0;height:36px;padding:0 8px;font-size:13.5px}
.facts .side .btn{height:36px;padding:0 14px;font-size:13.5px}
.facts .side .hint{margin-top:8px;font-size:12.5px;line-height:1.55;color:var(--n-500)}
.facts .side ul{list-style:none;margin:10px 0 0;padding:0;display:grid;gap:8px}
.facts .side li{display:flex;align-items:flex-start;gap:8px;font-size:13px;line-height:1.5;color:var(--n-800)}
.facts .side li span{flex:1;min-width:0}
.facts .side li small{display:block;font-size:12px;color:var(--n-500)}
.facts .side li form{flex:none}
.facts .side li button{height:26px;padding:0 8px;border:0;border-radius:5px;background:none;color:var(--n-600);font:inherit;font-size:12.5px;cursor:pointer}
.facts .side li button:hover{background:var(--danger-subtle);color:var(--danger)}
/* 반영된 업데이트 안내(누구나) */
/* 반영된 업데이트 안내(2026-12-11): 대화 아래 한 상자. 답변 → 반영된 안내 순서로 읽히게(메일과 같은 순서) */
.shipped{margin-left:50px;padding:12px 18px 6px;border:1px solid #B7DCC3;border-radius:10px;background:var(--n-0)}
.shipped h2{display:flex;align-items:center;gap:8px;margin:0;font-size:13px;font-weight:600;color:var(--ok)}
.shipped h2 svg{width:17px;height:17px}
.shipped ul{list-style:none;margin:6px 0 0;padding:0}
.shipped li{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;padding:9px 0;border-top:1px solid var(--n-150)}
.shipped .app{display:inline-flex;align-items:center;height:20px;padding:0 7px;border-radius:4px;background:var(--n-100);color:var(--n-700);font-size:12px;font-weight:600}
.shipped .t{flex:1;min-width:12em;font-size:14.5px;font-weight:600;color:var(--n-900)}
.shipped time{font-family:var(--mono);font-size:12.5px;font-variant-numeric:tabular-nums;color:var(--n-500)}
.shipped .go{display:inline-flex;align-items:center;gap:4px;min-height:28px;font-size:13.5px;font-weight:600;color:var(--brand);text-decoration:none}
.shipped .go:hover{text-decoration:underline}
.shipped .go svg{width:15px;height:15px;transition:transform .2s cubic-bezier(.2,.8,.2,1)}
.shipped .go:hover svg{transform:translateX(3px)}
.shipmark{display:inline-flex;align-items:center;gap:4px;color:var(--ok);font-weight:500}
@media (prefers-reduced-motion:reduce){.shipped .go svg{transition:none}}
.meta .same{color:var(--n-600)}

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
.guide{margin:0;padding:10px 14px 10px 30px;border-radius:6px;background:var(--n-50);font-size:13px;line-height:1.75;color:var(--n-600)}
.guide b{font-weight:600;color:var(--n-800)}
.actions{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.rooms{list-style:none;margin:28px 0 0;padding:0;border-top:1px solid var(--n-200)}
.rooms li{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:12px 32px;padding:22px 0;border-bottom:1px solid var(--n-200)}
.rooms b{display:block;font-size:17px;font-weight:600}
.rooms .desc{display:block;margin-top:4px;font-size:14.5px;line-height:1.65;color:var(--n-600)}
.rooms .note{display:block;margin-top:10px;font-size:13px;color:var(--n-600)}
.back{margin-top:40px;font-size:13.5px}

@media (max-width:1100px){
  .me .dept{display:none} header.bar .in{gap:20px} header.bar .sitenav{gap:18px}
}
@media (max-width:880px){
  .detail{grid-template-columns:1fr} aside.facts{position:static}
  .find{margin-left:0;width:100%} .find input{flex:1;width:auto}
  .me .dept{display:none}
}
@media (max-width:640px){
  main{padding:28px 18px 64px} header.bar .in{padding:0 16px;gap:14px} header.bar .sitenav{gap:14px;overflow-x:auto} .me{display:none}
  .home{font-size:16px} .find input[type=search]{width:auto;flex:1} .find{flex-wrap:wrap}
  .req{grid-template-columns:1fr;gap:6px} .side-info{flex-direction:row;align-items:center;gap:10px}
  .grid2,.rooms li{grid-template-columns:1fr}
  .post > header time{margin-left:0;width:100%}
  .turns::before{display:none} .turn{grid-template-columns:1fr} .av{display:none} .composer,.readonly{margin-left:0}
  .shipped{margin-left:0}
}
"""

SITE_NAV_CSS = """/* 사이트 메뉴(2026-12-08): 모든 Hi-TESS 화면 맨 위에 같은 메뉴. 연구실 사람에게는 오른쪽 끝에 '연구실 전용' 링크 */
.sitenav{display:flex;align-self:stretch;gap:24px;flex:1;min-width:0}
.sitenav .sn-a{display:inline-flex;align-items:center;gap:3px;white-space:nowrap;color:var(--on-navy-muted);text-decoration:none;font-size:14px;font-weight:500;box-shadow:inset 0 -2px 0 transparent;transition:color .15s}
.sitenav .sn-a:hover{color:var(--on-navy)}
.sitenav .sn-a[aria-current]{color:var(--on-navy);box-shadow:inset 0 -2px 0 var(--mint)}
.sitenav .sn-a.on{color:var(--on-navy);box-shadow:inset 0 -2px 0 var(--mint)}
.sitenav .lock{width:14px;height:14px;margin-right:3px}
.sn-dd{display:flex;margin-left:auto}   /* 연구실 전용은 오른쪽 끝(공개 메뉴와 떼어 둔다) */
.sn-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
"""
STYLE += SITE_NAV_CSS

STATUS_CLASS = {s: f"s{i}" for i, s in enumerate(board_mod.STATUSES)}
CLOSED_ITEM = ' class="closed"'   # 목록에서 처리 완료 글을 흐리게(2026-12-07). '.done' 은 저장 알림 줄이 쓰고 있어 다른 이름
ICON_REPLY = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
              'aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/></svg>')
ICON_PLUS = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true">'
             '<path d="M12 5v14M5 12h14"/></svg>')
ICON_NOTE = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
             'aria-hidden="true"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="m9 14 2 2 4-4"/></svg>')
ICON_ARROW = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
              'aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>')
ICON_FLAG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
             'aria-hidden="true"><path d="M5 21V4h11l-1.5 4L16 12H5"/></svg>')


ICON_NEWTAB = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
               'aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>')
# 사이트 메뉴(2026-12-08 사용자 결정): 왼쪽은 메인 페이지 구역 순서대로 누구나 보는 메뉴, 오른쪽 열쇠 '연구실 전용'은
# 연구실 첫 화면(/lab)으로 가는 링크다(2026-12-09 사용자 결정: 펼침 목록을 없앴다, 목적지는 /lab 목록에서 고른다).
# 주소 안내는 메인 아래쪽에만 둔다.
PUBLIC_MENU = (("/#programs", "프로그램 안내", "programs"), ("/#download", "다운로드", "download"),
               ("/#updates", "업데이트 안내", "updates"), ("/#events", "일정", "events"),   # 일정(계획 86, 2026-12-10)
               ("/board", "사용자 게시판", "board"))
# 관리자 전용(연구실 첫 화면의 '관리자 전용' 구역): 문제 해결 사례는 LogBook 관리자(is_admin), 사용 통계는 WorkBench 관리자(wb_admin) — 각 화면의 관문과 같은 기준
ADMIN_MENU = (("/cases", "문제 해결 사례", "현장 문제를 해석으로 푼 기록", "is_admin"),
              ("/insights", "사용 통계", "WorkBench 와 LogBook 사용 현황", "wb_admin"),
              ("/notes", "업데이트 안내 쓰기", "WorkBench 와 LogBook 안내를 직접 씀", "wb_admin"))   # 계획 88
ICON_KEY = ('<svg class="lock" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>')

def admin_items(user: dict | None) -> list[tuple[str, str, str]]:
    """그 사람이 볼 수 있는 관리자 전용 화면(주소, 이름, 설명). 연구실 전용 첫 화면의 관리자 칸이 쓴다."""
    if not user:
        return []
    return [(href, label, desc) for href, label, desc, key in ADMIN_MENU if user.get(key)]


def site_nav(user: dict | None, here: str = "") -> str:
    """Hi-TESS 모든 화면 맨 위 메뉴(2026-12-08 사용자 요청: 화면마다 메뉴가 달라 길이 끊겼다).
    연구실 운영 앱(frontend/src/labops/SiteBar.jsx)에도 같은 메뉴가 있다 — 항목을 바꾸면 같이 고친다."""
    current = {"/board": "/board", "/lbupdates": "/#updates", "/notes": "/#updates", "/events": "/#events"}.get(here, "")
    cur_attr = ' aria-current="page"'
    links = "".join(f'<a class="sn-a" href="{href}" data-sec="{sec}"{cur_attr if href == current else ""}>{label}</a>'
                    for href, label, sec in PUBLIC_MENU)
    if user is not None and not user.get("lab_member"):     # 확인했는데 연구실 밖: 눌러도 막히는 길이라 열쇠를 숨긴다
        return f'<nav class="sitenav" aria-label="Hi-TESS">{links}</nav>'
    # 연구실 사람과 누군지 모르는 사람(쿠키 없음) 모두 /lab 링크. 모르는 사람은 거기서 Windows 계정 확인으로 간다
    on = " on" if here == "/lab" or here.startswith("/lab/") or here.startswith("/cases") or here == "/insights" else ""
    cur = cur_attr if here == "/lab" else ""
    key = f'<div class="sn-dd"><a class="sn-a sn-key{on}" href="/lab"{cur}>{ICON_KEY}연구실 전용</a></div>'
    return f'<nav class="sitenav" aria-label="Hi-TESS">{links}{key}</nav>'


def shell(title: str, body: str, font: str = "", here: str = "", user: dict | None = None, narrow: bool = False,
          script: str = "", main_class: str = "") -> bytes:
    me = ""
    if user and user.get("name"):
        dept = f'<span class="dept">{esc(str(user.get("department") or ""))}</span>' if user.get("department") else ""
        dev = '<span class="dev">관리자</span>' if user.get("is_admin") else ""   # LogBook 관리자 등급과 같은 말(2026-12-03)
        me = (f'<div class="me"><b>{esc(str(user["name"]))}</b>{dept}{dev}'
              f'<a href="/lab/logout" title="소속이나 등급이 바뀌었으면 Windows 계정으로 다시 확인합니다">다시 확인</a></div>')
    page = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} - Hi-TESS</title><link rel="icon" href="/favicon.png" type="image/png"><meta name="robots" content="noindex">
<style>{font}{STYLE}</style></head><body>
<a class="skip" href="#main">본문으로 건너뛰기</a>
<header class="bar"><div class="in"><a class="home" href="/"><img src="/mark.png" alt="" width="26" height="26">Hi-TESS</a>
{site_nav(user, here)}{me}</div></header>
<main id="main" tabindex="-1"{f' class="{main_class}"' if main_class else (' class="narrow"' if narrow else "")}>{body}</main>{script}
</body></html>"""
    return page.encode("utf-8")


def message(title: str, text: str, user: dict | None = None, font: str = "", ok: bool = False, action: str = "") -> bytes:
    cls = "msg ok" if ok else "msg"
    body = f'<h1>{esc(title)}</h1><p class="{cls}">{esc(text)}</p>{action}<p class="back"><a href="/">Hi-TESS 첫 화면으로</a></p>'
    return shell(title, body, font, user=user, narrow=True)


def status_badge(status: str) -> str:
    return f'<span class="st {STATUS_CLASS.get(status, "s4")}"><i aria-hidden="true"></i>{esc(status)}</span>'


def with_ro(word: str) -> str:
    """'완료' → '완료로', '검토 중' → '검토 중으로'. 받침(ㄹ 제외)이 있으면 '으로'. '(으)로' 를 화면에 쓰지 않으려고."""
    last = (word or "").strip()[-1:]
    if "가" <= last <= "힣":
        jong = (ord(last) - 0xAC00) % 28
        return f"{word}{'으로' if jong not in (0, 8) else '로'}"
    return f"{word}(으)로"


def _short(stamp: str | None) -> str:
    """'2026-11-30 15:10' → '11-30 15:10'(올해면), 아니면 날짜만."""
    stamp = stamp or ""
    return stamp[5:] if stamp[:4] == __import__("time").strftime("%Y") else stamp[:10]


def _board_url(status: str = "", mine: bool = False, q: str = "", wait: bool = False) -> str:
    query = urlencode([(k, v) for k, v in (("status", status), ("wait", "1" if wait else ""), ("mine", "1" if mine else ""), ("q", q)) if v])
    return "/board" + (f"?{query}" if query else "")


MAIL_REASON = {
    "auth": "Hi-TESS 메일 계정 로그인이 거부됐습니다(암호 만료나 계정 잠김).",
    "net": "메일 서버(exmail.hd.com)에 닿지 못했습니다.",
    "http": "메일 서버가 요청을 받지 않았습니다.",
    "ews": "메일 서버가 메일을 거절했습니다.",
    "setup": "메일을 보낼 준비가 안 됐습니다(pywin32).",
    "error": "알 수 없는 오류로 보내지 못했습니다.",
}


def mail_state(mail: dict | None, quiet: bool = True) -> str:
    """관리자에게만: 게시판 메일 알림이 도는지(2026-12-03). 문제가 있으면 눈에 띄는 경고, 정상이면 quiet 일 때만 작은 한 줄."""
    if not mail:
        return ""
    state = mail.get("state")
    stamp = lambda s: _short(str(s or "")[:16]) if s else ""  # noqa: E731
    if state in ("blocked", "failing"):
        fail = mail.get("last_fail") or {}
        kind = str(fail.get("kind") or "error")
        head = "메일 알림이 멈췄습니다" if state == "blocked" else "최근 메일 알림을 보내지 못했습니다"
        what = f'<span class="when">{esc(stamp(fail.get("at")))}</span>, {MAIL_REASON.get(kind, MAIL_REASON["error"])}'
        lost = f' 그 뒤 못 보낸 알림 {int(mail.get("missed") or 0)}건.' if mail.get("missed") else ""
        if kind == "auth":
            fix = ("145 의 <code>backend\\.env</code> 에서 <code>HITESS_MAIL_PASSWORD</code> 를 새 암호로 바꾸고 Server Manager 에서 Portal 을 "
                   "다시 시작하세요. 다시 시작하면 1분 안에 점검하고 이 안내가 사라집니다.")
        else:
            fix = ("다음 알림이 나가거나 정기 점검(12시간마다)이 성공하면 이 안내는 사라집니다. "
                   "기록은 145 <code>backend\\logs\\portal\\mail.log</code>.")
        last = f' 마지막으로 보낸 때 <span class="when">{esc(stamp(mail.get("last_ok")))}</span>.' if mail.get("last_ok") else ""
        return (f'<div class="mailwarn" role="alert"><b>{head}</b><p>{what}{lost}{last}</p><p class="fix">{fix}</p></div>')
    if not quiet:
        return ""
    if state == "off":
        return ('<p class="mailstate off"><i aria-hidden="true"></i>메일 알림 꺼짐: 145 <code>backend\\.env</code> 에 '
                '<code>HITESS_MAIL_USER</code>, <code>HITESS_MAIL_PASSWORD</code> 가 없습니다.</p>')
    bits = ["메일 알림 정상"]
    if mail.get("last_ok"):
        bits.append(f'마지막 보냄 <span class="when">{esc(stamp(mail["last_ok"]))}</span>')
    check = mail.get("last_check") or {}
    if check.get("ok"):
        bits.append(f'로그인 점검 <span class="when">{esc(stamp(check.get("at")))}</span>')
    return f'<p class="mailstate"><i aria-hidden="true"></i>{", ".join(bits)}<span class="sr">(관리자에게만 보입니다)</span></p>'


def board_list(rows: list[dict], user: dict, font: str = "", counts: dict | None = None, status: str = "", mine: bool = False,
               q: str = "", mail: dict | None = None, wait: bool = False, note: str = "", mine_count: int | None = None) -> bytes:
    counts = counts or {}
    tabs = [("", "전체", counts.get("all", len(rows)))] + [(s, s, counts.get(s, 0)) for s in board_mod.STATUSES]
    seg = "".join(f'<a href="{esc(_board_url(key, mine, q))}"{" aria-current=page" if key == status and not wait else ""}>{esc(label)}<span>{n}</span></a>'
                  for key, label, n in tabs)
    if user.get("is_admin"):               # 답변 기다림(관리자만, 2026-12-03): 마지막 대화가 Hi-TESS 것이 아닌 글
        seg = (f'<a class="wait" href="{esc(_board_url("", mine, q, wait=True))}"{" aria-current=page" if wait else ""} '
               f'title="마지막 대화가 Hi-TESS 답변이 아닌 요청">답변 기다림<span>{counts.get("waiting", 0)}</span></a>') + seg
    # 내 요청(일반 사용자, 2026-12-11): 체크박스 대신 탭 줄 맨 앞에. 다시 누르면 풀린다. 상태 탭과 겹쳐 쓴다(내 요청 중 완료 등)
    my_tab = not user.get("is_admin") and mine_count is not None
    if my_tab:
        seg = (f'<a class="mytab" href="{esc(_board_url(status, not mine, q))}"{" aria-current=true" if mine else ""} '
               f'title="{"다시 누르면 모든 요청" if mine else "내가 올린 요청만"}">내 요청<span>{int(mine_count or 0)}</span></a>') + seg
    hidden = (f"<input type=hidden name=status value={esc(status)!r}>" if status else "") + ("<input type=hidden name=wait value=1>" if wait else "")
    if my_tab:
        hidden += "<input type=hidden name=mine value=1>" if mine else ""
        mine_box = ""
    else:
        mine_box = f'<label class="mine"><input type="checkbox" name="mine" value="1"{" checked" if mine else ""} onchange="this.form.submit()">내 요청만</label>'
    tools = (f'<div class="tools"><nav class="seg" aria-label="상태로 거르기">{seg}</nav>'
             f'<form class="find" method="get" action="/board" role="search">'
             f'{hidden}'
             f'{mine_box}'
             f'<label class="sr" for="board-q">제목과 내용에서 찾기</label>'
             f'<input id="board-q" type="search" name="q" value="{esc(q)}" placeholder="제목과 내용에서 찾기">'
             f'<button class="btn sub" type="submit">찾기</button></form></div>')
    items = []
    for r in rows:
        last = ""
        if r.get("last_reply_at"):
            mark = f'<span class="devmark">{esc(board_mod.ANSWER_NAME)} 답변</span>' if r.get("last_dev") else '<span class="who">덧붙임</span>'
            last = f'{mark}<span>{esc(_short(r["last_reply_at"]))}</span>'
        last = f'<span class="last">{last}</span>' if last else ""
        same = f'<span class="same">같은 문제 {int(r["votes"])}명</span>' if r.get("votes") else ""
        if user.get("is_admin") and r.get("has_draft"):     # 답변 초안이 기다리는 글(계획 85, 관리자 목록에만)
            same += '<span class="draftmark" title="Claude 답변 초안이 저장돼 있습니다">초안</span>'
        same += '<span class="shipmark">업데이트 안내 있음</span>' if r.get("notes") else ""
        items.append(
            f'<li{CLOSED_ITEM if r["status"] == board_mod.DONE_STATUS else ""}><a class="req" href="/board/{r["id"]}">{status_badge(r["status"])}'
            f'<span><span class="req-title">{esc(r["title"])}</span><span class="meta"><span class="no">#{r["id"]}</span>'
            f'<span>{esc(r["target"])}</span><span>{esc(r["author_name"] or "")} {esc(r.get("author_department") or "")}</span>'
            f'<span class="d">{esc(_short(r["created_at"]))}</span>'
            f'{same}</span></span>'
            f'<span class="side-info"><span class="cnt" title="답변 {r.get("reply_count", 0)}개">{ICON_REPLY}{r.get("reply_count", 0)}'
            f'<span class="sr">개 답변</span></span>{last}</span></a></li>')
    filtered = bool(status or mine or q or wait)
    found = ""
    if q:                                  # 찾는 중에는 몇 건인지와 풀기를 목록 바로 위에(탭 숫자도 찾은 것 기준)
        found = (f'<p class="found" role="status"><span>\'<b>{esc(q)}</b>\' 찾은 요청 <b>{len(items)}</b>건</span>'
                 f'<a href="{esc(_board_url(status, mine, "", wait))}">찾기 지우기</a></p>')
    if items:
        listing = f'<ol class="reqs">{"".join(items)}</ol>'
    elif filtered:
        listing = (f'<div class="empty"><b>조건에 맞는 요청이 없습니다</b>거르기를 풀면 모든 요청이 보입니다.'
                   f'<br><a class="btn sub" href="/board">거르기 풀기</a></div>')
    else:
        listing = (f'<div class="empty"><b>아직 등록된 요청이 없습니다</b>WorkBench 나 LogBook 을 쓰다 막힌 곳, 바라는 기능을 처음으로 남겨 주세요.'
                   f'<br><a class="btn" href="/board/new">{ICON_PLUS}요청 등록</a></div>')
    flash = f'<p class="done" role="status">{esc(note)}</p>' if note else ""
    # 관리자만 보는 메일 상태(정상일 때)와 접속 통계는 목록 아래로(2026-12-11, 머리는 사용자가 볼 것만). 멈춤 경고는 그대로 위에
    foot = ""
    if user.get("is_admin"):
        quiet = mail_state(mail) if (mail or {}).get("state") in ("ok", "off") else ""
        foot = f'<div class="list-foot">{quiet}<p class="mailstate"><a href="/stats">접속 통계 보기</a></p></div>'
    body = (f'<div class="page-head"><div><h1>사용자 게시판</h1>'
            f'<p class="lead">오류와 바라는 기능을 남기면 {esc(board_mod.ANSWER_NAME)}가 답변하고 처리 상태를 적습니다.</p>'
            f'</div>'
            f'<a class="btn" href="/board/new">{ICON_PLUS}요청 등록</a></div>{flash}{mail_state(mail, quiet=False)}{tools}{found}{listing}{foot}')
    return shell("사용자 게시판", body, font, "/board", user)


ICON_IMAGE = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
              'aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/></svg>')
ICON_X = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true">'
          '<path d="M6 6l12 12M18 6 6 18"/></svg>')
ICON_TRASH = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
              'aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg>')
ICON_MAIL = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
             'aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m4 7 8 6 8-6"/></svg>')


def _initial(name: str) -> str:
    name = (name or "").strip()
    return name[:1] or "?"


ICON_EDIT = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
             'aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16v4zM13.5 6.5l4 4"/></svg>')


def _cc_names(cc) -> str:
    return ", ".join(esc(p.get("name") or p.get("employee_id") or p.get("email") or "") + (f'({esc(p["department"])})' if p.get("department") else "")
                     for p in cc or [])


def _squeeze_blank_lines(text: str) -> str:
    """빈 줄(공백만 있는 줄 포함)이 여러 개 이어지면 하나만 남긴다. 줄 단위로 한 번만 훑는다(정규식은 긴 공백에서 제곱 시간, Codex 지적)."""
    out, blank = [], 0
    for line in text.replace("\r\n", "\n").split("\n"):
        blank = blank + 1 if not line.strip(" \t") else 0
        if blank <= 1:
            out.append(line)
    return "\n".join(out)


def _post_block(name: str, dept: str, stamp: str, content: str, role: str, dev: bool, pics: list[dict] | None = None,
                remove: str = "", edit: str = "", edited: str = "", real: str = "", cc=None) -> str:
    """대화 한 칸: 왼쪽 동그라미(이름 첫 글자, Hi-TESS 는 네이비)와 글 상자. 동그라미들은 세로선(.turns::before)으로 이어진다.
    edit = 고치기 주소(남긴 사람에게만), edited = 고친 때, real = Hi-TESS 답변의 실제 답변자(관리자 화면에만)."""
    who = f'<b>{esc(name)}</b>' + (f'<span class="dept">{esc(dept)}</span>' if dept else "")
    if real:
        who += f'<span class="real" title="실제 답변자, 관리자에게만 보입니다">({esc(real)})</span>'
    tag = f'<span class="role{" dev" if dev else ""}">{esc(role)}</span>' if role else ""
    mark = f'<span class="edited" title="고친 때 {esc(edited)}">고침</span>' if edited else ""
    shown = _squeeze_blank_lines(content or "")   # 연속 빈 줄은 하나로(화면만, 저장 글은 그대로, 2026-12-11)
    text = f'<div class="body">{board_mod.link_html(shown)}</div>' if content else ""   # 주소는 링크로(2026-12-09)
    docs = [p for p in pics or [] if not board_mod.is_image(p.get("mime", ""))]
    pics = [p for p in pics or [] if board_mod.is_image(p.get("mime", ""))]
    shots = ""
    if pics:
        shots = f'<div class="shots{" one" if len(pics) == 1 else ""}">' + "".join(
            f'<a href="/board/files/{int(p["id"])}" target="_blank" rel="noopener" title="원래 크기로 보기">'
            f'<img src="/board/files/{int(p["id"])}" alt="{esc(p.get("name") or "붙인 그림")}" loading="lazy"></a>' for p in pics) + "</div>"
    shots += _file_list(docs)
    rm = ""
    if remove:                             # 답변 하나 지우기: 접힌 확인을 거친다(글 지우기와 같은 방식)
        rm = (f'<details class="rm"><summary title="이 답변 지우기" aria-label="이 답변 지우기">{ICON_TRASH}</summary>'
              f'<form class="rm-ask" method="post" action="{esc(remove)}"><span>이 답변을 지울까요? 붙인 그림과 파일도 함께 사라집니다.</span>'
              f'<button class="btn danger" type="submit">지우기</button></form></details>')
    ed = f'<a class="ed" href="{esc(edit)}" title="고치기" aria-label="이 글 고치기">{ICON_EDIT}</a>' if edit else ""
    cls = ("post" + (" dev" if dev else "") + (" can-rm" if rm else "") + (" can-ed" if ed else ""))
    # 참조로 메일을 함께 받은 사람(2026-12-09, 관리자 화면에만)
    ccl = (f'<p class="cc-note" title="관리자에게만 보입니다">{ICON_MAIL}참조 메일 {_cc_names(cc)}</p>') if cc else ""
    return (f'<div class="turn{" dev" if dev else ""}"><span class="av" aria-hidden="true">{esc(_initial(name))}</span>'
            f'<article class="{cls}"><header>{who}{tag}{mark}<time>{esc(stamp)}</time></header>'
            f'{ed}{rm}{text}{shots}{ccl}</article></div>')


def _size(n: int) -> str:
    return f"{n / 1048576:.1f}MB" if n >= 1048576 else f"{max(1, round(n / 1024))}KB"


def _file_list(docs: list[dict]) -> str:
    """글 안의 PDF, CSV 줄(2026-12-11). PDF 는 누르면 화면 위 창(PDF_SCRIPT)으로 열리고, 스크립트가 없거나 Ctrl 을 누르면 새 탭.
    CSV 는 받기(서버가 attachment 로 낸다)."""
    if not docs:
        return ""
    rows = ""
    for p in docs:
        pdf = p.get("mime") == "application/pdf"
        kind = "pdf" if pdf else "csv"
        name = p.get("name") or ("붙인 PDF" if pdf else "붙인 CSV")
        attrs = (f' data-pdf data-name="{esc(name)}" target="_blank" rel="noopener" title="눌러서 바로 보기"' if pdf
                 else ' download title="내려받기"')
        rows += (f'<li><a href="/board/files/{int(p["id"])}"{attrs}><span class="ftype {kind}">{kind.upper()}</span>'
                 f'<span class="fname">{esc(name)}</span><span class="fmeta">{_size(int(p.get("size") or 0))}'
                 f'{"" if pdf else ", 받기"}</span></a></li>')
    return f'<ul class="files" aria-label="붙인 파일">{rows}</ul>'


PDF_DIALOG = ('<dialog class="pdfv" id="pdfv" aria-labelledby="pdfv-title"><div class="pv-head"><h2 id="pdfv-title"></h2>'
              '<a class="btn ghost" id="pdfv-tab" target="_blank" rel="noopener">새 탭에서 열기</a>'
              '<a class="btn ghost" id="pdfv-down">내려받기</a>'
              '<button class="btn ghost pv-x" type="button" aria-label="닫기" title="닫기 (Esc)" autofocus>__ICON_X__</button></div>'
              '<iframe title="PDF 보기"></iframe></dialog>')

# PDF 를 누르면 화면 위 창으로(2026-12-11 사용자 요청). Ctrl, Shift, 가운데 단추는 브라우저 기본(새 탭)대로 둔다. 닫으면 iframe 을 비운다
PDF_SCRIPT = """<script>
(function () {
  var d = document.getElementById('pdfv');
  if (!d || !d.showModal) return;
  var frame = d.querySelector('iframe'), title = d.querySelector('#pdfv-title'), tab = d.querySelector('#pdfv-tab'), down = d.querySelector('#pdfv-down');
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[data-pdf]');
    if (!a || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    title.textContent = a.getAttribute('data-name') || 'PDF';
    tab.href = a.href; down.href = a.href + '?download=1';
    frame.src = a.href;
    d.showModal();
  });
  d.querySelector('.pv-x').addEventListener('click', function () { d.close(); });
  d.addEventListener('click', function (e) { if (e.target === d) d.close(); });   // 바깥 어두운 곳을 누르면 닫기
  d.addEventListener('close', function () { frame.src = 'about:blank'; });
})();
</script>"""


def _person_key(p: dict) -> str:
    return str(p.get("employee_id") or p.get("email") or "")


def _picker(uid: str, field: str, label: str, people: list[dict], max_n: int, hint: str, placeholder: str, email: bool = False) -> str:
    """사람 고르기 칸(2026-12-09): Hi-TESS 회원을 이름, 부서, 사번으로 찾아 칩으로 고른다. 고른 값은 숨은 칸 field 에 쉼표로.
    email 이면 회원이 아닌 사람의 메일 주소를 그대로 적어 넣을 수 있다(칩에 사번 대신 주소). 찾기와 고르기는 COMPOSER_SCRIPT 의 [data-cc] 가 맡는다."""
    def chip(p: dict) -> str:
        key = _person_key(p)
        name = p.get("name") or key
        sub = p.get("department") or ""
        kind = ' class="mail"' if p.get("email") else ""
        return (f'<li data-id="{esc(key)}"{kind}><span>{esc(name)}'
                + ('<small>' + esc(sub) + '</small>' if sub and not p.get("email") else "") + '</span>'
                + f'<button type="button" aria-label="{esc(name)} 빼기" title="빼기">{ICON_X}</button></li>')
    chips = "".join(chip(p) for p in people)
    return (f'<div class="cc" data-cc data-max="{max_n}"{" data-email" if email else ""} data-ph="{esc(placeholder)}">'
            f'<label class="cc-label" for="{uid}">{esc(label)}</label>'
            f'<div class="cc-box"><ul class="cc-chips" aria-label="{esc(label)}로 고른 사람">{chips}</ul>'
            f'<input id="{uid}" class="cc-input" type="text" autocomplete="off" placeholder="{esc(placeholder)}" maxlength="254" role="combobox" '
            f'aria-expanded="false" aria-controls="{uid}-list" aria-autocomplete="list" aria-describedby="{uid}-hint"></div>'
            f'<ul class="cc-list" id="{uid}-list" role="listbox" aria-label="찾은 회원" hidden></ul>'
            f'<input type="hidden" name="{field}" value="{esc(",".join(_person_key(p) for p in people))}">'
            f'<p class="hint" id="{uid}-hint">{hint}</p></div>')


def _cc_field(cc: list[dict], mine: bool) -> str:
    """관리자 답변 칸의 '참조'(2026-12-09): 회원은 찾아 고르고, 회원이 아니면 메일 주소를 적는다. 처음에는 이 글에서 마지막으로 보낸 참조로 채운다."""
    who = "작성자에게 가는 답변 메일을 참조로 함께"   # 내 글이어도 작성자(나)에게 간다(2026-12-09)
    return _picker("cc-input", "cc", "참조", cc, board_mod.CC_MAX,
                   f"{who} 받습니다. 회원이 아니면 메일 주소를 그대로 적고 Enter. {board_mod.CC_MAX}명까지.",
                   "이름, 부서, 사번으로 찾기 또는 메일 주소", email=True)


def _author_field(person: dict | None) -> str:
    """새 글의 '작성자'(관리자만, 2026-12-09): 메일로 받은 문의를 그 사람 이름으로 대신 올린다. 비우면 내 이름."""
    return _picker("author-input", "author", "작성자", [person] if person else [], 1,
                   "메일로 받은 문의를 대신 올릴 때 그 사람(Hi-TESS 회원)을 고릅니다. 비우면 내 이름으로 올라갑니다. "
                   "답변 메일은 고른 사람에게 갑니다.", "비우면 내 이름, 대신 올릴 때 이름으로 찾기")



IMAGE_ACCEPT = "image/png,image/jpeg,image/gif,image/webp,application/pdf,.pdf,.csv,text/csv"   # PDF, CSV 는 2026-12-11


def _pick_button(uid: str) -> str:
    """그림, PDF, CSV 고르기 단추(스크립트 없이도 됨). 붙여넣기와 끌어다 놓기, 미리보기는 data-pics 가 붙은 양식에서 COMPOSER_SCRIPT 가 맡는다."""
    mb, doc_mb = board_mod.IMAGE_MAX // (1024 * 1024), board_mod.DOC_MAX // (1024 * 1024)
    return (f'<input class="sr" type="file" id="{uid}" name="images" accept="{IMAGE_ACCEPT}" multiple>'
            f'<label class="btn ghost" for="{uid}" title="그림(PNG, JPG, GIF, WEBP) {mb}MB, PDF와 CSV {doc_mb}MB, 모두 {board_mod.IMAGES_PER_POST}개까지">'
            f'{ICON_IMAGE}그림, 파일 붙이기</label>')


PICK_LIST = '<p class="pics-err" role="alert"></p><ul class="thumbs" aria-label="붙인 그림과 파일"></ul>'


COMPOSER_SCRIPT = """<script>
document.querySelectorAll('textarea[data-submit]').forEach(function (ta) {
  // 글 길이만큼 칸을 키운다(화면 높이의 70%까지, 2026-12-09: 초안이 든 답변 칸이 좁다는 사용자 지적). 손으로 늘린 높이보다 줄이지는 않는다
  function fit() {
    if (!ta.offsetParent) return;
    var keep = ta.offsetHeight; ta.style.height = 'auto';
    ta.style.height = Math.max(keep, Math.min(ta.scrollHeight + 2, Math.round(window.innerHeight * 0.7))) + 'px';
  }
  ta.addEventListener('input', fit); fit();
  ta.addEventListener('keydown', function (e) {   // Ctrl+Enter 로 등록(한글 조합 중에는 무시)
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing) { e.preventDefault(); ta.form.requestSubmit(); }
  });
});
// 내용과 붙인 파일이 없고 다른 상태를 골랐으면 등록 단추를 '상태만 바꾸기'로(2026-12-11).
// 파일만 붙여도 답변이 생기고 메일이 가므로 붙인 목록(.thumbs)이 바뀔 때도 다시 맞춘다(Codex 지적)
document.querySelectorAll('.state-pick').forEach(function (g) {
  var f = g.closest('form'), ta = f.querySelector('textarea'), b = f.querySelector('button[type=submit]'), list = f.querySelector('.thumbs');
  function sync() {
    var on = f.querySelector('input[name=status]:checked'), files = list ? list.children.length : 0;
    b.textContent = (!ta.value.trim() && !files && on && on.value !== g.dataset.now) ? '상태만 바꾸기' : b.dataset.label;
  }
  g.addEventListener('change', sync); ta.addEventListener('input', sync);
  if (list && window.MutationObserver) new MutationObserver(sync).observe(list, { childList: true });
  sync();
});
document.querySelectorAll('form[data-once]').forEach(function (f) {
  f.addEventListener('submit', function () { var b = f.querySelector('button[type=submit]'); if (b) { b.disabled = true; b.textContent = '보내는 중'; } });
});
// 그림 붙이기: 고르기, Ctrl+V, 끌어다 놓기를 한 목록(DataTransfer)으로 모아 file 칸에 넣는다
document.querySelectorAll('form[data-pics]').forEach(function (box) {
  var form = box, input = box.querySelector('input[type=file]'), list = box.querySelector('.thumbs'),
      err = box.querySelector('.pics-err'), MAX = __IMAGE_MAX__, DOC_MAX = __DOC_MAX__, COUNT = __IMAGES_PER_POST__,
      OK = ['image/png', 'image/jpeg', 'image/gif', 'image/webp'];
  // PDF, CSV(2026-12-11)는 확장자로 가린다(CSV 의 type 은 PC 마다 text/csv, application/vnd.ms-excel, 빈 값으로 다르다). 내용 확인은 서버가 한다
  function kind(f) { var n = (f.name || '').toLowerCase(); if (OK.indexOf(f.type) >= 0) return 'img'; if (/[.]pdf$/.test(n)) return 'pdf'; if (/[.]csv$/.test(n)) return 'csv'; return ''; }
  if (!window.DataTransfer) return;
  var dt = new DataTransfer();
  function stamp() { var d = new Date(); return ('0' + d.getHours()).slice(-2) + ('0' + d.getMinutes()).slice(-2) + ('0' + d.getSeconds()).slice(-2); }
  function add(files) {
    var msg = '';
    Array.prototype.forEach.call(files, function (f) {
      var k = kind(f);
      if (!k) { msg = '그림(PNG, JPG, GIF, WEBP), PDF, CSV 파일만 붙일 수 있습니다.'; return; }
      if (k === 'img' && f.size > MAX) { msg = '그림 한 장은 ' + Math.round(MAX / 1048576) + 'MB 까지입니다.'; return; }
      if (k !== 'img' && f.size > DOC_MAX) { msg = 'PDF, CSV 한 파일은 ' + Math.round(DOC_MAX / 1048576) + 'MB 까지입니다.'; return; }
      if (dt.files.length >= COUNT) { msg = '그림과 파일은 모두 ' + COUNT + '개까지 붙일 수 있습니다.'; return; }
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
      var li = document.createElement('li'), x = document.createElement('button'), k = kind(f), img;
      if (k === 'img') {
        img = document.createElement('img');
        img.src = URL.createObjectURL(f); img.alt = f.name; img.onload = function () { URL.revokeObjectURL(img.src); };
      } else {                     // PDF, CSV 는 종류 표시와 이름
        var t = document.createElement('span');
        t.className = 'ftype ' + k; t.textContent = k.toUpperCase();
        li.className = 'doc'; li.appendChild(t);
        img = document.createElement('span'); img.className = 'fname'; img.textContent = f.name; img.title = f.name;
      }
      x.type = 'button'; x.innerHTML = '__ICON_X__'; x.setAttribute('aria-label', f.name + ' 빼기'); x.title = '빼기';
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
// 사람 고르기(답변 참조, 새 글 작성자, 2026-12-09): Hi-TESS 회원을 찾아 고른다. 고른 사번(또는 메일 주소)은 숨은 칸에 쉼표로.
// data-email 이 붙은 칸은 회원이 아닌 사람의 메일 주소를 적고 Enter 로 넣을 수 있다
document.querySelectorAll('[data-cc]').forEach(function (box) {
  var input = box.querySelector('.cc-input'), list = box.querySelector('.cc-list'), chips = box.querySelector('.cc-chips'),
      hidden = box.querySelector('input[type=hidden]'), MAX = parseInt(box.getAttribute('data-max'), 10) || 1,
      EMAIL = box.hasAttribute('data-email'), PH = box.getAttribute('data-ph') || '',
      MAIL_RE = /^[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+([.][A-Za-z0-9-]+)*[.][A-Za-z]{2,}$/,
      timer = 0, seq = 0, rows = [], active = -1;
  box.style.setProperty('--cc-label', box.querySelector('.cc-label').offsetWidth + 'px');
  box.querySelector('.cc-box').addEventListener('click', function (e) { if (e.target === this) input.focus(); });
  function keyOf(p) { return p.employee_id || p.email; }
  function ids() { return Array.prototype.map.call(chips.children, function (li) { return li.getAttribute('data-id'); }); }
  function sync() {
    hidden.value = ids().join(',');
    var full = chips.children.length >= MAX;
    input.disabled = full;
    input.placeholder = full ? (MAX === 1 ? '' : MAX + '명까지 넣을 수 있습니다') : (chips.children.length ? '더 찾기' : PH);
  }
  function close() { list.hidden = true; list.innerHTML = ''; rows = []; active = -1; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); }
  function chip(p) {
    var li = document.createElement('li'), name = document.createElement('span'), x = document.createElement('button');
    li.setAttribute('data-id', keyOf(p));
    if (p.email) li.className = 'mail';
    name.textContent = p.name || keyOf(p);
    if (p.department) { var s = document.createElement('small'); s.textContent = p.department; name.appendChild(s); }
    x.type = 'button'; x.innerHTML = '__ICON_X__'; x.title = '빼기'; x.setAttribute('aria-label', (p.name || keyOf(p)) + ' 빼기');
    li.appendChild(name); li.appendChild(x); chips.appendChild(li);
  }
  chips.addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b) return;
    b.parentNode.remove(); sync(); input.focus();
  });
  function add(p) {
    if (ids().indexOf(keyOf(p)) < 0 && chips.children.length < MAX) chip(p);
    input.value = ''; close(); sync(); if (!input.disabled) input.focus();
  }
  function typedMail() {
    var q = input.value.trim().toLowerCase();
    return EMAIL && MAIL_RE.test(q) && ids().indexOf(q) < 0 ? q : '';
  }
  function mark(i) {
    active = i;
    Array.prototype.forEach.call(list.children, function (li, k) { li.setAttribute('aria-selected', k === i ? 'true' : 'false'); });
    if (i >= 0 && list.children[i]) { input.setAttribute('aria-activedescendant', list.children[i].id); list.children[i].scrollIntoView({ block: 'nearest' }); }
  }
  function show(found, down) {
    var have = ids(), mail = typedMail();
    rows = found.filter(function (p) { return have.indexOf(p.employee_id) < 0; });
    if (mail) rows.unshift({ email: mail });          // 회원이 아니면 적은 주소 그대로(맨 위)
    list.innerHTML = '';
    if (!rows.length) {
      var li = document.createElement('li'); li.className = 'empty';
      li.textContent = down ? '회원 목록을 불러오지 못했습니다. 잠시 뒤 다시 찾아 주세요.'
                            : (EMAIL ? '찾은 회원이 없습니다. 회원이 아니면 메일 주소를 모두 적어 주세요.' : '찾은 회원이 없습니다.');
      list.appendChild(li);
    }
    rows.forEach(function (p, i) {
      var li = document.createElement('li'), b = document.createElement('b'), eid = document.createElement('span');
      li.id = input.id + '-opt-' + i; li.setAttribute('role', 'option');
      if (p.email) {
        li.className = 'mail'; b.textContent = p.email; li.appendChild(b);
        eid.className = 'eid'; eid.textContent = '메일 주소로 넣기'; li.appendChild(eid);
      } else {
        b.textContent = p.name || p.employee_id; li.appendChild(b);
        if (p.department) { var s = document.createElement('small'); s.textContent = p.department; li.appendChild(s); }
        eid.className = 'eid'; eid.textContent = p.employee_id; li.appendChild(eid);
      }
      li.addEventListener('mousedown', function (e) { e.preventDefault(); add(rows[i]); });
      list.appendChild(li);
    });
    list.hidden = false; input.setAttribute('aria-expanded', 'true'); mark(rows.length ? 0 : -1);
  }
  input.addEventListener('input', function () {
    clearTimeout(timer);
    seq++; close();     // 검색어가 바뀌면 지난 결과를 바로 버린다(곧바로 Enter 를 눌러 지난 결과의 사람이 들어가지 않게)
    var q = input.value.trim();
    if (!q) return;
    if (q.indexOf('@') >= 0) { if (typedMail()) show([], false); return; }   // 주소를 적는 중에는 회원을 찾지 않는다
    timer = setTimeout(function () {
      var mine = ++seq;
      fetch('/board/members?q=' + encodeURIComponent(q), { credentials: 'same-origin', headers: { Accept: 'application/json' } })
        .then(function (r) { return r.ok ? r.json() : { rows: [], down: true }; })
        .catch(function () { return { rows: [], down: true }; })
        .then(function (d) { if (mine === seq && input.value.trim()) show(d.rows || [], d.down); });
    }, 200);
  });
  input.addEventListener('keydown', function (e) {
    if (e.isComposing) return;
    if (e.key === 'ArrowDown' && rows.length) { e.preventDefault(); mark((active + 1) % rows.length); }
    else if (e.key === 'ArrowUp' && rows.length) { e.preventDefault(); mark((active - 1 + rows.length) % rows.length); }
    else if (e.key === 'Enter' || (e.key === ',' && typedMail())) {    // 이 칸의 Enter 는 글을 보내지 않는다
      e.preventDefault();
      if (active >= 0) add(rows[active]); else if (typedMail()) add({ email: typedMail() });
    }
    else if (e.key === 'Escape' && !list.hidden) { e.preventDefault(); close(); }
    else if (e.key === 'Backspace' && !input.value && chips.lastElementChild) { chips.lastElementChild.remove(); sync(); }
  });
  input.addEventListener('blur', function () { setTimeout(close, 120); });
  sync();
});
</script>""".replace("__IMAGE_MAX__", str(board_mod.IMAGE_MAX)).replace("__DOC_MAX__", str(board_mod.DOC_MAX)).replace("__IMAGES_PER_POST__", str(board_mod.IMAGES_PER_POST)).replace("__ICON_X__", ICON_X)


def board_post(post: dict, user: dict, font: str = "", note: str = "", replies: list[dict] | None = None, error: str = "",
               draft: str = "", files: list[dict] | None = None, mail: dict | None = None, votes: tuple[int, bool] | None = None,
               notes: list[dict] | None = None, linker: bool = False, choices: dict | None = None, cc: list[dict] | None = None,
               pending: dict | None = None, status_pick: str = "") -> bytes:
    """status_pick = 저장 오류로 다시 그릴 때 관리자가 골랐던 처리 상태(있으면 기본값 대신 그대로 보인다)."""
    replies = replies or []
    notes = notes or []
    by_reply: dict = {}
    for f in files or []:
        by_reply.setdefault(f["reply_id"], []).append(f)
    is_dev = bool(user.get("is_admin"))
    me = user.get("employee_id")
    mine = post["author_id"] == me
    blocks = [_post_block(post["author_name"], post["author_department"], post["created_at"], post["content"], "작성자", False,
                          by_reply.get(None), edit=f'/board/{post["id"]}/edit' if mine else "", edited=post.get("edited_at") or "")]
    for r in replies:
        real = r["author_name"] if is_dev and r["is_dev"] and r.get("author_name") else ""   # 관리자에게만 실제 답변자(2026-12-03)
        if r["kind"] == "status":
            word = with_ro(r["content"])[len(r["content"]):]
            who = f' <span class="real" title="실제로 바꾼 사람, 관리자에게만 보입니다">({esc(real)})</span>' if real else ""
            if is_dev and r.get("cc"):
                who += f' <span class="real" title="관리자에게만 보입니다">참조 메일 {_cc_names(r["cc"])}</span>'
            blocks.append(f'<div class="turn ev"><span class="av" aria-hidden="true">{ICON_FLAG}</span>'
                          f'<p class="event"><span>{esc(board_mod.ANSWER_NAME)}가 처리 상태를 {status_badge(r["content"])}{word} 바꿨습니다{who}</span>'
                          f'<time>{esc(r["created_at"])}</time></p></div>')
            continue
        same = r["author_id"] == post["author_id"] and not r["is_dev"]
        role = "" if r["is_dev"] else ("작성자" if same else "")   # Hi-TESS 답변은 이름과 네이비 동그라미로 구분
        can_rm = bool(r["id"]) and (is_dev or (r["author_id"] == me and not r["is_dev"]))
        can_ed = bool(r["id"]) and r["author_id"] == me
        blocks.append(_post_block(board_mod.ANSWER_NAME if r["is_dev"] else r["author_name"], "", r["created_at"], r["content"], role,
                                  bool(r["is_dev"]), by_reply.get(r["id"]) if r["id"] else None,
                                  remove=f'/board/{post["id"]}/reply/{int(r["id"])}/delete' if can_rm else "",
                                  edit=f'/board/{post["id"]}/reply/{int(r["id"])}/edit' if can_ed else "",
                                  edited=r.get("edited_at") or "", real=real, cc=r.get("cc") if is_dev and r["is_dev"] else None))
    flash = f'<p class="done" role="status">{esc(note)}</p>' if note else ""
    err = f'<p class="err" role="alert" id="composer-error">{esc(error)}</p>' if error else ""
    focus = " autofocus" if error else ""      # 저장 오류는 답변 칸 안에 뜨므로 그 칸으로 바로 내려간다(P0, 2026-12-03)
    # 답변 초안(계획 85, 관리자만): Claude Code 명령이 넣은 초안으로 답변 칸을 채운다. 저장 오류로 다시 그릴 때는 입력한 글이 먼저다
    draft_box = ""
    if is_dev and pending and not error:
        draft = pending["content"]
        draft_box = (f'<div class="draft-note" role="note">{ICON_NOTE}<p><b>Claude 답변 초안</b>이 들어 있습니다'
                     f'<span class="hint">저장 {esc(_short(pending.get("saved_at") or ""))}</span><br>'
                     f'고치고 참조를 고른 뒤 [답변 등록]을 누르면 보냅니다. 등록 전에는 작성자에게 보이지 않습니다.</p>'
                     f'<form method="post" action="/board/{post["id"]}/draft/delete"><input type="hidden" name="draft_at" value="{esc(pending.get("saved_at") or "")}">'
                     f'<button class="btn ghost" type="submit">초안 버리기</button></form></div>')
    # 어느 초안을 보고 답변했는지(등록하면 그 판만 지운다). 저장 오류로 다시 그릴 때도 처음 본 판을 그대로 싣는다
    draft_at = f'<input type="hidden" name="draft_at" value="{esc(pending.get("saved_at") or "")}">' if is_dev and pending and pending.get("saved_at") else ""
    if is_dev or mine:
        if is_dev:
            # 접수 글에 답하면 '검토 중'을 미리 고른다(2026-12-11: 답이 달렸는데 '접수'로 남는 글이 생겼다). 다른 상태는 지금 상태 그대로
            pick = board_mod.STATUSES[1] if post["status"] == board_mod.STATUSES[0] else post["status"]
            if status_pick in board_mod.STATUSES:   # 저장 오류 뒤에는 처음 고른 상태를 지킨다(Codex 지적: 기본값으로 바뀌어 다시 내면 상태가 바뀌었다)
                pick = status_pick
            # 처리 상태는 누르는 단추(2026-12-11 사용자 요청: 드롭다운은 완료로 바꾸는 곳인지 몰랐다). 라디오라 키보드 화살표로도 고른다
            options = "".join(f'<label class="sp {STATUS_CLASS.get(s, "")}"><input type="radio" name="status" value="{esc(s)}"{" checked" if s == pick else ""}>'
                              f'<span><i aria-hidden="true"></i>{esc(s)}{"<small>지금</small>" if s == post["status"] else ""}</span></label>'
                              for s in board_mod.STATUSES)
            extra = ""
            state_row = (f'<div class="state-pick" role="radiogroup" aria-labelledby="state-label" data-now="{esc(post["status"])}">'
                         f'<span class="sp-label" id="state-label">처리 상태</span>{options}</div>')
            heading, button, ph = f"{board_mod.ANSWER_NAME} 이름으로 답변", "답변 등록", "확인한 내용, 처리 계획, 고친 판 번호를 적어 주세요."
            hint = "캡처는 Ctrl+V 로, PDF와 CSV 는 끌어다 놓거나 단추로 붙입니다. 상태만 바꿀 때는 상태를 누르고 내용 없이 [상태만 바꾸기]를 누르세요(메일은 가지 않습니다)."
        else:
            state_row = ""
            extra, heading, button, ph = "", "덧붙이기", "덧붙이기", "더 알게 된 점이나 아직 안 되는 점을 적어 주세요."
            hint = "캡처는 Ctrl+V 로, PDF와 CSV 는 끌어다 놓거나 단추로 붙입니다."
        composer = draft_box + (f'<form class="composer" method="post" action="/board/{post["id"]}/reply" enctype="multipart/form-data" data-once data-pics>{err}'
                    f'<div class="c-head"><h2 id="composer-title">{heading}</h2>{extra}</div>{state_row}'
                    f'<label class="sr" for="reply-body">{heading} 내용</label>'
                    f'<textarea id="reply-body" name="content" maxlength="{board_mod.ANSWER_MAX}" placeholder="{esc(ph)}" data-submit{focus}'
                    f'{" aria-describedby=composer-error" if error else ""}>{esc(draft)}</textarea>'
                    f'{PICK_LIST}{_cc_field(cc or [], mine) if is_dev else ""}{draft_at}'
                    f'<div class="c-foot">{_pick_button("reply-images")}<span class="hint">{hint}</span>'
                    f'<span class="keys" aria-hidden="true"><kbd>Ctrl</kbd>+<kbd>Enter</kbd></span>'
                    f'<button class="btn" type="submit" data-label="{esc(button)}">{button}</button></div></form>')
    else:
        composer = f'<p class="readonly">답변은 {esc(board_mod.ANSWER_NAME)}와 이 요청을 쓴 사람만 남길 수 있습니다. 같은 문제를 겪었다면 오른쪽 [저도 같은 문제예요]를 눌러 주세요.</p>'
    remove = ""
    if is_dev or mine:
        remove = (f'<details class="remove"><summary>{ICON_TRASH}이 요청 지우기</summary><p>지우면 목록과 이 화면에서 사라집니다. 답변도 함께 숨겨집니다.</p>'
                  f'<form method="post" action="/board/{post["id"]}/delete"><button class="btn danger" type="submit">지우기</button></form></details>')
    talk = [r for r in replies if r["kind"] == "reply"]
    last = talk[-1]["created_at"] if talk else ""
    n_votes, voted = votes or (0, False)
    if mine:   # 쓴 사람은 누를 수 없으니 0명이면 칸을 두지 않는다
        vote = (f'<div class="votes" id="votes"><p>같은 문제를 겪은 사람 <b>{n_votes}</b>명</p></div>') if n_votes else ""
    else:
        vote = (f'<div class="votes" id="votes"><p>같은 문제를 겪은 사람 <b>{n_votes}</b>명</p>'
                f'<form method="post" action="/board/{post["id"]}/vote"><button class="btn sub" type="submit" aria-pressed="{"true" if voted else "false"}">'
                f'{"같은 문제 표시 취소" if voted else "저도 같은 문제예요"}</button></form></div>')
    tool = f'<div class="tool"><a href="/board/{post["id"]}/edit">{ICON_EDIT}요청 고치기</a></div>' if mine else ""
    # 처리 상태는 답변 칸 머리의 '처리 상태' 하나로 바꾼다(2026-12-09 사용자 결정: 옆 칸과 두 곳이라 헷갈림, 옆 칸 '처리 상태' 를 뺌).
    # 상태만 바꿀 때는 답변 내용을 비우고 [답변 등록]. 서버의 only_status 는 예전 화면에서 보낸 요청을 위해 남긴다
    status_box = ""
    note_box = _note_box(post, notes, choices) if linker else ""
    facts = (f'<aside class="facts" aria-label="요청 정보"><div class="box">{status_box}<dl>'
             f'<dt>등록</dt><dd class="num">{esc(post["created_at"])}</dd>'
             f'<dt>대화</dt><dd class="num">{len(talk)}개{f"<span class=hint>마지막 {esc(_short(last))}</span>" if last else ""}</dd>'
             f'</dl>{vote}{note_box}{tool}{remove}</div></aside>')
    dept = f' {esc(post["author_department"])}' if post["author_department"] else ""
    proxy = ""
    if user.get("is_admin") and post.get("registered_by"):     # 대신 등록한 관리자(관리자 화면에만, 2026-12-09)
        proxy = f'<span class="real" title="메일 문의를 관리자가 대신 올림">{esc(post.get("registered_name") or post["registered_by"])} 대신 등록</span>'
    sub = (f'<p class="post-sub">{status_badge(post["status"])}<span class="no">#{post["id"]}</span><span>{esc(post["target"])}</span>'
           f'<span>{esc(post["author_name"])}{dept}</span>{proxy}</p>')
    body = (f'<nav class="crumb" aria-label="위치"><a href="/board">사용자 게시판</a><span aria-hidden="true">/</span><span>#{post["id"]}</span></nav>'
            f'<div class="page-head post-head"><h1>{esc(post["title"])}</h1>{sub}</div>{flash}{mail_state(mail, quiet=False)}'
            f'<div class="detail"><div class="thread"><div class="turns">{"".join(blocks)}</div>{_shipped(notes)}{composer}</div>{facts}</div>')
    return shell(post["title"], body + PDF_DIALOG.replace("__ICON_X__", ICON_X), font, "/board", user, script=COMPOSER_SCRIPT + PDF_SCRIPT)


def _shipped(notes: list[dict]) -> str:
    """요청이 반영된 업데이트 안내(누구나 본다, 계획 78). 단추는 메인 페이지 주소로 안내를 연다."""
    if not notes:
        return ""
    rows = "".join(
        f'<li><span class="app">{esc(n["app"])}</span><span class="t">{esc(n["title"])}</span>'
        f'<time datetime="{esc(n["date"])}">{esc(n["date"])}</time>'
        f'<a class="go" href="{esc(n["path"])}">업데이트 안내에서 확인{ICON_ARROW}</a></li>' for n in notes if n.get("path"))
    if not rows:
        return ""
    # 대화 아래 한 상자(2026-12-11): 예전에는 글 위에 안내마다 큰 띠가 있어 답변이 첫 화면 아래로 밀렸다
    return (f'<section class="shipped" id="notes" aria-labelledby="notes-title"><h2 id="notes-title">{ICON_NOTE}이 요청이 반영된 업데이트 안내</h2>'
            f'<ul>{rows}</ul></section>')


def _note_box(post: dict, notes: list[dict], choices: dict | None) -> str:
    """옆 칸 '업데이트 안내 연결'(지정한 사람만). 글 대상이 LogBook 이면 LogBook 안내를 위에 둔다."""
    have = {(n["source"], n["note_id"]) for n in notes}
    linked = "".join(
        f'<li><span>{esc(n["title"])}<small>{esc(n["app"])} {esc(n["date"])}</small></span>'
        f'<form method="post" action="/board/{post["id"]}/notes/remove"><input type="hidden" name="note" value="{esc(n["source"] + ":" + n["note_id"])}">'
        f'<button type="submit" aria-label="{esc(n["title"])} 연결 풀기">풀기</button></form></li>' for n in notes)
    choices = choices or {}
    order = ("lb", "wb") if post.get("target") == "LogBook" else ("wb", "lb")
    groups = ""
    for src in order:
        opts = "".join(f'<option value="{esc(src + ":" + c["id"])}">{esc(c["date"])} {esc(c["title"])}</option>'
                       for c in choices.get(src, []) if (src, c["id"]) not in have)
        if opts:
            groups += f'<optgroup label="{esc(board_mod.NOTE_SOURCES[src])} 업데이트 안내">{opts}</optgroup>'
    missing = "" if choices.get("wb") else " WorkBench 안내 목록은 지금 불러오지 못했습니다."
    if groups:
        form = (f'<form method="post" action="/board/{post["id"]}/notes" data-once><label class="sr" for="note-pick">연결할 업데이트 안내</label>'
                f'<div class="row"><select id="note-pick" name="note" required><option value="">안내 고르기</option>{groups}</select>'
                f'<button class="btn sub" type="submit">안내 연결</button></div>'
                f'<p class="hint">연결하면 대화 아래에 [업데이트 안내에서 확인] 링크가 생깁니다. 메일은 보내지 않습니다.{missing}</p></form>')
    else:
        form = f'<p class="hint">연결할 수 있는 안내가 없습니다.{missing}</p>'
    return (f'<div class="side" id="note-links"><h2>업데이트 안내 연결</h2>'
            f'{f"<ul>{linked}</ul>" if linked else ""}{form}</div>')


GUIDE = ("<ol class=guide><li><b>어느 화면</b>에서 (프로그램 이름과 버전, 호선이나 파일 이름)</li><li><b>무엇을 했을 때</b></li>"
         "<li><b>어떻게 되었는지</b> (오류 문구가 있으면 그대로)</li><li><b>어떻게 되기를 바라는지</b></li></ol>")


def _target_chips(chosen: str) -> str:
    """대상 고르기. 처음에는 아무것도 고르지 않는다(WorkBench 가 미리 골라져 LogBook 문제를 잘못 올리던 것, 2026-12-03)."""
    return "".join(f'<label><input type="radio" name="target" value="{esc(t)}"{" checked" if t == chosen else ""}{" required" if i == 0 else ""}>'
                   f'<span>{esc(t)}</span></label>' for i, t in enumerate(board_mod.TARGETS))


def board_new(user: dict, font: str = "", error: str = "", values: dict | None = None) -> bytes:
    values = values or {}
    chips = _target_chips(values.get("target") or "")
    err = f'<p class="err" role="alert">{esc(error)}</p>' if error else ""
    who = ""
    if user.get("is_admin"):          # 대신 등록(2026-12-09, 관리자만)
        person = values.get("author_person") or ({"employee_id": values["author"], "name": values["author"]} if values.get("author") else None)
        who = f'<div class="field-group author-pick">{_author_field(person)}</div>'
    body = (f'<nav class="crumb" aria-label="위치"><a href="/board">사용자 게시판</a><span aria-hidden="true">/</span><span>요청 등록</span></nav>'
            f'<h1>요청 등록</h1><p class="lead">등록하면 {esc(board_mod.ANSWER_NAME)}가 확인하고 이 글에 답변과 처리 상태를 적습니다. 답변이 달리면 메일로도 알려 드립니다.</p>'
            f'<form class="card" method="post" action="/board/new" enctype="multipart/form-data" data-once data-pics>{err}{who}'
            f'<fieldset><legend>대상</legend><div class="chips">{chips}</div></fieldset>'
            f'<label class="field">제목<input name="title" required maxlength="{board_mod.TITLE_MAX}" value="{esc(values.get("title", ""))}" '
            f'placeholder="한 줄로, 예: Model Builder 에서 CSV 오류 줄 번호가 안 나옵니다"></label>'
            f'<div class="field-group"><label class="field" for="new-body">내용</label>'
            f'<p class="hint" id="new-guide">이 네 가지를 적어 주시면 빨리 찾습니다.</p>{GUIDE}'
            f'<textarea id="new-body" name="content" required maxlength="{board_mod.CONTENT_MAX}" aria-describedby="new-guide" data-submit>'
            f'{esc(values.get("content", ""))}</textarea>{PICK_LIST}'
            f'<div class="c-foot">{_pick_button("new-images")}<span class="hint">오류 화면은 캡처해서 Ctrl+V 로 붙여 주세요. 원인을 찾는 데 가장 도움이 됩니다. 보고서 PDF와 입력 CSV 도 붙일 수 있습니다.</span></div></div>'
            f'<div class="actions"><button class="btn" type="submit">등록</button><a class="btn sub" href="/board">취소</a>'
            f'<span class="keys" aria-hidden="true"><kbd>Ctrl</kbd>+<kbd>Enter</kbd> 로 등록</span></div></form>')
    return shell("요청 등록", body, font, "/board", user, narrow=True, script=COMPOSER_SCRIPT)


def board_edit(post: dict, user: dict, font: str = "", error: str = "", values: dict | None = None, reply: dict | None = None) -> bytes:
    """고치기(2026-12-03). reply 가 있으면 그 답변이나 덧붙임의 내용만, 없으면 글의 대상과 제목과 내용. 그림은 그대로 둔다."""
    values = values or {}
    err = f'<p class="err" role="alert">{esc(error)}</p>' if error else ""
    back = f'/board/{post["id"]}'
    crumb = (f'<nav class="crumb" aria-label="위치"><a href="/board">사용자 게시판</a><span aria-hidden="true">/</span>'
             f'<a href="{back}">#{post["id"]}</a><span aria-hidden="true">/</span><span>고치기</span></nav>')
    actions = (f'<div class="actions"><button class="btn" type="submit">저장</button><a class="btn sub" href="{back}">취소</a>'
               f'<span class="keys" aria-hidden="true"><kbd>Ctrl</kbd>+<kbd>Enter</kbd> 로 저장</span></div>')
    if reply is not None:
        content = values.get("content", reply.get("content", ""))
        name = "답변" if reply.get("is_dev") else "덧붙임"
        body = (f'{crumb}<h1>{name} 고치기</h1><p class="lead">{esc(post["title"])}</p>'
                f'<form class="card" method="post" action="/board/{post["id"]}/reply/{int(reply["id"])}/edit" data-once>{err}'
                f'<label class="field" for="edit-body">내용<span class="hint">붙인 그림과 파일은 그대로 남습니다. 고친 때가 함께 보입니다.</span></label>'
                f'<textarea id="edit-body" name="content" maxlength="{board_mod.ANSWER_MAX}" data-submit autofocus>{esc(content)}</textarea>'
                f'{actions}</form>')
        return shell(f"{name} 고치기", body, font, "/board", user, narrow=True, script=COMPOSER_SCRIPT)
    v = {k: values.get(k, post.get(k, "")) for k in ("target", "title", "content")}
    body = (f'{crumb}<h1>요청 고치기</h1><p class="lead">붙인 그림과 파일은 그대로 남습니다. 고친 때가 함께 보입니다.</p>'
            f'<form class="card" method="post" action="/board/{post["id"]}/edit" data-once>{err}'
            f'<fieldset><legend>대상</legend><div class="chips">{_target_chips(v["target"])}</div></fieldset>'
            f'<label class="field">제목<input name="title" required maxlength="{board_mod.TITLE_MAX}" value="{esc(v["title"])}"></label>'
            f'<label class="field" for="edit-body">내용</label>'
            f'<textarea id="edit-body" name="content" required maxlength="{board_mod.CONTENT_MAX}" data-submit>{esc(v["content"])}</textarea>'
            f'{actions}</form>')
    return shell("요청 고치기", body, font, "/board", user, narrow=True, script=COMPOSER_SCRIPT)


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


LAB_ICON = {
    # 각 방의 작은 표식(2026-12-08 재설계: 카드 절반을 차지하던 큰 그림 대신). 선은 on-navy-muted, 민트는 한 곳만
    "ops": '<path d="M4 6h8M8 12h12M4 18h7"/><path class="m" d="M15.5 3.5v17"/>',
    "strategy": '<path d="M4 19.5h4v-4h4v-4h4v-4h4"/><circle class="mf" cx="20" cy="4.5" r="1.8"/>',
    "council": '<rect x="3.5" y="4" width="4.6" height="16" rx="1.2"/><rect class="m" x="9.7" y="4" width="4.6" height="10" rx="1.2"/>'
               '<rect x="15.9" y="4" width="4.6" height="6.5" rx="1.2"/>',
    "cases": '<rect x="3" y="5" width="18" height="14" rx="2"/><path class="mf" d="M10.2 9.2v5.6l4.8-2.8z"/>',
    "insights": '<path d="M5 20v-7M10 20V6M15 20v-10"/><path class="m" d="M20 20v-5"/>',
    "videos": '<rect x="3" y="7.5" width="14" height="12" rx="2"/><path d="M7 4.5h11a3 3 0 0 1 3 3v8"/><path class="mf" d="M8.5 10.6v5.8l4.8-2.9z"/>',
    "focus": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.6"/><circle class="mf" cx="12" cy="12" r="1.7"/>',   # 계획 90
    "notes": '<path d="M6 3.5h9l4 4v13H6z"/><path d="M9 11h7M9 14.5h7"/><path class="m" d="M9 18h4"/>',   # 계획 88
}

LOCK = ('<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>')
ARROW = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
         'aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>')

LAB_STYLE = """<style>
/* 연구실 전용(2026-12-08 재설계): 한 줄 머리 + 목록 행. 1280x720 에서도 목적지 다섯 곳이 스크롤 없이 보이게 */
main.lab{max-width:none;padding:0}
.lab .w{max-width:1120px;margin:0 auto;padding-left:32px;padding-right:32px}
.l-hero{padding:26px 0 30px;background:var(--navy-900);color:var(--on-navy)}
.l-hero ::selection{background:var(--mint);color:var(--navy-900)}
.l-hero h1{font-size:28px;line-height:1.25;letter-spacing:-.02em}
.l-hero p{margin-top:6px;color:var(--on-navy-muted);font-size:14.5px}
.l-body{padding:32px 0 64px}
.l-list{border:1px solid var(--n-200);border-radius:10px;background:var(--n-0);overflow:hidden}
.l-row{display:grid;grid-template-columns:48px minmax(0,1fr) auto 20px;align-items:center;gap:18px;padding:16px 22px;color:inherit;text-decoration:none;transition:background .15s}
.l-row+.l-row{border-top:1px solid var(--n-200)}
.l-row .tile{display:grid;place-items:center;width:48px;height:48px;border-radius:10px;background:var(--navy-900)}
.l-row .tile svg{width:22px;height:22px;fill:none;stroke:var(--on-navy-muted);stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}
.l-row .tile .m{stroke:var(--mint)}
.l-row .tile .mf{fill:var(--mint);stroke:none}
.l-row .tx{display:flex;flex-direction:column;gap:3px;min-width:0}
.l-row .tx b{font-size:16px;font-weight:600;line-height:1.4;letter-spacing:-.01em;color:var(--n-900)}
.l-row .tx>span{font-size:14px;line-height:1.55;color:var(--n-600)}
.l-row .l-st{display:inline-flex;align-items:center;gap:5px;font-size:13px;color:var(--n-500);white-space:nowrap}
.l-row .l-st .date{font-family:var(--mono);font-variant-numeric:tabular-nums}
.l-row .ar{display:grid;place-items:center;color:var(--n-500)}
.l-row .ar svg{width:18px;height:18px;transition:transform .2s ease-out}
a.l-row:hover{background:var(--n-50)}
a.l-row:hover .tx b,a.l-row:hover .ar{color:var(--brand)}
a.l-row:hover .ar svg{transform:translateX(3px)}
a.l-row:focus-visible{outline:3px solid var(--brand-ring);outline-offset:-3px}
.l-row.big{padding-top:22px;padding-bottom:22px}   /* 날마다 쓰는 곳: 표식 칸은 같게 두고(글자 시작선 맞춤) 여백과 제목만 키운다 */
.l-row.big .tx b{font-size:18px}
.l-row.locked .tile{opacity:.45}
.l-row.locked .tx b{color:var(--n-600)}
.l-row .note{display:flex;align-items:center;gap:6px;font-size:13px;color:var(--n-600)}
.l-row .note svg{flex:none}
.l-sec{display:flex;align-items:center;gap:6px;margin:32px 0 12px;font-size:14px;font-weight:600;color:var(--n-700)}
.l-sec svg{color:var(--n-500)}
@media (prefers-reduced-motion:reduce){.l-row,.l-row .ar svg{transition:none}a.l-row:hover .ar svg{transform:none}}
@media (max-width:640px){.lab .w{padding-left:18px;padding-right:18px}
  .l-row,.l-row.big{grid-template-columns:48px minmax(0,1fr) 20px;padding:14px 16px}.l-row .l-st{grid-column:2;grid-row:2}.l-row .ar{grid-column:3;grid-row:1}}
</style>"""


def _row(key: str, href: str, title: str, desc: str, status: str = "", big: bool = False, locked_note: str = "",
         new_tab: bool = False) -> str:
    """연구실 전용 목록의 한 행(표식, 이름과 설명, 상태, 화살표). 행 전체가 링크다."""
    cls = "l-row" + (" big" if big else "") + (" locked" if locked_note else "")
    tile = f'<span class="tile"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">{LAB_ICON[key]}</svg></span>'
    sub = f'<span class="note">{LOCK}{esc(locked_note)}</span>' if locked_note else f"<span>{esc(desc)}</span>"
    inner = f'{tile}<span class="tx"><b>{esc(title)}</b>{sub}</span><span class="l-st">{status}</span>'
    if locked_note:   # 들어갈 수 없는 방은 링크로 두지 않는다(누르면 막히는 길을 만들지 않게)
        return f'<div class="{cls}" aria-disabled="true">{inner}<span class="ar"></span></div>'
    if new_tab:       # 다른 서버 화면(협의체)은 새 탭으로 — Hi-TESS 탭은 그대로 남아 돌아올 곳이 있다
        return (f'<a class="{cls}" href="{href}" target="_blank" rel="noopener">{inner}'
                f'<span class="ar">{ICON_NEWTAB}<i class="sn-sr">새 탭에서 열림</i></span></a>')
    return f'<a class="{cls}" href="{href}">{inner}<span class="ar">{ARROW}</span></a>'


def lab_page(user: dict, font: str = "", council: bool = False, strategy_date: str = "", videos: str = "",
             focus_date: str | None = "") -> bytes:
    """연구실 전용 첫 화면(2026-12-08 재설계, 사용자 결정): 한 줄 머리 + 목록 행. 이름은 연구실 운영 앱 위쪽 바, ADMIN_MENU 와 같다.
    누구로 확인했는지는 위쪽 바의 이름과 소속이 보이므로 여기서 다시 말하지 않는다."""
    strat = f'갱신 <span class="date">{esc(strategy_date)}</span>' if strategy_date else "아직 서버에 없음"
    # 중점 과제(90): 갱신 날짜, 발행 전이면 '아직 서버에 없음', 파일을 못 읽으면(None) '읽을 수 없음'
    focus = (f'갱신 <span class="date">{esc(focus_date)}</span>' if focus_date else "읽을 수 없음" if focus_date is None else "아직 서버에 없음")
    rows = (_row("ops", "/lab/ops", "연구실 운영", "Teams 주간업무보고로 연구원 현황, 회의와 보고, 현업과 기술 과제를 봅니다.",
                 "Teams 주간업무보고", big=True)
            + _row("strategy", "/lab/strategy", "Hi-TESS 전략 지도", "철학부터 2030년의 모습까지 다섯 장으로 봅니다.", strat)
            + _row("focus", "/lab/focus", "중점 과제 경과", "여러 단계로 진행하는 중점 과제가 어디까지 왔는지 단계와 경과로 봅니다.", focus)   # 90
            + _row("videos", "/lab/videos", "Hi-TESS 영상", "WorkBench 의 Hi-TESS Story 영상을 브라우저에서 바로 봅니다.", esc(videos))   # 87
            + _row("council", "/lab/council", "협의체 과제 관리", "부서별 자동화 수요 과제와 진행 기록을 과제, 보드, 타임라인으로 봅니다.",
                   f"{LOCK}WorkBench 관리자", new_tab=True,
                   locked_note="" if council else "WorkBench 관리자만 들어갈 수 있습니다. 지금 계정은 WorkBench 관리자가 아닙니다."))
    # 관리자 전용(각 화면의 관문과 같은 기준, admin_items). 볼 수 있는 것이 없으면 구역째 없다
    admin_rows = {
        "/cases": _row("cases", "/cases", "문제 해결 사례", "현장 구조 문제를 해석으로 푼 과정을 원인, 영상, 전후 수치로 봅니다."),
        "/insights": _row("insights", "/insights", "사용 통계", "WorkBench 와 LogBook 사용 현황을 기간별, 부서별로 봅니다."),
        "/notes": _row("notes", "/notes", "업데이트 안내 쓰기", "WorkBench 와 LogBook 업데이트 안내를 배포 없이 직접 쓰고 고칩니다."),
    }
    admin = "".join(admin_rows[href] for href, _, _ in admin_items(user))
    admin_html = (f'<h2 class="l-sec">{LOCK}관리자 전용</h2><div class="l-list">{admin}</div>' if admin else "")
    body = (LAB_STYLE + '<header class="l-hero"><div class="w"><h1>연구실 전용</h1>'
            '<p>구조시스템연구실 구성원만 보는 공간입니다.</p></div></header>'
            f'<div class="w l-body"><div class="l-list">{rows}</div>{admin_html}</div>')
    page = shell("연구실 전용", body, font, "/lab", user)
    return page.replace(b'<main id="main" tabindex="-1">', b'<main id="main" tabindex="-1" class="lab">', 1)


def frame_page(title: str, src: str, user: dict, font: str = "", here: str = "") -> bytes:
    """다른 화면 한 장(전략 지도)을 사이트 메뉴 아래에 끼워 보인다(2026-12-08). 그 화면의 배치는 iframe 안에서 그대로 돈다."""
    body = f'<iframe src="{esc(src)}" title="{esc(title)}"></iframe>'
    return shell(title, body, font, here, user, main_class="frame")


# ── 접속 통계(/stats, 2026-12-04 재구성) ─────────────────────────────────
# 질문 넷에 답한다: 사람이 오는가(날마다 PC), 어느 문으로 가는가, 예전 주소를 정리해도 되는가, 게시판에 할 일이 있는가(관리자만).
# 큰 숫자 카드 대신 판단 문장 한 줄, 막대는 한 색(네이비), 오늘은 빗금(집계 중), 주말은 옅은 바탕, 원본 표는 접어 둔다.
STATS_STYLE = """<style>
.st-head{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:16px 32px}
.st-sum{margin-top:10px;font-size:16px;line-height:1.7;color:var(--n-700);max-width:44em}
.st-sum b{color:var(--n-900);font-weight:600}
.st-sum .num{font-family:var(--mono);font-variant-numeric:tabular-nums}
.st-sec{margin-top:40px;padding-top:28px;border-top:1px solid var(--n-200)}
.st-sec header{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:6px 24px}
.st-sec h2 + .sub,.st-sec header .sub{margin:0}
.st-sec .sub{font-size:13.5px;color:var(--n-500)}
.chart{position:relative;margin-top:22px;padding-top:22px}
.plot{position:relative;display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));align-items:end;height:180px;border-bottom:1px solid var(--n-300)}
.plot .gl{position:absolute;left:0;right:0;border-top:1px dashed var(--n-200);pointer-events:none}
.plot .gl i{position:absolute;right:0;top:-20px;font-style:normal;font-family:var(--mono);font-size:11.5px;color:var(--n-500)}
.col{position:relative;height:100%;display:flex;align-items:flex-end;justify-content:center;padding:0 1px}
.col.we{background:var(--n-50)}
.col b{display:block;width:100%;max-width:28px;min-height:0;border-radius:4px 4px 0 0;background:var(--navy-700)}
.col b.z{height:2px!important;border-radius:1px;background:var(--n-250)}
.col.today b{background:repeating-linear-gradient(135deg,var(--navy-700) 0 3px,#6E86AB 3px 6px)}
.col.before b{display:none}
.col .lbl{position:absolute;left:50%;transform:translateX(-50%);margin-bottom:4px;font-family:var(--mono);font-size:11.5px;color:var(--n-700);white-space:nowrap}
.col:hover b:not(.z){background:var(--brand-hover)}
.col[data-tip]:hover::after{content:attr(data-tip);position:absolute;bottom:calc(100% + 6px);left:50%;transform:translateX(-50%);z-index:2;
  padding:6px 9px;border-radius:6px;background:var(--n-900);color:#fff;font-size:12.5px;line-height:1.4;white-space:nowrap;box-shadow:0 4px 12px rgb(19 23 28 / .18)}
.axis{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));margin-top:6px;font-family:var(--mono);font-size:11.5px;color:var(--n-500)}
.axis span{white-space:nowrap;overflow:visible}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;margin-top:14px;font-size:12.5px;color:var(--n-600)}
.legend i{display:inline-block;width:12px;height:12px;margin-right:6px;border-radius:3px;vertical-align:-1px}
.legend .k-today{background:repeating-linear-gradient(135deg,var(--navy-700) 0 3px,#6E86AB 3px 6px)}
.legend .k-we{background:var(--n-50);box-shadow:inset 0 0 0 1px var(--n-200)}
.st-grid{display:grid;grid-template-columns:minmax(0,7fr) minmax(0,5fr);gap:0 48px}
.doors h3{margin-top:18px;font-size:12.5px;font-weight:600;color:var(--n-500)}
.doors ul{list-style:none;margin:6px 0 0;padding:0}
.doors li{display:grid;grid-template-columns:minmax(150px,13em) minmax(0,1fr) 4.5em;align-items:center;gap:14px;min-height:34px;font-size:14px}
.doors li small{display:block;font-size:12px;color:var(--n-500);line-height:1.3}
.doors .trk{height:8px;border-radius:4px;background:var(--n-100);overflow:hidden}
.doors .trk b{display:block;height:100%;border-radius:4px;background:var(--navy-700)}
.doors .v{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;color:var(--n-900)}
.doors li.zero .nm,.doors li.zero .v{color:var(--n-500)}
.judge{margin-top:18px;padding:16px 18px;border:1px solid var(--n-200);border-radius:10px;background:var(--n-0)}
.judge + .judge{margin-top:14px}
.judge h3{font-size:14px;font-weight:600;color:var(--n-800)}
.judge .verdict{display:inline-flex;align-items:center;gap:6px;height:24px;margin-top:10px;padding:0 9px;border-radius:12px;font-size:12.5px;font-weight:600}
.judge .verdict i{width:7px;height:7px;border-radius:50%;background:currentColor}
.judge .verdict.ok{background:var(--ok-subtle);color:var(--ok)}
.judge .verdict.wait{background:var(--warn-subtle);color:var(--warn)}
.judge dl{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;margin:12px 0 0;font-size:13.5px}
.judge dt{color:var(--n-500)}
.judge dd{margin:0;color:var(--n-900)}
.judge dd.num{font-family:var(--mono);font-variant-numeric:tabular-nums}
.judge p{margin-top:10px;font-size:13px;line-height:1.6;color:var(--n-600)}
.judge .go{display:inline-flex;align-items:center;gap:6px;margin-top:12px;font-size:13.5px;font-weight:600;white-space:nowrap}
.judge .go svg{width:16px;height:16px;flex:none}
.judge .stline{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.judge .stline .st span{font-family:var(--mono);font-weight:500}
details.raw{margin-top:40px;padding-top:24px;border-top:1px solid var(--n-200)}
details.raw summary{cursor:pointer;font-size:15px;font-weight:600;color:var(--n-800)}
details.raw summary span{margin-left:8px;font-size:13px;font-weight:400;color:var(--n-500)}
.tbl{margin-top:16px;overflow-x:auto;border:1px solid var(--n-200);border-radius:8px;background:var(--n-0)}
.tbl table{width:100%;border-collapse:collapse;font-size:13.5px}
.tbl caption{padding:10px 14px;text-align:left;font-size:12.5px;color:var(--n-500);caption-side:top}
.tbl th,.tbl td{padding:9px 12px;border-bottom:1px solid var(--n-200);text-align:right;white-space:nowrap}
.tbl thead th{background:var(--n-50);font-size:12.5px;font-weight:500;color:var(--n-600)}
.tbl th[scope=row],.tbl thead th:first-child,.tbl td.wd{text-align:left}
.tbl th[scope=row] .d,.tbl td.n{font-family:var(--mono);font-variant-numeric:tabular-nums}
.tbl th[scope=row]{font-weight:500;color:var(--n-700)}
.tbl td.n0{color:var(--n-400)}
.tbl tr.we th,.tbl tr.we td{background:var(--n-25)}
.tbl tr.today .now{margin-left:6px;font-size:12px;font-weight:600;color:var(--brand)}
.tbl tfoot th,.tbl tfoot td{font-weight:600;background:var(--n-50);border-bottom:0}
.notes{margin-top:28px;font-size:13px;line-height:1.7;color:var(--n-500);max-width:60em}
.notes li{margin-top:2px}
@media (max-width:1000px){.st-grid{grid-template-columns:1fr}.st-grid > section + section{margin-top:36px}}
@media (max-width:640px){.doors li{grid-template-columns:minmax(0,1fr) 4em} .doors .trk{grid-column:1 / -1;order:3}}
</style>"""


def _num(n) -> str:
    return f"{n:,}" if isinstance(n, int) else (f"{n:.1f}" if isinstance(n, float) else "-")


def stats_page(m: dict, font: str = "", board: dict | None = None, login_url: str = "", user: dict | None = None) -> bytes:
    rows, days = m["rows"], m["days"]
    seg = "".join(f'<a href="/stats{"" if d == 30 else f"?days={d}"}"{" aria-current=page" if d == days else ""}>최근 {d}일</a>' for d in (7, 30, 90))
    # 판단 문장
    if not m["first"]:
        summary = "아직 세어진 기록이 없습니다."
    else:
        last7, prev7 = m["avg_last7"], m["avg_prev7"]
        parts = []
        if last7 is not None:
            parts.append(f'지난 7일 하루 평균 <b>PC <span class="num">{_num(last7)}</span>대</b>'
                         + (f', 그 전 7일은 <span class="num">{_num(prev7)}</span>대입니다.' if prev7 is not None else "입니다. 그 전 7일은 기록이 없습니다."))
        else:
            parts.append("지난 날의 기록이 아직 없습니다.")
        parts.append(f'오늘은 <span class="num">{esc(m["clock"])}</span> 기준 <b>PC <span class="num">{m["today_visitors"]}</span>대</b>이고 아직 세는 중입니다.')
        summary = " ".join(parts)
    head = (f'<div class="st-head"><div><h1>접속 통계</h1><p class="st-sum">{summary}</p></div>'
            f'<nav class="seg" aria-label="기간">{seg}</nav></div>')
    # 날마다 들어온 PC
    peak = max(m["peak"], 1)
    first_mark = {i for i, r in enumerate(rows) if i == 0 or r["wd"] == "월" or r["today"]}
    cols, axis = [], []
    label_at = {i for i, r in enumerate(rows) if r["today"]}          # 가장 많은 날 값은 눈금 줄이 말한다
    for i, r in enumerate(rows):
        cls = "col" + (" we" if r["weekend"] else "") + (" today" if r["today"] else "") + (" before" if r["before"] else "")
        if r["before"]:
            tip = f'{r["date"][5:]}({r["wd"]}) 기록 전'
            bar = "<b></b>"
        else:
            tip = f'{r["date"][5:]}({r["wd"]}) PC {r["visitors"]}대, 메인 열람 {r["page"]:,}회' + (" (집계 중)" if r["today"] else "")
            h = round(r["visitors"] / peak * 100, 1)
            bar = f'<b style="height:{h}%"></b>' if r["visitors"] else '<b class="z"></b>'
        lbl = (f'<span class="lbl" style="bottom:{round(r["visitors"] / peak * 100, 1)}%">{r["visitors"]}</span>'
               if i in label_at and not r["before"] else "")
        cols.append(f'<div class="{cls}" data-tip="{esc(tip)}">{lbl}{bar}</div>')
        near_end = len(rows) - 1 - i < (3 if days <= 30 else 8) and not r["today"]       # 오늘 날짜 글자와 겹치지 않게
        marked = (i in first_mark) if days <= 30 else (i == 0 or r["today"] or r["date"].endswith("-01"))
        axis.append(f'<span>{r["date"][5:].replace("-", "/") if marked and not near_end else ""}</span>')
    before_note = (f' 기록은 <span class="num">{esc(m["first"])}</span> 부터 있습니다.' if m["first"] and rows[0]["before"] else "")
    aria = f'최근 {days}일 날마다 들어온 서로 다른 PC 수. 가장 많은 날 {m["peak"]}대. 자세한 숫자는 아래 날짜별 표에 있습니다.'
    chart = (f'<section class="st-sec" aria-labelledby="pc-title"><header><h2 id="pc-title">날마다 들어온 PC</h2>'
             f'<p class="sub">하루 안에서만 같은 PC 를 가려 셉니다. 기간 평균 {_num(m["avg_period"])}대.{before_note}</p></header>'
             f'<div class="chart" role="img" aria-label="{esc(aria)}" style="--n:{days}">'
             f'<div class="plot" style="--n:{days}"><span class="gl" style="bottom:100%"><i>{m["peak"]}대</i></span>{"".join(cols)}</div>'
             f'<div class="axis" aria-hidden="true">{"".join(axis)}</div></div>'
             f'<p class="legend" aria-hidden="true"><span><i class="k-today"></i>오늘(집계 중)</span><span><i class="k-we"></i>주말</span></p></section>')
    # 어느 문으로 갔나
    dmax = max(m["door_max"], 1)
    groups = ""
    for name, doors in m["groups"]:
        items = "".join(
            f'<li class="{"zero" if d["n"] == 0 else ""}"><span class="nm">{esc(d["label"])}<small>{esc(d["unit"])}</small></span>'
            f'<span class="trk" aria-hidden="true"><b style="width:{round(d["n"] / dmax * 100, 1)}%"></b></span><span class="v">{d["n"]:,}</span></li>'
            for d in doors)
        groups += f'<h3>{esc(name)}</h3><ul>{items}</ul>'
    doors = (f'<section class="doors" aria-labelledby="door-title"><header><h2 id="door-title">어느 문으로 갔나</h2>'
             f'<p class="sub">최근 {days}일 합계, 묶음 안에서 많은 순</p></header>{groups}</section>')
    # 판단 칸: 예전 주소, 게시판
    lg = m["legacy"]
    if not m["first"]:
        verdict = '<span class="verdict wait"><i></i>기록을 모으는 중</span>'
    elif lg["clear"]:
        verdict = '<span class="verdict ok"><i></i>정리해도 됩니다</span>'
    else:
        verdict = f'<span class="verdict wait"><i></i>아직 들어옵니다</span>'
    legacy = (f'<div class="judge"><h3>예전 주소(logbook.hd.com) 정리</h3>{verdict}'
              f'<dl><dt>최근 7일</dt><dd class="num">{lg["week"]:,}회</dd>'
              f'<dt>마지막으로 온 날</dt><dd class="num">{esc(lg["last"]) or "없음"}</dd>'
              f'<dt>이어서 0 인 날</dt><dd class="num">{lg["quiet"]}일</dd></dl>'
              f'<p>{lg["need"]}일 이어서 0 이면 정리해도 된다고 봅니다. 정리는 portal.json 의 legacy_hosts 와 DNS 를 함께 봅니다.</p></div>')
    if board is not None:
        c = board["counts"]
        stline = "".join(f'<span class="st {STATUS_CLASS.get(s, "s4")}"><i aria-hidden="true"></i>{esc(s)} <span>{c.get(s, 0)}</span></span>'
                         for s in board["statuses"])
        oldest = f'{board["oldest"]}일째' if board["oldest"] is not None else "없음"
        board_box = (f'<div class="judge"><h3>사용자 게시판 처리</h3>'
                     f'<dl><dt>답변 기다림</dt><dd class="num">{board["waiting"]}건</dd><dt>가장 오래 기다린 글</dt><dd class="num">{oldest}</dd>'
                     f'<dt>전체 요청</dt><dd class="num">{c.get("all", 0)}건</dd></dl><div class="stline">{stline}</div>'
                     f'<a class="go" href="/board?wait=1">답변 기다리는 글 보기{ICON_ARROW}</a></div>')
    else:
        board_box = (f'<div class="judge"><h3>사용자 게시판 처리</h3><p>관리자에게만 보입니다.'
                     f'{f" <a href={chr(34)}{esc(login_url)}{chr(34)}>Windows 계정으로 확인하기</a>" if login_url else ""}</p></div>')
    side = (f'<section aria-labelledby="judge-title"><header><h2 id="judge-title">판단할 것</h2></header>{legacy}{board_box}</section>')
    grid = f'<div class="st-sec st-grid">{doors}{side}</div>'
    # 날짜별 원본 표(접어 둠)
    columns = [("visitors", "서로 다른 PC"), ("page", "메인 페이지 열람")] + [("go:" + k, label) for k, label in m["columns"]] + [("legacy", "예전 주소")]

    def cell(r, key):
        return r["go"].get(key[3:], 0) if key.startswith("go:") else r[key]

    shown = [r for r in reversed(rows) if not r["before"]]
    body = ""
    for r in shown:
        tds = "".join(f'<td class="n{" n0" if cell(r, k) == 0 else ""}">{cell(r, k):,}</td>' for k, _ in columns)
        now = '<span class="now">집계 중</span>' if r["today"] else ""
        body += (f'<tr class="{"we" if r["weekend"] else ""}{" today" if r["today"] else ""}"><th scope="row"><span class="d">{r["date"]}</span>{now}</th>'
                 f'<td class="wd">{r["wd"]}</td>{tds}</tr>')
    if not shown:
        body = f'<tr><td colspan="{len(columns) + 2}" style="text-align:center;color:var(--n-500)">아직 기록이 없습니다.</td></tr>'
    foot = "".join((f'<td class="n">평균 {_num(m["avg_period"])}</td>' if k == "visitors" else f'<td class="n">{sum(cell(r, k) for r in shown):,}</td>')
                   for k, _ in columns)
    heads = "".join(f'<th scope="col">{esc(label)}</th>' for _, label in columns)
    table = (f'<details class="raw"><summary>날짜별 숫자<span>{len(shown)}일, 최근 날이 위</span></summary>'
             f'<div class="tbl" tabindex="0" role="region" aria-label="날짜별 숫자 표"><table><caption>최근 {days}일. 서로 다른 PC 는 날마다 따로 세므로 합계 대신 평균입니다.</caption>'
             f'<thead><tr><th scope="col">날짜</th><th scope="col">요일</th>{heads}</tr></thead><tbody>{body}</tbody>'
             f'<tfoot><tr><th scope="row">합계</th><td></td>{foot}</tr></tfoot></table></div></details>')
    notes = ('<ul class="notes"><li>hitess.hd.com 을 거쳐 간 숫자입니다. 누가 들어왔는지는 남기지 않고, IP 는 저장하지 않습니다.</li>'
             '<li>메인 페이지 열람은 새로 고칠 때마다 셉니다. 사람 수는 서로 다른 PC 로 봅니다.</li>'
             '<li>LogBook 안의 활동과 WorkBench 안의 사용은 각 프로그램에서 봅니다.</li></ul>')
    return shell("접속 통계", head + chart + grid + table + notes, font, "/stats", user, script=STATS_STYLE)
