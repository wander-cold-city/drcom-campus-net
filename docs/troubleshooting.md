# 常见问题与排错

## 认证失败对照表

| 返回值 | 含义 | 怎么修 |
|---|---|---|
| `"msg":"账号不存在"` | 账号格式错 | 检查有没有被拼上 `undefined` 之类的后缀 |
| `"msga":"ldap auth error"` | 密码错 | 核对密码，注意大小写和特殊字符 |
| `Error code: 203 Bad request(2)` | URL 参数错 | 密码里的 `@` `#` `&` 等必须 URL 编码 |
| `"result":"0","msg":"指令请求超时"` | 找不到 NAS | 这个 IP 没绑定到 AC，通常是网络层问题 |
| `"result":"0","msg":"没有配置接入服务器"` | 缺 AC 参数 | 需要 `wlan_ac_ip` / `wlan_ac_name` |
| `curl` 返回 `000` | 连接失败 | 大概率是 IPv6 超时，加 `-4` |
| `curl` 返回 `204` 但实际没网 | 走错网卡 | 移动数据抢了默认路由，加 `--interface wlan0` |

---

## 为什么必须加 `-4`

Android 上 `wlan0` 通常只有 `fe80::` 链路本地地址，没有全局 IPv6。
curl 默认会先尝试 IPv6，连接超时后返回 `000`，看起来像是"连不上"，实际是协议栈选择问题。

```bash
curl -4 -s --interface wlan0 http://172.16.254.6/
```

---

## 为什么 proot / 容器里测不准

手机同时开 WiFi 和移动数据时，Android 的策略路由会让：
- 容器进程 → 走移动数据
- 特定 app → 走 WiFi

所以在 Termux / proot Ubuntu 里 `curl` 出去的流量，**根本不经过校园网**。
测出来 `generate_204` 是 204，但那是移动数据给的，不是认证通过。

**三种解法**：

1. 关掉移动数据（最可靠）
2. `curl --interface wlan0`（需要 root 或网络权限）
3. 在 Android 侧用 root 执行

验证是不是真的走了校园网：

```bash
curl -4 -s --interface wlan0 https://ipinfo.io/ip
```

如果是学校出口 IP（电信 / 联通 / 教育网），说明走对了。
如果是 `10.x.x.x` 开头的移动数据段，说明走错了。

---

## 认证成功后 `/drcom/login` 变 404

正常。已在线时 Portal 会关掉登录端点。
掉线后再请求就恢复。

---

## 抓不到包

`tcpdump` 需要 root。Android 侧：

```bash
su -c 'tcpdump -i wlan0 -s 0 -w /sdcard/auth.pcap tcp port 80'
```

如果 Portal 走 801 或 8080，记得把端口加上：

```bash
tcpdump -i wlan0 -s 0 -w /sdcard/auth.pcap 'tcp port 80 or tcp port 801 or tcp port 8080'
```

---

## 页面 JS 是压缩的怎么读

`a41.js` 通常是 gzip 压缩 + minify。

```bash
curl -4 -s --interface wlan0 "http://PORTAL/a41.js?version=xxx" -o a41.js
python3 -c "
import gzip
d = open('a41.js','rb').read()
try: out = gzip.decompress(d)
except: out = d
open('a41_dec.js','wb').write(out)
"
# GBK 编码的页面
iconv -f gbk -t utf-8 a41_dec.js > a41_utf8.js
```

**但其实不用读 JS**——直接抓包更快，见 README 第三步。

---

## 十六进制 IP 解码

认证页里到处是这种编码：

```bash
# 命令行
echo "ac12640a" | sed 's/../0x& /g' | xargs printf "%d." | sed 's/\.$//'
# 172.18.100.100
```

```python
# Python
def hex2ip(h):
    return '.'.join(str(int(h[i:i+2], 16)) for i in (0, 2, 4, 6))
```

---

## 账号被拼上了 `undefined`

前端运营商选择器的默认值没设置，把字符串 `"undefined"` 拼到了账号后面。

**现象**：抓包看到 `DDDDD=20230123undefined`

**修法**：手动拼 URL 时去掉它。或者用脚本时别复用页面生成的 URL。

---

## 断网后怎么快速恢复

```bash
sh tools/drcom_keepalive.sh login
```

如果还是不行，检查：

```bash
# 1. WiFi 连上了吗
ip -4 addr show wlan0 | grep inet

# 2. 能 ping 通网关吗
ping -I wlan0 -c 2 172.18.207.254

# 3. 能 ping 通 Portal 吗
ping -I wlan0 -c 2 172.16.254.6

# 4. 当前在线状态
curl -4 -s --interface wlan0 -o /dev/null -w '%{http_code}\n' http://connect.rom.miui.com/generate_204
```

前三步有一项不通 → 网络层问题，不是认证问题。
前三步都通但第 4 步不是 204 → 认证掉了，重新登录。
