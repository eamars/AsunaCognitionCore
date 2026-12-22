#!/usr/bin/env python3
"""bilibili 的零依赖离线自检（不联网、不碰账号、不花配额）。
查：frontmatter 能解析且 name 与目录名一致、章节齐、脚本能编译、换行是 LF、正文与脚本里没有手机号形状或裸 7+ 位数字串（账号事实不该在这里）、
没有 cookie/token 形状的字面值、脚本不硬编码 uid／blogId／绝对用户目录、关键规矩要点都在。
用法：python3 check_skill.py     退出码 0=全绿；否则最后一行写「N/M 通过，失败：...」
"""
import ast
import gzip
import importlib.util
import io
import os
import re
import sys
import urllib.error
import zlib

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = os.path.basename(HERE)
SECTIONS = ['## 什么时候读这一份', '## 文件约定', '## 自动化的最低形状', '## 扫码重登', '## 登录后的读侧与写侧', '## 搜索', '## 免登录调用链', '## 实测坑', '## 错误码表', '## 未核实', '## 停手规矩']
MUST = [('http_get_auto_decompress', '**`http_get` 按 `Content-Encoding` 自动解压**'), ('http_get_no_manual', '不必手工解压'), ('nav_probe', 'code=0` 且 `data.isLogin=true'), ('dead_only_101', '`code=-101` 才判死'), ('ttl_180', '约 180 秒'), ('foreground_poll', '前台、带 timeout'), ('same_trip', '出码与轮询在同一趟'), ('png_path_only', 'PNG 落盘的绝对路径'), ('ask_before_issue', '先确认人在场'), ('no_second_card', '不自己再发第二张'), ('cookie_sep', 'cookie 头分隔符是 `; `，不是 `&`'), ('wbi', '投稿族要 wbi 签名'), ('hot_chain', 'x/v2/reply?type=1&oid=<aid>&sort=2'), ('avoid_main', '/x/v2/reply/main'), ('backup_url', 'backup_url'), ('raw_deflate', 'raw deflate'), ('site_clock_is_site_side', '站点侧'), ('unverified_list', '写侧（评论、动态、专栏投稿）全部没发过'), ('search_endpoint', 'x/web-interface/wbi/search/type'), ('search_order_click', '`order=click` 是按播放量排'), ('search_pubtime_epoch_only', '只吃 epoch 秒'), ('search_window_local_clock', '**窗口口径写死**：`--from/--to` 收的是**本机钟面**日期'), ('search_untested_column', '**实测没跑到**：'), ('search_command_line', 'python3 bili_auto.py search KW --from D --to D')]
SCRIPTS = ['bili_auto.py']

checks = []


def check(name, ok, why=""):
    checks.append((name, bool(ok), why))


skill = open(os.path.join(HERE, "SKILL.md"), "rb").read()
text = skill.decode("utf-8")
m = re.match(r"---\n(.*?)\n---\n", text, re.S)
check("frontmatter_parses", m, "开头没有 --- 包着的头")
head = m.group(1) if m else ""
check("name_matches_dir", re.search(r"^name: %s$" % re.escape(NAME), head, re.M), "name 与目录名不一致")
check("has_description", re.search(r"^description: .{40,}", head, re.M), "description 缺或太短")
check("home_only", re.search(r"^scene_kinds: \[home\]$", head, re.M), "应只在 home 可用")
for s in SECTIONS:
    check("section:" + s, s in text, "缺章节 " + s)
for key, needle in MUST:
    check("must:" + key, needle in text, "正文缺「%s」" % needle)

all_files = [f for f in os.listdir(HERE) if f.endswith((".md", ".py"))]
for f in all_files:
    b = open(os.path.join(HERE, f), "rb").read()
    check("lf_only:" + f, b.count(b"\r") == 0, "有 CR")
for f in SCRIPTS:
    try:
        compile(open(os.path.join(HERE, f), encoding="utf-8").read(), f, "exec")
        ok = True
    except Exception as e:
        ok = False
    check("compiles:" + f, ok, "编译不过")
PHONE = re.compile(r"(?<!\d)(?:\+?86)?1[3-9]\d{9}(?!\d)")
BARE = re.compile(r"(?<![\w.])\d{7,11}(?![\w.,])")
COOKIEVAL = re.compile(r"(SESSDATA|bili_jct|LOFTER-PHONE-LOGIN-AUTH)\s*=\s*[A-Za-z0-9%]{12,}")
for f in all_files:
    if f == "check_skill.py":
        continue
    t = open(os.path.join(HERE, f), encoding="utf-8").read()
    check("no_phone_shape:" + f, not PHONE.search(t), "有手机号形状")
    bare = [x for x in BARE.findall(t)]
    check("no_bare_digits:" + f, not bare, "有裸 7+ 位数字串：%d 处" % len(bare))
    check("no_cookie_value:" + f, not COOKIEVAL.search(t), "有 cookie 值形状")
for f in SCRIPTS:
    t = open(os.path.join(HERE, f), encoding="utf-8").read()
    check("no_hardcoded_user_dir:" + f, not re.search(r"[A-Za-z]:[\\/]+(Users|workspace)", t), "脚本里硬编码了绝对路径")
check("changelog_first_entry", open(os.path.join(HERE, "CHANGELOG.md"), encoding="utf-8").read().lstrip().startswith("# CHANGELOG"), "CHANGELOG 格式")
check("no_placeholder", not re.search(r"TODO|FIXME|待填|XXX占位", text), "有占位符")

# ---------------- 脚本行为钉（12-23 加）：不联网、不碰账号、不花配额——手搓压缩字节＋假 opener ----------------
_bili = None
try:
    _spec = importlib.util.spec_from_file_location("bili_under_check", os.path.join(HERE, "bili_auto.py"))
    _bili = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_bili)
    check("imports:bili_auto.py", True)
except Exception as e:
    check("imports:bili_auto.py", False, "导不进：" + type(e).__name__)

SAMP = '<d p="1,1">正文样本</d>'.encode("utf-8")


def _raw_deflate(b):
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return c.compress(b) + c.flush()


class _Resp(object):
    def __init__(self, body, headers, status=200):
        self._b, self.headers, self.status = body, headers, status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._b


class _Opener(object):
    def __init__(self, resp=None, raise_=None):
        self._r, self._e = resp, raise_

    def open(self, req, timeout=25):
        if self._e is not None:
            raise self._e
        return self._r


if _bili:
    _d = _bili._decode_body
    _gz_before = gzip.compress(SAMP)
    check("behavior_gzip", _d({"Content-Encoding": "gzip"}, gzip.compress(SAMP)) == SAMP, "gzip 响应没解开")
    check("behavior_deflate_zlib", _d({"Content-Encoding": "deflate"}, zlib.compress(SAMP)) == SAMP, "带 zlib 头的 deflate 没解开")
    check("behavior_deflate_raw_minus15", _d({"Content-Encoding": "deflate"}, _raw_deflate(SAMP)) == SAMP, "raw deflate（弹幕 XML 那一档）没解开")
    check("behavior_no_header_identity", _d({"Content-Type": "application/json"}, SAMP) == SAMP, "没带 Content-Encoding 的响应被动过字节")
    check("behavior_no_header_no_sniffing", _d({"Content-Type": "text/html"}, _gz_before) == _gz_before, "没带头的 gzip 字节被动过（不许嗅魔术字猜压缩）")
    check("behavior_empty_body_untouched", _d({"Content-Encoding": "gzip"}, b"") == b"", "空响应应原样返回（不该尝试解压）")
    check("behavior_header_case_insensitive", _d({"content-encoding": "GZIP"}, gzip.compress(SAMP)) == SAMP, "响应头大小写没兜住")
    check("behavior_unknown_encoding_identity", _d({"Content-Encoding": "br"}, SAMP) == SAMP, "认不出的编码应原样返回字节")
    check("behavior_corrupt_body_identity", _d({"Content-Encoding": "gzip"}, b"\x1f\x8b-not-gzip") == b"\x1f\x8b-not-gzip", "解压失败应原样返回字节，不该抛")
    _gz = gzip.compress(SAMP)
    _st, _hd, _body = _bili.http_get("https://example.invalid/a", opener=_Opener(_Resp(_gz, {"Content-Encoding": "gzip"})))
    check("behavior_http_get_decompresses", _st == 200 and _body == SAMP, "http_get 把压缩响应原样丢回来了")
    _err = urllib.error.HTTPError("https://example.invalid/b", 567, "Unknown Status", {"Content-Encoding": "gzip"}, io.BytesIO(_gz))
    _st, _hd, _body = _bili.http_get("https://example.invalid/b", opener=_Opener(raise_=_err))
    check("behavior_http_get_httperror_decompresses", _st == 567 and _body == SAMP, "HTTPError 那条返回路径没解压（镜像失败页也会撞）")
    _src = open(os.path.join(HERE, "bili_auto.py"), encoding="utf-8").read()
    _fns = {}
    for _nd in ast.parse(_src).body:
        if isinstance(_nd, ast.FunctionDef):
            _fns[_nd.name] = ast.get_source_segment(_src, _nd) or ""
    _nodes = {n.name: n for n in ast.parse(_src).body if isinstance(n, ast.FunctionDef)}
    _hg = _nodes.get("http_get")
    _rets = [n for n in ast.walk(_hg) if isinstance(n, ast.Return) and n.value is not None] if _hg else []
    _dec = [any(isinstance(x, ast.Call) and getattr(x.func, "id", "") == "_decode_body" for x in ast.walk(n.value)) for n in _rets]
    check("ast_http_get_returns_decoded", bool(_rets) and all(_dec) and len(_rets) >= 2,
          "http_get 共 %d 条 return，其中没走解压的 %d 条——压缩响应会原样丢回调用方（docstring 提一句不算走过）"
          % (len(_rets), sum(1 for x in _dec if not x)))
    check("ast_danmaku_no_manual_decompress", "zlib" not in _fns.get("task_danmaku", "zlib"), "task_danmaku 里还在手工解压（自动解压上线后会双重解压）")
    check("request_side_no_accept_encoding",
          not re.search(r"""(["']Accept-Encoding["']\s*:)|(\[\s*["']Accept-Encoding["']\s*\]\s*=)""", _src),
          "请求头里真种了 Accept-Encoding（响应面就不是「一字不变」了）")

bad = [c for c in checks if not c[1]]
for n, ok, why in checks:
    print(("PASS " if ok else "FAIL ") + n + (("  - " + why) if not ok else ""))
print("%d/%d 通过%s" % (len(checks) - len(bad), len(checks), ("，失败：" + "、".join(c[0] for c in bad)) if bad else ""))
sys.exit(1 if bad else 0)
