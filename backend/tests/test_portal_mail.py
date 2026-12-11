"""게시판 알림 메일(app/portal/mailer.py, 2026-12-03). 실제 EWS 에는 붙지 않는다."""
import io

from app.portal import mailer


def _mailer(tmp_path, send, settings=None):
    return mailer.Mailer(settings or mailer.Settings(user="u@test", password="p"), send=send,
                         log_file=tmp_path / "mail.log", out=io.StringIO())


def test_settings_from_env_file_and_environ(tmp_path):
    env = tmp_path / ".env"
    env.write_text('LOGBOOK_X=1\nHITESS_MAIL_USER=VA1@bp.test\nHITESS_MAIL_PASSWORD="p w#1"\n', encoding="utf-8")
    s = mailer.load_settings(env, environ={})
    assert (s.user, s.password, s.sender, s.ews, s.auth) == ("VA1@bp.test", "p w#1", "hitess@hd.com", mailer.DEFAULT_EWS, "Negotiate")
    assert s.ready
    s = mailer.load_settings(env, environ={"HITESS_MAIL_PASSWORD": "env", "HITESS_MAIL_AUTH": "NTLM"})   # 환경 변수가 먼저
    assert (s.password, s.auth) == ("env", "NTLM")
    assert not mailer.load_settings(tmp_path / "none.env", environ={}).ready                         # 없으면 꺼짐


def test_disabled_without_password_sends_nothing(tmp_path):
    box = []
    m = _mailer(tmp_path, lambda *a: box.append(a), mailer.Settings(user="u"))
    assert not m.enabled and m.notify("s", "b") is False and box == [] and "꺼짐" in m.describe()


def test_soap_escapes_user_text():
    xml = mailer.soap_message("a <b> & c", "x\x01y </t:Body><evil/>", ["k@hd.com"]).decode("utf-8")
    assert "a &lt;b&gt; &amp; c" in xml and "xy &lt;/t:Body&gt;&lt;evil/&gt;" in xml and "\x01" not in xml
    assert 'MessageDisposition="SendAndSaveCopy"' in xml and 'BodyType="HTML"' in xml and "<t:EmailAddress>k@hd.com</t:EmailAddress>" in xml
    assert "<t:Attachments>" not in xml
    xml = mailer.soap_message("s", "b", ["k@hd.com"], [("a.png", "image/png", b"abc", "c1@x")]).decode("utf-8")
    # 스키마 순서: Subject, Body, Attachments, ToRecipients
    assert xml.index("</t:Body>") < xml.index("<t:Attachments>") < xml.index("<t:ToRecipients>")
    assert "<t:ContentId>c1@x</t:ContentId><t:IsInline>true</t:IsInline><t:Content>YWJj</t:Content>" in xml


def test_check_response():
    ok = (b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
          b'<m:CreateItemResponse xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"><m:ResponseMessages>'
          b'<m:CreateItemResponseMessage ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode></m:CreateItemResponseMessage>'
          b'</m:ResponseMessages></m:CreateItemResponse></s:Body></s:Envelope>')
    mailer.check_response(ok)
    bad = ok.replace(b'"Success"', b'"Error"').replace(b"NoError", b"ErrorInvalidRecipients")
    try:
        mailer.check_response(bad)
    except mailer.MailError as exc:
        assert exc.kind == "ews" and "ErrorInvalidRecipients" in str(exc)
    else:
        raise AssertionError("거절을 놓침")


def test_auth_failure_stops_further_sends(tmp_path):
    calls = []

    def deny(*args):
        calls.append(args)
        raise mailer.MailError("auth", "로그인 거부(401)")

    m = _mailer(tmp_path, deny)
    assert m.notify("[Hi-TESS 게시판] 새 글: 1", "b")
    m.drain()
    assert m.blocked and len(calls) == 1
    assert m.notify("[Hi-TESS 게시판] 새 글: 2", "b") is False and len(calls) == 1      # 계정이 잠기지 않게 다시 시도하지 않음
    log = (tmp_path / "mail.log").read_text(encoding="utf-8")
    assert "알림을 멈춥니다" in log and "새 글: 2" in log


def test_other_failures_keep_sending(tmp_path):
    results = iter([mailer.MailError("net", "끊김"), None])
    sent = []

    def flaky(settings, subject, body, to, attachments=()):
        err = next(results)
        if err:
            raise err
        sent.append(subject)

    m = _mailer(tmp_path, flaky)
    m.notify("a", "b")
    m.notify("c", "d")
    m.drain()
    assert sent == ["c"] and not m.blocked
    log = (tmp_path / "mail.log").read_text(encoding="utf-8")
    assert "못 보냄(net) 끊김: a" in log and "보냄(" in log


def test_mail_text_clips_long_content():
    post = {"id": 3, "title": "t", "target": "기타", "author_name": "김", "author_department": "", "created_at": "2026-12-03 10:00",
            "content": "가" * 1500 + "\n둘째 줄"}
    subject, body, att = mailer.new_post_mail(post, "http://hitess.hd.com/board/3")
    assert subject == "[Hi-TESS 게시판] 김님의 새 요청: t" and [a[3] for a in att] == [mailer.LOGO_CID]
    assert "가" * 1000 in body and "가" * 1001 not in body and "앞부분만 실었습니다" in body
    assert "<b>김</b>님이 요청을 남겼습니다" in body and "12월 3일(목) 오전 10:00" in body
    subject, body, _ = mailer.reply_mail(post, "", "덧붙임\n줄", "http://x/board/3", when="2026-12-03 13:05")
    assert subject == "[Hi-TESS 게시판] 이름 없는 사용자님의 덧붙임: t" and "덧붙임<br>줄" in body and "오후 1:05" in body


def test_image_size_and_budget():
    png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + (1920).to_bytes(4, "big") + (1080).to_bytes(4, "big")
    gif = b"GIF89a" + (300).to_bytes(2, "little") + (200).to_bytes(2, "little")
    jpg = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08" + (480).to_bytes(2, "big") + (640).to_bytes(2, "big") + b"\x03" + b"\x00" * 20
    assert mailer.image_size(png) == (1920, 1080) and mailer.image_size(gif) == (300, 200) and mailer.image_size(jpg) == (640, 480)
    assert mailer.image_size(b"nope") is None
    picked, left = mailer.pick_images([("a", "image/png", b"x" * 6), ("b", "image/png", b"x" * 6), ("c", "image/png", b"x" * 2)], budget=10)
    assert [p[0] for p in picked] == ["a", "c"] and left == 1 and len({p[3] for p in picked}) == 2
    _, body, _ = mailer.new_post_mail({"title": "t", "content": "c"}, "http://x", [("a.png", "image/png", png), ("g.gif", "image/gif", gif)])
    assert 'width="590"' in body and 'width="300"' in body                                        # 큰 그림만 줄인다


def test_retry_without_images_when_rejected(tmp_path):
    calls = []

    def send(settings, subject, body, to, attachments=()):
        calls.append((len(attachments), "싣지 못했습니다" in body))
        if attachments:
            raise mailer.MailError("ews", "EWS 거절 ErrorMessageSizeExceeded")

    m = _mailer(tmp_path, send)
    m.notify("s", "<html><body>x</body></html>", [("a.png", "image/png", b"x", "c@x")])
    m.drain()
    assert calls == [(1, False), (0, True)]
    assert "빼고 다시 보냅니다" in (tmp_path / "mail.log").read_text(encoding="utf-8")


def test_signature(tmp_path):
    cfg = tmp_path / "portal.json"
    cfg.write_text('{"contact": {"team": "구조시스템연구실", "name": "<담당>", "email": "a@hd.com", "phone": "3-1234"}}', encoding="utf-8")
    sig = mailer.signature_html("logo@x", mailer.contact_info(cfg))
    assert 'src="cid:logo@x"' in sig and "HD현대중공업 구조시스템연구실" in sig and 'href="http://hitess.hd.com/wbdownload"' in sig
    assert "담당" not in sig and "a@hd.com" not in sig and "3-1234" not in sig and "문의" not in sig   # 개인 연락처는 싣지 않음(2026-12-03)
    assert "\u00b7" not in sig                                                     # 가운뎃점 쓰지 않음
    sig = mailer.signature_html("", mailer.contact_info(tmp_path / "none.json"))  # 설정과 로고가 없어도 깨지지 않음
    assert "cid:" not in sig and "Hi-TESS" in sig and "문의" not in sig


def test_retry_keeps_logo(tmp_path):
    calls = []

    def send(settings, subject, body, to, attachments=()):
        calls.append([a[3] for a in attachments])
        if len(attachments) > 1:
            raise mailer.MailError("ews", "too big")

    m = _mailer(tmp_path, send)
    m.notify("s", "<html><body>x</body></html>", [("a.png", "image/png", b"x", "c@x"), ("l.png", "image/png", b"y", mailer.LOGO_CID)])
    m.drain()
    assert calls == [["c@x", mailer.LOGO_CID], [mailer.LOGO_CID]]


RESOLVE_OK = (b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
              b'<m:ResolveNamesResponse xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages" '
              b'xmlns:t="http://schemas.microsoft.com/exchange/services/2006/types"><m:ResponseMessages>'
              b'<m:ResolveNamesResponseMessage ResponseClass="Success"><m:ResponseCode>NoError</m:ResponseCode>'
              b'<m:ResolutionSet TotalItemsInView="1"><t:Resolution><t:Mailbox><t:Name>A1</t:Name>'
              b'<t:EmailAddress>kim@hd.com</t:EmailAddress></t:Mailbox></t:Resolution></m:ResolutionSet>'
              b'</m:ResolveNamesResponseMessage></m:ResponseMessages></m:ResolveNamesResponse></s:Body></s:Envelope>')


def test_parse_resolve():
    assert mailer.parse_resolve(RESOLVE_OK) == "kim@hd.com"
    none = RESOLVE_OK.replace(b'"Success"', b'"Error"').replace(b"NoError", b"ErrorNameResolutionNoResults")
    assert mailer.parse_resolve(none) is None
    two = RESOLVE_OK.replace(b"</t:Resolution>", b"</t:Resolution><t:Resolution><t:Mailbox><t:EmailAddress>lee@hd.com"
                                                 b"</t:EmailAddress></t:Mailbox></t:Resolution>", 1)
    assert mailer.parse_resolve(two) is None                                      # 여럿이면 아무에게도 안 보냄
    assert mailer.resolve_email(mailer.Settings(user="u", password="p"), "A1<x>") is None   # 사번 모양이 아니면 묻지도 않음


def test_author_mail_skipped_when_address_unknown(tmp_path):
    sent = []
    m = mailer.Mailer(mailer.Settings(user="u", password="p"), send=lambda s, subj, body, to, att=(): sent.append(to),
                      log_file=tmp_path / "mail.log", out=io.StringIO(), resolve=lambda s, eid: {"A1": "a1@hd.com"}.get(eid))
    m.notify("a", "<html><body>x</body></html>", to_employee="A1")
    m.notify("b", "<html><body>x</body></html>", to_employee="Z9")
    m.notify("c", "<html><body>x</body></html>")
    m.drain()
    assert sent == [["a1@hd.com"], ["hitess@hd.com"]]
    assert "Z9 의 메일 주소를 사내 주소록에서 찾지 못해" in (tmp_path / "mail.log").read_text(encoding="utf-8")


def test_answer_mail_texts():
    post = {"id": 1, "title": "검색 느림", "author_name": "김", "status": "접수"}
    s, b, _ = mailer.answer_mail(post, "권", "고쳤습니다", "http://x/board/1", old_status="접수", new_status="완료")
    assert s == "[Hi-TESS 게시판] 요청하신 글에 답변이 달렸습니다: 검색 느림" and "<b>김</b>님, 요청하신 글에 <b>Hi-TESS</b>가 답변을" in b and "<b>권</b>" not in b
    assert "답변 보기" in b and ">완료</b>" in b
    s, b, _ = mailer.answer_mail(post, "권", "", "http://x/board/1", old_status="접수", new_status="검토 중")
    assert "처리 상태가 '검토 중'(으)로 바뀌었습니다" in s and "처리 상태를 &#x27;검토 중&#x27;(으)로 바꿨습니다." in b
    assert "업데이트 안내" not in b                     # 연결된 안내가 없으면 칸도 없다


def test_answer_mail_includes_question():
    """답변 메일에 원글(제목, 작성자, 날짜, 본문)이 답변 아래에 실린다(2026-12-11). 상태 변경 메일과 관리자 사본도 같다."""
    post = {"id": 1, "title": "검색 느림", "author_name": "김", "author_department": "구조팀", "status": "접수",
            "created_at": "2026-12-03 12:46", "content": "검색이 <느립니다>\n둘째 줄 http://a.test/x"}
    _, b, _ = mailer.answer_mail(post, "권", "고쳤습니다", "http://x/board/1",
                                 notes=[{"app": "LogBook", "title": "n", "date": "", "path": "/lbupdates/n-1"}])
    assert "원래 요청 글" in b and "김님 (구조팀), 12월 3일(목) 오후 12:46" in b
    assert "검색이 &lt;느립니다&gt;<br>둘째 줄" in b and 'href="http://a.test/x"' in b
    # 요청 → Hi-TESS 답변 → 답변에서 안내한 업데이트 → [답변 보기] (2026-12-11 사용자 지시)
    assert b.index("원래 요청 글") < b.index("Hi-TESS 답변") < b.index("고쳤습니다") < b.index("답변에서 안내한 업데이트") < b.index("답변 보기")
    assert "\u00b7" not in mailer.question_html(post)
    _, b, _ = mailer.answer_mail(post, "권", "", "http://x/board/1", old_status="접수", new_status="완료", copy_of="김님께")
    assert "원래 요청 글" in b and "검색이 &lt;느립니다&gt;" in b
    long = mailer.question_html({**post, "content": "가" * (mailer.QUESTION_MAX + 5)})
    assert "원글이 길어 앞부분만" in long and "가" * (mailer.QUESTION_MAX + 1) not in long
    assert "그림만 붙인 글입니다" in mailer.question_html({**post, "content": ""})
    q = mailer.question_html(post, [{"name": "보고서 <1>.pdf", "size": 2_500_000}, {"name": "in.csv", "size": 900}])
    assert "붙인 파일: 보고서 &lt;1&gt;.pdf (2.4MB), in.csv (1KB)" in q
    assert "붙인 파일" not in mailer.question_html(post)


def test_board_file_names_keep_extension():
    """긴 이름은 본이름만 줄이고 확인한 확장자로 끝난다(Codex 검토 2026-12-11)."""
    from app.portal import board
    got = board._clean_name("x" * 116 + ".cmd.csv", "csv")
    assert got.endswith("x.cmd.csv") is False and got.endswith(".csv") and len(got) <= 120
    assert board._clean_name("보고서.PDF", "pdf") == "보고서.pdf"
    assert board._clean_name("image", "png") == "image.png" and board._clean_name("", "pdf") == "파일.pdf"
    assert board._clean_name("../../a.pdf", "pdf") == "a.pdf"
    pics = board.check_images([("y" * 200 + ".pdf", b"%PDF-1.4\n")])
    assert pics[0][0].endswith(".pdf") and len(pics[0][0]) == 120


def test_answer_copy_setting():
    from pathlib import Path
    s = mailer.load_settings(path=Path("없는.env"), environ={"HITESS_MAIL_ANSWER_COPY": " A@hd.com; bad, b@hd.com ,a@hd.com"})
    assert s.answer_copy == ("a@hd.com", "b@hd.com")
    assert mailer.load_settings(path=Path("없는.env"), environ={}).answer_copy == ()


def test_link_html_and_mail_links():
    """글 속 http(s) 주소는 링크로(2026-12-09). 뒤에 붙은 한글, 마침표, 짝 없는 괄호는 빼고, 나머지는 그대로 이스케이프."""
    from app.portal.board import link_html
    got = link_html("안내는 http://hitess.hd.com/lbupdates/a-1에서 보세요. (https://x.test/a?b=1&c=2) <b>")
    assert '<a href="http://hitess.hd.com/lbupdates/a-1" target="_blank" rel="noopener noreferrer">http://hitess.hd.com/lbupdates/a-1</a>에서' in got
    assert '(<a href="https://x.test/a?b=1&amp;c=2"' in got and "c=2</a>) &lt;b&gt;" in got
    assert link_html("끝 http://a.test/x.") .endswith("http://a.test/x</a>.")
    assert link_html("http://a.test/f(1)") .count("f(1)</a>") == 1
    assert link_html('javascript:alert(1) "http://"') == "javascript:alert(1) &quot;http://&quot;"
    post = {"id": 1, "title": "t", "author_name": "김", "status": "접수"}
    _, b, _ = mailer.answer_mail(post, "x", "주소 http://hitess.hd.com\n둘째 줄", "http://x/board/1")
    assert '<a href="http://hitess.hd.com" target="_blank" rel="noopener noreferrer" style="color:#0B5CAD;text-decoration:underline">' in b
    assert "http://hitess.hd.com</a><br>둘째 줄" in b


def test_answer_mail_note_buttons():
    """연결된 업데이트 안내는 본문 아래 칸에 '○○ 업데이트 안내 보기' 단추로(2026-12-09). 주소는 메인 페이지 절대 주소."""
    post = {"id": 1, "title": "검색 느림", "author_name": "김", "status": "접수"}
    notes = [{"app": "LogBook", "title": "검색이 빨라졌습니다", "date": "2026-12-09", "path": "/lbupdates/n-12"},
             {"app": "WorkBench", "title": "경로 없는 안내", "date": "2026-12-09", "path": ""}]
    _, b, _ = mailer.answer_mail(post, "권", "고쳤습니다", "http://x/board/1", notes=notes)
    assert "답변에서 안내한 업데이트" in b and "LogBook 업데이트 안내 보기 &amp;rarr;" not in b
    assert 'href="http://hitess.hd.com/lbupdates/n-12"' in b and "LogBook 업데이트 안내 보기 &rarr;" in b
    assert "검색이 빨라졌습니다" in b and "경로 없는 안내" not in b
    assert b.index("고쳤습니다") < b.index("답변에서 안내한 업데이트") < b.index("답변 보기")    # 답변 상자 안 끝, [답변 보기] 위(2026-12-11)
    box_end = b.index("</td></tr></table></td></tr>", b.index("고쳤습니다"))
    assert b.index("답변에서 안내한 업데이트") < box_end                         # 답변 상자 밖으로 떨어지지 않는다
    assert mailer.notes_html([{"title": "x", "path": ""}]) == ""



# ── 발송 상태와 정기 점검(2026-12-03) ──
def _status_mailer(tmp_path, send, check=lambda s: None):
    return mailer.Mailer(mailer.Settings(user="u@test", password="p"), send=send, log_file=tmp_path / "mail.log",
                         out=io.StringIO(), check=check)


def test_status_ok_after_send_and_survives_restart(tmp_path):
    m = _status_mailer(tmp_path, lambda *a: None)
    assert m.status()["state"] == "ok" and m.status()["last_ok"] == ""
    m.notify("a", "<html><body>x</body></html>")
    m.drain()
    st = m.status()
    assert st["state"] == "ok" and st["last_ok"] and st["missed"] == 0
    again = _status_mailer(tmp_path, lambda *a: None)                  # Portal 재시작
    assert again.status()["last_ok"] == st["last_ok"]
    assert mailer.Mailer(mailer.Settings(), log_file=None, out=io.StringIO()).status()["state"] == "off"


def test_status_failing_then_recovers(tmp_path, monkeypatch):
    clock = iter(f"2026-12-03 10:00:{i:02d}" for i in range(60))
    monkeypatch.setattr(mailer, "_now", lambda: next(clock))
    fail = {"on": True}

    def send(*a):
        if fail["on"]:
            raise mailer.MailError("net", "연결 실패")
    m = _status_mailer(tmp_path, send)
    m.notify("a", "<html><body>x</body></html>")
    m.drain()
    st = m.status()
    assert st["state"] == "failing" and st["last_fail"]["kind"] == "net" and st["last_fail"]["subject"] == "a" and st["missed"] == 1
    fail["on"] = False
    m.notify("b", "<html><body>x</body></html>")
    m.drain()
    assert m.status()["state"] == "ok" and m.status()["missed"] == 0


def test_auth_failure_blocks_and_counts_missed(tmp_path):
    def send(*a):
        raise mailer.MailError("auth", "로그인 거부(401)")
    m = _status_mailer(tmp_path, send)
    m.notify("a", "<html><body>x</body></html>")
    m.drain()
    m.notify("b", "<html><body>x</body></html>")                      # 멈춘 뒤 → 보내지 않고 센다
    st = m.status()
    assert st["state"] == "blocked" and st["last_fail"]["kind"] == "auth" and st["missed"] == 2


def test_check_now_detects_expired_password_without_sending(tmp_path, monkeypatch):
    clock = iter(f"2026-12-03 11:00:{i:02d}" for i in range(60))
    monkeypatch.setattr(mailer, "_now", lambda: next(clock))
    sent, calls = [], []

    def bad(settings):
        calls.append(settings.sender)
        raise mailer.MailError("auth", "로그인 거부(401)")
    m = _status_mailer(tmp_path, lambda *a: sent.append(a), check=bad)
    assert m.check_now() is False and calls == ["hitess@hd.com"] and sent == []
    st = m.status()
    assert st["state"] == "blocked" and st["last_check"]["ok"] is False and st["missed"] == 0
    assert m.check_now() is False and len(calls) == 1                 # 멈춘 뒤에는 다시 로그인하지 않는다(잠김 방지)
    good = _status_mailer(tmp_path, lambda *a: None)                   # 암호를 고치고 재시작
    assert good.status()["state"] == "failing"                         # 지난 실패가 남아 있다가
    assert good.check_now() is True and good.status()["state"] == "ok"  # 점검이 성공하면 풀린다


def test_check_login_reads_resolve_names(monkeypatch):
    seen = []
    ok = (b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
          b'<m:ResolveNamesResponse xmlns:m="http://schemas.microsoft.com/exchange/services/2006/messages"><m:ResponseMessages>'
          b'<m:ResolveNamesResponseMessage ResponseClass="Error"><m:ResponseCode>ErrorNameResolutionNoResults</m:ResponseCode>'
          b'</m:ResolveNamesResponseMessage></m:ResponseMessages></m:ResolveNamesResponse></s:Body></s:Envelope>')
    monkeypatch.setattr(mailer, "ews_call", lambda s, data: seen.append(data) or ok)
    mailer.check_login(mailer.Settings(user="u", password="p"))
    assert b"<m:UnresolvedEntry>hitess@hd.com</m:UnresolvedEntry>" in seen[0]


def test_mail_state_view():
    from app.portal import views
    assert views.mail_state(None) == ""
    ok = views.mail_state({"state": "ok", "last_ok": "2026-12-03 13:40:12", "last_check": {"at": "2026-12-03 13:00:00", "ok": True}})
    assert "메일 알림 정상" in ok and "12-03 13:40" in ok and "로그인 점검" in ok
    assert views.mail_state({"state": "ok"}, quiet=False) == ""
    warn = views.mail_state({"state": "blocked", "missed": 3, "last_ok": "2026-12-03 09:00:00",
                             "last_fail": {"at": "2026-12-03 13:40:00", "kind": "auth"}}, quiet=False)
    assert 'role="alert"' in warn and "메일 알림이 멈췄습니다" in warn and "HITESS_MAIL_PASSWORD" in warn and "3건" in warn
    assert "·" not in warn + ok
    assert "꺼짐" in views.mail_state({"state": "off"})


def test_soap_message_cc():
    """게시판 답변 참조(2026-12-09): 참조가 있으면 ToRecipients 바로 뒤에 CcRecipients, 없으면 칸이 없다."""
    xml = mailer.soap_message("s", "b", ["k@hd.com"], cc=["p@hd.com", "q&lt;@hd.com"]).decode("utf-8")
    assert "</t:ToRecipients><t:CcRecipients><t:Mailbox><t:EmailAddress>p@hd.com</t:EmailAddress></t:Mailbox>" in xml
    assert "q&amp;lt;@hd.com" in xml and "<t:CcRecipients>" in xml
    assert "CcRecipients" not in mailer.soap_message("s", "b", ["k@hd.com"]).decode("utf-8")


def test_cc_lookup_error_does_not_cancel_mail(tmp_path):
    """참조 한 사람의 주소록 조회가 실패해도(중복 결과, EWS 거절) 작성자와 나머지 참조자에게는 보낸다(2026-12-09 Codex 검토)."""
    import io

    sent = []

    def resolve(s, eid):
        if eid == "BAD":
            raise mailer.MailError("ews", "주소록 찾기 실패")
        return f"{eid.lower()}@hd.test"

    m = mailer.Mailer(mailer.Settings(user="u", password="p"), send=lambda s, subj, body, to, att=(), cc=(): sent.append((to, list(cc))),
                      log_file=tmp_path / "mail.log", out=io.StringIO(), resolve=resolve)
    m.notify("s", "b", to_employee="A2", cc_employees=["BAD", "A6"])
    m.drain()
    assert sent == [(["a2@hd.test"], ["a6@hd.test"])] and "참조 BAD" in (tmp_path / "mail.log").read_text(encoding="utf-8")
