"""문제 해결 사례(계획 83) 목록 카드 썸네일 만들기 — 유튜브 썸네일처럼 영상 한 장면 위에 큰 제목 두 줄.

    python scripts/case_thumb.py <영상.mp4> <초> <저장할 thumb.jpg> --label "4289호선 래싱브리지 원인분석" \
        --line1 "왜 꺾였나?" --line2 "해석이 " --em "답했다"

장면은 ffmpeg 로 뽑고(PATH 에 ffmpeg), 아래 자막 띠(높이의 13%)는 바탕색으로 덮고, 왼쪽 위를 네이비로 가라앉혀 글자를 얹는다.
글자는 왼쪽 위, 카드의 '해석 영상' 표시는 왼쪽 아래라 겹치지 않는다. 글꼴은 Noto Sans KR 가변(굵기 850) → 맑은 고딕 굵게.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
NAVY, DEEP, MINT, WHITE, CHIP = (0, 24, 59), (3, 10, 33), (107, 232, 193), (255, 255, 255), (27, 62, 110)
FONTS = [Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts/NotoSansKR-VariableFont_wght.ttf",
         Path("C:/Windows/Fonts/NotoSansKR-VF.ttf"), Path("C:/Windows/Fonts/malgunbd.ttf")]


def _font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    path = next(p for p in FONTS if p.is_file())
    f = ImageFont.truetype(str(path), size)
    try:
        f.set_variation_by_axes([weight])
    except (OSError, AttributeError):
        pass                                   # 가변 글꼴이 아니면 그대로
    return f


def _fade(v: float, a: float, b: float) -> float:
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return 1 - t * t * (3 - 2 * t)


def frame(video: str, sec: float) -> Image.Image:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "f.png"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(sec), "-i", video, "-frames:v", "1",
                        "-vf", f"scale={W}:{H}", str(out)], check=True)
        return Image.open(out).convert("RGB")


def build(src: Image.Image, label: str, line1: str, line2: str, em: str) -> Image.Image:
    bg = Image.new("RGB", (W, H), DEEP)
    bg.paste(src.crop((0, 0, W, int(H * 0.867))), (0, 0))      # 아래 자막 띠를 덮는다
    mask = Image.new("L", (W, H), 0)
    px = mask.load()
    assert px is not None
    for y in range(H):
        fy = _fade(y, 285, 380)
        for x in range(W):
            px[x, y] = int(255 * fy * _fade(x, 620, 770))
    img = Image.composite(Image.new("RGB", (W, H), NAVY), bg, mask)
    d = ImageDraw.Draw(img)
    x0, y0 = 64, 56
    if label:
        f = _font(30, 700)
        d.rounded_rectangle((x0, y0, x0 + d.textlength(label, font=f) + 28, y0 + 46), radius=8, fill=CHIP)
        d.text((x0 + 14, y0 + 5), label, font=f, fill=WHITE)
    size = 82                                  # 오른쪽 그림(사진)에 닿지 않게 줄이 길면 글자를 줄인다
    while size > 56 and max(d.textlength(line1, font=_font(size, 850)), d.textlength(line2 + em, font=_font(size, 850))) > 660:
        size -= 4
    big, y = _font(size, 850), y0 + 78
    for line in ([(line1, WHITE)], [(line2, WHITE), (em, MINT)]):
        x = x0
        for text, color in line:
            if text:
                d.text((x + 2, y + 3), text, font=big, fill=(0, 12, 32))       # 얕은 그림자
                d.text((x, y), text, font=big, fill=color)
                x += d.textlength(text, font=big)
        y += int(size * 1.27)
    return img


def main() -> None:
    ap = argparse.ArgumentParser(description="문제 해결 사례 목록 카드 썸네일 만들기")
    ap.add_argument("video")
    ap.add_argument("sec", type=float)
    ap.add_argument("out")
    for name in ("--label", "--line1", "--line2"):
        ap.add_argument(name, default="")
    ap.add_argument("--em", default="", help="둘째 줄 끝에 민트로 붙일 구절")
    a = ap.parse_args()
    build(frame(a.video, a.sec), a.label, a.line1, a.line2, a.em).save(a.out, quality=90)
    print(a.out)


if __name__ == "__main__":
    main()
