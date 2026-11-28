#!/usr/bin/env python3
"""녹음 파일 + 스크립트 → 검정 배경/흰 자막 9:16 쇼츠 (thumbnail.png, short.mp4)."""
import argparse
import difflib
import math
import re
import subprocess
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
INTRO = 1.0  # 썸네일 정지 화면 길이(초). 음성은 이 뒤에 시작
LINE_MAX = 15  # 한 줄 최대 글자 수(공백 포함, 대략)
FONT_CANDIDATES = [
    "~/Library/Fonts/Pretendard-Bold.otf",
    "/Library/Fonts/Pretendard-Bold.otf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]


def find_font(arg):
    for p in ([arg] if arg else FONT_CANDIDATES):
        p = Path(p).expanduser()
        if p.exists():
            return p
    raise SystemExit("폰트를 찾을 수 없음: --font 로 Pretendard-Bold.otf 경로를 지정하세요")


# ---------- 썸네일 ----------
def make_thumbnail(lines, font_path, out, margin=150):
    img = Image.new("RGB", (W, H), "#000")
    d = ImageDraw.Draw(img)
    size = 220
    while size > 20:
        font = ImageFont.truetype(str(font_path), size)
        if max(d.textlength(l, font=font) for l in lines) <= W - 2 * margin:
            break
        size -= 2
    gap = int(size * 0.3)
    heights = [font.getbbox(l)[3] - font.getbbox(l)[1] for l in lines]
    y = (H - sum(heights) - gap * (len(lines) - 1)) / 2
    for l, h in zip(lines, heights):
        top = font.getbbox(l)[1]
        d.text(((W - d.textlength(l, font=font)) / 2, y - top), l, font=font, fill="#fff")
        y += h + gap
    img.save(out)


# ---------- 스크립트 → 구절 ----------
def split_balanced(words, n):
    """단어 리스트를 글자 수가 비슷한 n 덩어리로 나눔."""
    total = len(" ".join(words))
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        done = len(" ".join(sum(chunks, []) + cur))
        if len(chunks) < n - 1 and done >= total * (len(chunks) + 1) / n:
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def two_lines(words):
    """단어들을 최대 2줄로: 긴 줄이 가장 짧아지는 지점에서 나눔."""
    if len(" ".join(words)) <= LINE_MAX or len(words) == 1:
        return [" ".join(words)]
    best = min(range(1, len(words)),
               key=lambda k: max(len(" ".join(words[:k])), len(" ".join(words[k:]))))
    return [" ".join(words[:best]), " ".join(words[best:])]


def to_phrases(script, fits=lambda l: len(l) <= LINE_MAX + 1):
    """문장/쉼표 단위로 자른 뒤, 한 화면 2줄(줄당 ~15자, 화면 폭 이내) 안에 들어오게 쪼갬. 각 구절 = 줄 리스트."""
    phrases = []
    for clause in re.split(r"(?<=[.?!,])\s+|\n+", script.strip()):
        words = clause.split()
        if not words:
            continue
        n = math.ceil(len(clause) / (LINE_MAX * 2))
        while True:  # 모든 줄이 fits 를 만족할 때까지 화면 수를 늘림
            screens = [two_lines(c) for c in split_balanced(words, n)]
            if all(fits(l) for sc in screens for l in sc) or n >= len(words):
                break
            n += 1
        phrases += screens
    return phrases


# ---------- 정렬 ----------
def norm_chars(s):
    return [c for c in s.lower() if c.isalnum()]


_models = {}


def transcribe(audio, model_name="small"):
    """음성 인식. 반환: (인식 텍스트, 글자 리스트, 글자별 시작 시각, 글자별 끝 시각)"""
    if model_name not in _models:
        _models[model_name] = WhisperModel(model_name, device="cpu", compute_type="int8")
    segs, _ = _models[model_name].transcribe(str(audio), language="ko", word_timestamps=True)
    text, chars, starts, ends = [], [], [], []
    for seg in segs:
        text.append(seg.text.strip())
        for w in seg.words:
            cs = norm_chars(w.word)
            dur = (w.end - w.start) / max(len(cs), 1)
            for i, c in enumerate(cs):
                chars.append(c)
                starts.append(w.start + dur * i)
                ends.append(w.start + dur * (i + 1))
    return "\n".join(text), chars, starts, ends


def align(phrases, asr_chars, asr_s, asr_e):
    """스크립트 글자 ↔ 인식 글자를 difflib로 매칭해 각 구절의 (시작, 끝) 시각을 구함."""
    sc, owner = [], []
    for pi, lines in enumerate(phrases):
        cs = norm_chars(" ".join(lines))
        sc += cs
        owner += [pi] * len(cs)
    st = np.full(len(sc), np.nan)
    en = np.full(len(sc), np.nan)
    sm = difflib.SequenceMatcher(None, sc, asr_chars, autojunk=False)
    for a, b, n in sm.get_matching_blocks():
        st[a:a + n] = asr_s[b:b + n]
        en[a:a + n] = asr_e[b:b + n]
    idx = np.arange(len(sc))
    ok = ~np.isnan(st)
    st = np.interp(idx, idx[ok], st[ok])  # 매칭 안 된 글자는 앞뒤로 보간
    en = np.interp(idx, idx[ok], en[ok])
    owner = np.array(owner)
    return [(st[owner == i].min(), en[owner == i].max()) for i in range(len(phrases))]


# ---------- ASS ----------
def ass_time(t):
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def write_ass(phrases, times, total, font_name, out, size):
    events = []
    for i, (lines, (s, e)) in enumerate(zip(phrases, times)):
        nxt = times[i + 1][0] if i + 1 < len(times) else None
        # 다음 구절과 간격이 짧으면 이어 붙이고, 길면 말 끝난 뒤 잠깐만 남김
        end = nxt if nxt is not None and nxt - e < 0.8 else min(e + 0.4, total - INTRO)
        text = r"\N".join(l.replace("{", "(").replace("}", ")") for l in lines)
        events.append(f"Dialogue: 0,{ass_time(s + INTRO)},{ass_time(end + INTRO)},Main,,0,0,0,,{text}")
    out.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{font_name},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,90,90,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(events) + "\n", encoding="utf-8")


def render(audio, script, thumb_lines, out, asr, size=92, font=None):
    """asr = transcribe() 결과. out 폴더에 thumbnail.png, subs.ass, short.mp4 생성. 반환: [(시작, 끝, 줄들)]"""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    font = find_font(font)
    font_name = ImageFont.truetype(str(font), 10).getname()[0]

    thumb = out / "thumbnail.png"
    make_thumbnail(thumb_lines, font, thumb)

    sub_font = ImageFont.truetype(str(font), size)
    phrases = to_phrases(script, lambda l: len(l) <= LINE_MAX + 1 and sub_font.getlength(l) <= W - 2 * 90)
    times = align(phrases, *asr[1:])

    dur = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(audio)]))
    total = INTRO + dur
    ass = out / "subs.ass"
    write_ass(phrases, times, total, font_name, ass, size)

    vf = (f"[0][1]overlay=eof_action=pass[v0];"
          f"[v0]ass={ass}:fontsdir={font.parent}[v];"
          f"[2]adelay={int(INTRO * 1000)}:all=1[a]")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=black:s={W}x{H}:r={FPS}:d={total}",
        "-loop", "1", "-framerate", str(FPS), "-t", str(INTRO), "-i", str(thumb),
        "-i", str(audio),
        "-filter_complex", vf, "-map", "[v]", "-map", "[a]", "-t", str(total),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(out / "short.mp4"),
    ], check=True)
    return [(s + INTRO, e + INTRO, lines) for lines, (s, e) in zip(phrases, times)]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("audio", nargs="?", default="voice.m4a")
    ap.add_argument("--script", default="script.txt", help="실제로 말한 최종 스크립트 (자막 원문)")
    ap.add_argument("--thumb", default="AI에 대체될까|불안하다면", help="썸네일 문구, 줄바꿈은 |")
    ap.add_argument("--out", default="out")
    ap.add_argument("--model", default="small", help="faster-whisper 모델 (small 이상 권장)")
    ap.add_argument("--font", help="볼드 한글 폰트 파일 경로")
    ap.add_argument("--size", type=int, default=92, help="자막 글자 크기(px)")
    a = ap.parse_args()

    for f in (a.audio, a.script):
        if not Path(f).exists():
            raise SystemExit(f"파일 없음: {f}")
    print(f"음성 인식 중 ({a.model})...")
    asr = transcribe(a.audio, a.model)
    script = Path(a.script).read_text(encoding="utf-8")
    timeline = render(a.audio, script, a.thumb.split("|"), a.out, asr, a.size, a.font)
    for s, e, lines in timeline:
        print(f"{s:6.2f}–{e:6.2f}  {' / '.join(lines)}")
    print(f"완료: {a.out}/thumbnail.png, {a.out}/short.mp4")


if __name__ == "__main__":
    main()
