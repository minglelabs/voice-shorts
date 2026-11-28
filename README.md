# voice-shorts

내레이션 녹음 파일 하나로 **검정 배경에 흰 자막만 나오는 9:16 유튜브 쇼츠**를 만듭니다.

- `thumbnail.png`: 1080x1920, 검정 배경 + 중앙 흰색 볼드 문구
- `short.mp4`: 1080x1920 / 30fps / H.264 + AAC. 0~1초 썸네일 정지 화면, 이후 음성에 맞춘 자막(한 화면 최대 2줄, 줄당 ~15자, 화면 중앙 = 쇼츠 UI가 덮는 하단 20% 회피)

## 동작 방식
1. **음성 인식**: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) `large-v3-turbo`(CPU, int8)로 단어 단위 타임스탬프 추출
2. **구절 나누기**: 문장 끝(세그먼트 끝, `~요/~니다/~죠`)으로 문장을 자르고, 한 화면(2줄)에 안 들어가면 쉼·연결 어미·조사 뒤처럼 자연스러운 곳에서 나눔
3. **자막 = 인식된 단어 그대로**, 시간 = 그 단어들이 실제로 말해진 시각. 사용자는 틀린 글자만 고치면 됨
4. ASS 자막을 만들어 ffmpeg로 구움

## 요구사항
- Python 3.10+, `ffmpeg`(libass 포함)
- 볼드 한글 폰트: Pretendard Bold 또는 Noto Sans CJK KR Bold (없으면 `--font`로 경로 지정)

```bash
uv venv && uv pip install -r requirements.txt
```
처음 실행할 때 음성 인식 모델(약 1.6GB)을 내려받습니다.

## 웹으로 쓰기
```bash
.venv/bin/python app.py   # http://localhost:8000
```
1. 음성 파일을 끌어다 놓거나 클릭해서 선택 → 음성 인식 후 구절별 자막이 표시되고 바로 영상이 만들어짐
2. 틀린 글자를 고치고 **다시 만들기** (타이밍은 그대로, 몇 초면 재렌더링)
   - 한 화면 안에서 줄을 직접 나누려면 `/`, 구절을 빼려면 내용을 비우기
   - 시간을 누르면 그 위치부터 재생, 재생 중인 구절은 강조 표시
3. `short.mp4`, `thumbnail.png` 받기

작업 파일은 `jobs/`에 쌓입니다(gitignore).

## CLI로 쓰기
```bash
.venv/bin/python make_short.py voice.m4a --thumb "AI에 대체될까|불안하다면"
# out/subs.json 의 text 를 고친 뒤 음성 인식 없이 다시 렌더링
.venv/bin/python make_short.py voice.m4a --subs out/subs.json
```

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--subs` | | 수정한 `subs.json`으로 렌더링 (음성 인식 생략) |
| `--thumb` | `AI에 대체될까\|불안하다면` | 썸네일 문구, `\|`로 줄바꿈 |
| `--model` | `large-v3-turbo` | faster-whisper 모델 |
| `--size` | `92` | 자막 글자 크기(px) |
| `--font` | 자동 탐색 | 볼드 한글 폰트 경로 |
| `--out` | `out` | 출력 폴더 |

## License
MIT
