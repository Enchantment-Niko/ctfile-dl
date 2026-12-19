#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later

import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import tkinter.scrolledtext as scrolledtext
from tkinter import filedialog, messagebox, ttk

import ctfile_dl as core

CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "ctfile-dl")
CONFIG_PATH = os.path.join(CONFIG_DIR, "gui.json")
CARRIERS = {"电信": 1, "联通": 2, "移动": 3, "北美": 7}
VERIFY = {"仅校验大小": "size", "校验 ZIP 完整性": "zip", "不校验": "none"}


class GuiLog:
    def __init__(self, q):
        self.q = q

    def info(self, msg=""):
        self.q.put(("log", str(msg)))

    def progress(self, msg):
        self.q.put(("prog", str(msg)))

    def end_progress(self):
        self.q.put(("prog_end", ""))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ctfile-dl %s  城通网盘下载器" % core.VERSION)
        self.geometry("880x660")
        self.minsize(820, 620)
        self.q = queue.Queue()
        self.worker = None
        self.stop_flag = threading.Event()
        self.current_dl = None
        self.cur_size = 0
        self.last_bytes = 0
        self.last_time = time.time()
        self.speed = 0.0
        self._build()
        self._load_config()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(120, self._pump)

    def _build(self):
        pad = {"padx": 8, "pady": 4}
        top = ttk.Frame(self)
        top.pack(fill="x", **pad)

        ttk.Label(top, text="分享链接（每行一个）").grid(row=0, column=0, sticky="w")
        self.txt_urls = tk.Text(top, height=3, wrap="none", relief="solid", borderwidth=1)
        self.txt_urls.grid(row=1, column=0, columnspan=6, sticky="we")

        row = ttk.Frame(top)
        row.grid(row=2, column=0, columnspan=6, sticky="we", pady=(6, 0))
        ttk.Label(row, text="访问密码").pack(side="left")
        self.var_pass = tk.StringVar()
        ttk.Entry(row, textvariable=self.var_pass, width=10).pack(side="left", padx=(4, 14))
        ttk.Label(row, text="access_pass").pack(side="left")
        self.var_ap = tk.StringVar()
        ttk.Entry(row, textvariable=self.var_ap, width=44).pack(side="left", padx=(4, 6))
        ttk.Label(row, text="（设了人机验证才需要）", foreground="#666").pack(side="left")

        row2 = ttk.Frame(top)
        row2.grid(row=3, column=0, columnspan=6, sticky="we", pady=(6, 0))
        ttk.Label(row2, text="保存目录").pack(side="left")
        self.var_dir = tk.StringVar(value=os.path.abspath("./downloads"))
        ttk.Entry(row2, textvariable=self.var_dir).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(row2, text="浏览", command=self._pick_dir, width=8).pack(side="left")

        adv = ttk.LabelFrame(self, text="下载参数")
        adv.pack(fill="x", **pad)
        self.var_conns = tk.IntVar(value=2)
        self.var_chunk = tk.IntVar(value=4)
        self.var_carrier = tk.StringVar(value="电信")
        self.var_verify = tk.StringVar(value="仅校验大小")
        self.var_rate = tk.StringVar()
        self.var_proxy = tk.StringVar()
        for i, text in enumerate(("并发连接", "分块 MB", "线路", "校验方式", "限速", "代理")):
            ttk.Label(adv, text=text).grid(row=0, column=i * 2, sticky="e", padx=(8, 2), pady=6)
        ttk.Spinbox(adv, from_=1, to=8, textvariable=self.var_conns, width=5).grid(row=0, column=1, sticky="w")
        ttk.Spinbox(adv, from_=1, to=64, textvariable=self.var_chunk, width=5).grid(row=0, column=3, sticky="w")
        ttk.Combobox(adv, textvariable=self.var_carrier, values=list(CARRIERS), width=6, state="readonly").grid(row=0, column=5, sticky="w")
        ttk.Combobox(adv, textvariable=self.var_verify, values=list(VERIFY), width=16, state="readonly").grid(row=0, column=7, sticky="w")
        ttk.Entry(adv, textvariable=self.var_rate, width=9).grid(row=0, column=9, sticky="w")
        ttk.Entry(adv, textvariable=self.var_proxy, width=22).grid(row=0, column=11, sticky="w", padx=(2, 8))

        bar = ttk.Frame(self)
        bar.pack(fill="x", **pad)
        self.pb = ttk.Progressbar(bar, mode="determinate", maximum=100.0)
        self.pb.pack(fill="x")
        self.var_status = tk.StringVar(value="就绪")
        ttk.Label(bar, textvariable=self.var_status, foreground="#333").pack(anchor="w", pady=(4, 0))

        btns = ttk.Frame(self)
        btns.pack(fill="x", **pad)
        self.btn_probe = ttk.Button(btns, text="解析链接", command=self._probe, width=12)
        self.btn_probe.pack(side="left")
        self.btn_start = ttk.Button(btns, text="开始下载", command=self._start, width=12)
        self.btn_start.pack(side="left", padx=6)
        self.btn_stop = ttk.Button(btns, text="停止", command=self._stop, width=10, state="disabled")
        self.btn_stop.pack(side="left")
        ttk.Button(btns, text="打开目录", command=self._open_dir, width=10).pack(side="left", padx=6)
        ttk.Button(btns, text="清空日志", command=self._clear_log, width=10).pack(side="right")

        self.log = scrolledtext.ScrolledText(self, height=14, state="disabled", relief="solid", borderwidth=1)
        self.log.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def _load_config(self):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        try:
            self.var_dir.set(d.get("out") or self.var_dir.get())
            self.var_pass.set(d.get("passcode", ""))
            self.var_conns.set(int(d.get("conns", 2)))
            self.var_chunk.set(int(d.get("chunk", 4)))
            self.var_carrier.set(d.get("carrier", "电信"))
            self.var_verify.set(d.get("verify", "仅校验大小"))
            self.var_rate.set(d.get("rate", ""))
            self.var_proxy.set(d.get("proxy", ""))
            if d.get("urls"):
                self.txt_urls.insert("1.0", d["urls"])
        except (tk.TclError, ValueError, TypeError):
            pass

    def _save_config(self):
        d = {
            "urls": self.txt_urls.get("1.0", "end").strip(),
            "passcode": self.var_pass.get().strip(),
            "out": self.var_dir.get().strip(),
            "conns": self._int(self.var_conns, 2, 1, 8),
            "chunk": self._int(self.var_chunk, 4, 1, 64),
            "carrier": self.var_carrier.get(),
            "verify": self.var_verify.get(),
            "rate": self.var_rate.get().strip(),
            "proxy": self.var_proxy.get().strip(),
        }
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    @staticmethod
    def _int(var, default, low, high):
        try:
            v = int(var.get())
        except (tk.TclError, ValueError):
            return default
        return max(low, min(high, v))

    def _log(self, msg):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _urls(self):
        raw = self.txt_urls.get("1.0", "end")
        tokens = raw.replace("\r", " ").replace("\n", " ").split()
        return [t for t in tokens if t and not t.startswith("#")]

    def _pick_dir(self):
        path = filedialog.askdirectory(initialdir=self.var_dir.get() or ".")
        if path:
            self.var_dir.set(path)

    def _open_dir(self):
        path = self.var_dir.get().strip() or "."
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            messagebox.showwarning("提示", "目录不存在：\n" + path)
            return
        try:
            if os.name == "nt":
                os.startfile(path)
            elif sys.platform == "darwin":
                os.system('open "%s"' % path)
            else:
                os.system('xdg-open "%s" >/dev/null 2>&1 &' % path)
        except Exception as e:
            messagebox.showerror("打开失败", str(e))

    def _make_args(self):
        args = core.build_parser().parse_args([])
        args.out = self.var_dir.get().strip() or "./downloads"
        args.passcode = self.var_pass.get().strip()
        args.access_pass = self.var_ap.get().strip()
        args.conns = self._int(self.var_conns, 2, 1, core.MAX_CONNS)
        args.chunk = self._int(self.var_chunk, 4, 1, 64)
        args.carrier = CARRIERS.get(self.var_carrier.get(), 1)
        args.verify = VERIFY.get(self.var_verify.get(), "size")
        args.limit_rate = self.var_rate.get().strip()
        args.proxy = self.var_proxy.get().strip()
        args.quiet = True
        args.json = False
        args.log = None
        return args

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        self.btn_start.configure(state=state)
        self.btn_probe.configure(state=state)
        self.btn_stop.configure(state="normal" if busy else "disabled")

    def _probe(self):
        urls = self._urls()
        if not urls:
            messagebox.showinfo("提示", "请先填写分享链接。")
            return
        args = self._make_args()
        self._set_busy(True)
        self.var_status.set("正在解析链接…")
        self._log("—— 解析链接 ——")

        def work():
            client = core.Client(ua=args.user_agent, proxy=args.proxy,
                                 insecure=args.insecure, timeout=args.timeout)
            cache = core.TokenCache(enabled=True, log=GuiLog(self.q))
            for url in urls:
                try:
                    share = core.Share(url, args.passcode, args.access_pass, client, cache, GuiLog(self.q))
                    info = share.load()
                    self.q.put(("log", "[可下载] %s  %s  上传者 %s" % (
                        info["file_name"], core.human(int(info["file_size_bytes"])),
                        info.get("username", ""))))
                except Exception as e:
                    self.q.put(("log", "[失败] %s\n        %s" % (url, e)))
            self.q.put(("busy", False))
            self.q.put(("status", "解析完成"))

        threading.Thread(target=work, daemon=True).start()

    def _start(self):
        urls = self._urls()
        if not urls:
            messagebox.showinfo("提示", "请先填写分享链接。")
            return
        out = os.path.abspath(self.var_dir.get().strip() or "./downloads")
        try:
            os.makedirs(out, exist_ok=True)
        except OSError as e:
            messagebox.showerror("无法创建目录", str(e))
            return
        self.var_dir.set(out)
        args = self._make_args()
        args.out = out
        self.stop_flag.clear()
        self._set_busy(True)
        self.pb.configure(value=0)
        self._save_config()
        self._log("—— 开始下载到 %s ——" % out)

        def work():
            client = core.Client(ua=args.user_agent, proxy=args.proxy,
                                 insecure=args.insecure, timeout=args.timeout)
            log = GuiLog(self.q)
            cache = core.TokenCache(enabled=True, log=log)
            total = len(urls)
            okc = 0
            for idx, url in enumerate(urls, 1):
                if self.stop_flag.is_set():
                    break
                self.q.put(("status", "(%d/%d) 解析中…" % (idx, total)))
                try:
                    share = core.Share(url, args.passcode, args.access_pass, client, cache, log)
                    info = share.load()
                    self.q.put(("log", "[%d/%d] %s  %s" % (
                        idx, total, info["file_name"], core.human(int(info["file_size_bytes"])))))
                    dl = core.Downloader(share, out, args, log)
                    self.q.put(("dl", dl))
                    ok, err = dl.run()
                    self.q.put(("dl", None))
                    if ok and not core.verify_file(dl.out, args.verify, log):
                        ok, err = False, "校验未通过"
                    if ok:
                        okc += 1
                        self.q.put(("log", "    完成：%s" % dl.out))
                    else:
                        self.q.put(("log", "    失败：%s" % (err or "未知原因")))
                except Exception as e:
                    self.q.put(("dl", None))
                    self.q.put(("log", "    失败：%s" % e))
            self.q.put(("busy", False))
            self.q.put(("status", "全部结束：成功 %d / %d" % (okc, total)))

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def _stop(self):
        self.stop_flag.set()
        dl = self.current_dl
        if dl is not None:
            dl.stop.set()
        self.var_status.set("正在停止，已下载分块会被保留…")

    def _pump(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self._log(payload)
                elif kind == "status":
                    self.var_status.set(payload)
                elif kind == "busy":
                    self._set_busy(bool(payload))
                elif kind == "dl":
                    self.current_dl = payload
                    if payload is not None:
                        self.cur_size = payload.size
                        self.last_bytes = payload.done_bytes
                        self.last_time = time.time()
        except queue.Empty:
            pass

        dl = self.current_dl
        if dl is not None and self.cur_size:
            now = time.time()
            if now - self.last_time >= 0.5:
                delta = dl.done_bytes - self.last_bytes
                self.speed = delta / (now - self.last_time)
                self.last_bytes = dl.done_bytes
                self.last_time = now
            pct = dl.done_bytes * 100.0 / self.cur_size
            self.pb.configure(value=min(100.0, pct))
            left = max(0, self.cur_size - dl.done_bytes)
            eta = left / self.speed if self.speed > 0 else 0
            self.var_status.set("%s  %.1f%%  %.1f/%.1f MB  %.0f KB/s  剩余 %s" % (
                dl.name, pct, dl.done_bytes / 1048576.0, self.cur_size / 1048576.0,
                self.speed / 1024.0, core.eta_text(eta)))
        self.after(120, self._pump)

    def _on_close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askokcancel("确认退出", "下载仍在进行，退出会中断当前任务（可稍后续传）。确定退出？"):
                return
            self._stop()
        self._save_config()
        self.destroy()


def main():
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    try:
        app = App()
    except tk.TclError as e:
        sys.stderr.write("无法创建窗口（可能没有图形界面）：%s\n" % e)
        return 1
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
