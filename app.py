#!/usr/bin/env python3
"""웹 UI: 음성 파일 여러 개 업로드 → 순서대로 음성 인식 + 영상 생성(큐) → 자막/썸네일 수정 후 다시 만들기.

실행: python app.py  (http://localhost:8000)
"""
import io
import json
import queue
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

import make_short

ROOT = Path(__file__).parent
JOBS = ROOT / "jobs"
JOBS.mkdir(exist_ok=True)
STATS = JOBS / "stats.json"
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
        job = jobs[job_id]
        job["task"], job["error"] = pending.pop(job_id), None
        try:
            if job["task"] == "full":
                if not make_short._models:
                    job["status"], job["phase_start"] = "model", time.time()
                    make_short.load_model()
                job["status"], job["phase_start"], job["p_stt"] = "stt", time.time(), 0.0
                words = make_short.transcribe(job["audio"], on_progress=lambda p: job.update(p_stt=p))
                learn("stt", (time.time() - job["phase_start"]) / job["duration"])
                layout = make_short.Layout(make_short.find_font(None), SIZE)
                job["phrases"] = make_short.group_words(words, layout)
                if not job["thumb"].strip() and job["phrases"]:  # 썸네일 문구를 안 정했으면 첫 구절로
                    job["thumb"] = "\n".join(layout.lines(job["phrases"][0]["text"]))
                job["rev"] += 1
            job["status"], job["phase_start"], job["p_render"] = "render", time.time(), 0.0
            thumb_lines = [l.strip() for l in job["thumb"].splitlines() if l.strip()] or [" "]
            make_short.render(job["audio"], job["phrases"], thumb_lines, job["dir"], SIZE,
                              on_progress=lambda p: job.update(p_render=p))
            learn("render", max(time.time() - job["phase_start"] - K["render_base"], 0) / job["duration"])
            job["status"], job["version"] = "done", int(time.time())
        except Exception as e:
            job["status"], job["error"] = "error", str(e)[:300]
        if job_id in pending:  # 처리 중에 다시 만들기 요청이 들어온 경우
            job["status"] = "queued"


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


@app.post("/api/jobs")
def create_jobs(files: list[UploadFile]):
    ids = []
    for f in files:
        job_id = uuid.uuid4().hex[:12]
        d = JOBS / job_id
        d.mkdir()
        audio = d / ("input" + (Path(f.filename or "").suffix or ".m4a"))
        audio.write_bytes(f.file.read())
        try:
            dur = make_short.audio_duration(audio)
        except Exception:
            raise HTTPException(400, f"오디오를 읽을 수 없음: {f.filename}")
        jobs[job_id] = {"id": job_id, "name": f.filename, "audio": audio, "dir": d, "duration": dur,
                        "status": "queued", "task": "full", "error": None, "phrases": None, "rev": 0,
                        "thumb": "", "version": 0, "p_stt": 0.0, "p_render": 0.0, "phase_start": 0.0}
        enqueue(job_id, "full")
        ids.append(job_id)
    return {"ids": ids}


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
            "id": j["id"], "name": j["name"], "duration": j["duration"], "status": j["status"],
            "task": j["task"], "error": j["error"], "progress": round(p, 4), "eta": round(rem, 1),
            "rev": j["rev"], "phrases": j["phrases"], "thumb": j["thumb"],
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


@app.post("/api/jobs/{job_id}/render")
def rerender(job_id: str, req: RenderReq):
    job = jobs.get(job_id)
    if not job or job["phrases"] is None:
        raise HTTPException(404, "음성 인식이 끝난 작업만 다시 만들 수 있어요")
    job["phrases"] = [p.model_dump() for p in req.phrases]
    job["thumb"] = req.thumb
    enqueue(job_id, "render")
    return {"ok": True}


app.mount("/jobs", StaticFiles(directory=JOBS), name="jobs")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
