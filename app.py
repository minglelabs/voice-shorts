#!/usr/bin/env python3
"""웹 UI: 음성 파일 업로드 → 음성 인식(단어 타임스탬프) → 자막 구절 확인/수정 → 쇼츠 영상 생성.

실행: python app.py  (http://localhost:8000)
"""
import threading
import time
import uuid
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import make_short

ROOT = Path(__file__).parent
JOBS = ROOT / "jobs"
JOBS.mkdir(exist_ok=True)

app = FastAPI()
jobs = {}  # id -> 업로드한 음성 파일 경로
lock = threading.Lock()  # 무거운 작업(음성 인식/렌더링)은 한 번에 하나씩


@app.get("/")
def index():
    return FileResponse(ROOT / "index.html")


@app.post("/api/transcribe")
def transcribe(file: UploadFile):
    job_id = uuid.uuid4().hex[:12]
    d = JOBS / job_id
    d.mkdir()
    audio = d / ("input" + (Path(file.filename or "").suffix or ".m4a"))
    audio.write_bytes(file.file.read())
    with lock:
        try:
            words = make_short.transcribe(audio)
        except Exception as e:
            raise HTTPException(400, f"음성 인식 실패: {e}")
    jobs[job_id] = audio
    layout = make_short.Layout(make_short.find_font(None), 92)
    return {"id": job_id, "phrases": make_short.group_words(words, layout)}


class Phrase(BaseModel):
    start: float
    end: float
    text: str


class RenderReq(BaseModel):
    id: str
    phrases: list[Phrase]
    thumb: str
    size: int = 92


@app.post("/api/render")
def render(req: RenderReq):
    audio = jobs.get(req.id)
    if not audio:
        raise HTTPException(404, "작업을 찾을 수 없음. 음성 파일을 다시 올려주세요")
    thumb_lines = [l.strip() for l in req.thumb.splitlines() if l.strip()] or [" "]
    with lock:
        make_short.render(audio, [p.model_dump() for p in req.phrases], thumb_lines, JOBS / req.id, req.size)
    v = int(time.time())
    return {"video": f"/jobs/{req.id}/short.mp4?v={v}", "thumbnail": f"/jobs/{req.id}/thumbnail.png?v={v}"}


app.mount("/jobs", StaticFiles(directory=JOBS), name="jobs")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
