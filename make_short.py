#!/usr/bin/env python3
"""녹음 파일 → 음성 인식(단어 타임스탬프) → 검정 배경/흰 자막 9:16 쇼츠 (thumbnail.png, short.mp4)."""
import argparse
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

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
    img.save(out, "PNG")  # out: 경로 또는 파일 객체

DEFAULT_MODEL = "large-v3-turbo"
MARGIN_X = 90  # 자막 좌우 여백(px)
PAUSE = 0.3  # 이보다 긴 쉼은 자연스러운 끊는 지점(초)
NOT_END = {"필요", "중요", "요"}  # '요'로 끝나지만 문장 끝이 아닌 단어
CONNECT = re.compile(r"(면|고|서|데|만|며|니까|게|든|는데|지만|면서),?$|,$")  # 연결 어미: 끊기 좋음
PARTICLE = re.compile(r"(는|은|를|을|에|도|가|이|에서|으로|로)$")  # 조사: 끊어도 무난


# ---------- 음성 인식 ----------
_models = {}
_stt_lock = threading.Lock()  # 쇼츠 만들기 작업과 편집기 자막 만들기가 동시에 모델을 쓰지 않게


_LOAD_T = Path(os.environ.get("VOICE_SHORTS_HOME", Path.home() / ".voice-shorts")) / "cache" / "model_load_s.json"


def _load_times():
    try:
        return json.loads(_LOAD_T.read_text())
    except Exception:
        return {}


def load_model(model_name=DEFAULT_MODEL, on_load=None):
    """처음 한 번은 모델 다운로드(약 1.6GB)로 몇 분 걸림. 이후엔 캐시에서 몇 초.
    on_load(0~1): 불러오기 진행률 (지난번에 걸린 시간 기준 추정, 끝나기 전엔 최대 99%)"""
    if model_name in _models:
        return _models[model_name]
    expect = max(_load_times().get(model_name, 25.0), 3.0)
    t0, done = time.time(), threading.Event()
    if on_load:
        def tick():
            while not done.wait(0.3):  # 예상 시간을 넘기면 천천히 99% 로 다가감
                r = (time.time() - t0) / expect
                on_load(min(0.99, r * 0.9 if r < 1 else 0.9 + 0.09 * (1 - 1 / r)))
        on_load(0.0)
        threading.Thread(target=tick, daemon=True).start()
    try:
        _models[model_name] = WhisperModel(model_name, device="cpu", compute_type="int8")
    finally:
        done.set()
    took = time.time() - t0
    try:
        d = _load_times()
        d[model_name] = round(took, 1)
        _LOAD_T.parent.mkdir(parents=True, exist_ok=True)
        _LOAD_T.write_text(json.dumps(d))
    except Exception:
        pass
    if on_load:
        on_load(1.0)
    return _models[model_name]


def transcribe(audio, model_name=DEFAULT_MODEL, on_progress=None, language="ko", on_phase=None):
    """faster-whisper 단어 타임스탬프. 반환: [{"w": 단어, "s": 시작초, "e": 끝초}]
    on_progress(0~1): 인식이 오디오의 어디까지 진행됐는지 (약 30초 단위로 갱신)
    on_phase(단계, 0~1): "wait"(다른 작업이 모델 쓰는 중) → "load"(모델 불러오기, %) → "stt" """
    ph = on_phase or (lambda *a: None)
    if not _stt_lock.acquire(blocking=False):
        ph("wait", 0)
        _stt_lock.acquire()
    try:
        load_model(model_name, on_load=lambda f: ph("load", f))
        ph("stt", 0)
        return _transcribe(audio, model_name, on_progress, language)
    finally:
        _stt_lock.release()


def _transcribe(audio, model_name, on_progress, language):
    t0 = time.time()
    segs, info = load_model(model_name).transcribe(
        str(audio), language=language, word_timestamps=True, vad_filter=True, condition_on_previous_text=False)
    dur, real, done = max(info.duration, 0.1), [0.0], threading.Event()
    rate = _load_times().get(model_name + ":rate", 5.0)  # 1초에 몇 초 분량을 인식하는지 (지난번 기준)
    if on_progress:  # 뒤로 가지 않게
        cb, last = on_progress, [0.0]
        def on_progress(f):
            last[0] = max(last[0], float(f))
            cb(last[0])
    if on_progress:  # 결과는 약 30초 분량씩 나오므로 그 사이는 걸린 시간으로 추정해 % 를 움직임
        def tick():
            while not done.wait(0.5):
                est = (time.time() - t0) * rate / dur
                on_progress(min(max(real[0], est), real[0] + 30 / dur, 0.99))
        threading.Thread(target=tick, daemon=True).start()
    try:
        words = _collect(segs, dur, real, on_progress)
    finally:
        done.set()
    if dur > 20:
        try:
            d = _load_times()
            d[model_name + ":rate"] = round(dur / max(time.time() - t0, 0.1), 2)
            _LOAD_T.write_text(json.dumps(d))
        except Exception:
            pass
    if on_progress:
        on_progress(1.0)
    return words


def _collect(segs, dur, real, on_progress):
    words, prev = [], None
    for seg in segs:
        real[0] = min(seg.end / dur, 1.0)
        if on_progress:
            on_progress(real[0])
        text = seg.text.strip()
        # 끝부분 무음에서 나오는 '감사합니다' 반복 같은 환각 제거: 너무 짧거나 직전과 같은 세그먼트
        if seg.end - seg.start < 0.3 or text == prev:
            continue
        prev = text
        ws = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)}
              for w in seg.words if w.word.strip()]
        if ws:
            ws[-1]["eos"] = True  # 세그먼트 끝 = 문장 끝 후보
        words += ws
    return words


# ---------- 단어 → 자막 구절 ----------
class Layout:
    """자막 줄 나누기: 한 줄 ~15자 & 화면 폭 이내, 한 화면 최대 2줄."""

    def __init__(self, font, size):
        self.font = ImageFont.truetype(str(font), size)

    def fits(self, line):
        return len(line) <= LINE_MAX + 1 and self.font.getlength(line) <= W - 2 * MARGIN_X

    def lines(self, text):
        if "/" in text:  # 사용자가 직접 줄을 나눈 경우
            return [l.strip() for l in text.split("/") if l.strip()]
        words = text.split()
        if self.fits(text) or len(words) == 1:
            return [text]
        def cost(k):  # 긴 줄이 짧을수록, 연결 어미/조사 뒤에서 끊을수록 좋음
            width = max(self.font.getlength(" ".join(words[:k])), self.font.getlength(" ".join(words[k:])))
            good = CONNECT.search(words[k - 1]) or PARTICLE.search(words[k - 1])
            return width + (0 if good else self.font.size * 4)
        k = min(range(1, len(words)), key=cost)
        two = [" ".join(words[:k]), " ".join(words[k:])]
        if all(self.fits(l) for l in two):
            return two
        out = [words[0]]  # 그래도 넘치면 단순 줄바꿈 (화면 3줄 이상 → group_words 가 피함)
        for w in words[1:]:
            if self.fits(out[-1] + " " + w):
                out[-1] += " " + w
            else:
                out.append(w)
        return out


def is_sentence_end(w):
    t = w["w"]
    return bool(w.get("eos")) or t[-1] in ".?!" or t.endswith(("니다", "죠")) or (t.endswith("요") and t not in NOT_END)


def split_sentence(ws, layout):
    """한 문장을 화면(최대 2줄) 단위로 나눔. 화면 수는 적게, 끊는 곳은 쉼/연결 어미/조사 뒤를 선호 (DP)."""
    def break_cost(k):
        if k == len(ws) - 1:
            return 0
        w = ws[k]["w"]
        if ws[k + 1]["s"] - ws[k]["e"] > PAUSE or CONNECT.search(w):
            return 0
        return 1 if PARTICLE.search(w) else 3

    n = len(ws)
    best, prev = [0.0] + [float("inf")] * n, [0] * (n + 1)
    for j in range(1, n + 1):
        for i in range(j - 1, -1, -1):
            text = " ".join(x["w"] for x in ws[i:j])
            if j - i > 1 and len(layout.lines(text)) > 2:
                break
            c = best[i] + 4 + break_cost(j - 1) + (2 if len(text) < 6 else 0)
            if c < best[j]:
                best[j], prev[j] = c, i
    cuts, j = [], n
    while j > 0:
        cuts.append((prev[j], j))
        j = prev[j]
    return [{"start": ws[i]["s"], "end": ws[j - 1]["e"], "text": " ".join(x["w"] for x in ws[i:j])}
            for i, j in reversed(cuts)]


def group_words(words, layout):
    """단어 → 문장 → 화면 단위 구절. 반환: [{"start", "end", "text"}] (오디오 기준 초)"""
    phrases, cur = [], []
    for w in words:
        cur.append(w)
        if is_sentence_end(w):
            phrases += _tag(split_sentence(cur, layout), phrases)
            cur = []
    if cur:
        phrases += _tag(split_sentence(cur, layout), phrases)
    return phrases


def _tag(parts, before):
    """같은 문장에서 나온 구절에 같은 문장 번호(sent)를 붙임 (번역 때 문장 단위로 묶으려고)."""
    k = before[-1]["sent"] + 1 if before else 0
    return [{**p, "sent": k} for p in parts]


# ---------- ASS ----------
def ass_time(t):
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def write_ass(phrases, layout, duration, font_name, size, out):
    events = []
    for i, p in enumerate(phrases):
        nxt = phrases[i + 1]["start"] if i + 1 < len(phrases) else None
        # 다음 구절과 간격이 짧으면 이어 붙이고, 길면 말 끝난 뒤 잠깐만 남김
        end = nxt if nxt is not None and nxt - p["end"] < 0.8 else min(p["end"] + 0.4, duration)
        text = r"\N".join(l.replace("{", "(").replace("}", ")") for l in layout.lines(p["text"]))
        events.append(f"Dialogue: 0,{ass_time(p['start'] + INTRO)},{ass_time(end + INTRO)},Main,,0,0,0,,{text}")
    out.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{font_name},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,{MARGIN_X},{MARGIN_X},0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(events) + "\n", encoding="utf-8")


# ---------- 렌더링 ----------
def audio_duration(audio):
    """소리 길이(초). 동영상 파일도 소리 트랙이 있으면 됨, 없으면 ValueError."""
    out = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                                   "stream=index:format=duration", "-of", "json", str(audio)])
    info = json.loads(out)
    if not info.get("streams"):
        raise ValueError(f"소리 트랙 없음: {audio}")
    return float(info["format"]["duration"])


def render(audio, phrases, thumb_lines, out, size=92, font=None, on_progress=None, trim=(0, 0)):
    """phrases = [{"start", "end", "text"}] (오디오 기준 초). out 에 thumbnail.png, subs.ass, short.mp4 생성.
    trim = (앞에서 자를 초, 뒤에서 자를 초). on_progress(0~1): 인코딩 진행률"""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    font = find_font(font)
    font_name = ImageFont.truetype(str(font), 10).getname()[0]
    layout = Layout(font, size)

    thumb = out / "thumbnail.png"
    make_thumbnail(thumb_lines, font, thumb)

    full = audio_duration(audio)
    cut_a = min(max(trim[0], 0), full - 1)
    cut_b = max(min(full - max(trim[1], 0), full), cut_a + 1)
    dur = cut_b - cut_a
    # 자른 구간 밖의 자막은 빼고, 남은 자막 시간은 자른 만큼 앞당김
    phrases = sorted(({**p, "start": max(p["start"], cut_a) - cut_a, "end": min(p["end"], cut_b) - cut_a}
                      for p in phrases if p["text"].strip() and p["end"] > cut_a and p["start"] < cut_b),
                     key=lambda p: p["start"])
    ass = out / "subs.ass"
    write_ass(phrases, layout, dur, font_name, size, ass)

    total = INTRO + dur
    vf = (f"[0][1]overlay=eof_action=pass[v0];"
          f"[v0]ass={ass}:fontsdir={font.parent}[v];"
          f"[2:a:0]atrim=start={cut_a:.3f}:end={cut_b:.3f},asetpts=PTS-STARTPTS,adelay={int(INTRO * 1000)}:all=1[a]")
    run_ffmpeg([
        "-f", "lavfi", "-i", f"color=black:s={W}x{H}:r={FPS}:d={total}",
        "-loop", "1", "-framerate", str(FPS), "-t", str(INTRO), "-i", str(thumb),
        "-i", str(audio),
        "-filter_complex", vf, "-map", "[v]", "-map", "[a]", "-t", str(total),
        *ENCODE, str(out / "short.mp4"),
    ], total, on_progress)


# 휴대폰 편집기(유튜브 앱 등) 호환: 1초마다 키프레임, B프레임 없음, 최소 비트레이트 보장, 스테레오 48kHz
ENCODE = [
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-r", str(FPS),
    "-profile:v", "high", "-level", "4.1", "-bf", "0", "-g", str(FPS), "-keyint_min", str(FPS),
    "-sc_threshold", "0", "-x264-params", "vbv-maxrate=8000:vbv-bufsize=16000", "-tag:v", "avc1",
    "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000", "-movflags", "+faststart",
]


def run_ffmpeg(args, total, on_progress=None):
    """ffmpeg 실행. total(초) 기준 진행률을 on_progress(0~1)로 알림."""
    proc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-nostats", "-progress", "pipe:1", *args],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    for line in proc.stdout:
        if on_progress and line.startswith("out_time_us=") and line[12:].strip().isdigit():
            on_progress(min(int(line[12:]) / 1e6 / max(total, 0.1), 1.0))
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg 실패: " + proc.stderr.read()[-500:])


def probe(path):
    """{duration, width, height, audio} — 영상 스트림이 없으면 width=0."""
    info = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:stream_tags=rotate:stream_side_data=rotation:format=duration,format_name",
         "-of", "json", str(path)]))
    v = next((s for s in info.get("streams", []) if s["codec_type"] == "video"), None)
    w, h = (v["width"], v["height"]) if v else (0, 0)
    rot = v and (v.get("tags", {}).get("rotate") or next((d.get("rotation") for d in v.get("side_data_list", [])), 0))
    if rot and abs(int(float(rot))) % 180 == 90:  # 휴대폰 세로 영상
        w, h = h, w
    fmt = info["format"].get("format_name", "")
    return {"duration": float(info["format"].get("duration", 0)), "width": w, "height": h,
            "audio": any(s["codec_type"] == "audio" for s in info.get("streams", [])),
            "image": fmt == "image2" or fmt.endswith("_pipe")}  # 사진 한 장


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("audio", nargs="?", default="voice.m4a")
    ap.add_argument("--subs", help="수정한 subs.json 으로 다시 렌더링 (음성 인식 생략)")
    ap.add_argument("--thumb", default="AI에 대체될까|불안하다면", help="썸네일 문구, 줄바꿈은 |")
    ap.add_argument("--out", default="out")
    ap.add_argument("--model", default=DEFAULT_MODEL, help="faster-whisper 모델")
    ap.add_argument("--font", help="볼드 한글 폰트 파일 경로")
    ap.add_argument("--size", type=int, default=92, help="자막 글자 크기(px)")
    a = ap.parse_args()

    if not Path(a.audio).exists():
        raise SystemExit(f"파일 없음: {a.audio}")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.subs:
        phrases = json.loads(Path(a.subs).read_text(encoding="utf-8"))
    else:
        print(f"음성 인식 중 ({a.model})...")
        phrases = group_words(transcribe(a.audio, a.model), Layout(find_font(a.font), a.size))
        (out / "subs.json").write_text(json.dumps(phrases, ensure_ascii=False, indent=1), encoding="utf-8")
    for p in phrases:
        print(f"{p['start'] + INTRO:6.2f}–{p['end'] + INTRO:6.2f}  {p['text']}")
    render(a.audio, phrases, a.thumb.split("|"), out, a.size, a.font)
    print(f"완료: {out}/short.mp4, {out}/thumbnail.png (자막 수정: {out}/subs.json 고친 뒤 --subs 로 다시 실행)")


if __name__ == "__main__":
    main()
