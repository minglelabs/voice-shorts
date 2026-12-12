"""voice-shorts API 예시: 영상 하나 → 자막 + 번역 → mp4.

    ~/voice-shorts/.venv/bin/python docs/api_example.py 영상.mp4 --src ko --langs zh en --out out.mp4

표준 라이브러리만 씀 (다른 프로젝트에서 복사해 써도 됨). 서버: http://127.0.0.1:8000 (docs/API.md)
"""
import argparse
import json
import mimetypes
import os
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

BASE = os.environ.get("VOICE_SHORTS_URL", "http://127.0.0.1:8000")


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {path} → {e.code}: {e.read().decode()[:300]}")


def upload(path, files, field="files"):
    """multipart/form-data 업로드."""
    bnd = uuid.uuid4().hex
    body = b""
    for f in files:
        f = Path(f)
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        body += (f"--{bnd}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{f.name}\"\r\n"
                 f"Content-Type: {ctype}\r\n\r\n").encode() + f.read_bytes() + b"\r\n"
    body += f"--{bnd}--\r\n".encode()
    req = urllib.request.Request(BASE + path, data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={bnd}"})
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def wait(path, busy, label):
    """백그라운드 작업이 끝날 때까지 상태를 봄."""
    while True:
        s = call("GET", path)
        if s["status"] not in busy:
            if s["status"] == "error":
                raise SystemExit(f"{label} 실패: {s.get('error')}")
            if s["status"] == "idle":
                raise SystemExit(f"{label} 작업이 사라졌어요 (서버가 다시 켜졌을 수 있음). 다시 시작하세요")
            return s
        print(f"  {label}: {s['status']} {s.get('phase') or s.get('lang') or ''} {round(s.get('progress', 0) * 100)}%", end="\r")
        time.sleep(1.5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--src", default="ko", help="말하는 언어 (ko/en/zh/ja)")
    ap.add_argument("--langs", nargs="*", default=["zh", "en"], help="번역 언어 (최대 2개)")
    ap.add_argument("--ratio", default="9:16", help="auto / 9:16 / 16:9 / 1:1 / 4:5")
    ap.add_argument("--seg", default="short", choices=["short", "medium", "long"], help="자막 덩어리 길이")
    ap.add_argument("--wm", default="", help="글자 워터마크 (예: @mingle)")
    ap.add_argument("--out", default="out.mp4")
    a = ap.parse_args()

    pid = call("POST", "/api/projects", {"name": Path(a.video).stem})["id"]
    print("프로젝트", pid)
    up = upload(f"/api/projects/{pid}/media", [a.video])
    if not up["ids"]:
        raise SystemExit(f"영상이 아니에요: {up['skipped']}")
    mid = up["ids"][0]
    dur = next(m["duration"] for m in call("GET", "/api/media") if m["id"] == mid)

    timeline = {"clips": [{"m": mid, "i": 0, "o": dur}], "tracks": [], "texts": [], "ratio": a.ratio,
                "wms": [{"on": True, "type": "text", "text": a.wm, "x": 0.85, "y": 0.06}] if a.wm else []}
    call("PUT", f"/api/projects/{pid}", timeline)

    base = {"9:16": 16, "4:5": 16, "1:1": 20, "16:9": 30}.get(a.ratio, 16)
    maxc = round(base * {"short": 1, "medium": 1.7, "long": 2.6}[a.seg])
    call("POST", f"/api/projects/{pid}/subs/make", {"src": a.src, "langs": a.langs, "maxc": maxc, "timeline": timeline})
    wait(f"/api/projects/{pid}/subs/status", ("stt", "translate"), "자막")
    subs = call("GET", f"/api/projects/{pid}")["subs"]
    print(f"\n자막 {len(subs['cues'])}개. 첫 자막: {subs['cues'][0]['t'] if subs['cues'] else '-'}")

    call("POST", f"/api/projects/{pid}/export", timeline)
    s = wait(f"/api/projects/{pid}/export", ("running",), "내보내기")
    with urllib.request.urlopen(BASE + urllib.parse.quote(s["url"])) as r, open(a.out, "wb") as f:
        shutil.copyfileobj(r, f)
    print(f"\n완료: {a.out} (프로젝트 {pid} 는 편집기에서 열어 고칠 수 있어요)")


if __name__ == "__main__":
    main()
