# voice-shorts API 가이드 (다른 세션·스크립트용)

편집기 화면이 하는 일은 전부 아래 HTTP API로 할 수 있습니다. 영상 올리기, 자동 자막(음성 인식), 번역, 화면 텍스트, 워터마크, 내보내기 모두입니다.

- **주소:** `http://127.0.0.1:8000`. 같은 Mac 안에서만 열립니다. 인증은 없습니다.
- **자동 문서:** <http://127.0.0.1:8000/docs>에 모든 엔드포인트와 입력 형식이 나옵니다.
- **서버:** launchd 서비스로 항상 켜져 있습니다. 확인은 `~/voice-shorts/scripts/service.sh status`로 합니다. 다시 켜기는 `restart`이며, 돌고 있는 작업이 끝날 때까지 기다립니다. **세션 셸에서 직접 띄우지 마세요.**
- **데이터:** `~/.voice-shorts/`에 있습니다. 내보낸 mp4는 `~/.voice-shorts/exports/`에 생깁니다.
- **언어 코드:** `ko`(한국어), `en`(영어), `zh`(중국어 간체), `ja`(일본어).
- **시간:** 모든 시간 단위는 초(float)입니다.

## 한눈에 보는 흐름

1. 프로젝트 만들기: `POST /api/projects`
2. 영상 올리기: `POST /api/projects/{pid}/media`. 미디어 id를 받습니다.
3. 영상 길이 확인: `GET /api/media`
4. 타임라인 정하기: 클립 목록(아래 "타임라인 JSON")을 만들고 `PUT /api/projects/{pid}`로 저장합니다.
5. 자동 자막과 번역: `POST /api/projects/{pid}/subs/make`. 끝날 때까지 `GET .../subs/status`를 반복해서 봅니다.
6. 자막 확인·수정: `GET /api/projects/{pid}`의 `subs`를 읽고, `PUT /api/projects/{pid}/subs`로 고칩니다.
7. 내보내기: `POST /api/projects/{pid}/export`. `GET .../export`로 상태를 보다가, 끝나면 `url`을 받거나 파일을 바로 씁니다.

자막과 내보내기는 **백그라운드 작업**입니다. 시작 요청은 바로 돌아오고, 끝났는지는 상태 API를 1~2초 간격으로 확인해야 합니다.

## 1. 프로젝트

```bash
curl -s -X POST localhost:8000/api/projects -H 'Content-Type: application/json' -d '{"name":"내 쇼츠"}'
# → {"id":"3750a2c35f","name":"내 쇼츠","clips":[],"media":[],...}
```

| 하는 일 | 요청 |
|---|---|
| 목록 | `GET /api/projects` |
| 전체 상태 | `GET /api/projects/{pid}` (clips, tracks, texts, wms, media, subs, voice …) |
| 이름 바꾸기 | `PATCH /api/projects/{pid}` `{"name":"..."}` |
| 삭제 | `DELETE /api/projects/{pid}` |

## 2. 영상·사진 올리기

```bash
curl -s -X POST localhost:8000/api/projects/$PID/media -F files=@a.mp4 -F files=@b.mov
# → {"ids":["u_1a2b3c4d5e6f", ...], "skipped":[], "media":[...]}
```

- 올린 파일마다 미디어 id(`u_...`)가 나옵니다. 사진도 올릴 수 있고, 정지 화면으로 원하는 길이만큼 씁니다.
- 영상이 아닌 파일은 `skipped`에 들어갑니다.
- 검정 화면은 올릴 필요 없이 id `b_black`을 쓰면 됩니다.
- 쇼츠 만들기 탭에서 만든 영상은 `j_...` id로 이미 들어 있습니다.

길이와 크기는 `GET /api/media`에서 확인합니다. 항목마다 `id`, `duration`, `width`, `height`, `audio`, `image`가 나옵니다.

## 3. 타임라인 JSON (Project)

타임라인을 저장할 때와 자막 만들기·내보내기를 요청할 때 모두 이 형식을 씁니다.

```json
{
  "clips":  [ {"m":"u_1a2b3c4d5e6f","i":0,"o":12.5}, {"m":"u_...","i":3,"o":8,"s":1.5} ],
  "tracks": [ [ {"m":"u_...","i":0,"o":4,"t":2.0} ] ],
  "texts":  [ [ {"t":0,"d":3,"text":"제목","x":0.5,"y":0.2,"size":1,"color":"#ffffff","box":false,"tl":["en"],"tr":{"en":"Title"}} ] ],
  "wms":    [ {"on":true,"type":"text","text":"@mingle","x":0.85,"y":0.06,"size":1,"opacity":0.7} ],
  "ratio":  "9:16",
  "size":   null
}
```

**클립 (`clips`, `tracks`의 항목)**
- 필드:
  - `m`: 미디어 id
  - `i`/`o`: 원본 영상의 시작/끝 초
  - `s`: 속도 (기본 1)
  - `c`: 크롭 `{x,y,w,h}`, 원본 대비 0~1
- `clips`는 **메인 트랙**입니다. 클립이 순서대로 이어 붙고, 타임라인 길이는 `Σ (o-i)/s`입니다.
- `tracks`는 **위 트랙들**입니다.
  - 순서는 아래 트랙에서 위 트랙 순입니다. 위에 있는 트랙일수록 화면 위에 보입니다.
  - 각 클립은 `t`(타임라인 시작 초)에 놓입니다.
  - 소리는 모든 트랙이 섞입니다.

**화면 텍스트 (`texts`)**
- 텍스트 트랙들의 배열입니다. 순서는 아래 트랙에서 위 트랙 순입니다.
- 필드:
  - `t`: 시작
  - `d`: 길이
  - `x`, `y`: 가운데 위치, 0~1
  - `size`: 1이면 화면 짧은 변의 8%
  - `box`: 검정 상자
  - `tl`: 밑에 붙일 번역 언어
  - `tr`: 언어별 번역문. 직접 넣거나 6절의 `/api/translate`로 만듭니다.
  - `hs`: true면 원문을 숨기고 번역만 보여 줍니다.

**워터마크 (`wms`)**
- 영상 내내 맨 위에 보입니다. **`"on": true`를 꼭 넣어야 합니다.** 기본값이 false입니다.
- 종류:
  - `type:"text"`는 `text`를 씁니다.
  - `type:"sns"`는 `sns`와 `handle`을 씁니다.
    - `sns` 값: `threads`, `instagram`, `x`, `youtube`, `tiktok`, `xiaohongshu`
    - `handle` 예: `"@mingle"`
  - `type:"image"`는 이미지를 먼저 올리고 `img`에 파일 이름을 넣습니다.
    - 올리는 방법: `POST /api/projects/{pid}/watermark?wid=아무id -F file=@logo.png`
    - 응답의 `img`를 넣으면 됩니다.
- 위치는 `x`, `y`(0~1), 크기는 `size`, 진하기는 `opacity`(0~1)입니다.
- 저장해 둔 워터마크는 `GET /api/wm-saved`, 세트는 `GET /api/wm-sets`로 볼 수 있고, 항목을 그대로 `wms`에 넣으면 됩니다.

**화면 비율·크기**
- `ratio`는 `auto`(첫 클립 모양), `9:16`, `16:9`, `1:1`, `4:5` 중 하나입니다.
- `size`는 `[가로, 세로]`로 크기를 직접 정할 때만 씁니다.

저장:

```bash
curl -s -X PUT localhost:8000/api/projects/$PID -H 'Content-Type: application/json' -d @timeline.json
```

## 4. 자동 자막 + 번역

```bash
curl -s -X POST localhost:8000/api/projects/$PID/subs/make -H 'Content-Type: application/json' -d '{
  "src": "ko", "langs": ["zh","en"], "maxc": 16,
  "timeline": { ...3절의 타임라인 JSON... }
}'
```

- **`src`:** 말하는 언어입니다.
- **`langs`:** 번역할 언어로, 최대 2개입니다. 비우면 원문 자막만 만듭니다.
- **`timeline`:** 이 타임라인의 소리를 인식합니다.
  - 따로 올린 음성 트랙(`POST /api/projects/{pid}/voice -F file=@voice.m4a`)이 있으면 `timeline` 없이 그 음성을 씁니다.
- **`maxc`:** 자막 한 덩어리의 최대 글자 수입니다. 편집기는 이렇게 계산합니다.

  | 화면 | 짧게(숏폼) ×1 | 보통 ×1.7 | 길게(롱폼) ×2.6 |
  |---|---|---|---|
  | 세로 (9:16, 4:5) | 16 | 27 | 42 |
  | 정사각 (1:1) | 20 | 34 | 52 |
  | 가로 (16:9) | 30 | 51 | 78 |

- **번역 방식:** 문장 단위로 먼저 통째로 번역하고, 시간 비율에 맞춰 각 자막 조각에 나눠 넣습니다. 그래서 한 조각만 떼어 보면 뜻이 끊길 수 있지만, 이어서 읽으면 자연스럽습니다.
- **번역 엔진:** 기본은 Claude Opus 5.5 API입니다. 키는 편집기 ⚙ 설정에 이미 등록돼 있습니다. `GET /api/settings`로 `has_key`를 확인할 수 있습니다.

상태 확인 (1~2초마다):

```bash
curl -s localhost:8000/api/projects/$PID/subs/status
# {"status":"stt","phase":"load","load":0.4,"progress":0.0,...}   모델 불러오는 중 40%
# {"status":"stt","phase":"stt","progress":0.35,...}             음성 인식 35%
# {"status":"translate","lang":"zh","progress":0.5,...}          번역 중
# {"status":"done","progress":1}  또는  {"status":"error","error":"..."}
```

- **`status`:** `idle`, `stt`, `translate`, `done`, `error` 중 하나입니다.
- **`phase` (`stt` 중일 때):**
  - `audio`: 영상에서 소리 뽑는 중
  - `wait`: 다른 인식 작업이 끝나길 기다리는 중
  - `load`: 모델 불러오는 중
  - `stt`: 인식 중
- 인식 결과는 번역 전에 먼저 저장됩니다.
- 한 프로젝트에서는 자막 작업이 하나만 돕니다. 이미 돌고 있으면 409가 납니다.
- 음성 인식은 Mac 전체에서 한 번에 하나씩만 돕니다. 다른 작업이 돌고 있으면 순서를 기다립니다.

### 결과 읽기·고치기

`GET /api/projects/{pid}`의 `subs`:

```json
{"src":"ko","langs":["zh","en"],"on":true,"y":0.72,"size":1,"seg":"short","show_src":true,"bg":true,
 "cues":[{"s":0.0,"e":2.4,"t":{"ko":"안녕하세요","zh":"大家好","en":"Hi everyone"},"g":0}, ...]}
```

- **`cues`:**
  - `s`/`e`: 시작/끝 초
  - `t`: 언어별 글자
  - `g`: 문장 번호
  - `x`/`y`: 그 자막만 따로 정한 위치. 넣을 때만 생깁니다.
- **자막 전체 설정:**
  - `on`: 자막 보이기
  - `y`: 기본 세로 위치
  - `size`: 크기
  - `show_src`: false면 번역 줄만 보여 줍니다
  - `bg`: 자막 뒤 옅은 검정 배경

고칠 때는 이 객체 **전체**를 다시 보냅니다.

```bash
curl -s -X PUT localhost:8000/api/projects/$PID/subs -H 'Content-Type: application/json' -d @subs.json
```

다른 언어로 다시 번역하려면, 저장된 자막을 문장 단위로 다시 번역합니다.

```bash
curl -s -X POST localhost:8000/api/projects/$PID/subs/translate -H 'Content-Type: application/json' -d '{"src":"ko","langs":["ja","en"]}'
# 상태는 똑같이 subs/status 로 확인
```

## 5. 내보내기

```bash
curl -s -X POST localhost:8000/api/projects/$PID/export -H 'Content-Type: application/json' -d @timeline.json
curl -s localhost:8000/api/projects/$PID/export
# {"status":"running","progress":0.42,...}  →  {"status":"done","url":"/exports/내_쇼츠_20261212_101500.mp4"}
curl -s -o out.mp4 "http://127.0.0.1:8000$URL"     # 또는 ~/.voice-shorts/exports/ 의 파일을 바로 사용
```

- **보내는 것:** 본문에는 타임라인 JSON을 넣습니다. 클립, 트랙, 텍스트, 워터마크, 비율이 여기서 옵니다.
- **서버가 저장된 것을 쓰는 것:** 자막·음성 트랙·음소거는 프로젝트에 저장된 값을 씁니다.
- **결과물:** H.264 mp4입니다. 자막·텍스트·워터마크가 영상에 박혀 나옵니다.
- **동시 실행:** 한 프로젝트에서는 한 번에 하나만 내보낼 수 있습니다. 이미 돌고 있으면 409가 납니다.

## 6. 화면 텍스트 번역 (단발성)

```bash
curl -s -X POST localhost:8000/api/translate -H 'Content-Type: application/json' -d '{"text":"카리나 오늘 미쳤다","langs":["en","zh"]}'
# → {"tr":{"en":"Karina was insane today","zh":"..."}}
```

- 원문 언어는 자동으로 알아봅니다. 줄바꿈은 그대로 유지됩니다.
- 언어는 최대 3개까지 넣을 수 있습니다.
- K-pop 이름과 신조어를 신경 써서 번역합니다.
- 결과는 `texts`의 `tr`에 넣으면 됩니다.

## 음성 트랙 (선택)

| 하는 일 | 요청 |
|---|---|
| 올리기 | `POST /api/projects/{pid}/voice -F file=@voice.m4a` |
| 시작 위치·볼륨·영상 소리 끄기 | `PATCH /api/projects/{pid}/voice` `{"offset":1.5,"vol":1.2,"mute":true}` |
| 빼기 | `DELETE /api/projects/{pid}/voice` |

## 주의

- **편집기와 동시에 쓰지 마세요.** 브라우저 편집기에 같은 프로젝트가 열려 있으면, 편집기의 자동 저장이 API로 바꾼 타임라인을 덮어쓸 수 있습니다. API로 작업할 때는 따로 프로젝트를 만들어 쓰세요.
- **서버가 다시 켜지면 작업이 사라집니다.** 돌던 자막·내보내기 작업은 없어지고, 상태가 `idle`로 돌아가 있으면 다시 시작하면 됩니다. `restart`는 원래 작업이 끝날 때까지 기다립니다.
- **삭제는 되돌릴 수 없습니다.** 프로젝트를 지우면 다른 프로젝트가 쓰지 않는 업로드 파일도 같이 지워집니다.
- **돌고 있는 작업 수:** `GET /api/busy` → `{"busy": n}`

## 파이썬 예시 (처음부터 끝까지)

[`docs/api_example.py`](api_example.py)를 보세요. 영상 하나를 올리고, 9:16으로 자막과 중·영 번역을 붙인 뒤 mp4로 받습니다.

```bash
~/voice-shorts/.venv/bin/python docs/api_example.py 영상.mp4 --src ko --langs zh en --out out.mp4
```
