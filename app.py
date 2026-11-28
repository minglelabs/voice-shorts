#!/usr/bin/env python3
"""웹 UI: 음성 파일 업로드 → 음성 인식 → 자막 스크립트 확인/수정 → 쇼츠 영상 생성.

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
MODEL = "small"

app = FastAPI()
jobs = {}  # id -> {"audio": Path, "asr": transcribe 결과}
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
            asr = make_short.transcribe(audio, MODEL)
        except Exception as e:
            raise HTTPException(400, f"음성 인식 실패: {e}")
    jobs[job_id] = {"audio": audio, "asr": asr}
    return {"id": job_id, "text": asr[0]}


class RenderReq(BaseModel):
    id: str
    script: str
    thumb: str
    size: int = 92


@app.post("/api/render")
def render(req: RenderReq):
    job = jobs.get(req.id)
    if not job:
        raise HTTPException(404, "작업을 찾을 수 없음. 음성 파일을 다시 올려주세요")
    if not req.script.strip():
        raise HTTPException(400, "스크립트가 비어 있음")
    thumb_lines = [l.strip() for l in req.thumb.splitlines() if l.strip()] or [" "]
    with lock:
        timeline = make_short.render(job["audio"], req.script, thumb_lines,
                                     JOBS / req.id, job["asr"], req.size)
    v = int(time.time())
    return {
        "video": f"/jobs/{req.id}/short.mp4?v={v}",
        "thumbnail": f"/jobs/{req.id}/thumbnail.png?v={v}",
        "timeline": [{"start": s, "end": e, "text": " / ".join(l)} for s, e, l in timeline],
    }


app.mount("/jobs", StaticFiles(directory=JOBS), name="jobs")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
