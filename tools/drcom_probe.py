#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Dr.COM 哆点门户探测工具（纯标准库，零依赖）

用法:
    python3 drcom_probe.py                  # 完整探测
    python3 drcom_probe.py --portal 10.0.0.1
    python3 drcom_probe.py --iface wlan0    # 绑定网卡（多网卡环境必须）

做的事情:
    1. 判断是否被 captive portal 拦截
    2. 定位认证服务器地址
    3. 识别门户厂商
    4. 拉认证页，提取明文参数
    5. 枚举常见接口，看有没有自助开号入口
"""
import argparse
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request

UA = ('Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36')

CHECKS = [
    ('http://connect.rom.miui.com/generate_204', 204),
    ('http://www.gstatic.com/generate_204', 204),
    ('http://captive.apple.com/hotspot-detect.html', 200),
]

# 各厂商的特征
VENDORS = {
    'Dr.COM': ['DrcomServer', 'drcom', 'eportal', 'cityhot'],
    '锐捷 RG': ['/eportal/', 'ruijie', 'RG-'],
    '深澜 srun': ['srun_portal', 'srun', 'challenge'],
    'bossWeb': ['bossWeb', 'webauth.do'],
    '华为': ['hwportal', 'huawei'],
}

ENDPOINTS = [
    '/drcom/login', '/drcom/chkstatus',
    '/eportal/portal/page/loadConfig',
    '/eportal/portal/online_list',
    '/eportal/portal/perceive',
    '/eportal/portal/self/register',
    '/eportal/portal/visitor/checkUserStateByIP',
    '/eportal/portal/sms/send',
    '/eportal/portal/wechat/login',
    '/eportal/portal/register',
    '/eportal/portal/trial',
    '/api/visitor-input/-1.do',
    '/webauth.do',
]


def fetch(url, timeout=8, iface=None):
    """如果给了 iface 就用 curl，因为 urllib 没法绑网卡"""
    if iface:
        import subprocess
        try:
            out = subprocess.run(
                ['curl', '-4', '-s', '-m', str(timeout), '--interface', iface,
                 '-A', UA, '-w', '\n__CODE__%{http_code}', url],
                capture_output=True, text=True, timeout=timeout + 3)
            body, _, code = out.stdout.rpartition('__CODE__')
            return int(code or 0), body
        except Exception:
            return None, ''
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        r = urllib.request.urlopen(req, timeout=timeout)
        return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'replace')
    except Exception:
        return None, ''


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('223.5.5.5', 53))
        return s.getsockname()[0]
    except Exception:
        return '?'
    finally:
        s.close()


def hex2ip(h):
    h = h.replace('0x', '')
    if len(h) != 8:
        return '?'
    return '.'.join(str(int(h[i:i + 2], 16)) for i in (0, 2, 4, 6))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--portal', help='认证服务器地址')
    ap.add_argument('--iface', help='绑定的网卡，如 wlan0')
    args = ap.parse_args()

    print('=' * 60)
    print('Dr.COM 哆点门户探测')
    print('=' * 60)
    print('本机 IP:', local_ip())
    if args.iface:
        print('绑定网卡:', args.iface)

    # 1. 是否被拦截
    print('\n[1] 连通性检测')
    blocked = False
    for url, want in CHECKS:
        code, body = fetch(url, iface=args.iface)
        status = 'OK' if code == want else 'BLOCKED'
        print('  %-50s %s (%s)' % (url, code, status))
        if code != want:
            blocked = True
    print('  判定:', '被拦截' if blocked else '已在线')

    # 2. 定位 Portal
    portal = args.portal
    print('\n[2] 定位认证入口')
    if not portal:
        for url in ('http://www.msftncsi.com/ncsi.txt',
                    'http://detectportal.firefox.com/'):
            code, body = fetch(url, iface=args.iface)
            m = re.search(r'location\.href\s*=\s*["\'](https?://[^"\']+)', body or '')
            if m:
                portal = m.group(1)
                print('  从跳转页提取:', portal)
                break
            if code in (301, 302, 307):
                print('  重定向到:', url)
                portal = url
                break
    if portal:
        print('  Portal:', portal)
    else:
        print('  未找到（可能已在线）')

    if not portal:
        return

    base = portal.rstrip('/')
    host = re.sub(r'^https?://', '', base).split('/')[0]

    # 3. 识别厂商
    print('\n[3] 识别厂商')
    code, body = fetch(base + '/', iface=args.iface)
    head = (body or '')[:2000]
    detected = []
    for vendor, sigs in VENDORS.items():
        for sig in sigs:
            if sig.lower() in head.lower():
                detected.append(vendor)
                break
    print('  识别结果:', ', '.join(detected) if detected else '未知')

    # 4. 提取明文参数
    print('\n[4] 认证页参数')
    code, body = fetch(base + '/a79.htm', iface=args.iface)
    if not body:
        code, body = fetch(base + '/', iface=args.iface)
    params = {
        'v4serip': r"v4serip\s*=\s*'([^']+)'",
        'v46ip': r"v46ip\s*=\s*'([^']+)'",
        'ss1 (AC MAC)': r"ss1\s*=\s*\"([^\"]+)\"",
        'ss3 (本机IP hex)': r"ss3\s*=\s*\"([^\"]+)\"",
        'aolno (计费组)': r"aolno\s*=\s*(\d+)",
    }
    found = {}
    for name, pat in params.items():
        m = re.search(pat, body or '')
        val = m.group(1) if m else '-'
        found[name] = val
        print('  %-20s %s' % (name, val))
    if found.get('ss3 (本机IP hex)', '-') != '-':
        print('  ss3 解码 ->', hex2ip(found['ss3 (本机IP hex)']))

    # 5. 枚举接口
    print('\n[5] 接口枚举')
    for path in ENDPOINTS:
        code, body = fetch(base + path, iface=args.iface, timeout=5)
        msg = re.sub(r'\s+', ' ', (body or ''))[:90]
        # 200 但响应体为空 = 兜底路由的假阳性，标出来
        if code == 200 and not msg:
            print('  [%s] %-42s (空响应，疑似兜底路由)' % (code, path))
        elif code and code != 404:
            print('  [%s] %-42s %s' % (code, path, msg))
        else:
            print('  [%s] %-42s' % (code or 'ERR', path))

    print('\n完成。如果第 5 节里没有 visitor/register/sms 类接口，')
    print('说明这套部署没有自助开号入口。')


if __name__ == '__main__':
    main()
