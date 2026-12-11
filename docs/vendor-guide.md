# 门户厂商判读表

拿到一个陌生校园网，先判断是哪套系统，再决定走哪条路。

## 快速判别

```bash
curl -4 -i --interface wlan0 http://被劫持的域名/ | head -20
```

看三个东西：`Server` 头、`Location` 跳转地址、认证页路径。

---

## 六种常见门户

| 特征 | 厂商 | 登录端点 | 优先排查 |
|---|---|---|---|
| `Server: DrcomServer1.0` + `a79.htm` | **Dr.COM 哆点** | `/drcom/login`（80） | 密码编码、运算符后缀 |
| `/eportal/` + `userIndex` + `wlan_user_ip` | **锐捷 RG** | `/eportal/portal/login`（801） | `isBindMac` 免认证列表 |
| `srun_portal` + `challenge` + `jsonp` | **深澜 srun** | `/cgi-bin/srun_portal` | HMAC-MD5 计算是否正确 |
| `bossWeb` + `webauth.do` | **bossWeb** | `/webauth.do` | 访客登记是否免审核 |
| `enet.10000.gd.cn` + `/qs/index.jsp` | **中国电信天翼** | 电信侧 | 查套餐和微信领时长 |
| `NetEngine Server` | 运营商网关 | 运营商侧 | 同上 |

---

## Dr.COM 哆点（本仓库实测）

```
Server: DrcomServer1.0
认证页: /a79.htm（GBK 编码）
登录:   GET /drcom/login?DDDDD=账号&upass=密码&0MKKey=123456&...
管理:   :801 /eportal/
自助:   /Self/（通常是 192.168.x.x:8080）
```

**页面里的明文参数**（`a79.htm` 的 script 段）：

```javascript
v4serip='172.16.254.6';   // 认证服务器
ss3="ac12640a";           // 本机 IP 的十六进制
ss1="0010f3767f2b";       // AC 的 MAC
aolno=848;                // 计费组
```

**密码是明文的**（`en_md5: 0`），特殊字符必须 URL 编码。

---

## 锐捷 RG

```
认证页带 userIndex、wlan_user_ip、wlan_ac_ip
登录: /eportal/portal/login
```

重点查 `isBindMac` 和免认证 MAC 列表。开了的话，复制已认证设备的 MAC 可以长期免认证
（代价是互相踢下线）。

---

## 深澜 srun

```
/cgi-bin/get_challenge   -> 拿 token
/cgi-bin/srun_portal     -> 登录
```

密码不是明文，要算：

```python
hmd5 = hmac.new(token.encode(), password.encode(), hashlib.md5).hexdigest()
# 有些版本还要 xencode 做自定义 base64
```

`info` 字段也有各自的编码算法，不同版本不一样，得对着 JS 实现。

---

## bossWeb

```
/api/visitor-input/-1.do   访客登记页
/api/visitor-input.do      提交
POST /webauth.do           主认证
```

参考 [zhaoqing-aviation-college-campus-net](https://github.com/3499428365/zhaoqing-aviation-college-campus-net)：
它的访客登记接口免审核，且把账号密码直接放在 HTTP 响应里返回。

**这只是个别部署的配置问题，不是通用漏洞。** 大多数学校的同类接口要么关了，要么真审核。

---

## 中国电信天翼校园网

```
Location: http://enet.10000.gd.cn:10001/?wlanuserip=...&wlanacip=...
Server: NetEngine Server
```

账号归运营商管，不在学校。折腾注册没用，去看：

1. 手机套餐里有没自带宽带账号（很多学生有号但不知道）
2. Portal 页面的「微信连 WiFi」领时长
3. 学校网络中心发的账号

---

## 判断是不是自建门户

看 IP 段：

- `10.x` / `172.16-31.x` → 校内自建
- 公网 IP / 运营商域名 → 运营商侧

本校 `172.16.254.6` 是内网地址，属于自建。

---

## 认证前放行范围怎么测

被拦截时能访问的地址，就是所有可能的突破口：

```bash
for d in www.baidu.com qq.com mirrors.aliyun.com 114.114.114.114; do
  echo -n "$d -> "
  curl -4 -s -o /dev/null --interface wlan0 -w '%{http_code}\n' "http://$d/"
done
```

- 全 302 → 只放行认证页，没有白名单可利用
- 某些返回 200 且有真实内容 → 有白名单，可能可以打 DNS 隧道

---

## IPv6 能不能绕

```bash
ip -6 addr show wlan0 | grep "inet6 2"
```

没有全局 IPv6（`2xxx:` 开头）就是没下发，这条路直接死。

有的话再测：

```bash
curl -6 -s -o /dev/null -w '%{http_code}\n' http://ipv6.baidu.com/
```

很多 Portal 只拦 IPv4，IPv6 直接放过——这是真实存在的配置缺陷。
