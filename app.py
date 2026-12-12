#!/usr/bin/env python3
"""웹 UI: 음성 파일 여러 개 업로드 → 순서대로 음성 인식 + 영상 생성(큐) → 자막/썸네일 수정 후 다시 만들기.

실행: python app.py  (http://localhost:8000)
"""
import io
import urllib.request
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import quote

import uvicorn
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import anthropic

import make_short
from PIL import ImageFont

ROOT = Path(__file__).parent
# 작업 데이터는 코드 폴더와 분리해 한 곳에 보관 (서버를 다시 켜거나 다른 폴더에서 실행해도 그대로 남음)
DATA = Path(os.environ.get("VOICE_SHORTS_HOME", "~/.voice-shorts")).expanduser()
JOBS = DATA / "jobs"
JOBS.mkdir(parents=True, exist_ok=True)
STATS = DATA / "stats.json"
MEDIA = DATA / "media"  # 편집기에 올린 영상
CACHE = DATA / "cache"  # 타임라인용 썸네일 띠/파형 이미지
EXPORTS = DATA / "exports"  # 편집기에서 내보낸 영상
VOICES = DATA / "voices"  # 편집기 프로젝트에 넣은 음성(내레이션)
WMARKS = DATA / "watermarks"  # 프로젝트별 워터마크 이미지
PROJECTS = DATA / "projects"  # 편집기 프로젝트 (프로젝트마다 타임라인 하나 + 담아 둔 영상)
for _d in (MEDIA, CACHE, EXPORTS, PROJECTS, VOICES, WMARKS):
    _d.mkdir(parents=True, exist_ok=True)
SAVED = ("id", "name", "duration", "created", "status", "task", "error", "phrases", "rev", "thumb", "version", "trim")
SIZE = 92

# 처리 시간 예측 계수 (M4 Pro CPU 실측 기준 초기값, 작업이 끝날 때마다 실제 값으로 보정)
#   음성 인식 ≈ stt × 음성 길이 (+ 모델 로딩 load), 렌더링 ≈ render_base + render × 음성 길이
K = {"stt": 0.24, "render": 0.035, "render_base": 1.5, "load": 4.0}
if STATS.exists():
    K.update(json.loads(STATS.read_text()))

app = FastAPI()
jobs = {}  # id -> job (생성 순서 유지)
work = queue.Queue()  # 처리할 job id
pending = {}  # 큐에 있는 job id -> "full"(인식+렌더) | "render"
ACTIVE = ("model", "stt", "render")


def learn(key, value):
    K[key] = round(K[key] * 0.6 + value * 0.4, 4)
    STATS.write_text(json.dumps(K))


def save(job):
    """작업 상태를 <작업 폴더>/job.json 에 저장 (서버 재시작 시 복원용)."""
    tmp = job["dir"] / "job.json.tmp"
    tmp.write_text(json.dumps({k: job[k] for k in SAVED}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(job["dir"] / "job.json")


def expected(job):
    """(음성 인식, 렌더링) 예상 소요 시간(초)."""
    d = job["duration"]
    stt = K["stt"] * d + (0 if make_short._models else K["load"]) if job["task"] == "full" else 0
    return stt, K["render_base"] + K["render"] * d


def progress(job, now):
    """(진행률 0~1, 남은 예상 초). 실제 진행 신호와 경과 시간 기반 예측을 섞어 매끄럽게 움직이게 함."""
    stt_s, ren_s = expected(job)
    total = stt_s + ren_s
    st = job["status"]
    if st not in ACTIVE:
        return (1.0, 0.0) if st == "done" else (0.0, total)
    elapsed = now - job["phase_start"]
    if st == "model":  # 첫 실행 모델 다운로드: 길이 예측 불가
        return 0.0, total
    if st == "stt":
        real = job["p_stt"]
        chunk = 30 / max(job["duration"], 1)  # 인식 결과는 약 30초 분량씩 나옴
        p = min(max(elapsed / max(stt_s, 0.1), real), real + chunk, 0.99)
        rem = elapsed * (1 - p) / p if p > 0.2 else max(stt_s - elapsed, 1)
        return p * stt_s / total, rem + ren_s
    p = max(job["p_render"], min(elapsed / ren_s, 0.99) * 0.5)
    return (stt_s + p * ren_s) / total, max(ren_s * (1 - p), 0.5)


def worker():
    while True:
        job_id = work.get()
        task = pending.pop(job_id, None)
        job = jobs.get(job_id)
        if not job or not task:  # 대기 중에 삭제된 작업
            continue
        job["task"], job["error"] = task, None
        try:
            if job["task"] == "full":
                if not make_short._models:
                    job["status"], job["phase_start"], job["p_load"] = "model", time.time(), 0.0
                    make_short.load_model(on_load=lambda f: job.update(p_load=f))
                job["status"], job["phase_start"], job["p_stt"] = "stt", time.time(), 0.0
                words = make_short.transcribe(job["audio"], on_progress=lambda p: job.update(p_stt=p))
                learn("stt", (time.time() - job["phase_start"]) / job["duration"])
                layout = make_short.Layout(make_short.find_font(None), SIZE)
                job["phrases"] = make_short.group_words(words, layout)
                if not job["thumb"].strip() and job["phrases"]:  # 썸네일 문구를 안 정했으면 첫 구절로
                    job["thumb"] = "\n".join(layout.lines(job["phrases"][0]["text"]))
                job["rev"] += 1
                save(job)
            job["status"], job["phase_start"], job["p_render"] = "render", time.time(), 0.0
            thumb_lines = [l.strip() for l in job["thumb"].splitlines() if l.strip()] or [" "]
            make_short.render(job["audio"], job["phrases"], thumb_lines, job["dir"], SIZE,
                              on_progress=lambda p: job.update(p_render=p), trim=job["trim"])
            learn("render", max(time.time() - job["phase_start"] - K["render_base"], 0) / job["duration"])
            job["status"], job["version"] = "done", int(time.time())
        except Exception as e:
            job["status"], job["error"] = "error", str(e)[:300]
        if job_id in pending:  # 처리 중에 다시 만들기 요청이 들어온 경우
            job["status"] = "queued"
        if job_id in jobs:
            save(job)


threading.Thread(target=worker, daemon=True).start()


def enqueue(job_id, task):
    job = jobs[job_id]
    if job_id in pending:
        if pending[job_id] != "full":
            pending[job_id] = task
    else:
        pending[job_id] = task
        work.put(job_id)
    if job["status"] not in ACTIVE:
        job["status"], job["task"] = "queued", pending[job_id]
    save(job)


def restore():
    """저장된 작업 불러오기. 끝나지 않은 작업은 다시 큐에 넣음."""
    metas = []
    for f in JOBS.glob("*/job.json"):
        try:
            metas.append((json.loads(f.read_text(encoding="utf-8")), f.parent))
        except Exception:
            pass
    for meta, d in sorted(metas, key=lambda m: m[0].get("created", 0)):
        audio = next(d.glob("input.*"), None)
        if not audio:
            continue
        jobs[meta["id"]] = {"trim": [0, 0], **meta, "audio": audio, "dir": d, "p_stt": 0.0, "p_render": 0.0, "phase_start": 0.0}
        if meta["status"] not in ("done", "error"):
            meta_task = "full" if meta["phrases"] is None else "render"
            jobs[meta["id"]]["status"] = "queued"
            enqueue(meta["id"], meta_task)


restore()


@app.get("/api/thumbnail")
def thumbnail(text: str, name: str = "thumbnail", dl: bool = False):
    """썸네일 문구 → PNG (영상 다시 만들지 않고 바로 미리보기/받기)."""
    lines = [l.strip() for l in text.splitlines() if l.strip()] or [" "]
    buf = io.BytesIO()
    make_short.make_thumbnail(lines, make_short.find_font(None), buf)
    headers = {}
    if dl:
        headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(name)}.png"
    return Response(buf.getvalue(), media_type="image/png", headers=headers)


@app.get("/")
def index():
    return FileResponse(ROOT / "index.html")


@app.get("/editor")
def editor_page():
    return FileResponse(ROOT / "editor.html")


@app.post("/api/jobs")
def create_jobs(files: list[UploadFile]):
    ids, skipped = [], []
    for f in files:
        job_id = uuid.uuid4().hex[:12]
        d = JOBS / job_id
        d.mkdir()
        audio = d / ("input" + (Path(f.filename or "").suffix or ".m4a"))
        audio.write_bytes(f.file.read())
        try:
            dur = make_short.audio_duration(audio)
        except Exception:
            shutil.rmtree(d, ignore_errors=True)
            skipped.append(f.filename)
            continue
        jobs[job_id] = {"id": job_id, "name": f.filename, "audio": audio, "dir": d, "duration": dur,
                        "status": "queued", "task": "full", "error": None, "phrases": None, "rev": 0,
                        "thumb": "", "version": 0, "trim": [0, 0], "created": time.time(), "p_stt": 0.0, "p_render": 0.0, "phase_start": 0.0}
        enqueue(job_id, "full")
        ids.append(job_id)
    return {"ids": ids, "skipped": skipped}


@app.get("/api/jobs")
def list_jobs():
    now = time.time()
    # 대기 중인 작업의 남은 시간 = 앞선 작업들의 남은 시간 + 자기 처리 시간
    order = [j for j in jobs.values() if j["status"] in ACTIVE] + [jobs[i] for i in list(work.queue)]
    eta, wait = {}, 0.0
    for j in order:
        p, rem = progress(j, now)
        wait += rem
        eta[j["id"]] = (p, wait)
    out = []
    for j in jobs.values():
        p, rem = eta.get(j["id"]) or progress(j, now)
        v = j["version"]
        out.append({
            "id": j["id"], "name": j["name"], "duration": j["duration"], "status": j["status"], "created": j.get("created", 0),
            "task": j["task"], "error": j["error"], "progress": round(p, 4), "eta": round(rem, 1), "load": round(j.get("p_load", 0), 3),
            "rev": j["rev"], "phrases": j["phrases"], "thumb": j["thumb"], "trim": j["trim"],
            "video": f"/jobs/{j['id']}/short.mp4?v={v}" if v else None,
            "thumbnail": f"/jobs/{j['id']}/thumbnail.png?v={v}" if v else None,
        })
    return out


class Phrase(BaseModel):
    start: float
    end: float
    text: str


class RenderReq(BaseModel):
    phrases: list[Phrase]
    thumb: str
    trim: list[float] = [0, 0]  # (앞에서 자를 초, 뒤에서 자를 초)


@app.post("/api/jobs/{job_id}/render")
def rerender(job_id: str, req: RenderReq):
    job = jobs.get(job_id)
    if not job or job["phrases"] is None:
        raise HTTPException(404, "음성 인식이 끝난 작업만 다시 만들 수 있어요")
    job["phrases"] = [p.model_dump() for p in req.phrases]
    job["thumb"] = req.thumb
    job["trim"] = [max(float(x), 0) for x in (req.trim + [0, 0])[:2]]
    enqueue(job_id, "render")
    return {"ok": True}


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "작업을 찾을 수 없음")
    if job["status"] in ACTIVE:
        raise HTTPException(409, "처리 중인 작업은 끝난 뒤에 지울 수 있어요")
    pending.pop(job_id, None)
    del jobs[job_id]
    shutil.rmtree(job["dir"], ignore_errors=True)
    return {"ok": True}

# ---------- 편집기 ----------
_probes = {}  # (경로, 수정 시각) -> probe 결과
STRIP_H = 72  # 썸네일 띠 한 칸 높이(px)
PHOTO_MAX = 600.0  # 사진 클립은 최대 이 길이(초)까지 늘릴 수 있음
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".gif", ".bmp", ".tif", ".tiff"}


def _normalize_image(path):
    """사진을 회전(EXIF) 반영한 JPEG 로 바꿈. 사진이 아니면 None."""
    src = path
    if path.suffix.lower() in (".heic", ".heif"):  # macOS sips 로 변환
        src = path.with_suffix(".conv.jpg")
        if subprocess.run(["sips", "-s", "format", "jpeg", str(path), "--out", str(src)], capture_output=True).returncode:
            return None
    try:
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(src))
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "#000")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        out = path.parent / "photo.jpg"
        im.convert("RGB").save(out, "JPEG", quality=92)
    except Exception:
        return None
    finally:
        if src != path:
            src.unlink(missing_ok=True)
    if out != path:
        path.unlink(missing_ok=True)
    return out


def _probe(path):
    key = (str(path), path.stat().st_mtime)
    if key not in _probes:
        _probes[key] = make_short.probe(path)
    return _probes[key]


BLACK = "b_black"  # 검정 화면 (어느 프로젝트에서나 쓰는 가상 영상)


def _black_png(W=1080, H=1920):
    out = CACHE / f"black_{W}x{H}.png"
    if not out.exists():
        from PIL import Image
        Image.new("RGB", (W, H), "#000").save(out)
    return out


@app.get("/api/black.png")
def black_png():
    return FileResponse(_black_png(), headers={"Cache-Control": "max-age=31536000"})


def _media(mid):
    """id → (파일 경로, 버전, 이름, 종류). job 영상은 j_<id>, 올린 영상은 u_<id>, 검정 화면은 b_black."""
    if mid == BLACK:
        return _black_png(), 1, "검정 화면", "black"
    kind, _, key = mid.partition("_")
    if kind == "j" and key in jobs and jobs[key]["version"]:
        j = jobs[key]
        return j["dir"] / "short.mp4", j["version"], j["name"].rsplit(".", 1)[0], "shorts"
    if kind == "u" and (MEDIA / key / "meta.json").exists():
        mf = MEDIA / key / "meta.json"
        meta = json.loads(mf.read_text(encoding="utf-8"))
        if "image" not in meta:  # 예전에 올린 파일: 사진이면 회전 반영 JPEG 로 바꿔 둠
            path = MEDIA / key / meta["file"]
            meta["image"] = bool(path.suffix.lower() in IMAGE_EXT or make_short.probe(path)["image"])
            if meta["image"]:
                out = _normalize_image(path)
                if out:
                    meta["file"], meta["created"] = out.name, time.time()
            mf.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        if meta.get("pending"):
            return MEDIA / key / meta["file"], int(meta["created"]), meta["name"], "pending"
        return MEDIA / key / meta["file"], int(meta["created"]), meta["name"], "photo" if meta["image"] else "upload"
    raise HTTPException(404, "영상을 찾을 수 없음")


def _media_item(mid):
    path, ver, name, kind = _media(mid)
    info = dict(_probe(path))
    if kind in ("photo", "pending", "black"):  # 사진·검정 화면: 원하는 만큼 늘릴 수 있는 정지 화면
        info.update(duration=PHOTO_MAX, audio=False, image=True)
    else:
        info["image"] = False
    n = 1 if kind in ("photo", "pending", "black") else max(1, min(120, int(info["duration"] + 0.999)))
    tile_w = max(2, round(STRIP_H * info["width"] / max(info["height"], 1) / 2) * 2)
    url = "/api/black.png" if kind == "black" else \
        (f"/jobs/{mid[2:]}/short.mp4" if kind == "shorts" else f"/media/{mid[2:]}/{path.name}") + f"?v={ver}"
    return {"id": mid, "name": name, "kind": kind, "url": url, **info, "frames": n, "tile_w": tile_w,
            "strip": f"/api/media/{mid}/strip.jpg?v={ver}", "wave": f"/api/media/{mid}/wave.png?v={ver}" if info["audio"] else None,
            "created": ver}


@app.get("/api/media")
def list_media():
    """쇼츠 만들기 탭 영상 + 올린 영상 전체."""
    ids = [f"j_{j['id']}" for j in jobs.values() if j["version"] and (j["dir"] / "short.mp4").exists()]
    ids += [f"u_{d.name}" for d in MEDIA.iterdir() if (d / "meta.json").exists()]
    ids.append(BLACK)
    out = []
    for mid in ids:
        try:
            out.append(_media_item(mid))
        except Exception:
            pass
    return sorted(out, key=lambda m: -m["created"])


def _cached(mid, ver, name, make):
    out = CACHE / f"{mid}_{ver}_{name}"
    if not out.exists():
        tmp = out.with_suffix(".tmp" + out.suffix)
        make(tmp)
        tmp.replace(out)
    return FileResponse(out, headers={"Cache-Control": "max-age=31536000"})


@app.get("/api/media/{mid}/strip.jpg")
def media_strip(mid: str):
    """타임라인용 썸네일 띠: 영상 전체에서 고르게 뽑은 n장을 가로로 이어 붙인 이미지."""
    path, ver, _, _ = _media(mid)
    item = _media_item(mid)
    n, dur = item["frames"], item["duration"]
    if item["image"]:
        return _cached(mid, ver, "strip.jpg", lambda out: subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(path), "-vf", f"scale={item['tile_w']}:{STRIP_H}", "-frames:v", "1",
             "-q:v", "4", str(out)], check=True))
    return _cached(mid, ver, "strip.jpg", lambda out: subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(path), "-vf",
         f"fps={n / dur:.6f},scale={item['tile_w']}:{STRIP_H},tile={n}x1", "-frames:v", "1", "-q:v", "4", str(out)],
        check=True))


@app.get("/api/media/{mid}/wave.png")
def media_wave(mid: str):
    path, ver, _, _ = _media(mid)
    return _cached(mid, ver, "wave.png", lambda out: subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(path), "-filter_complex",
         "aformat=channel_layouts=mono,showwavespic=s=3000x80:colors=#7ee2a8:scale=sqrt", "-frames:v", "1", str(out)],
        check=True))


class Crop(BaseModel):  # 원본 화면 대비 0~1
    x: float
    y: float
    w: float
    h: float


class Clip(BaseModel):
    m: str  # 영상 id
    i: float  # 원본에서 시작(초)
    o: float  # 원본에서 끝(초)
    s: float = 1.0  # 속도 (0.1~10배)
    c: Crop | None = None  # 크롭
    t: float = 0.0  # 위 트랙 클립: 타임라인에서 시작 위치(초). 메인 트랙은 순서대로 이어 붙여서 안 씀


class Text(BaseModel):  # 화면 위 글자 (텍스트 트랙)
    t: float  # 시작(타임라인 초)
    d: float  # 길이(초)
    text: str
    x: float = 0.5  # 글자 덩어리 가운데 위치 (화면 대비 0~1)
    y: float = 0.5
    size: float = 1.0  # 1 = 짧은 변의 8%
    color: str = "#ffffff"
    box: bool = False  # 검정 반투명 배경
    hs: bool = False  # 원문 숨기기 (번역 줄만)
    tl: list[str] = []  # 아래에 붙일 번역 언어
    tr: dict[str, str] = {}  # 언어 → 번역문


class Watermark(BaseModel):  # 영상 전체에 계속 보이는 워터마크 (여러 개)
    id: str = ""
    on: bool = False
    type: str = "text"  # text | image | sns
    sns: str = ""  # sns 종류: threads | instagram | x | youtube | tiktok | xiaohongshu
    handle: str = ""  # sns 아이디 (@...)
    text: str = ""
    img: str | None = None  # WMARKS 안 파일 이름
    x: float = 0.85  # 가운데 위치 (화면 대비 0~1)
    y: float = 0.06
    size: float = 1.0  # 글자: 짧은 변의 4.5%, 이미지: 화면 폭의 22%
    opacity: float = 0.7


class Project(BaseModel):
    wm: Watermark | None = None  # 예전 단일 워터마크 (wms 가 있으면 무시)
    wms: list[Watermark] = []
    texts: list[list[Text]] = []  # 텍스트 트랙들 (아래 → 위, 영상들보다 위에 보임)
    clips: list[Clip]  # 메인 트랙 (순서대로 이어 붙임)
    tracks: list[list[Clip]] = []  # 위 트랙들 (아래 → 위 순서, 위 트랙이 화면 위에 올라옴)
    ratio: str = "auto"  # 화면 비율 (auto = 첫 클립 모양)
    size: list[int] | None = None  # 내보낼 [가로, 세로]


class NewProject(BaseModel):
    name: str | None = None
    media: list[str] = []


class Rename(BaseModel):
    name: str


_plock = threading.Lock()


def _pload(pid):
    f = PROJECTS / f"{pid}.json"
    if not pid.isalnum() or not f.exists():
        raise HTTPException(404, "프로젝트를 찾을 수 없음")
    return json.loads(f.read_text(encoding="utf-8"))


def _psave(p):
    p["updated"] = time.time()
    f = PROJECTS / f"{p['id']}.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)
    return p


def _pall():
    out = []
    for f in PROJECTS.glob("*.json"):
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except Exception:
            pass
    return sorted(out, key=lambda p: -p["updated"])


def _pnew(name=None, media=()):
    n = len(list(PROJECTS.glob("*.json"))) + 1
    p = {"id": uuid.uuid4().hex[:10], "name": (name or "").strip()[:60] or f"프로젝트 {n}", "created": time.time(),
         "clips": [], "ratio": "auto", "size": None, "media": list(dict.fromkeys(media))}
    return _psave(p)


def _gc_uploads():
    """어느 프로젝트에도 담겨 있지 않은 올린 영상은 지움."""
    used = {m for p in _pall() for m in p["media"]}
    for d in MEDIA.iterdir():
        if (d / "meta.json").exists() and f"u_{d.name}" not in used:
            shutil.rmtree(d, ignore_errors=True)


def _migrate():
    """예전 단일 타임라인(editor.json)을 첫 프로젝트로 옮김."""
    old = DATA / "editor.json"
    if any(PROJECTS.glob("*.json")):
        return
    p = json.loads(old.read_text(encoding="utf-8")) if old.exists() else {"clips": []}
    uploads = [f"u_{d.name}" for d in MEDIA.iterdir() if (d / "meta.json").exists()]
    if not p["clips"] and not uploads:
        return
    q = _pnew("프로젝트 1", uploads + [c["m"] for c in p["clips"]])
    q.update(clips=p["clips"], ratio=p.get("ratio", "auto"), size=p.get("size"))
    _psave(q)
    if old.exists():
        old.rename(old.with_suffix(".json.bak"))


_migrate()


# ---------- Apple Photos 원본 가져오기 ----------
# Photos 앱에서 브라우저로 끌어다 놓으면 원본 대신 "<보관함 id>_4_5005_c.jpeg" 같은 미리보기 이미지만 넘어옴.
# 같은 Mac 의 Photos 보관함에서 그 id 로 원본(영상/사진)을 내보내 바꿔 끼움.
PHOTOS_RE = re.compile(r"^([0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12})_\d+_\d+_[a-z]$")
VIDEO_EXT = {".mov", ".mp4", ".m4v", ".avi", ".mkv", ".3gp"}
_photos_q = queue.Queue()


def _photos_export(pid_uuid, out_dir):
    script = f'''tell application "Photos"
    set m to media item id "{pid_uuid}/L0/001"
    export {{m}} to (POSIX file "{out_dir}") with using originals
end tell'''
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=1800)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:200] or "Photos 내보내기 실패")
    files = [f for f in out_dir.iterdir() if f.is_file()]
    vids = [f for f in files if f.suffix.lower() in VIDEO_EXT]
    if not (vids or files):
        raise RuntimeError("Photos 에서 파일을 못 받음")
    return max(vids or files, key=lambda f: f.stat().st_size)


def _photos_fetch(key):
    d = MEDIA / key
    mf = d / "meta.json"
    if not mf.exists():
        return
    meta = json.loads(mf.read_text(encoding="utf-8"))
    tmp = d / "orig"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    old = d / meta["file"]
    try:
        f = _photos_export(meta["photos"], tmp)
        path = d / ("original" + f.suffix.lower())
        f.replace(path)
        image = f.suffix.lower() not in VIDEO_EXT
        if image:
            path = _normalize_image(path)
            assert path, "사진을 열 수 없음"
        info = make_short.probe(path)
        assert info["width"]
        if path != old:
            old.unlink(missing_ok=True)
        meta.update(file=path.name, image=image, name=f.stem, created=time.time(), pending=False)
        duration = info["duration"]
    except Exception as e:
        meta.update(pending=False, photos_error=str(e)[:200])  # 못 가져오면 미리보기 사진으로 남김
        image, duration = True, None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    mf.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    if not image:  # 사진 3초로 들어가 있던 클립은 영상 전체 길이로
        mid = f"u_{key}"
        with _plock:
            for p in _pall():
                ch = False
                for c in p["clips"]:
                    if c["m"] == mid and c["i"] == 0 and c["o"] <= 3.01:
                        c["o"] = duration
                        ch = True
                if ch:
                    _psave(p)


def _photos_worker():
    while True:
        key = _photos_q.get()
        try:
            _photos_fetch(key)
        except Exception:
            pass


threading.Thread(target=_photos_worker, daemon=True).start()
for _d in sorted(MEDIA.iterdir(), key=lambda d: d.stat().st_mtime):  # 이미 올린 Photos 미리보기도 원본으로
    _mf = _d / "meta.json"
    if not _mf.exists():
        continue
    _m = json.loads(_mf.read_text(encoding="utf-8"))
    _hit = PHOTOS_RE.match(_m.get("name", ""))
    if _hit and _m.get("image", True) and "photos_error" not in _m and (_m.get("pending") or "photos" not in _m):
        _m.update(pending=True, photos=_hit.group(1))
        _mf.write_text(json.dumps(_m, ensure_ascii=False), encoding="utf-8")
        _photos_q.put(_d.name)


def _summary(p):
    return {"id": p["id"], "name": p["name"], "updated": p["updated"], "clips": len(p["clips"]), "media": len(p["media"]),
            "duration": round(sum((c["o"] - c["i"]) / (c.get("s") or 1) for c in p["clips"]), 2)}


@app.get("/api/projects")
def list_projects():
    return [_summary(p) for p in _pall()]


@app.post("/api/projects")
def create_project(req: NewProject):
    with _plock:
        return _pnew(req.name, [m for m in req.media if m.startswith(("j_", "u_"))])


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    p = _pload(pid)
    if p.get("subs"):
        p["subs"] = _subs(p)
    return p


@app.put("/api/projects/{pid}")
def put_project(pid: str, req: Project):
    with _plock:
        p = _pload(pid)
        d = req.model_dump()
        p.update(clips=d["clips"], tracks=[t for t in d["tracks"] if t], texts=[t for t in d["texts"] if t],
                 ratio=d["ratio"], size=d["size"], wm=d["wm"], wms=d["wms"])
        used = [c["m"] for c in d["clips"]] + [c["m"] for t in d["tracks"] for c in t]
        p["media"] += [m for m in dict.fromkeys(used) if m not in p["media"] and m != BLACK]
        _psave(p)
    return {"ok": True, "media": p["media"]}


@app.patch("/api/projects/{pid}")
def rename_project(pid: str, req: Rename):
    with _plock:
        p = _pload(pid)
        p["name"] = req.name.strip()[:60] or p["name"]
        return _summary(_psave(p))


@app.delete("/api/projects/{pid}")
def delete_project(pid: str):
    with _plock:
        _pload(pid)
        v = _pload(pid).get("voice")
        if v:
            (VOICES / v["file"]).unlink(missing_ok=True)
        (PROJECTS / f"{pid}.json").unlink()
        _gc_uploads()
    return {"ok": True}


@app.post("/api/projects/{pid}/media")
def upload_media(pid: str, files: list[UploadFile]):
    """영상을 올려 프로젝트에 담음 (타임라인에는 안 넣음)."""
    _pload(pid)
    ids, skipped = [], []
    for f in files:
        key = uuid.uuid4().hex[:12]
        d = MEDIA / key
        d.mkdir()
        path = d / ("source" + (Path(f.filename or "").suffix.lower() or ".mp4"))
        with path.open("wb") as fp:
            shutil.copyfileobj(f.file, fp)
        image = path.suffix.lower() in IMAGE_EXT
        try:
            if not image:
                image = make_short.probe(path)["image"]
            if image:
                path = _normalize_image(path)
                assert path
            info = make_short.probe(path)
            assert info["width"] and (image or info["duration"] > 0)
        except Exception:
            shutil.rmtree(d, ignore_errors=True)
            skipped.append(f.filename)
            continue
        name = (f.filename or "영상").rsplit(".", 1)[0]
        meta = {"name": name, "file": path.name, "created": time.time(), "image": image}
        m = PHOTOS_RE.match(name)
        if image and m:  # Photos 앱에서 끌어온 미리보기 이미지 → 원본을 보관함에서 꺼내 옴
            meta.update(pending=True, photos=m.group(1))
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        if meta.get("pending"):
            _photos_q.put(key)
        ids.append(f"u_{key}")
    with _plock:
        p = _pload(pid)
        p["media"] += [m for m in ids if m not in p["media"]]
        _psave(p)
    return {"ids": ids, "skipped": skipped, "media": p["media"]}


@app.put("/api/projects/{pid}/media/{mid}")
def attach_media(pid: str, mid: str):
    _media(mid)
    with _plock:
        p = _pload(pid)
        if mid not in p["media"]:
            p["media"].append(mid)
            _psave(p)
    return {"media": p["media"]}


@app.delete("/api/projects/{pid}/media/{mid}")
def detach_media(pid: str, mid: str):
    """프로젝트에서 영상을 뺌 (그 영상을 쓰던 클립도 빠짐). 올린 영상은 다른 프로젝트에서 안 쓰면 파일도 지움."""
    with _plock:
        p = _pload(pid)
        p["media"] = [m for m in p["media"] if m != mid]
        p["clips"] = [c for c in p["clips"] if c["m"] != mid]
        _psave(p)
        _gc_uploads()
    return {"media": p["media"]}



# ---------- 음성 트랙 · 자막 ----------
LANGS = {"ko": "Korean (한국어)", "en": "English", "zh": "Simplified Chinese (简体中文)", "ja": "Japanese (日本語)"}
SUB_FS = 0.064  # 자막 글자 크기: 짧은 변 대비
SUB_Y = 0.8  # 자막 기본 세로 위치 (화면 위에서 80%)
SUB_DEFAULT = {"src": "ko", "langs": ["zh", "en"], "cues": [], "on": True, "y": SUB_Y, "size": 1.0, "seg": "short", "show_src": True, "bg": True}
SEGS = ("short", "medium", "long")  # 자막 한 덩어리 길이: 숏폼 / 보통 / 롱폼
# 번역: OpenAI 호환 로컬 서버 (기본 = qwen-start 로 띄우는 Qwen3.8-27B llama-server)
LLM_URL = os.environ.get("VOICE_SHORTS_LLM_URL", "http://127.0.0.1:11435/v1").rstrip("/")
LLM_MODEL = os.environ.get("VOICE_SHORTS_LLM_MODEL", "qwen3.8-27b-local")
LLM_START = Path(os.environ.get("VOICE_SHORTS_LLM_START", "~/.local/bin/qwen-start")).expanduser()  # 꺼져 있으면 실행
CJK_FONTS = {  # (글꼴 이름, 파일) 후보: 중국어 간체 / 일본어
    "zh": [("Hiragino Sans GB", "/System/Library/Fonts/Hiragino Sans GB.ttc"),
           ("Noto Sans CJK SC", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")],
    "ja": [("Hiragino Sans", "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"),
           ("Noto Sans CJK JP", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")],
}
subjobs = {}  # 프로젝트 id -> 자막 만들기 상태


def _subs(p):
    s = {**SUB_DEFAULT, **(p.get("subs") or {})}
    if s["y"] == 0.72:  # 예전 기본 위치(0.72)를 그대로 쓰던 자막은 새 기본 위치로
        s["y"] = SUB_Y
    return s


def _voice_out(p):
    v = p.get("voice")
    return {**v, "url": f"/voices/{v['file']}"} if v else None


class SubsReq(BaseModel):
    src: str = "ko"
    langs: list[str] = []
    cues: list[dict] = []
    on: bool = True
    y: float = SUB_Y
    size: float = 1.0
    seg: str = "short"
    show_src: bool = True  # 원문 줄 보이기 (끄면 번역만)
    bg: bool = True  # 자막 뒤 옅은 검정 배경


class MakeSubs(BaseModel):
    src: str = "ko"
    langs: list[str] = []
    maxc: int = 16  # 한 줄 최대 글자 수 (화면 비율에 따라)
    timeline: Project | None = None  # 음성 트랙이 없으면 이 타임라인 소리로 인식


class AudioReq(BaseModel):
    offset: float | None = None
    vol: float | None = None
    mute: bool | None = None


def _clean_langs(src, langs):
    return [l for l in dict.fromkeys(langs) if l in LANGS and l != src][:2]


@app.post("/api/projects/{pid}/voice")
def upload_voice(pid: str, file: UploadFile):
    _pload(pid)
    name = f"{pid}_{uuid.uuid4().hex[:6]}" + (Path(file.filename or "").suffix.lower() or ".m4a")
    path = VOICES / name
    with path.open("wb") as fp:
        shutil.copyfileobj(file.file, fp)
    try:
        dur = make_short.audio_duration(path)
    except Exception:
        path.unlink(missing_ok=True)
        raise HTTPException(400, "소리가 있는 파일이 아니에요")
    with _plock:
        p = _pload(pid)
        if p.get("voice"):
            (VOICES / p["voice"]["file"]).unlink(missing_ok=True)
        p["voice"] = {"file": name, "name": (file.filename or "음성").rsplit(".", 1)[0], "duration": round(dur, 3),
                      "offset": 0.0, "vol": 1.0}
        _psave(p)
    return {"voice": _voice_out(p), "mute": p.get("mute", False)}


# ---------- SNS 마크: 아이콘(직접 그린 단순한 모양) + @아이디 ----------
SNS = ("threads", "instagram", "x", "youtube", "tiktok", "xiaohongshu")


def _sns_icon(sns, S=120):
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    R = round(S * 0.24)
    bold = make_short.find_font(None)
    if sns == "instagram":  # 노랑→분홍→보라 대각선 그라데이션 + 흰 카메라 모양
        g = Image.new("RGBA", (S, S))
        stops = [(0, (254, 218, 117)), (0.35, (250, 126, 30)), (0.6, (214, 41, 118)), (0.8, (150, 47, 191)), (1, (79, 91, 213))]
        px = g.load()
        for yy in range(S):
            for xx in range(S):
                t = (xx + (S - yy)) / (2 * S)
                for (a, ca), (b, cb) in zip(stops, stops[1:]):
                    if a <= t <= b:
                        f = (t - a) / (b - a)
                        px[xx, yy] = tuple(round(ca[i] + (cb[i] - ca[i]) * f) for i in range(3)) + (255,)
                        break
        mask = Image.new("L", (S, S), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), R, fill=255)
        im.paste(g, (0, 0), mask)
        w = round(S * 0.075)
        d.rounded_rectangle((S * 0.22, S * 0.22, S * 0.78, S * 0.78), round(S * 0.17), outline="white", width=w)
        d.ellipse((S * 0.36, S * 0.36, S * 0.64, S * 0.64), outline="white", width=w)
        d.ellipse((S * 0.64, S * 0.29, S * 0.71, S * 0.36), fill="white")
    elif sns == "youtube":  # 빨간 둥근 사각형 + 흰 삼각형
        d.rounded_rectangle((0, S * 0.15, S - 1, S * 0.85), R, fill=(255, 0, 0))
        d.polygon([(S * 0.41, S * 0.33), (S * 0.41, S * 0.67), (S * 0.69, S * 0.5)], fill="white")
    elif sns == "xiaohongshu":  # 빨간 둥근 사각형 + 小红书
        d.rounded_rectangle((0, 0, S - 1, S - 1), R, fill=(255, 36, 66))
        zh = _font_for("zh")[1]
        try:
            f = ImageFont.truetype(str(zh), round(S * 0.27), index=1)  # 굵은 글꼴이 있으면
        except Exception:
            f = ImageFont.truetype(str(zh), round(S * 0.27))
        d.text((S / 2, S / 2), "小红书", font=f, fill="white", anchor="mm")
    else:  # 검정 둥근 사각형
        d.rounded_rectangle((0, 0, S - 1, S - 1), R, fill=(0, 0, 0))
        if sns == "x":  # 굵은 획 + 가는 획
            d.line((S * 0.27, S * 0.25, S * 0.73, S * 0.75), fill="white", width=round(S * 0.11))
            d.line((S * 0.73, S * 0.25, S * 0.27, S * 0.75), fill="white", width=round(S * 0.05))
        elif sns == "threads":
            d.text((S / 2, S * 0.47), "@", font=ImageFont.truetype(str(bold), round(S * 0.72)), fill="white", anchor="mm")
        elif sns == "tiktok":  # 음표: 하늘색·빨강을 살짝 어긋나게 겹치고 흰색
            def note(dx, dy, c):
                cx, cy, r, w = S * 0.4 + dx, S * 0.66 + dy, S * 0.16, round(S * 0.09)
                d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=c, width=w)
                d.rectangle((cx + r - w, S * 0.16 + dy, cx + r, cy), fill=c)
                d.arc((cx + r - w, S * 0.04 + dy, cx + r + S * 0.24, S * 0.4 + dy), 180, 270, fill=c, width=w)
            note(-S * 0.025, -S * 0.02, (37, 244, 238))
            note(S * 0.025, S * 0.02, (254, 44, 85))
            note(0, 0, "white")
    return im


def _sns_png(sns, handle):
    """SNS 마크 이미지 (아이콘 + 흰 글자 @아이디, 검정 테두리). 미리보기와 내보내기가 같은 이미지를 씀."""
    import hashlib
    from PIL import Image, ImageDraw
    handle = handle.strip()[:40]
    out = CACHE / f"sns_{sns}_{hashlib.md5(handle.encode()).hexdigest()[:10]}_v2.png"
    if out.exists():
        return out
    S, pad = 120, 8
    icon = _sns_icon(sns, S)
    f = ImageFont.truetype(str(make_short.find_font(None)), 78)
    tw = round(f.getlength(handle)) + 2 * pad if handle else 0
    im = Image.new("RGBA", (S + (round(S * 0.22) + tw if handle else 0), S + 2 * pad), (0, 0, 0, 0))
    im.paste(icon, (0, pad), icon)
    if handle:
        ImageDraw.Draw(im).text((S + round(S * 0.22), (S + 2 * pad) / 2), handle, font=f, fill="white", anchor="lm",
                                stroke_width=5, stroke_fill=(0, 0, 0))
    im.save(out)
    return out


@app.get("/api/sns-mark.png")
def sns_mark(sns: str, handle: str = ""):
    if sns not in SNS:
        raise HTTPException(404, "모르는 SNS")
    return FileResponse(_sns_png(sns, handle), headers={"Cache-Control": "max-age=31536000"})


@app.post("/api/projects/{pid}/watermark")
def upload_watermark(pid: str, file: UploadFile, wid: str = ""):
    """워터마크 이미지 (투명 배경 유지, 회전 반영해 PNG 로 저장)."""
    _pload(pid)
    from PIL import Image, ImageOps
    try:
        im = ImageOps.exif_transpose(Image.open(file.file)).convert("RGBA")
    except Exception:
        raise HTTPException(400, "이미지 파일이 아니에요")
    im.thumbnail((1600, 1600))
    wid = "".join(ch for ch in wid if ch.isalnum())[:16]
    name = f"{pid}_{wid}.png" if wid else f"{pid}.png"
    im.save(WMARKS / name)
    return {"img": name, "url": f"/watermarks/{name}?v={int(time.time())}", "w": im.width, "h": im.height}


WMLIB = DATA / "wm_saved.json"  # 저장한 워터마크 (모든 프로젝트에서 다시 쓰기)
_wmlock = threading.Lock()


def _wmlib():
    try:
        return json.loads(WMLIB.read_text(encoding="utf-8"))
    except Exception:
        return []


def _wm_keep_img(name):
    """프로젝트 이미지를 saved_<해시>.png 로 복사 (프로젝트에서 바꾸거나 지워도 남도록). 없으면 None."""
    import hashlib
    src = WMARKS / Path(name or "x").name
    if not name or not src.is_file():
        return None
    if src.name.startswith("saved_"):
        return src.name
    out = "saved_" + hashlib.sha1(src.read_bytes()).hexdigest()[:16] + ".png"
    if not (WMARKS / out).exists():
        shutil.copyfile(src, WMARKS / out)
    return out


def _wm_ok(w):  # 보일 내용이 있는 워터마크인지
    t = w.get("type", "text")
    return (t == "text" and (w.get("text") or "").strip()) or (t == "sns" and w.get("sns")) or (t == "image" and w.get("img"))


def _wm_key(w):  # 같은 내용이면 새로 안 쌓고 덮어씀
    return (w.get("type"), (w.get("text") or "").strip(), w.get("img") or "", w.get("sns") or "", (w.get("handle") or "").strip())


@app.get("/api/wm-saved")
def wm_saved():
    return _wmlib()


@app.post("/api/wm-saved")
def wm_save(w: Watermark):
    d = w.model_dump()
    d.pop("on", None)
    if d["type"] == "image":  # 프로젝트 이미지가 바뀌어도 남도록 따로 복사
        d["img"] = _wm_keep_img(d["img"])
        if not d["img"]:
            raise HTTPException(400, "이미지를 먼저 고르세요")
    elif d["type"] == "text" and not d["text"].strip():
        raise HTTPException(400, "글자를 먼저 쓰세요")
    with _wmlock:
        lib = [x for x in _wmlib() if _wm_key(x) != _wm_key(d)]
        d["id"] = uuid.uuid4().hex[:10]
        lib.insert(0, d)
        tmp = WMLIB.with_suffix(".tmp")
        tmp.write_text(json.dumps(lib, ensure_ascii=False), encoding="utf-8")
        tmp.replace(WMLIB)
    return lib


@app.get("/api/wm-recent")
def wm_recent(exclude: str = ""):
    """다른 프로젝트에서 썼던 워터마크 (최근 수정한 프로젝트 순, 같은 건 하나만). 이미지는 따로 복사해 둠."""
    ps = []
    for f in PROJECTS.glob("*.json"):
        if f.stem == exclude:
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        ps.append((d.get("updated", 0), d.get("name", ""), d.get("wms") or ([d["wm"]] if d.get("wm") else [])))
    out, seen = [], set()
    for _, pname, wl in sorted(ps, key=lambda x: -x[0]):
        for w in wl:
            w = {k: v for k, v in w.items() if k != "on"}
            t = w.get("type", "text")
            if t == "text" and not (w.get("text") or "").strip():
                continue
            if t == "sns" and not w.get("sns"):
                continue
            if t == "image":
                w["img"] = _wm_keep_img(w.get("img"))
                if not w["img"]:
                    continue
            k = _wm_key(w)
            if k in seen:
                continue
            seen.add(k)
            w["id"] = uuid.uuid4().hex[:10]
            w["from"] = pname
            out.append(w)
    return out[:30]


WMSETS = DATA / "wm_sets.json"  # 워터마크 세트 (조합 + 위치 그대로 불러오기)


class WmSetReq(BaseModel):
    name: str
    wms: list[Watermark]


def _wmsets():
    try:
        return json.loads(WMSETS.read_text(encoding="utf-8"))
    except Exception:
        return []


def _wmsets_save(sets):
    tmp = WMSETS.with_suffix(".tmp")
    tmp.write_text(json.dumps(sets, ensure_ascii=False), encoding="utf-8")
    tmp.replace(WMSETS)


def _wm_clean(wl):
    out = []
    for w in wl:
        w = {k: v for k, v in w.items() if k not in ("on", "from")}
        if w.get("type") == "image":
            w["img"] = _wm_keep_img(w.get("img"))
        if _wm_ok(w):
            out.append(w)
    return out


@app.get("/api/wm-sets")
def wm_sets(exclude: str = ""):
    """저장한 세트 + 다른 프로젝트들의 워터마크 조합 (최근 순, 같은 조합은 하나만)."""
    saved = _wmsets()
    seen = {tuple(sorted(_wm_key(w) for w in s["wms"])) for s in saved}
    ps = []
    for f in PROJECTS.glob("*.json"):
        if f.stem == exclude:
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        ps.append((d.get("updated", 0), d.get("name", ""), [w for w in (d.get("wms") or ([d["wm"]] if d.get("wm") else [])) if w.get("on", True)]))
    recent = []
    for _, pname, wl in sorted(ps, key=lambda x: -x[0]):
        wl = _wm_clean(wl)
        k = tuple(sorted(_wm_key(w) for w in wl))
        if not wl or k in seen:
            continue
        seen.add(k)
        recent.append({"id": "", "name": pname, "wms": wl})
    return {"saved": saved, "recent": recent[:15]}


@app.post("/api/wm-sets")
def wm_set_save(req: WmSetReq):
    wl = _wm_clean([w.model_dump() for w in req.wms if w.on])
    if not wl:
        raise HTTPException(400, "켜진 워터마크가 없어요")
    name = req.name.strip()[:40] or "세트"
    with _wmlock:
        sets = [s for s in _wmsets() if s["name"] != name]  # 같은 이름이면 덮어씀
        sets.insert(0, {"id": uuid.uuid4().hex[:10], "name": name, "wms": wl})
        _wmsets_save(sets)
    return wm_sets()


@app.delete("/api/wm-sets/{sid}")
def wm_set_del(sid: str):
    with _wmlock:
        _wmsets_save([s for s in _wmsets() if s["id"] != sid])
    return wm_sets()


@app.delete("/api/wm-saved/{sid}")
def wm_unsave(sid: str):
    with _wmlock:
        lib = [x for x in _wmlib() if x.get("id") != sid]
        tmp = WMLIB.with_suffix(".tmp")
        tmp.write_text(json.dumps(lib, ensure_ascii=False), encoding="utf-8")
        tmp.replace(WMLIB)
    return lib


@app.patch("/api/projects/{pid}/voice")
def set_audio(pid: str, req: AudioReq):
    with _plock:
        p = _pload(pid)
        if p.get("voice") and req.offset is not None:
            p["voice"]["offset"] = round(min(max(req.offset, -3600), 3600), 3)
        if p.get("voice") and req.vol is not None:
            p["voice"]["vol"] = min(max(req.vol, 0), 3)
        if req.mute is not None:
            p["mute"] = req.mute
        _psave(p)
    return {"voice": _voice_out(p), "mute": p.get("mute", False)}


@app.delete("/api/projects/{pid}/voice")
def delete_voice(pid: str):
    with _plock:
        p = _pload(pid)
        if p.get("voice"):
            (VOICES / p["voice"]["file"]).unlink(missing_ok=True)
        p["voice"] = None
        _psave(p)
    return {"voice": None, "mute": p.get("mute", False)}


@app.put("/api/projects/{pid}/subs")
def put_subs(pid: str, req: SubsReq):
    if subjobs.get(pid, {}).get("status") in ("stt", "translate"):
        raise HTTPException(409, "자막을 만드는 중이에요")
    with _plock:
        p = _pload(pid)
        d = req.model_dump()
        d["langs"] = _clean_langs(d["src"], d["langs"])
        d["cues"] = [{"s": round(float(c["s"]), 3), "e": round(float(c["e"]), 3),
                      "t": {k: str(v)[:300] for k, v in (c.get("t") or {}).items() if k in LANGS},
                      **({"g": int(c["g"])} if isinstance(c.get("g"), int) else {}),
                      **{k: min(max(float(c[k]), 0.0), 1.0) for k in ("x", "y") if isinstance(c.get(k), (int, float))}}
                     for c in d["cues"] if float(c["e"]) > float(c["s"])]
        d["y"], d["size"] = min(max(d["y"], 0.05), 0.95), min(max(d["size"], 0.4), 2.5)
        d["seg"] = d["seg"] if d["seg"] in SEGS else "short"
        p["subs"] = d
        _psave(p)
    return {"ok": True}


@app.get("/api/projects/{pid}/subs/status")
def subs_status(pid: str):
    return subjobs.get(pid, {"status": "idle", "progress": 0, "error": None})


class _OneLine:
    """make_short.group_words 에 넘기는 '한 줄' 레이아웃: maxc 글자를 넘으면 한 화면에 안 들어감."""

    def __init__(self, n):
        self.n = n

    def lines(self, text):
        return [text] if len(text) <= self.n else [text] * 3


_llm_lock = threading.Lock()
# 번역 공통 지침: 한국 숏폼은 아이돌·연예인·밈·인터넷 말투가 많아서 이름과 은어를 뜻대로 옮기게 함
TR_GUIDE = (
    "The content is often about Korean pop culture (K-pop idols, actors, variety shows, memes) and uses Korean internet slang. "
    "Names of Korean celebrities, idols and groups: use the name fans who speak the target language actually use "
    "(e.g. 카리나 = aespa's Karina, 장원영 = Jang Wonyoung / 张元英, 뉴진스 = NewJeans). Never turn a name into a different word or name "
    "(카리나 is never 'Carolina'), and never translate a name literally. "
    "Translate slang by meaning, not word by word (e.g. 난리난 = going viral / blowing up, 미쳤다 = insane (as praise), "
    "찢었다 = killed it, 실화냐 = is this for real, 꿀팁 = pro tip, ㅋㅋ = lol). "
    "Sound like a native creator in the target language: short, punchy, natural; never stiff or literal. "
    "Captions must fit on a phone screen: keep the translation about as short as the original, prefer the shorter natural phrasing. ")


def _llm_up():
    try:
        with urllib.request.urlopen(LLM_URL + "/models", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def _llm_ready(st=None):
    """번역 모델 서버가 꺼져 있으면 시작 스크립트로 켜고 기다림."""
    with _llm_lock:
        if _llm_up():
            return
        if not LLM_START.exists():
            raise RuntimeError(f"번역 모델 서버({LLM_URL})가 꺼져 있어요")
        if st is not None:
            st.update(status="translate", lang="model", progress=0)
        subprocess.run([str(LLM_START)], capture_output=True, timeout=600)
        for _ in range(300):
            if _llm_up():
                return
            time.sleep(1)
        raise RuntimeError(f"번역 모델 서버를 켜지 못했어요 ({LLM_START})")


# ---------- 번역 엔진: Claude API(기본) 또는 로컬 LLM ----------
SETTINGS = DATA / "settings.json"  # API 키 등 (이 Mac 에만, 본인만 읽기)
CLAUDE_MODEL = "claude-opus-5-5"
ENGINES = ("claude", "local")


def _settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_settings(d):
    tmp = SETTINGS.with_suffix(".tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(SETTINGS)


def _api_key():
    return _settings().get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY") or ""


def _engine():
    e = _settings().get("translator", "claude")
    return e if e in ENGINES else "claude"


_claude_clients = {}


def _claude(system, user):
    key = _api_key()
    if not key:
        raise RuntimeError("Claude API 키를 먼저 등록하세요 (편집기 오른쪽 위 ⚙ 설정)")
    if key not in _claude_clients:
        _claude_clients.clear()
        _claude_clients[key] = anthropic.Anthropic(api_key=key, max_retries=3)
    try:
        # 서버 쪽 대체 모델: 안전 분류기가 거절하면 같은 요청을 다른 모델로 다시 처리
        r = _claude_clients[key].beta.messages.create(
            model=CLAUDE_MODEL, max_tokens=16000, system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    except anthropic.AuthenticationError:
        raise RuntimeError("Claude API 키가 올바르지 않아요 (⚙ 설정에서 다시 등록)")
    except anthropic.PermissionDeniedError:
        raise RuntimeError("이 API 키로는 Claude Opus 5.5 를 쓸 수 없어요")
    except anthropic.RateLimitError:
        raise RuntimeError("Claude API 사용량 한도에 걸렸어요. 잠시 뒤 다시 해 주세요")
    except anthropic.APIStatusError as e:
        raise RuntimeError(f"Claude API 오류 ({e.status_code}): {e.message[:150]}")
    except anthropic.APIConnectionError:
        raise RuntimeError("Claude API 에 연결할 수 없어요 (인터넷 확인)")
    if r.stop_reason == "refusal":
        raise RuntimeError("Claude 가 이 내용의 번역을 거절했어요")
    return "".join(b.text for b in r.content if b.type == "text").strip()


def _ready(st=None):
    """번역 엔진 준비: Claude 는 키 확인, 로컬은 서버를 켬."""
    if _engine() == "claude":
        if not _api_key():
            raise RuntimeError("Claude API 키를 먼저 등록하세요 (편집기 오른쪽 위 ⚙ 설정)")
    else:
        _llm_ready(st)


def _json_obj(text):
    """```json 울타리나 앞뒤 말이 붙어도 JSON 객체만 꺼냄."""
    a, b = text.find("{"), text.rfind("}")
    return json.loads(text[a:b + 1] if a >= 0 and b > a else text)


def _chat(system, user, json_mode=True, temperature=0.2):
    if _engine() == "claude":
        return _claude(system, user)
    return _chat_local(system, user, json_mode, temperature)


def _chat_local(system, user, json_mode=True, temperature=0.2):
    body = {"model": LLM_MODEL, "temperature": temperature, "max_tokens": 4096,
            "chat_template_kwargs": {"enable_thinking": False},  # Qwen3: 생각 과정 없이 바로 답
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(LLM_URL + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        text = json.loads(r.read())["choices"][0]["message"]["content"] or ""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


SENT_END = re.compile(r"([.?!…~]|요|다|죠|까|네|어|야|지)[\"')\]]*$")


def _sentences(cues, src):
    """자막 조각들을 문장 단위로 묶음 → [[조각 번호, ...], ...]. 자막을 만들 때 기록한 문장 번호(g)가 있으면 그대로,
    없으면 문장 끝 말투·쉼(0.8초 이상)으로 나눔. 한 문장은 최대 6조각."""
    groups, cur = [], []
    for i, c in enumerate(cues):
        cur.append(i)
        nxt = cues[i + 1] if i + 1 < len(cues) else None
        if "g" in c and nxt is not None and "g" in nxt:
            end = nxt["g"] != c["g"]
        else:
            end = nxt is None or nxt["s"] - c["e"] > 0.8 or bool(SENT_END.search((c["t"].get(src) or "").strip()))
        if end or len(cur) >= 6:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def _split_by_time(text, secs, lang):
    """번역문을 조각 길이(초)에 비례해 n 조각으로 나눔 (모델 답이 이상할 때 대비). 중·일은 글자, 나머지는 단어 단위."""
    n = len(secs)
    units, sep = (list(text.replace(" ", "")), "") if lang in ("zh", "ja") else (text.split(), " ")
    if n == 1 or len(units) <= 1:
        return [text] + [""] * (n - 1)
    total, out, i = sum(secs) or n, [], 0
    acc = 0.0
    for k, s in enumerate(secs):
        acc += s
        j = len(units) if k == n - 1 else max(i + 1, min(len(units) - (n - 1 - k), round(len(units) * acc / total)))
        out.append(sep.join(units[i:j]))
        i = j
    return out


def _translate_sentences(cues, groups, src, tgt, on_progress=None, st=None):
    """문장 전체를 먼저 번역한 뒤, 그 번역을 원래 조각 수만큼 시간에 맞춰 나눠 배치 (어순이 달라도 자연스럽게 읽히게).
    반환: 조각마다 번역문."""
    _ready(st)
    if st is not None:
        st.update(status="translate", lang=tgt)
    src_text = lambda i: (cues[i]["t"].get(src) or "").strip()
    script = "\n".join(" ".join(src_text(i) for i in g) for g in groups)
    out = [""] * len(cues)
    B = 12
    for b0 in range(0, len(groups), B):
        batch = groups[b0:b0 + B]
        items = [{"text": " ".join(src_text(i) for i in g), "n": len(g),
                  "secs": [round(cues[i]["e"] - cues[i]["s"], 2) for i in g]} for g in batch]
        system = (f"You are a native-level subtitle localizer for short-form videos (YouTube Shorts / TikTok), "
                  f"translating from {LANGS[src]} to {LANGS[tgt]}. " + TR_GUIDE +
                  "You get the whole transcript for context, then a list of sentences. Each sentence was shown on screen "
                  "as n consecutive subtitle pieces lasting secs seconds each. For each sentence: first translate the WHOLE sentence "
                  "naturally as one sentence (never piece by piece; word order may change completely, e.g. Korean vs English). "
                  "Then split YOUR translation into exactly n pieces in reading order, each roughly proportional to its secs, "
                  "breaking at natural reading points. A piece does not need to match the meaning of the original piece at that time; "
                  "it only needs to read well in sequence. Every piece must be non-empty when the translation has enough words. "
                  "Fix obvious speech-recognition typos using context. "
                  f"Write only in {LANGS[tgt]}. "
                  'Reply with JSON only: {"s": [{"full": "...", "pieces": ["...", ...]}, ...]} with exactly '
                  f"{len(items)} items in the same order.")
        user = f"Whole transcript:\n{script}\n\nSentences:\n" + json.dumps(items, ensure_ascii=False)
        res = None
        for _ in range(2):
            try:
                r = _json_obj(_chat(system, user))["s"]
                if isinstance(r, list) and len(r) == len(items):
                    res = r
                    break
            except Exception:
                pass
        if res is None:
            raise RuntimeError("번역 결과를 읽지 못했어요. 다시 해 주세요")
        for g, it, r in zip(batch, items, res):
            full = str(r.get("full") or "").strip()
            pieces = [str(x).strip() for x in (r.get("pieces") or [])]
            if len(pieces) != it["n"] or (full and not all(pieces[:min(len(full.split()), it["n"])])):
                pieces = _split_by_time(full or " ".join(pieces), it["secs"], tgt)  # 조각 수가 안 맞으면 시간 비례로
            for i, t in zip(g, pieces):
                out[i] = t
        if on_progress:
            on_progress(min(1.0, (b0 + len(batch)) / len(groups)))
    return out


def _translate_cues(st, cues, src, langs):
    groups = _sentences(cues, src)
    for n, lang in enumerate(langs):
        tr = _translate_sentences(cues, groups, src, lang, lambda f: st.update(progress=(n + f) / len(langs)), st)
        for c, t in zip(cues, tr):
            c["t"][lang] = t


def _save_cues(pid, cues, src, langs):
    with _plock:
        p = _pload(pid)
        p["subs"] = {**_subs(p), "src": src, "langs": langs, "cues": cues}
        _psave(p)


def _make_subs(pid, st, req, clips):
    try:
        p = _pload(pid)
        voice = p.get("voice")
        st.update(status="stt", progress=0, phase="audio" if not voice else "stt", load=0)
        if voice:
            audio, off = VOICES / voice["file"], voice["offset"]
        else:  # 타임라인 소리를 wav 로 뽑아서 인식
            audio, off = CACHE / f"tl_{pid}.wav", 0.0
            args, chains, _ = _clip_inputs(clips, 0, 0, video=False)
            graph = ";".join(chains) + ";" + "".join(f"[a{k}]" for k in range(len(clips))) + f"concat=n={len(clips)}:v=0:a=1[a]"
            subprocess.run(["ffmpeg", "-y", "-v", "error", *args, "-filter_complex", graph, "-map", "[a]", "-ac", "1", "-ar", "16000",
                            str(audio)], check=True)
        words = make_short.transcribe(audio, on_progress=lambda f: st.update(progress=f), language=req.src,
                                      on_phase=lambda ph, f: st.update(phase=ph, load=f))
        if not words:
            raise RuntimeError("말소리를 찾지 못했어요")
        phrases = make_short.group_words(words, _OneLine(min(max(6, req.maxc), 90)))
        cues = []
        for i, ph in enumerate(phrases):
            nxt = phrases[i + 1]["start"] if i + 1 < len(phrases) else None
            end = nxt if nxt is not None and nxt - ph["end"] < 0.8 else ph["end"] + 0.4
            cues.append({"s": round(ph["start"] + off, 3), "e": round(end + off, 3), "t": {req.src: ph["text"]}, "g": ph.get("sent")})
        cues = [c for c in cues if c["e"] > 0]
        langs = _clean_langs(req.src, req.langs)
        _save_cues(pid, cues, req.src, langs)  # 인식 결과는 번역 전에도 먼저 저장
        _translate_cues(st, cues, req.src, langs)
        _save_cues(pid, cues, req.src, langs)
        st.update(status="done", progress=1)
    except Exception as e:
        st.update(status="error", error=str(e)[:300])


def _retranslate(pid, st, src, langs):
    try:
        cues = _subs(_pload(pid))["cues"]
        _translate_cues(st, cues, src, langs)
        _save_cues(pid, cues, src, langs)
        st.update(status="done", progress=1)
    except Exception as e:
        st.update(status="error", error=str(e)[:300])


@app.get("/api/busy")
def busy():
    """돌고 있는 작업 수 (scripts/service.sh restart 가 이게 0 이 될 때까지 기다림)."""
    n = sum(1 for j in jobs.values() if j.get("status") in ACTIVE or j.get("status") == "queued")
    n += sum(1 for st in subjobs.values() if st.get("status") in ("stt", "translate"))
    n += sum(1 for st in exports.values() if st.get("status") == "running")
    return {"busy": n}


def _start_sub_job(pid, target, *args):
    st = subjobs.setdefault(pid, {"status": "idle", "progress": 0, "error": None})
    if st["status"] in ("stt", "translate"):
        raise HTTPException(409, "이미 자막을 만드는 중이에요")
    st.update(status="stt", progress=0, error=None, lang=None)
    threading.Thread(target=target, args=(pid, st, *args), daemon=True).start()
    return st


class SettingsReq(BaseModel):
    anthropic_api_key: str | None = None
    translator: str | None = None


def _settings_out():
    st, key = _settings(), _api_key()
    return {"translator": _engine(), "model": CLAUDE_MODEL, "has_key": bool(key),
            "key_hint": ("…" + key[-4:]) if key else "", "key_from_env": bool(key) and not st.get("anthropic_api_key")}


@app.get("/api/settings")
def get_settings():
    return _settings_out()


@app.put("/api/settings")
def put_settings(req: SettingsReq):
    st = _settings()
    if req.anthropic_api_key is not None:
        key = req.anthropic_api_key.strip()
        try:  # 토큰을 쓰지 않는 모델 조회로 키 확인
            anthropic.Anthropic(api_key=key, max_retries=1).models.retrieve(CLAUDE_MODEL)
        except anthropic.AuthenticationError:
            raise HTTPException(400, "API 키가 올바르지 않아요")
        except anthropic.PermissionDeniedError:
            raise HTTPException(400, "이 키로는 Claude Opus 5.5 를 쓸 수 없어요")
        except anthropic.APIStatusError as e:
            raise HTTPException(400, f"키 확인 실패 ({e.status_code})")
        except anthropic.APIConnectionError:
            raise HTTPException(400, "Claude API 에 연결할 수 없어요 (인터넷 확인)")
        st["anthropic_api_key"] = key
    if req.translator is not None:
        if req.translator not in ENGINES:
            raise HTTPException(400, "모르는 번역 엔진")
        st["translator"] = req.translator
    _save_settings(st)
    return _settings_out()


@app.delete("/api/settings/key")
def delete_key():
    st = _settings()
    st.pop("anthropic_api_key", None)
    _save_settings(st)
    return _settings_out()


class TranslateReq(BaseModel):
    text: str
    langs: list[str]


@app.post("/api/translate")
def translate_text(req: TranslateReq):
    """화면 텍스트 번역 (원문 언어는 자동). 줄바꿈 유지."""
    langs = [l for l in dict.fromkeys(req.langs) if l in LANGS][:3]
    if not req.text.strip() or not langs:
        return {"tr": {}}
    try:
        _ready()
        def one(lang):
            return lang, _chat(
                f"You are a native-level localizer of on-screen captions for Korean short-form videos, translating into {LANGS[lang]}. "
                "Detect the source language yourself. If the caption is already in the target language, return it unchanged. "
                + TR_GUIDE +
                "Keep the same line breaks (same number of lines). Reply with the translation only, no quotes or notes.",
                req.text.strip()[:500], json_mode=False, temperature=0.3).strip().strip('"')
        # 언어별로 동시에 (Claude 는 병렬 처리 가능, 로컬은 서버가 차례로 처리)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(len(langs)) as ex:
            out = dict(ex.map(one, langs))
        return {"tr": out}
    except Exception as e:
        raise HTTPException(503, f"번역 실패: {str(e)[:200]}")


@app.post("/api/projects/{pid}/subs/make")
def make_subs(pid: str, req: MakeSubs):
    p = _pload(pid)
    if req.src not in LANGS:
        raise HTTPException(400, "지원하지 않는 언어")
    clips = _clip_list(req.timeline) if req.timeline else []
    if not p.get("voice") and not clips:
        raise HTTPException(400, "음성을 넣거나 타임라인에 영상을 넣어 주세요")
    return _start_sub_job(pid, _make_subs, req, clips)


@app.post("/api/projects/{pid}/subs/translate")
def retranslate(pid: str, req: MakeSubs):
    p = _pload(pid)
    if not _subs(p)["cues"]:
        raise HTTPException(400, "먼저 자막을 만들어 주세요")
    st = _start_sub_job(pid, _retranslate, req.src, _clean_langs(req.src, req.langs))
    st["status"] = "translate"
    return st


def _font_for(lang):
    if lang in CJK_FONTS:
        for name, path in CJK_FONTS[lang]:
            if Path(path).exists():
                return name, path
    path = make_short.find_font(None)
    return ImageFont.truetype(str(path), 20).getname()[0], path


def sub_order(subs):
    """화면에 보일 언어 순서: 원문(끄지 않았으면) → 번역들."""
    return ([subs["src"]] if subs.get("show_src", True) else []) + list(subs["langs"])


def sub_sizes(subs, W, H):
    """언어별 글자 크기(px): 원문·번역 모두 같은 크기 (짧은 변의 6.4% × 크기)."""
    base = min(W, H) * SUB_FS * subs["size"]
    return [round(base) for _ in sub_order(subs)]


def _ass_color(hexc):
    h = (hexc or "#ffffff").lstrip("#")
    h = h if len(h) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in h) else "ffffff"
    return f"&H{h[4:6]}{h[2:4]}{h[0:2]}&".upper()  # ASS 는 BGR 순서


def wrap_balanced(line, font, maxw):
    """화면 폭(maxw px)을 넘는 한 줄을 고르게 여러 줄로. 띄어쓰기에서 끊고, 띄어쓰기 없는 글(중·일)은 글자 사이에서."""
    if font.getlength(line) <= maxw:
        return [line]
    words = line.split(" ")
    sep = " "
    if len(words) == 1:
        words, sep = list(line), ""

    def pack(limit):
        lines = [words[0]]
        for w in words[1:]:
            cand = lines[-1] + sep + w
            if font.getlength(cand) <= limit:
                lines[-1] = cand
            else:
                lines.append(w)
        return lines
    k = len(pack(maxw))
    lo, hi = max(font.getlength(w) for w in words), maxw  # 줄 수는 그대로, 가장 긴 줄은 최대한 짧게
    for _ in range(20):
        mid = (lo + hi) / 2
        if len(pack(mid)) <= k:
            hi = mid
        else:
            lo = mid
    return pack(hi)


def _round_rect(w, h, r):
    """ASS 그리기 명령: 모서리가 둥근 사각형 (0,0)~(w,h)."""
    r = max(0, min(r, w // 2, h // 2))
    k = round(r * 0.45)  # 베지어 근사
    return (f"m {r} 0 l {w - r} 0 b {w - k} 0 {w} {k} {w} {r} l {w} {h - r} b {w} {h - k} {w - k} {h} {w - r} {h} "
            f"l {r} {h} b {k} {h} 0 {h - k} 0 {h - r} l 0 {r} b 0 {k} {k} 0 {r} 0")


def _write_ass(subs, W, H, out, texts=(), wms=()):
    """자막: 언어마다 한 줄(화면 폭을 넘는 줄은 그 줄만 글자를 줄임). texts: [(트랙 번호, Text)] 화면 위 글자."""
    use_subs = subs["on"] and subs["cues"]
    order = sub_order(subs) or [subs["src"]]
    use_subs = use_subs and bool(sub_order(subs))
    fonts = {l: _font_for(l) for l in order}
    sizes = sub_sizes(subs, W, H)
    maxw = W * 0.92
    events = []
    tname = _font_for("ko")[0]
    widest = [0]

    def esc(t, path, fs, maxw):  # 줄마다 화면 폭에 맞춰 고르게 줄바꿈
        font = ImageFont.truetype(str(path), fs)
        lines = [w for l in t.strip().split("\n") for w in (wrap_balanced(l.strip(), font, maxw) if l.strip() else [""])]
        widest[0] = max([widest[0]] + [font.getlength(l) for l in lines])
        return "\\N".join(l.replace("{", "(").replace("}", ")").replace("\\", "/") for l in lines)
    tpath = _font_for("ko")[1]
    for lane, tx in texts:
        fs = max(8, round(min(W, H) * 0.08 * min(max(tx.size, 0.2), 5)))
        maxw = W * 0.9 - (fs * 0.7 if tx.box else 0)
        widest[0] = 0
        parts = []
        if not tx.hs and tx.text.strip():
            parts.append(esc(tx.text, tpath, fs, maxw))
        for lang in tx.tl:  # 번역 줄: 작게(원문을 숨기면 첫 번역은 원문 크기), 언어에 맞는 글꼴
            tfs = fs if tx.hs and not parts else round(fs * 0.62)
            name, path = _font_for(lang) if lang in LANGS else (None, None)
            t = esc(tx.tr.get(lang, ""), path, tfs, maxw) if name and tx.tr.get(lang, "").strip() else ""
            if t:
                parts.append(f"{{\\fn{name}\\fs{tfs}}}" + t.replace("\\N", f"\\N{{\\fs{tfs}}}"))
        if not parts:
            continue
        body = "\\N".join(parts)
        half = widest[0] / 2 + (fs * 0.35 if tx.box else fs * 0.06)  # 글자 덩어리가 화면 밖으로 안 나가게
        x = round(min(max(min(max(tx.x, 0), 1) * W, half), W - half)) if half * 2 < W else W // 2
        y = round(min(max(tx.y, 0), 1) * H)
        style = "Box" if tx.box else "Txt"
        bord = round(fs * 0.25) if tx.box else max(2, round(fs * 0.06))
        events.append(f"Dialogue: {lane + 1},{make_short.ass_time(tx.t)},{make_short.ass_time(tx.t + tx.d)},{style},,0,0,0,,"
                      f"{{\\an5\\pos({x},{y})\\fn{tname}\\fs{fs}\\bord{bord}\\1c{_ass_color(tx.color)}}}{body}")
    for wm in [w for w in wms if w.on and w.type == "text" and w.text.strip()]:  # 글자 워터마크: 영상 내내, 맨 위
        fs = max(8, round(min(W, H) * 0.045 * min(max(wm.size, 0.2), 5)))
        t = wm.text.strip().replace("\n", " ").replace("{", "(").replace("}", ")").replace("\\", "/")
        half = ImageFont.truetype(str(tpath), fs).getlength(t) / 2 + fs * 0.1
        x = round(min(max(wm.x * W, half), W - half)) if half * 2 < W else W // 2
        y = round(min(max(wm.y * H, fs * 0.7), H - fs * 0.7))
        a = f"{round((1 - min(max(wm.opacity, 0.05), 1)) * 255):02X}"
        events.append(f"Dialogue: 99,0:00:00.00,99:59:59.00,Txt,,0,0,0,,"
                      f"{{\\an5\\pos({x},{y})\\fn{tname}\\fs{fs}\\bord{max(1, round(fs * 0.06))}\\alpha&H{a}&}}{t}")
    for c in (subs["cues"] if use_subs else []):
        parts, widest, boxh, bw_ = [], 0, 0.0, 0.0
        for lang, fs in zip(order, sizes):
            t = (c["t"].get(lang) or "").replace("\n", " ").replace("{", "(").replace("}", ")").replace("\\", "/").strip()
            if not t:
                continue
            name, path = fonts[lang]
            f = fs  # 화면 폭을 넘으면 최대 2줄로 고르게 나누고, 그래도 넘치면 글자를 줄임
            lines = wrap_balanced(t, ImageFont.truetype(str(path), f), maxw)
            while len(lines) > 2 and f > 12:
                f = int(f * 0.9)
                lines = wrap_balanced(t, ImageFont.truetype(str(path), f), maxw)
            font = ImageFont.truetype(str(path), f)
            widest = max([widest] + [font.getlength(l) for l in lines])
            a_, d_ = font.getmetrics()  # libass 는 \fs 를 (위+아래 높이)로 맞춰서 PIL 보다 작게 그림
            bw_ = max(bw_, max(font.getlength(l) for l in lines) * f / max(a_ + d_, 1))
            parts.append(f"{{\\fn{name}\\fs{f}\\bord{max(2, round(f * 0.08))}}}" + "\\N".join(lines))
            boxh += len(lines) * f * 1.12
        if parts:  # 자막마다 위치(x, y)를 따로 정할 수 있음 (없으면 전체 기본 위치). 화면 밖으로 안 나가게
            half = widest / 2 + 4
            x = round(min(max(c.get("x", 0.5) * W, half), W - half)) if half * 2 < W else W // 2
            y = round(c.get("y", subs["y"]) * H)
            if subs.get("bg", True):  # 옅은 검정 배경 (글자 덩어리를 감싸는 둥근 상자, 글자보다 먼저 그려 뒤에 깔림)
                px, py = sizes[0] * 0.4, sizes[0] * 0.18
                bw, bh = min(bw_ + 2 * px, W), boxh + 2 * py
                x0, y0 = round(max(0, x - bw / 2)), round(y - bh / 2)
                events.append(f"Dialogue: 0,{make_short.ass_time(c['s'])},{make_short.ass_time(c['e'])},Sub,,0,0,0,,"
                              f"{{\\an7\\pos({x0},{y0})\\bord0\\shad0\\1c&H000000&\\1a&HA6&\\p1}}{_round_rect(round(bw), round(bh), round(sizes[0] * 0.25))}{{\\p0}}")
            events.append(f"Dialogue: 0,{make_short.ass_time(c['s'])},{make_short.ass_time(c['e'])},Sub,,0,0,0,,"
                          f"{{\\an5\\pos({x},{y})}}" + "\\N".join(parts))
    out.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{fonts[order[0]][0]},{sizes[0]},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,4,0,5,0,0,0,1
Style: Txt,{tname},80,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,4,0,5,0,0,0,1
Style: Box,{tname},80,&H00FFFFFF,&H00FFFFFF,&H40000000,&H40000000,-1,0,0,0,100,100,0,0,3,20,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(events) + "\n", encoding="utf-8")


exports = {}  # 프로젝트 id -> 내보내기 상태
IDLE = {"status": "idle", "progress": 0.0, "url": None, "error": None}


def _atempo(sp):
    """atempo 는 한 번에 0.5~2배만 확실하므로 여러 번 이어 붙임 (예: 0.1 = 0.5×0.5×0.5×0.8)."""
    parts = []
    while sp < 0.5:
        parts.append(0.5)
        sp /= 0.5
    while sp > 2:
        parts.append(2.0)
        sp /= 2
    return parts + [sp]


def _clip_inputs(clips, W, H, video=True):
    """클립마다 ffmpeg 입력과 필터 체인 [v{k}] [a{k}] 을 만듦."""
    FPS = make_short.FPS
    args, chains, n = [], [], 0
    for k, (path, info, a, b, sp, cr) in enumerate(clips):
        if info["image"]:  # 사진: 같은 장면을 (b-a) 초 동안
            args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{b - a:.3f}", "-i", str(path)]
        else:
            args += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(path)]
        vi = n
        n += 1
        if info["audio"]:
            ai = f"{vi}:a:0"
        else:
            args += ["-f", "lavfi", "-t", f"{(b - a) / sp:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
            ai, n = f"{n}:a", n + 1
        tempo = ""
        if info["audio"] and sp != 1:
            tempo = "," + ",".join(f"atempo={t:.6f}" for t in _atempo(sp))
        if video:
            crop = f"crop=iw*{cr.w:.5f}:ih*{cr.h:.5f}:iw*{cr.x:.5f}:ih*{cr.y:.5f}," if cr else ""
            chains.append(f"[{vi}:v:0]setpts=(PTS-STARTPTS)/{sp:.6f},{crop}scale={W}:{H}:force_original_aspect_ratio=decrease,"
                          f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS},format=yuv420p[v{k}]")
        chains.append(f"[{ai}]asetpts=PTS-STARTPTS{tempo},aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a{k}]")
    return args, chains, n


def _voice_chain(n, voice):
    """음성 트랙(입력 n번)을 타임라인 위치(offset 초)에 맞춤 → [nv]"""
    off = voice["offset"]
    shift = f"adelay={int(off * 1000)}:all=1" if off >= 0 else f"atrim=start={-off:.3f},asetpts=PTS-STARTPTS"
    return f"[{n}:a:0]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={voice.get('vol', 1.0):.3f},{shift}[nv]"


def _export(st, clips, out, W, H, voice=None, mute=False, ass=None, ovs=(), min_total=0.0, wm_imgs=()):
    """메인 트랙을 이어 붙이고(크롭 후 화면 비율이 다르면 검정 여백), 위 트랙 클립들을 그 시각에 겹쳐 올린 W×H 30fps mp4.
    소리는 모든 트랙 + 음성 트랙을 섞고, 자막을 구움. ovs: [(path, info, a, b, sp, crop, t0)] 아래 트랙부터."""
    FPS = make_short.FPS
    args, chains, n = _clip_inputs(clips, W, H)
    main = sum((b - a) / sp for _, _, a, b, sp, _ in clips)
    total = max([main, min_total] + [t0 + (b - a) / sp for _, _, a, b, sp, _, t0 in ovs])
    segs = len(clips)
    if total - main > 0.01:  # 위 트랙이 메인보다 길면 검정 화면으로 메인을 늘림
        pad = total - main
        args += ["-f", "lavfi", "-t", f"{pad:.3f}", "-i", f"color=c=black:s={W}x{H}:r={FPS}",
                 "-f", "lavfi", "-t", f"{pad:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        chains.append(f"[{n}:v]setsar=1,format=yuv420p[v{segs}];[{n + 1}:a]aformat=sample_fmts=fltp:channel_layouts=stereo[a{segs}]")
        n += 2
        segs += 1
    graph = ";".join(chains) + ";" + "".join(f"[v{k}][a{k}]" for k in range(segs)) + f"concat=n={segs}:v=1:a=1[b0][a0]"
    base, mix = "b0", []
    for j, (path, info, a, b, sp, cr, t0) in enumerate(ovs):
        if info["image"]:
            args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{b - a:.3f}", "-i", str(path)]
        else:
            args += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(path)]
        vi, n = n, n + 1
        crop = f"crop=iw*{cr.w:.5f}:ih*{cr.h:.5f}:iw*{cr.x:.5f}:ih*{cr.y:.5f}," if cr else ""
        t1 = t0 + (b - a) / sp
        graph += (f";[{vi}:v:0]setpts=(PTS-STARTPTS)/{sp:.6f},fps={FPS},{crop}"
                  f"scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,format=yuva420p,"
                  f"setpts=PTS+{t0:.3f}/TB[o{j}]"
                  f";[{base}][o{j}]overlay=x=(W-w)/2:y=(H-h)/2:eof_action=pass:enable='between(t,{t0:.3f},{t1:.3f})'[b{j + 1}]")
        base = f"b{j + 1}"
        if info["audio"]:
            tempo = "," + ",".join(f"atempo={t:.6f}" for t in _atempo(sp)) if sp != 1 else ""
            graph += (f";[{vi}:a:0]asetpts=PTS-STARTPTS{tempo},aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                      f"adelay={int(t0 * 1000)}:all=1[oa{j}]")
            mix.append(f"[oa{j}]")
    graph += f";[{base}]format=yuv420p" + (f",subtitles=filename={ass}" if ass else "") + ("[w0]" if wm_imgs else "[v]")
    for k, (path, x, y, w, h, op) in enumerate(wm_imgs):  # 이미지·SNS 워터마크: 맨 위에 영상 내내
        args += ["-loop", "1", "-i", str(path)]
        last = k == len(wm_imgs) - 1
        graph += (f";[{n}:v]scale={w}:{h},format=rgba,colorchannelmixer=aa={op:.3f}[wm{k}]"
                  f";[w{k}][wm{k}]overlay=x={x}:y={y}:shortest=1" + (",format=yuv420p[v]" if last else f"[w{k + 1}]"))
        n += 1
    clip_audio = "[a0]"
    if mix:
        graph += f";[a0]{''.join(mix)}amix=inputs={1 + len(mix)}:duration=first:normalize=0[am]"
        clip_audio = "[am]"
    graph += f";{clip_audio}volume={0 if mute else 1}[a1]"
    if voice:
        args += ["-i", str(VOICES / voice["file"])]
        graph += ";" + _voice_chain(n, voice) + ";[a1][nv]amix=inputs=2:duration=first:normalize=0[a]"
    else:
        graph += ";[a1]anull[a]"
    try:
        make_short.run_ffmpeg([*args, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", *make_short.ENCODE, str(out)],
                              total, lambda p: st.update(progress=p))
        st.update(status="done", progress=1.0, url=f"/exports/{out.name}")
    except Exception as e:
        st.update(status="error", error=str(e)[:300])


def _clip_list(p, src=None):
    clips = []
    for c in (p.clips if src is None else src):
        path, _, _, _ = _media(c.m)
        info = _media_item(c.m)
        if c.m == BLACK:  # 검정 화면은 내보낼 화면 크기 그대로 (위 트랙에서도 화면 전체를 덮음)
            path = _black_png(*_canvas(p))
        a, b = max(c.i, 0), min(c.o, info["duration"])
        if b - a > 0.03:
            cr = c.c
            if cr:
                x, y = min(max(cr.x, 0), 0.95), min(max(cr.y, 0), 0.95)
                cr = Crop(x=x, y=y, w=min(max(cr.w, 0.02), 1 - x), h=min(max(cr.h, 0.02), 1 - y))
            clips.append((path, info, a, b, min(max(c.s, 0.1), 10), cr) + ((max(c.t, 0.0),) if src is not None else ()))
    return clips


def _canvas(p):
    W, H = p.size if p.size and len(p.size) == 2 else (make_short.W, make_short.H)
    return tuple(min(max(int(v) // 2 * 2, 16), 3840) for v in (W, H))


@app.post("/api/projects/{pid}/export")
def start_export(pid: str, p: Project):
    saved = _pload(pid)
    st = exports.setdefault(pid, dict(IDLE))
    if st["status"] == "running":
        raise HTTPException(409, "이미 내보내는 중이에요")
    clips = _clip_list(p)
    ovs = [o for t in p.tracks for o in sorted(_clip_list(p, t), key=lambda o: o[6])]
    texts = [(lane, tx) for lane, row in enumerate(p.texts) for tx in row if tx.d > 0.03 and tx.text.strip()]
    if not clips and not ovs:
        raise HTTPException(400, "영상을 하나 이상 넣어 주세요")
    safe = "".join(ch for ch in saved["name"] if ch.isalnum() or ch in " -_").strip().replace(" ", "_") or "edit"
    out = EXPORTS / f"{safe}_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    W, H = _canvas(p)
    subs = _subs(saved)
    ass = None
    wms = [w for w in (p.wms or ([p.wm] if p.wm else [])) if w.on]
    wm_imgs = []
    from PIL import Image
    for wm in wms:
        if wm.type == "image" and wm.img and (WMARKS / wm.img).exists():
            path = WMARKS / wm.img
            iw, ih = Image.open(path).size
            w = max(2, round(W * 0.22 * min(max(wm.size, 0.1), 5)) // 2 * 2)  # 이미지: 화면 폭의 22%
            h = max(2, round(w * ih / iw) // 2 * 2)
        elif wm.type == "sns" and wm.sns in SNS:
            path = _sns_png(wm.sns, wm.handle)
            iw, ih = Image.open(path).size
            h = max(2, round(min(W, H) * 0.05 * min(max(wm.size, 0.1), 5)) // 2 * 2)  # SNS: 짧은 변의 5% 높이
            w = max(2, round(h * iw / ih) // 2 * 2)
        else:
            continue
        x = round(min(max(wm.x * W - w / 2, 0), max(W - w, 0)))
        y = round(min(max(wm.y * H - h / 2, 0), max(H - h, 0)))
        wm_imgs.append((path, x, y, w, h, min(max(wm.opacity, 0.05), 1)))
    if (subs["on"] and subs["cues"]) or texts or any(w.type == "text" and w.text.strip() for w in wms):
        ass = CACHE / f"subs_{pid}.ass"
        _write_ass(subs, W, H, ass, texts, wms)
    st.update(status="running", progress=0.0, url=None, error=None)
    threading.Thread(target=_export, args=(st, clips, out, W, H, saved.get("voice"), saved.get("mute", False), ass, ovs,
                                                   max([tx.t + tx.d for _, tx in texts], default=0.0), wm_imgs),
                     daemon=True).start()
    return {"ok": True}


@app.get("/api/projects/{pid}/export")
def export_status(pid: str):
    return exports.get(pid, IDLE)


app.mount("/jobs", StaticFiles(directory=JOBS), name="jobs")
app.mount("/media", StaticFiles(directory=MEDIA), name="media")
app.mount("/exports", StaticFiles(directory=EXPORTS), name="exports")
app.mount("/voices", StaticFiles(directory=VOICES), name="voices")
app.mount("/watermarks", StaticFiles(directory=WMARKS), name="watermarks")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
