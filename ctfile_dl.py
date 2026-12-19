#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

def _setup_output():
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except Exception:
            pass
    for stream in (sys.stdout, sys.stderr):
        try:
            enc = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
            if enc != "utf8" and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_setup_output()

VERSION = "2.4.0"

API = "https://api.ctfile.com"
DEFAULT_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
DEFAULT_CHUNK_MB = 4
MAX_CONNS = 8
STATE_VER = 2
CACHE_DEFAULT = os.path.join(os.path.expanduser("~"), ".config", "ctfile-dl", "session.json")
CACHE_TTL = 20 * 3600

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_INTERRUPT = 130


class Log:
    def __init__(self, quiet=False, json_mode=False, path=None):
        self.quiet = quiet
        self.json_mode = json_mode
        self.path = path
        self._lock = threading.Lock()
        self._progress_shown = False

    def info(self, msg=""):
        if self.quiet or self.json_mode:
            return
        with self._lock:
            if self._progress_shown:
                sys.stdout.write("\n")
                self._progress_shown = False
            print(msg, flush=True)
            self._to_file(msg)

    def progress(self, msg):
        if self.quiet or self.json_mode:
            return
        with self._lock:
            sys.stdout.write("\r" + msg + "   ")
            sys.stdout.flush()
            self._progress_shown = True

    def end_progress(self):
        if self.quiet or self.json_mode:
            return
        with self._lock:
            if self._progress_shown:
                sys.stdout.write("\n")
                sys.stdout.flush()
                self._progress_shown = False

    def _to_file(self, msg):
        if not self.path:
            return
        try:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}\n")
        except OSError:
            pass


class Client:
    def __init__(self, ua=DEFAULT_UA, proxy="", insecure=False, timeout=40):
        self.ua = ua
        self.proxy = proxy
        self.insecure = insecure
        self.timeout = timeout

    def _opener(self):
        handlers = []
        if self.proxy:
            handlers.append(urllib.request.ProxyHandler(
                {"http": self.proxy, "https": self.proxy}))
        if self.insecure:
            import ssl
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            handlers.append(urllib.request.HTTPSHandler(context=ctx))
        return urllib.request.build_opener(*handlers)

    def _request(self, req):
        try:
            with self._opener().open(req, timeout=self.timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                d = json.loads(raw)
            except ValueError:
                d = {"code": e.code, "msg": str(e.reason)}
            if isinstance(d, dict) and "code" not in d:
                d["code"] = e.code
            return d
        try:
            return json.loads(raw)
        except ValueError:
            raise RuntimeError(f"接口返回的不是 JSON：{raw[:200]!r}")

    def get(self, path, params):
        url = f"{API}{path}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={
            "User-Agent": self.ua,
            "Accept": "application/json",
            "Origin": "https://url74.ctfile.com",
            "Referer": "https://url74.ctfile.com/",
        })
        return self._request(req)

    def post(self, path, body):
        req = urllib.request.Request(
            f"{API}{path}", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "User-Agent": self.ua,
                     "Origin": "https://url74.ctfile.com",
                     "Referer": "https://url74.ctfile.com/"})
        return self._request(req)


class TokenCache:

    def __init__(self, path=CACHE_DEFAULT, enabled=True, log=None):
        self.path = path
        self.enabled = enabled
        self.log = log
        self.data = {"tokens": {}}
        if enabled:
            self._load()

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("tokens"), dict):
                self.data = d
        except (OSError, ValueError):
            pass

    def get(self, uid):
        if not self.enabled:
            return ""
        item = self.data["tokens"].get(str(uid)) or {}
        ts = item.get("updated", 0)
        if ts and time.time() - ts < CACHE_TTL:
            return item.get("access_pass", "")
        return ""

    def put(self, uid, token):
        if not self.enabled or not token:
            return
        self.data["tokens"][str(uid)] = {"access_pass": token, "updated": int(time.time())}
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        except OSError as e:
            if self.log:
                self.log.info(f"提示：access_pass 缓存写入失败（{e}），本次仍可正常下载。")


def parse_share(url):
    m = re.search(r"/f/(\d+)-(\d+)-([0-9a-zA-Z]+)", url)
    if not m:
        raise ValueError("无法识别的分享链接，仅支持 https://<域名>/f/<uid>-<file_id>-<fk> 形式")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    passcode = (q.get("p") or q.get("passcode") or [""])[0]
    return m.group(1), m.group(2), m.group(3), passcode


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.2f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024.0


def parse_rate(text):
    if not text:
        return 0
    t = str(text).strip().lower().replace("/s", "")
    mult = 1
    if t.endswith("k"):
        mult, t = 1024, t[:-1]
    elif t.endswith("m"):
        mult, t = 1024 * 1024, t[:-1]
    elif t.endswith("g"):
        mult, t = 1024 * 1024 * 1024, t[:-1]
    try:
        return max(0, int(float(t) * mult))
    except ValueError:
        raise ValueError(f"无法识别的限速值：{text}（示例：500k、2m、1048576）")


def eta_text(sec):
    sec = int(max(0, sec))
    if sec >= 3600:
        return f"{sec // 3600}h{(sec % 3600) // 60:02d}m"
    return f"{sec // 60:02d}:{sec % 60:02d}"


class Share:
    def __init__(self, url, passcode, access_pass, client, cache, log):
        self.url = url
        self.client = client
        self.cache = cache
        self.log = log
        self.uid, self.file_id, self.fk, url_pass = parse_share(url)
        self.passcode = passcode or url_pass or ""
        self.access_pass = access_pass or cache.get(self.uid)
        self.resource_id = f"{self.uid}-{self.file_id}-{self.fk}"
        self.info = None

    def load(self):
        params = {"kind": "file", "id": self.resource_id, "folder_id": "0",
                  "fk": "", "passcode": self.passcode, "type_id": "0"}
        if self.access_pass:
            params["access_pass"] = self.access_pass
        d = self.client.get("/url/resource", params)
        code = d.get("code")
        if code == 423:
            raise PermissionError(
                "该分享需要访问密码。请用 --passcode 传入密码；若已传入仍失败，"
                "说明服务端启用了人机验证，需按 README 从浏览器复制一次 access_pass。")
        if code == 403:
            raise PermissionError(f"链接被拒绝：{d.get('msg')}（access_pass 可能已过期，需重新获取）")
        if code != 200:
            raise RuntimeError(f"获取文件信息失败：{code} {d.get('msg')}")
        self.info = d["data"]["file"]
        caps = d["data"].get("capabilities", {})
        if caps.get("passcodeRequired") and not self.access_pass:
            raise PermissionError("该分享设置了访问密码，需要提供 access_pass（见 README）。")
        issued = d["data"].get("access_pass")
        if issued:
            self.access_pass = issued
        if self.access_pass:
            self.cache.put(self.uid, self.access_pass)
        return self.info

    def context(self):
        return {"kind": "file", "id": self.resource_id, "folder_id": "0", "fk": "",
                "passcode": self.passcode, "type_id": "0",
                "access_pass": self.access_pass}

    def direct_url(self, carrier=1, log=None):
        f = self.info
        body = {
            "context": self.context(),
            "app": False,
            "verifycode": f.get("verifycode", ""),
            "original_file": {
                "file_id": int(self.file_id),
                "userid": int(f["userid"]),
                "file_chk": f.get("file_chk", ""),
                "start_time": int(f.get("start_time", 0)),
                "wait_seconds": int(f.get("wait_seconds", 0)),
            },
            "carrier": carrier,
        }
        last = ""
        for attempt in range(5):
            try:
                d = self.client.post("/url/download", body)
                u = (d.get("data") or {}).get("downurl")
                if d.get("code") == 200 and u:
                    return u
                last = f"{d.get('code')} {d.get('msg')}"
            except Exception as e:
                last = str(e)
            time.sleep(min(3 * (attempt + 1), 15))
        raise RuntimeError(f"获取下载直链失败（{last}）。verifycode 可能已过期，"
                           f"请重新打开分享页并更新 access_pass。")


class Downloader:
    def __init__(self, share, out_dir, args, log):
        self.share = share
        self.args = args
        self.log = log
        self.size = int(share.info["file_size_bytes"])
        self.name = share.info["file_name"]
        self.out = os.path.join(out_dir, self.name)
        self.state_path = self.out + ".ctdl.json"
        self.chunk = max(1, args.chunk) * 1024 * 1024
        self.total = (self.size + self.chunk - 1) // self.chunk
        self.conns = max(1, min(args.conns, MAX_CONNS))
        self.retries = max(1, args.retries)
        self.done = set()
        self.idx = 0
        self.lock = threading.Lock()
        self.tokens = {}
        self.done_bytes = 0
        self.stop = threading.Event()
        self.t0 = time.time()
        self.t_last = self.t0
        self.bytes_last = 0
        self.speed = 0.0
        self.give_up = 0
        self.abort_reason = ""
        self.rate = parse_rate(getattr(args, "limit_rate", "") or "")
        self.sent_bytes = 0
        self.rate_t0 = time.time()

    def _chunk_len(self, i):
        return min((i + 1) * self.chunk, self.size) - i * self.chunk

    def _load_state(self):
        if self.args.no_resume or not os.path.exists(self.state_path):
            return
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                st = json.load(f)
            if (st.get("version") == STATE_VER and st.get("size") == self.size
                    and st.get("chunk") == self.chunk):
                self.done = {int(i) for i in st.get("done", [])
                             if 0 <= int(i) < self.total}
                self.done_bytes = sum(self._chunk_len(i) for i in self.done)
        except (OSError, ValueError, TypeError):
            self.done = set()
            self.done_bytes = 0

    def _save_state(self):
        with self.lock:
            data = {"version": STATE_VER, "name": self.name, "size": self.size,
                    "chunk": self.chunk, "done": sorted(self.done),
                    "updated": int(time.time())}
        tmp = self.state_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self.state_path)
        except OSError:
            pass

    def _token(self, wid, refresh=False):
        with self.lock:
            if refresh or wid not in self.tokens:
                self.tokens[wid] = self.share.direct_url(self.args.carrier)
            return self.tokens[wid]

    def _opener(self):
        handlers = []
        if self.args.proxy:
            handlers.append(urllib.request.ProxyHandler(
                {"http": self.args.proxy, "https": self.args.proxy}))
        if self.args.insecure:
            import ssl
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            handlers.append(urllib.request.HTTPSHandler(context=ctx))
        return urllib.request.build_opener(*handlers)

    def _throttle(self, n):
        if not self.rate:
            return
        with self.lock:
            self.sent_bytes += n
            expect = self.sent_bytes / self.rate
        spent = time.time() - self.rate_t0
        if expect > spent:
            time.sleep(min(expect - spent, 5))

    def _write_range(self, resp, head, start, want):
        written = 0
        with open(self.out, "r+b") as f:
            f.seek(start)
            if head:
                f.write(head)
                written += len(head)
            remaining = want - written
            while remaining > 0:
                b = resp.read(min(1 << 20, remaining))
                if not b:
                    break
                f.write(b)
                written += len(b)
                remaining -= len(b)
                self._throttle(len(b))
        return written

    def _fetch(self, opener, url, start, end):
        want = end - start + 1
        req = urllib.request.Request(url, headers={
            "User-Agent": self.args.user_agent,
            "Range": f"bytes={start}-{end}",
            "Accept-Encoding": "identity",
            "Referer": "https://url74.ctfile.com/",
        })
        try:
            resp = opener.open(req, timeout=self.args.timeout)
        except urllib.error.HTTPError as e:
            return str(e.code), 0, False
        with resp:
            code = resp.status
            head = resp.read(256)
            if head.lstrip().lower().startswith((b"<!doctype", b"<html")):
                return str(code), len(head), True
            if code == 206:
                return str(code), self._write_range(resp, head, start, want), False
            if code == 200:
                skip = max(0, start - len(head))
                while skip > 0:
                    b = resp.read(min(1 << 20, skip))
                    if not b:
                        return str(code), 0, False
                    skip -= len(b)
                carry = head[start:] if start < len(head) else b""
                return str(code), self._write_range(resp, carry, start, want), False
            return str(code), 0, False

    def _worker(self, wid):
        opener = self._opener()
        while not self.stop.is_set():
            with self.lock:
                while self.idx < self.total and self.idx in self.done:
                    self.idx += 1
                if self.idx >= self.total:
                    return
                i = self.idx
                self.idx += 1
            start = i * self.chunk
            end = min(start + self.chunk - 1, self.size - 1)
            want = end - start + 1
            fails = 0
            ok = False
            while not self.stop.is_set():
                try:
                    url = self._token(wid, refresh=(fails > 0 and fails % 6 == 0))
                    code, got, is_html = self._fetch(opener, url, start, end)
                except Exception as e:
                    code, got, is_html = "", 0, False
                    if fails == 0:
                        self.log.info(f"连接异常：{e}")
                if code == "206" and got == want:
                    ok = True
                    break
                fails += 1
                hint = "限流页面" if is_html else f"HTTP {code or '无响应'}"
                if fails >= self.retries:
                    self.log.info(f"分块 {i} 重试 {fails} 次仍失败（{hint}），跳过该分块。")
                    with self.lock:
                        self.give_up += 1
                        over = self.give_up >= max(6, self.conns * 3)
                        if over and not self.abort_reason:
                            self.abort_reason = (
                                "服务端持续返回限流页面或错误响应，已停止本次下载。"
                                "建议稍后重试，或降低 --conns。")
                    if over:
                        self.stop.set()
                    continue
                if is_html or code == "503":
                    delay = min(8 * (2 ** (fails - 1)), 90)
                elif code in ("403", "404", "410"):
                    delay = 2
                else:
                    delay = min(3 * fails, 20)
                self.stop.wait(delay)
            if self.stop.is_set():
                return
            with self.lock:
                self.done.add(i)
                self.done_bytes += want
                finished = len(self.done)
            if finished % 3 == 0 or finished == self.total:
                self._report()
                self._save_state()

    def _report(self):
        now = time.time()
        el = now - self.t_last
        if el >= 0.5:
            self.speed = (self.done_bytes - self.bytes_last) / el
            self.t_last = now
            self.bytes_last = self.done_bytes
        got = self.done_bytes
        left = self.size - got
        eta = left / self.speed if self.speed > 0 else 0
        self.log.progress(
            f"{got / 1048576:7.1f}/{self.size / 1048576:.1f} MB  "
            f"{got * 100.0 / self.size:5.1f}%  {self.speed / 1024:6.0f} KB/s  "
            f"剩余 {eta_text(eta)}  分块 {len(self.done)}/{self.total}")

    def _check_disk(self):
        free = shutil.disk_usage(os.path.dirname(self.out) or ".").free
        need = max(0, self.size - self.done_bytes)
        if free < need + 16 * 1024 * 1024 and not self.args.force:
            raise RuntimeError(
                f"磁盘剩余空间不足：还需 {human(need)}，可用 {human(free)}。"
                f"清理后可重试，或加 --force 忽略检查。")

    def run(self):
        self._load_state()
        self._check_disk()
        if not os.path.exists(self.out) or self.args.no_resume:
            with open(self.out, "wb") as f:
                f.truncate(self.size)
        elif os.path.getsize(self.out) != self.size:
            with open(self.out, "r+b") as f:
                f.truncate(self.size)

        self.log.info(f"文件：{self.name}  {human(self.size)}  "
                      f"分块 {self.total} 个（{self.chunk // 1048576} MB）  "
                      f"已完成 {len(self.done)} 个  连接 {self.conns}")
        self.t0 = self.t_last = time.time()
        self.bytes_last = 0
        threads = [threading.Thread(target=self._worker, args=(i,), daemon=True)
                   for i in range(self.conns)]
        for t in threads:
            t.start()
        try:
            for t in threads:
                while t.is_alive():
                    t.join(0.5)
        except KeyboardInterrupt:
            self.stop.set()
            self._save_state()
            raise

        self._report()
        self.log.end_progress()
        self._save_state()
        missing = self.total - len(self.done)
        if missing:
            if self.abort_reason:
                self.log.info(self.abort_reason)
                return False, self.abort_reason
            self.log.info(f"仍有 {missing} 个分块未完成，重跑同一命令将从断点继续。")
            return False, "部分分块未完成"
        if os.path.getsize(self.out) != self.size:
            self.log.info("文件大小与预期不一致，建议删除后重新下载。")
            return False, "文件大小不符"
        for i in range(self.conns):
            p = self.out + f".part{i}"
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
        if not self.args.keep_state:
            try:
                os.remove(self.state_path)
            except OSError:
                pass
        cost = time.time() - self.t0
        avg = self.size / cost / 1024 if cost > 0 else 0
        self.log.info(f"完成：{self.out}（{human(self.size)}，用时 {eta_text(cost)}，"
                      f"平均 {avg:.0f} KB/s）")
        return True, ""


def verify_file(path, mode, log):
    if mode == "none":
        return True
    if not os.path.exists(path):
        log.info("校验失败：文件不存在。")
        return False
    if mode == "zip":
        if not path.lower().endswith(".zip"):
            return True
        if shutil.which("unzip") is None:
            log.info("未找到 unzip，跳过 ZIP 完整性校验。")
            return True
        r = subprocess.run(["unzip", "-t", path], capture_output=True, text=True)
        if r.returncode == 0:
            log.info("ZIP 完整性校验通过（unzip -t）。")
            return True
        log.info("ZIP 完整性校验未通过，文件可能损坏，建议删除后重新下载。")
        return False
    return True


def read_input_file(path):
    items = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            items.append((parts[0], parts[1] if len(parts) > 1 else ""))
    return items


def build_parser():
    p = argparse.ArgumentParser(
        prog="ctfile_dl.py",
        description="城通网盘（ctfile）分享链接下载器。仅用于下载你本人有权访问的文件。",
        epilog="示例：python3 ctfile_dl.py https://url74.ctfile.com/f/12345678-1234567890-abcdef "
               "--passcode 1234 --out ./downloads")
    p.add_argument("urls", nargs="*", help="分享链接，可传多个")
    p.add_argument("-i", "--input", metavar="FILE",
                   help="清单文件，每行一个链接，可在链接后空格跟访问密码，# 开头为注释")
    p.add_argument("--passcode", default="", help="分享访问密码（也可写在链接的 ?p= 参数里）")
    p.add_argument("--access-pass", default="", help="浏览器中复制的 access_pass 票据")
    p.add_argument("--no-cache", action="store_true", help="不读写 access_pass 缓存")
    p.add_argument("--cache-file", default=CACHE_DEFAULT, help="access_pass 缓存文件路径")
    p.add_argument("-o", "--out", default="./downloads", help="保存目录，默认 ./downloads")
    p.add_argument("-c", "--conns", type=int, default=2,
                   help=f"并发连接数，默认 2，最大 {MAX_CONNS}")
    p.add_argument("--chunk", type=int, default=DEFAULT_CHUNK_MB,
                   help=f"分块大小（MB），默认 {DEFAULT_CHUNK_MB}")
    p.add_argument("--retries", type=int, default=8, help="单个分块最大重试次数，默认 8")
    p.add_argument("--carrier", type=int, default=1,
                   help="下载线路：1 电信 / 2 联通 / 3 移动 / 7 北美，默认 1")
    p.add_argument("--limit-rate", default="", metavar="RATE",
                   help="总限速，如 500k、2m、1048576")
    p.add_argument("--proxy", default="", help="代理，如 http://127.0.0.1:7890")
    p.add_argument("--user-agent", default=DEFAULT_UA, help="自定义 User-Agent")
    p.add_argument("--timeout", type=int, default=30,
                   help="接口超时（秒）与单分块下载超时（分钟）的基准值，默认 30")
    p.add_argument("--insecure", action="store_true", help="跳过 TLS 证书校验（不推荐）")
    p.add_argument("--no-resume", action="store_true", help="忽略已有进度，从头下载")
    p.add_argument("--keep-state", action="store_true", help="完成后保留 .ctdl.json 状态文件")
    p.add_argument("--verify", choices=["none", "size", "zip"], default="size",
                   help="下载后校验方式，默认 size；zip 会调用 unzip -t")
    p.add_argument("--force", action="store_true", help="跳过磁盘空间检查")
    p.add_argument("--probe", action="store_true", help="只解析链接并显示文件信息")
    p.add_argument("--json", action="store_true", help="以 JSON 输出结果，便于脚本调用")
    p.add_argument("-q", "--quiet", action="store_true", help="除错误外不输出")
    p.add_argument("--log", metavar="FILE", help="同时把日志写入文件")
    p.add_argument("--version", action="version", version=f"ctfile_dl {VERSION}")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    log = Log(quiet=args.quiet, json_mode=args.json, path=args.log)

    tasks = [(u, args.passcode) for u in args.urls]
    if args.input:
        try:
            tasks += read_input_file(args.input)
        except OSError as e:
            print(f"读取清单文件失败：{e}", file=sys.stderr)
            return EXIT_FAIL
    if not tasks:
        print("没有可处理的链接。用法见 --help。", file=sys.stderr)
        return EXIT_FAIL

    try:
        os.makedirs(args.out, exist_ok=True)
    except OSError as e:
        print(f"创建保存目录失败：{e}", file=sys.stderr)
        return EXIT_FAIL

    client = Client(ua=args.user_agent, proxy=args.proxy,
                    insecure=args.insecure, timeout=args.timeout)
    cache = TokenCache(path=args.cache_file, enabled=not args.no_cache, log=log)
    results = []
    interrupted = False

    for url, passcode in tasks:
        item = {"url": url, "name": "", "size": 0, "path": "", "ok": False, "error": ""}
        try:
            share = Share(url, passcode or args.passcode, args.access_pass, client, cache, log)
            info = share.load()
            item["name"] = info["file_name"]
            item["size"] = int(info["file_size_bytes"])
            log.info(f"[解析成功] {info['file_name']}  {human(item['size'])}  "
                     f"上传者 {info.get('username', '')}")
            if args.probe:
                item["ok"] = True
                results.append(item)
                continue
            dl = Downloader(share, args.out, args, log)
            ok, err = dl.run()
            item["path"] = dl.out
            item["ok"] = ok
            item["error"] = err
            if ok and not verify_file(dl.out, args.verify, log):
                item["ok"] = False
                item["error"] = "校验未通过"
        except KeyboardInterrupt:
            interrupted = True
            item["error"] = "用户中断"
            results.append(item)
            break
        except (PermissionError, RuntimeError, ValueError, OSError) as e:
            item["error"] = str(e)
            log.end_progress()
            log.info(f"[失败] {url}\n        {e}")
        results.append(item)

    failed = [r for r in results if not r["ok"]]
    if args.json:
        print(json.dumps({"version": VERSION, "results": results,
                          "ok": not failed and not interrupted},
                         ensure_ascii=False, indent=2))
    elif not args.quiet:
        if len(results) > 1:
            log.info(f"共 {len(results)} 个任务，成功 {len(results) - len(failed)} 个，"
                     f"失败 {len(failed)} 个。")
            for r in failed:
                log.info(f"  失败：{r['name'] or r['url']}  {r['error']}")

    if interrupted:
        return EXIT_INTERRUPT
    return EXIT_OK if not failed else EXIT_FAIL


def cli(argv=None):
    try:
        sys.exit(main(argv))
    except KeyboardInterrupt:
        print("\n已中断，重跑同一条命令可从断点继续。")
        sys.exit(EXIT_INTERRUPT)


if __name__ == "__main__":
    cli()
