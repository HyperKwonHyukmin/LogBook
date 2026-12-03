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
    assert 'width="640"' in body and 'width="300"' in body                                        # 큰 그림만 줄인다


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
    assert "그림 없이 다시 보냅니다" in (tmp_path / "mail.log").read_text(encoding="utf-8")


def test_signature(tmp_path):
    cfg = tmp_path / "portal.json"
    cfg.write_text('{"contact": {"team": "구조시스템연구실", "name": "<담당>", "email": "a@hd.com", "phone": "3-1234"}}', encoding="utf-8")
    sig = mailer.signature_html("logo@x", mailer.contact_info(cfg))
    assert 'src="cid:logo@x"' in sig and "HD현대중공업 구조시스템연구실" in sig and "문의 &lt;담당&gt;" in sig
    assert 'href="mailto:a@hd.com"' in sig and "3-1234" in sig and 'href="http://hitess.hd.com/wbdownload"' in sig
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
