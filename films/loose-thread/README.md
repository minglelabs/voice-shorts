# LOOSE THREAD

6분 49초짜리 오리지널 단편 애니메이션. 모델은 Blender, 연출과 렌더는 three.js, 소리는 전부 Python으로 합성했습니다. 외부 에셋은 없습니다.

세상은 거대한 베틀 **Loom**이 미리 짜 둔 천입니다. 무늬에 없는 행동을 한 사람이 "풀린 실(loose thread)"이고, **Ravel**은 그런 사람을 천 밖으로 빼냅니다. **Joon**은 모두가 서 있을 때 선로로 뛰어내린 청년이고, **The Tailor**는 사람을 옷처럼 입는 수선공입니다. 전체 대본은 [SCRIPT.md](SCRIPT.md)에 있습니다.

인물·세계·음악은 모두 이 작품을 위해 새로 만들었습니다. Joon은 낯선 사람을 구하려고 선로에 내려간 이들의 용기에서 출발한 가상 인물이며, 실존 인물을 묘사하지 않습니다.

## 만들기

Node, Python(numpy, scipy), ffmpeg, Chrome, Blender가 필요합니다. 순서대로 실행합니다.

| 명령 | 하는 일 |
|---|---|
| `npm install` | three.js 설치 |
| `npm run models` | Blender로 인물과 소품을 만들어 `assets/`에 저장 |
| `npm run voice` | 대사 음성과 입 모양 데이터 생성 (macOS 음성) |
| `npm run cues` | 모든 효과음 시점을 영화 시간으로 계산 |
| `npm run audio` | 효과음, 배경음, 음악 합성 후 믹스 |
| `npm run render` | 빠진 컷만 골라 1920×804로 렌더. 다시 뽑기: `node tools/render.mjs --force 컷이름` |
| `npm run check` | 검은 화면, 멈춘 화면, 길이 오류 검사 |
| `npm run film` | 자막과 소리를 합쳐 `out/loose-thread.mp4`(마스터)와 `out/loose-thread-web.mp4`(가벼운 공유용) 생성. 30MB 미만 휴대폰용은 이어서 `python3 tools/assemble.py --phone` |
| `npm run view` | 브라우저에서 실시간으로 재생 |

## 구조

- `blender/`: 부호 거리 함수로 조각한 인물, 소품
- `src/engine/`: 렌더러(한 프레임을 여러 번 겹쳐 모션 블러·심도·그림자 처리), 자체 리그, 천, 파티클
- `src/sets/`, `src/shots/`: 세트와 207개 컷. 컷 목록은 순수 데이터이고 `src/film.js`가 순서를 정합니다
- `audio/`: `sfx.py` 효과음, `beds.py` 공간음과 군중, `compose.py` 악보, `mix.py` 믹스
- `src/lab/`, `lab.html`: 컷을 콘택트 시트로 뽑아 보는 도구와 움직임 검사. 예: `node tools/chrome.mjs "/lab.html?m=heads&s=fight"`(한 프레임에 너무 빨리 도는 고개), `m=jumps`(순간이동하는 몸과 손), `m=drift`(시간이 지나며 어긋나는 자세), `m=finite`(깨진 수치)
