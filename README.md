# voice-shorts

내레이션 녹음(m4a) + 대본으로 **검정 배경에 흰 자막만 나오는 9:16 유튜브 쇼츠**를 만드는 스크립트 하나.

- `thumbnail.png`: 1080x1920, 검정 배경 + 중앙 흰색 볼드 문구
- `short.mp4`: 1080x1920 / 30fps / H.264 + AAC. 0~1초 썸네일 정지 화면, 이후 음성에 맞춘 구절 자막(한 화면 최대 2줄, 줄당 ~15자, 화면 중앙 = 하단 20% 회피)

자막 텍스트는 **대본 그대로** 쓰고, faster-whisper 단어 타임스탬프는 타이밍 정렬에만 씁니다(글자 단위 difflib 매칭 → 미매칭 구간은 보간).

## 요구사항
- Python 3.10+, `ffmpeg`(libass 포함)
- 볼드 한글 폰트: Pretendard Bold 또는 Noto Sans CJK KR Bold (없으면 `--font`로 경로 지정)

```bash
uv venv && uv pip install -r requirements.txt
```

## 사용법
```bash
.venv/bin/python make_short.py voice.m4a --script script.txt --thumb "AI에 대체될까|불안하다면"
```
결과는 `out/`에 생성됩니다 (`thumbnail.png`, `subs.ass`, `short.mp4`).

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--script` | `script.txt` | 실제로 말한 대본 (자막 원문) |
| `--thumb` | `AI에 대체될까\|불안하다면` | 썸네일 문구, `\|`로 줄바꿈 |
| `--model` | `small` | faster-whisper 모델 (small 이상 권장) |
| `--size` | `92` | 자막 글자 크기(px) |
| `--font` | 자동 탐색 | 볼드 한글 폰트 경로 |
| `--out` | `out` | 출력 폴더 |

구절은 문장부호(`. ? ! ,`) 기준으로 나뉘고, 길면 균등하게 쪼갭니다. 원하는 위치에서 끊고 싶으면 대본에 쉼표를 넣으세요.

## License
MIT
