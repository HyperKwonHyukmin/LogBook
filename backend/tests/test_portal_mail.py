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
    assert 'MessageDisposition="SendAndSaveCopy"' in xml and 'BodyType="Text"' in xml and "<t:EmailAddress>k@hd.com</t:EmailAddress>" in xml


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

    def flaky(settings, subject, body, to):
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
    post = {"id": 3, "title": "t", "target": "WorkBench", "author_name": "김", "author_department": "", "created_at": "2026-12-03 10:00",
            "content": "가" * 1500}
    subject, body = mailer.new_post_mail(post, "http://hitess.hd.com/board/3")
    assert subject == "[Hi-TESS 게시판] 새 글: t" and "가" * 1000 in body and "가" * 1001 not in body and "뒷부분 생략" in body
    assert "작성자: 김\n" in body
    subject, body = mailer.reply_mail(post, "", "덧붙임", "http://x/board/3", when="2026-12-03 11:00")
    assert subject == "[Hi-TESS 게시판] 댓글: t" and "(이름 없음)" in body and "덧붙임" in body
