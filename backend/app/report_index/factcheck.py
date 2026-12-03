"""36 D — 근거 요약의 숫자와 재질 기호 대조(2026-12-03). LLM 을 부르지 않는다.

답의 줄마다 그 줄이 인용한 발췌([S#])에서 숫자(351.5, 325,000)와 재질 기호(AH36, SM490A)를 찾고, 못 찾은 값을 돌려준다.
'정확하다'는 인증이 아니다 — 숫자가 발췌에 있어도 다른 부재나 하중에 붙인 오류, OCR 오독은 잡지 못한다. 화면은 '근거에서 못 찾음'으로만 보인다.
- 다른 출처에 같은 숫자가 있다고 통과시키지 않는다(그 줄이 인용한 발췌만 본다).
- qwen2.5 는 출처를 묶음의 마지막 줄에만 다는 일이 많다 → 출처 없는 줄은 같은 문단(빈 줄이나 제목 줄 전까지)에서 뒤따르는 첫 출처 줄의
  출처로 본다. 그래도 없으면 대조하지 않는다(다른 문단의 숫자로 통과시키지 않는다 — Codex 검토).
- 단위 없는 한 자리 정수(Load case 1, 3번 항목)는 잡음이라 보지 않는다. 5%, 3mm, t=8, 3배는 본다.
- 숫자는 Decimal 로 맞춘다(315.0 = 315, 1.2E+05 = 120000). 답에 '-' 가 붙은 값은 부호까지 맞아야 하고, 부호 없는 값은 크기만 본다.
- 재질 기호는 영문 1~4자 + 숫자 2~4자리 + 영문 0~2자(AH36, SM490A, A5083, S355). LC10 같은 하중 케이스, M03 같은 모델 번호는 뺀다.
  발췌의 'SM490 A' 처럼 띄어 쓴 모양도 같은 값으로 본다.
"""
import re
from decimal import Decimal, InvalidOperation

# 답변 속 출처 표기. [S1] 뿐 아니라 qwen2.5 가 자주 쓰는 묶음 [S6, S9, S11] 도 읽는다(2026-12-03 145 실측).
# 구분자 모양([S1, S99,], [S1–S3], [S1 및 S2])과 상관없이 대괄호 안의 S번호를 모두 읽어야 없는 번호가 검증을 빠져나가지 않는다.
# 발췌는 최대 16개라 번호는 한두 자리 — '[S355]' 같은 강재 기호는 출처로 읽지 않는다.
BRACKET = re.compile(r"\[([^\[\]]*)\]")
SOURCE_ID = re.compile(r"(?<![A-Za-z0-9])S\d{1,2}(?!\d)")

# 앞이 영숫자나 소수점이 아닌 수. 부호(-, −)는 앞이 숫자나 영문이 아닐 때만(10-20, LC1-2 의 '-' 는 부호가 아니다)
_NUMBER = re.compile(
    r"(?<![A-Za-z0-9_.,])(?P<sign>(?<![A-Za-z0-9])[-−])?"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?P<exp>[eE][-+]?\d+)?(?!\d|[.,]\d)")
_UNIT_AFTER = re.compile(r"\s?(?:%|[A-Za-z°℃]|배|도|개|층)")
_MATERIAL = re.compile(r"(?<![A-Za-z0-9])([A-Z]{1,4})(\d{2,4})([A-Z]{0,2})(?![A-Za-z0-9])")
_NOT_MATERIAL = {"LC", "LCS", "M", "S"}   # 하중 케이스, 모델 번호, 출처 번호 모양(S 는 S355 처럼 세 자리 이상이면 재질)
_LIST_MARK = re.compile(r"^\s*(?:[-*•·]|\d{1,2}[.)])\s+")


def cited_ids(text):
    return {sid for inner in BRACKET.findall(text) for sid in SOURCE_ID.findall(inner)}


def _decimal(num, exp=""):
    try:
        return Decimal(num.replace(",", "") + (exp or "")).normalize()
    except InvalidOperation:
        return None


def numbers(text):
    """발췌의 수 → (부호 붙은 값 집합, 크기 집합)."""
    signed, size = set(), set()
    for m in _NUMBER.finditer(text):
        d = _decimal(m.group("num"), m.group("exp"))
        if d is None:
            continue
        size.add(d)
        signed.add(-d if m.group("sign") else d)
    return signed, size


def _is_material(m):
    prefix, digits = m.group(1), m.group(2)
    if prefix in _NOT_MATERIAL and not (prefix == "S" and len(digits) >= 3):
        return False
    return True


def _material_in(m, text):
    """재질 기호가 발췌에 있는지 — 'SM490 A' 처럼 끝 영문 앞에 빈칸 하나는 같은 값."""
    prefix, digits, suffix = m.group(1), m.group(2), m.group(3)
    pattern = r"(?<![A-Za-z0-9])" + re.escape(prefix) + re.escape(digits) + (r"\s?" + re.escape(suffix) if suffix else "") + r"(?![A-Za-z0-9])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _values(line):
    """줄에서 대조할 값 [(종류, 보이는 모양, 열쇠 또는 매치)]. 출처 표기와 줄머리 목록 번호는 뺀다."""
    body = _LIST_MARK.sub("", BRACKET.sub(lambda m: " " if SOURCE_ID.search(m.group(1)) else m.group(0), line))
    out = []
    for m in _MATERIAL.finditer(body):
        if _is_material(m):
            out.append(("material", m.group(0), m))
    taken = [m.span() for m in _MATERIAL.finditer(body)]
    for m in _NUMBER.finditer(body):
        if any(a <= m.start() < b for a, b in taken):
            continue
        num = m.group("num")
        if re.fullmatch(r"\d", num) and not m.group("exp"):
            before = body[max(0, m.start() - 2):m.start()]
            if not (_UNIT_AFTER.match(body, m.end()) or re.search(r"t\s?=\s?$", before, re.IGNORECASE)):
                continue
        d = _decimal(num, m.group("exp"))
        if d is None:
            continue
        out.append(("number", m.group(0), (-d, True) if m.group("sign") else (d, False)))
    return out


_HEADING = re.compile(r"^\s*(?:#{1,6}\s|\d{1,2}[.)]\s*[^:：\[\]]{1,15}[:：]\s*$|\*\*[^*]{1,20}\*\*\s*[:：]?\s*$)")


def check(answer, citations):
    """→ [{"line": 줄 번호(0부터, \n 기준), "missing": [못 찾은 값, …]}] — 못 찾은 값이 있는 줄만."""
    texts = {c["id"]: c["text"] for c in citations}
    lines = re.split(r"\r?\n", answer or "")
    own = [sorted(cited_ids(line) & texts.keys()) for line in lines]
    result = []
    for i, line in enumerate(lines):
        values = _values(line)
        if not values:
            continue
        scope = own[i]
        if not scope:   # 같은 문단에서 뒤따르는 첫 출처
            for j in range(i + 1, len(lines)):
                if not lines[j].strip() or _HEADING.match(lines[j]):
                    break
                if own[j]:
                    scope = own[j]
                    break
        if not scope:
            continue   # 범위를 정할 수 없는 줄은 대조하지 않는다
        source = " ".join(texts[s] for s in scope)
        signed, size = numbers(source)
        missing = []
        for kind, shown, key in values:
            if kind == "material":
                found = _material_in(key, source)
            else:
                value, has_sign = key
                found = value in signed if has_sign else value in size
            if not found and shown not in missing:
                missing.append(shown)
        if missing:
            result.append({"line": i, "missing": missing})
    return result
