#!/bin/zsh
# voice-shorts 서버를 macOS 백그라운드 서비스(launchd)로 실행: 터미널·세션을 닫아도 계속 켜져 있고, 죽으면 다시 켜짐.
#   scripts/service.sh install   # 등록하고 켜기 (로그인하면 자동 시작)
#   scripts/service.sh restart   # 코드 바꾼 뒤 다시 켜기
#   scripts/service.sh stop      # 끄기 (다시 켜려면 install)
#   scripts/service.sh status    # 상태
#   scripts/service.sh log       # 로그 보기
set -u
ROOT="${0:A:h:h}"
LABEL="com.minglelabs.voice-shorts"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DATA="${VOICE_SHORTS_HOME:-$HOME/.voice-shorts}"
LOG="$DATA/server.log"
DOMAIN="gui/$(id -u)"

write_plist() {
  mkdir -p "$DATA" "${PLIST:h}"
  cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$ROOT/.venv/bin/python</string><string>$ROOT/app.py</string></array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$HOME/.local/bin</string>
    <key>PYTHONUNBUFFERED</key><string>1</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>5</integer>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PL
}

case "${1:-status}" in
  install)
    write_plist
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null
    launchctl bootstrap "$DOMAIN" "$PLIST" && echo "켜짐: http://127.0.0.1:8000 (로그: $LOG)" ;;
  restart)  # 자막·번역·내보내기 작업이 돌고 있으면 끝날 때까지 기다림 (최대 30분, --force 면 바로)
    if [[ "${2:-}" != "--force" ]]; then
      for i in {1..360}; do
        n=$(curl -s --max-time 3 http://127.0.0.1:8000/api/busy | sed -E 's/.*"busy":([0-9]+).*/\1/')
        [[ "$n" == <-> && "$n" -gt 0 ]] || break
        (( i == 1 )) && echo "작업 ${n}개 끝날 때까지 기다리는 중…"
        sleep 5
      done
    fi
    launchctl kickstart -k "$DOMAIN/$LABEL" && echo "다시 켬" ;;
  stop)
    launchctl bootout "$DOMAIN/$LABEL" && echo "끔" ;;
  status)
    launchctl print "$DOMAIN/$LABEL" 2>/dev/null | grep -E "state =|pid =" || echo "등록 안 됨 (scripts/service.sh install)" ;;
  log)
    tail -n 50 -f "$LOG" ;;
  *) echo "사용법: $0 install|restart|stop|status|log"; exit 1 ;;
esac
