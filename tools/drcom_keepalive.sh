#!/system/bin/sh
# Dr.COM 哆点校园网自动登录 + 保活
#
# 实测环境: 开放 SSID + Dr.COM 门户
# 用法:
#   sh drcom_keepalive.sh login     # 登录一次
#   sh drcom_keepalive.sh status    # 查在线状态
#   sh drcom_keepalive.sh loop      # 后台保活（每 60 秒检测）
#
# 需要根据自己学校改 PORTAL / 账号 / 密码

# ===== 配置 =====
PORTAL="172.16.254.6"          # 认证服务器地址
MIN_PORT="80"                   # /drcom/login 走 80
UID_="YOUR_STUDENT_ID"          # 账号
PWD_="YOUR_PASSWORD"            # 密码；含 @ # & 等特殊字符时需 URL 编码（@ -> %40）
IFACE="wlan0"
INTERVAL=60                     # 检测间隔（秒）
# ================

CHECK_URL="http://connect.rom.miui.com/generate_204"
LOG="$(dirname "$0")/keepalive.log"
UA="Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120.0 Mobile Safari/537.36"

log() { echo "[$(date '+%F %T')] $*" >> "$LOG"; }

get_ip() {
  ip -4 addr show "$IFACE" 2>/dev/null | sed -n 's/.*inet \([0-9.]*\).*/\1/p' | head -1
}

is_online() {
  c=$(curl -4 -s -m 6 --interface "$IFACE" -o /dev/null -w '%{http_code}' "$CHECK_URL" 2>/dev/null)
  [ "$c" = "204" ]
}

do_login() {
  ip=$(get_ip)
  [ -z "$ip" ] && { log "no ip on $IFACE"; return 1; }
  v=$(date +%s | tail -c 5)
  url="http://$PORTAL:$MIN_PORT/drcom/login?callback=dr1003"
  url="$url&DDDDD=$UID_&upass=$PWD_"
  url="$url&0MKKey=123456&R1=0&R2=&R3=0&R6=1&para=00&v6ip="
  url="$url&terminal_type=2&lang=zh-cn&jsVersion=4.1.3&v=$v&lang=zh"
  r=$(curl -4 -s -m 12 --interface "$IFACE" -A "$UA" \
        -H "Referer: http://$PORTAL/" "$url" 2>/dev/null)
  log "LOGIN ip=$ip resp=$(echo "$r" | cut -c1-160)"
  echo "$r" | grep -q '"result":1'
}

case "${1:-loop}" in
  login)
    if do_login; then log "login ok"; echo "登录成功";
    else log "login fail"; echo "登录失败，查看 $LOG"; fi
    ;;
  status)
    if is_online; then echo "在线"; else echo "离线"; fi
    ;;
  loop)
    log "=== keepalive start uid=$UID_ interval=${INTERVAL}s ==="
    fail=0
    while :; do
      if is_online; then
        [ "$fail" -gt 0 ] && { log "recovered"; fail=0; }
      else
        log "offline, relogin"
        if do_login; then
          log "relogin ok"; fail=0
        else
          fail=$((fail + 1)); log "relogin fail ($fail)"
        fi
      fi
      sleep "$INTERVAL"
    done
    ;;
  *)
    echo "用法: sh $0 [login|status|loop]"
    ;;
esac
