# Dr.COM 哆点校园网认证实录

> 从"连上 WiFi 上不了网"到 `generate_204` 返回 204 的完整过程。
> 实测环境：某高校 `YOUR-SSID`（开放 SSID）+ Dr.COM 哆点门户。

**关键词**：校园网 / 认证 / Dr.COM / 哆点 / eportal / drcom / captive portal / ldap auth error

---

## 一句话结论

**先确认密码是对的，再怀疑系统。**

`ldap auth error` 不是系统在拦你，是账号密码验证没过。
本文这次的真实原因很简单：密码记错了（少输了一个字符）。

从「账号不存在」→「ldap auth error」→ 认证成功，三个阶段对应三个不同的问题：

| 报错 | 问题在哪 |
|---|---|
| 账号不存在 | 账号格式错，比如被拼了多余字符 |
| `ldap auth error` | 账号对了，**密码不对** |
| `Error code: 203` | 密码对，但 URL 里的特殊字符没编码 |

密码里有没有特殊字符**因人而异**。如果你的密码是纯字母数字，直接传就行；
如果有 `@` `#` `&` `%` 这类字符，就必须做 URL 编码（`@` → `%40`）。

---

## 环境速查

| 项 | 值 |
|---|---|
| WiFi SSID | `YOUR-SSID`（开放，无加密） |
| 本机 IP | `172.18.100.100/20` |
| 网关 | `172.18.207.254` |
| 认证门户 | `http://172.16.254.6`（80 端口） |
| 管理后台 | `http://172.16.254.6:801` |
| 系统 | Dr.COM 哆点（`Server: DrcomServer1.0`） |
| 自服务站 | `http://192.168.1.10:8080/Self/` |
| 出口 IP（认证后） | 电信线路，非移动数据 |

---

## 判断你在哪种网络

先确认是不是 Portal 拦截，而不是网络坏了：

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://connect.rom.miui.com/generate_204
```

- `204` → 已认证，能上网
- `200` / `302` → 被 Portal 拦截

**注意坑**：如果手机同时开了移动数据和 WiFi，默认路由会走移动数据，
proot / 终端里的 `curl` 测出来是 204，但那是假象。必须绑定 WiFi 网卡：

```bash
curl -4 --interface wlan0 http://connect.rom.miui.com/generate_204
```

`-4` 是必须的，否则 curl 会先尝试 IPv6 然后超时。

---

## 第一步：找到 Portal

被拦截时，访问任意网站都会 302 到认证页。用 `curl -i` 看 `Location`：

```bash
curl -4 -i --interface wlan0 http://www.msftncsi.com/ncsi.txt | grep -i location
```

实测返回：

```
HTTP/1.1 302 Moved Temporarily
Location: http://172.16.254.6
```

Portal 找到了。拉认证页看它是什么系统：

```bash
curl -4 -s --interface wlan0 -i http://172.16.254.6/ | head -20
```

`Server: DrcomServer1.0` → 这是 Dr.COM 哆点，不是锐捷、不是深澜、不是 bossWeb。

---

## 第二步：从登录页提取参数

认证页 `a79.htm` 的 HTML 里有一段 JS 变量，全是明文的：

```javascript
v4serip='172.16.254.6';        // 认证服务器
v46ip='172.18.100.100';        // 本机 IP
mip=172018199161;              // 本机 IP 的十进制
ipm="ac10fe06";                // 服务器 IP 的十六进制（172.16.254.6）
ss1="0010f3767f2b";            // AC 的 MAC
ss3="ac12640a";                // 本机 IP 的十六进制（172.18.100.100）
ss5="172.18.100.100";          // 本机 IP
timet=1796992482;
aolno=848;                     // 计费组
```

十六进制 IP 的解码方法：

```python
def hex2ip(h):
    return '.'.join(str(int(h[i:i+2], 16)) for i in (0, 2, 4, 6))

hex2ip('ac12640a')   # 172.18.100.100
hex2ip('ac10fe06')   # 172.16.254.6
```

---

## 第三步：抓真实的登录请求

页面里的 `a41.js` 是压缩过的，直接读很费劲。**最快的方法是抓一次真实登录的包**：

```bash
# Android 侧（root）
tcpdump -i wlan0 -s 0 -w /sdcard/Download/auth.pcap \
  'tcp port 801 or (tcp port 80 and host 172.16.254.6)'
```

然后在手机浏览器里手动登录一次，停止抓包，解析：

```bash
tshark -r auth.pcap -Y "http.request" -T fields -e http.host -e http.request.uri
```

关键的那一行就出来了：

```
172.16.254.6  /drcom/login?callback=dr1003&DDDDD=20230123undefined&upass=YOUR_PASSWORD&0MKKey=123456&R1=0&R2=&R3=0&R6=1&para=00&v6ip=&terminal_type=2&lang=zh-cn&jsVersion=4.1.3&v=5614
```

**从这里能看出两件事：**

1. 登录端点是 `/drcom/login`（80 端口），不是 `/eportal/portal/login`（801 端口）
2. 账号被拼成了 `20230123undefined`——页面上的运营商选择器没生效，把字符串 `"undefined"` 拼到了学号后面

这就是最初报「账号不存在」的真正原因。

---

## 第四步：修掉 undefined

手动拼 URL，把 `undefined` 去掉：

```bash
curl -4 -s --interface wlan0 \
  "http://172.16.254.6/drcom/login?callback=dr1003&DDDDD=20230123&upass=YOUR_PASSWORD&0MKKey=123456&R1=0&R2=&R3=0&R6=1&para=00&v6ip=&terminal_type=2&lang=zh-cn&jsVersion=4.1.3&v=1234&lang=zh"
```

返回：

```json
{"result":0,"msg":1,"uid":"20230123","msga":"ldap auth error"}
```

**报错变了。** 从「账号不存在」变成「ldap auth error」——

账号格式对了，LDAP 能查到人，但密码验证没过。

还试了运营商后缀，全部一样报错：

```bash
DDDDD=20230123@dx   # 电信
DDDDD=20230123@lt   # 联通
DDDDD=20230123@yd   # 移动
```

---

## 第五步：密码里的特殊字符要 URL 编码

> 这一步只对**密码含特殊字符**的人适用。纯字母数字密码直接传，跳过这节。

本文这次的情况是密码末尾有个 `@`。**直接拼进 URL 会失败**：

```
Error code: 203 Bad request(2)
```

因为 `@` 在 URL 里是保留字符，服务端解析时就断了。必须编码成 `%40`：

```bash
curl -4 -s --interface wlan0 \
  "http://172.16.254.6/drcom/login?callback=dr1003&DDDDD=20230123&upass=YOUR_PASSWORD%40&0MKKey=123456&R1=0&R2=&R3=0&R6=1&para=00&v6ip=&terminal_type=2&lang=zh-cn&jsVersion=4.1.3&v=1234&lang=zh"
```

返回：

```json
{"result":1,"aolno":859,"olmac":"aabbccddeeff","uid":"20230123","UL":"http://connect.rom.miui.com/generate_204",...}
```

**`"result":1` —— 认证成功。**

---

## 第六步：验证真的通了

```bash
curl -4 -s -o /dev/null -w '%{http_code}\n' --interface wlan0 http://connect.rom.miui.com/generate_204
curl -4 -s -o /dev/null -w '%{http_code}\n' --interface wlan0 http://www.gstatic.com/generate_204
curl -4 -s -o /dev/null -w '%{http_code}\n' --interface wlan0 http://www.baidu.com/
```

全部 `204` / `200`，出口 IP 变成了电信线路。

---

## 完整协议

```
GET http://172.16.254.6/drcom/login
```

| 参数 | 值 | 说明 |
|---|---|---|
| `callback` | `dr1003` | JSONP 回调名 |
| `DDDDD` | 学号 | 账号 |
| `upass` | 密码 | **特殊字符必须 URL 编码** |
| `0MKKey` | `123456` | 固定值 |
| `R1` | `0` | 固定值 |
| `R2` | 空 | |
| `R3` | `0` | |
| `R6` | `1` | |
| `para` | `00` | |
| `v6ip` | 空 | IPv6 地址，无则空 |
| `terminal_type` | `2` | 2 = 移动端 |
| `lang` | `zh-cn` | |
| `jsVersion` | `4.1.3` | |
| `v` | 时间戳 | 随便一个数 |

**成功标志**：返回 JSON 里 `"result":1`

**失败标志**：
- `"msg":"账号不存在"` → 账号格式错（检查有没有多余字符）
- `"msga":"ldap auth error"` → 密码错
- `Error code: 203` → 密码里的特殊字符没编码

---

## 保活脚本

见 [`tools/drcom_keepalive.sh`](tools/drcom_keepalive.sh)。

```bash
sh drcom_keepalive.sh login    # 登录一次
sh drcom_keepalive.sh status   # 看在线状态
sh drcom_keepalive.sh loop     # 后台保活
```

逻辑很简单：每 60 秒检测 `generate_204`，返回 204 就说明在线，
否则重新登录。日志写到同目录 `keepalive.log`。

---

## 走过的死路

记录下来，省得别人重走。

### 1. 以为要破解加密

看到 `a41.js` 里有 DES、base64、MD5 就以为要解密码。
**实际是明文传输**——`en_md5: 0`，密码直接躺在 URL 里。

**但也别急着下这个结论**：这次之所以卡住，是因为密码本身就记错了。
在动手分析协议之前，先确认账号密码能正常登录——这一步能省掉后面 80% 的功夫。

### 2. 找自助开号接口

参考了 [zhaoqing-aviation-college-campus-net](https://github.com/3499428365/zhaoqing-aviation-college-campus-net) 的思路：
找访客登记接口，免审核开号。

逐个探测，全部 404：

| 接口 | 结果 |
|---|---|
| `visitor/register` | 404 controller not found |
| `guest/apply` | 404 |
| `sms/send` | 404 |
| `wechat/login` | 404 |
| `trial` / `freeTime` | 404 |
| `register` | 404 |

**这套部署把能自助拿账号的入口全关了。** 唯一剩的是自服务站，只有登录和改密码。

### 3. 试 IPv6 绕过

很多学校的 Portal 只拦 IPv4，IPv6 直接放过。

实测：`wlan0` 只有 `fe80::` 链路本地地址，**校园网不下发 IPv6**。
测出来的 200 全是移动数据在跑。

### 4. 试白名单域名

以为 DNS、微软检测页之类会被放行。

实测：`www.baidu.com`、`qq.com`、`mirrors.aliyun.com` 全部 302 跳认证页。
**没有任何白名单能出真实内容。**

### 5. 以为 /eportal/portal/login 是登录端点

那个接口确实存在，但真正用的是 `/drcom/login`（80 端口）。
`/eportal/` 是管理后台（801 端口）。

### 6. 试 MAC 免认证

需要先有一个已认证设备的 MAC。当时网段里 `online_list` 返回空，
扫不到任何活跃设备，无从下手。

---

## 工具与环境细节

### proot 里测不准

如果在 Termux / proot Ubuntu / 类似的容器环境里跑，
**默认路由会走移动数据**，`curl` 测出来 `generate_204` 是 204，但那是假的。

三种解法：

1. 关掉移动数据
2. 加 `--interface wlan0`
3. 到 Android 侧用 root 跑

### Android 侧必须加 `-4`

```bash
curl -4 --interface wlan0 ...
```

不加 `-4` 时，curl 会先尝试 IPv6 连接然后超时（返回 `000`）。
这个坑排查了很久。

### 十六进制 IP 解码

认证页里到处都是这种编码：

```bash
echo "ac12640a" | sed 's/../0x& /g' | xargs printf "%d." | sed 's/\.$//'
```

---

## 这类系统的本质

Dr.COM 哆点的认证模型是：

```
终端 → Portal（认证明文 HTTP）→ RADIUS → LDAP（账号库）→ BRAS（放行）
```

**安全性全压在"账号"上。**

只要有一个能通过 LDAP 的账号，认证就能过。
而密码是明文传输的（HTTP，80 端口），同网段抓包就能看到别人的密码——
这是它真正的设计缺陷，不是我的功劳。

---

## 给运维的话

如果这套系统是你在维护，按 P0 排序：

1. **认证走 HTTPS**。现在密码明文过网络，同网段抓包就能拿。
2. **登录失败限速**。现在可以无限次试，没有任何限流。
3. **去掉 `undefined` 这个前端 bug**。运营商选择器默认值没设置，
   导致所有用户第一次登录都会带 `undefined` 后缀。

---

## 免责

本文档仅供网络排障学习与个人设备调试参考。

所有内网地址、账号、密码、MAC 均已脱敏为占位符。

未经授权访问他人网络可能违反法律与校规，请勿用于非本人设备的网络。

---

## License

MIT
