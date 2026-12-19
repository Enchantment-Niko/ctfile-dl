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
    def __init__(self, q, path=None):
        self.q = q
        self.lock = threading.Lock()
        self.fh = None
        if path:
            try:
                d = os.path.dirname(os.path.abspath(path))
                if d:
                    os.makedirs(d, exist_ok=True)
                self.fh = open(path, "a", encoding="utf-8")
            except OSError:
                self.fh = None

    def _write(self, msg):
        if not self.fh:
            return
        with self.lock:
            try:
                self.fh.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
                self.fh.flush()
            except OSError:
                pass

    def info(self, msg=""):
        msg = str(msg)
        self.q.put(("log", msg))
        self._write(msg)

    def progress(self, msg):
        msg = str(msg)
        self.q.put(("prog", msg))
        self._write(msg)

    def end_progress(self):
        self.q.put(("prog_end", ""))

    def close(self):
        if self.fh:
            try:
                self.fh.close()
            except OSError:
                pass
            self.fh = None


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ctfile-dl %s  城通网盘下载器" % core.VERSION)
        self.geometry("960x780")
        self.minsize(880, 640)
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
        self._apply_mode()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(120, self._pump)

    def _build(self):
        outer = ttk.Frame(self)
        outer.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(outer, borderwidth=0, highlightthickness=0)
        vsb = ttk.Scrollbar(outer, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.inner = ttk.Frame(self.canvas)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(seq, self._on_wheel)

        pad = {"padx": 8, "pady": 4}

        box = ttk.Frame(self.inner)
        box.pack(fill="x", **pad)

        ttk.Label(box, text="分享链接（每行一个，也可用空格分隔）").pack(anchor="w")
        self.txt_urls = tk.Text(box, height=4, wrap="none", relief="solid", borderwidth=1)
        self.txt_urls.pack(fill="x", pady=(2, 4))

        lb = ttk.Frame(box)
        lb.pack(fill="x")
        ttk.Button(lb, text="导入清单…", command=self._import_list, width=12).pack(side="left")
        ttk.Button(lb, text="清空链接", command=self._clear_urls, width=10).pack(side="left", padx=6)
        ttk.Label(lb, text="清单每行一个链接，链接后可用空格跟该行的访问密码，# 开头为注释").pack(side="left", padx=6)

        r1 = ttk.Frame(box)
        r1.pack(fill="x", pady=(8, 0))
        ttk.Label(r1, text="访问密码").pack(side="left")
        self.var_pass = tk.StringVar()
        ttk.Entry(r1, textvariable=self.var_pass, width=12).pack(side="left", padx=(4, 14))
        ttk.Label(r1, text="access_pass").pack(side="left")
        self.var_ap = tk.StringVar()
        ttk.Entry(r1, textvariable=self.var_ap, width=44).pack(side="left", padx=(4, 10))
        self.var_nocache = tk.BooleanVar(value=False)
        ttk.Checkbutton(r1, text="不使用缓存", variable=self.var_nocache).pack(side="left")

        r2 = ttk.Frame(box)
        r2.pack(fill="x", pady=(6, 0))
        ttk.Label(r2, text="保存目录").pack(side="left")
        self.var_dir = tk.StringVar(value=os.path.abspath("./downloads"))
        ttk.Entry(r2, textvariable=self.var_dir).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(r2, text="浏览…", command=self._pick_dir, width=8).pack(side="left")

        r3 = ttk.Frame(box)
        r3.pack(fill="x", pady=(8, 0))
        ttk.Label(r3, text="并发连接").pack(side="left")
        self.var_conns = tk.IntVar(value=2)
        ttk.Spinbox(r3, from_=1, to=8, textvariable=self.var_conns, width=5).pack(side="left", padx=(4, 14))
        ttk.Label(r3, text="分块大小(MB)").pack(side="left")
        self.var_chunk = tk.IntVar(value=4)
        ttk.Spinbox(r3, from_=1, to=64, textvariable=self.var_chunk, width=5).pack(side="left", padx=(4, 14))
        ttk.Label(r3, text="下载线路").pack(side="left")
        self.var_carrier = tk.StringVar(value="电信")
        ttk.Combobox(r3, textvariable=self.var_carrier, values=list(CARRIERS), width=6,
                     state="readonly").pack(side="left", padx=(4, 14))
        ttk.Label(r3, text="校验方式").pack(side="left")
        self.var_verify = tk.StringVar(value="仅校验大小")
        ttk.Combobox(r3, textvariable=self.var_verify, values=list(VERIFY), width=16,
                     state="readonly").pack(side="left", padx=(4, 14))

        r4 = ttk.Frame(box)
        r4.pack(fill="x", pady=(8, 0))
        ttk.Label(r4, text="界面模式").pack(side="left")
        self.var_mode = tk.StringVar(value="普通")
        for text in ("普通", "高级"):
            ttk.Radiobutton(r4, text=text, value=text, variable=self.var_mode,
                            command=self._apply_mode).pack(side="left", padx=(8, 0))
        ttk.Label(r4, text="高级模式提供重试、超时、UA、证书、断点、日志等全部参数").pack(side="left", padx=10)

        self.adv = ttk.LabelFrame(self.inner, text="高级参数")
        a1 = ttk.Frame(self.adv)
        a1.pack(fill="x", padx=6, pady=4)
        ttk.Label(a1, text="限速").pack(side="left")
        self.var_rate = tk.StringVar()
        ttk.Entry(a1, textvariable=self.var_rate, width=9).pack(side="left", padx=(4, 14))
        ttk.Label(a1, text="代理").pack(side="left")
        self.var_proxy = tk.StringVar()
        ttk.Entry(a1, textvariable=self.var_proxy, width=20).pack(side="left", padx=(4, 14))
        ttk.Label(a1, text="分块重试").pack(side="left")
        self.var_retries = tk.IntVar(value=8)
        ttk.Spinbox(a1, from_=1, to=50, textvariable=self.var_retries, width=5).pack(side="left", padx=(4, 14))
        ttk.Label(a1, text="超时(秒)").pack(side="left")
        self.var_timeout = tk.IntVar(value=30)
        ttk.Spinbox(a1, from_=5, to=300, textvariable=self.var_timeout, width=6).pack(side="left", padx=(4, 14))

        a2 = ttk.Frame(self.adv)
        a2.pack(fill="x", padx=6, pady=4)
        ttk.Label(a2, text="User-Agent").pack(side="left")
        self.var_ua = tk.StringVar()
        ttk.Entry(a2, textvariable=self.var_ua).pack(side="left", fill="x", expand=True, padx=(4, 14))
        ttk.Label(a2, text="日志文件").pack(side="left")
        self.var_logfile = tk.StringVar()
        ttk.Entry(a2, textvariable=self.var_logfile, width=24).pack(side="left", padx=(4, 4))
        ttk.Button(a2, text="浏览…", command=self._pick_log, width=8).pack(side="left")

        a3 = ttk.Frame(self.adv)
        a3.pack(fill="x", padx=6, pady=4)
        self.var_insecure = tk.BooleanVar(value=False)
        ttk.Checkbutton(a3, text="跳过 TLS 证书校验", variable=self.var_insecure).pack(side="left")
        self.var_noresume = tk.BooleanVar(value=False)
        ttk.Checkbutton(a3, text="忽略已有进度", variable=self.var_noresume).pack(side="left", padx=12)
        self.var_keepstate = tk.BooleanVar(value=False)
        ttk.Checkbutton(a3, text="完成后保留状态文件", variable=self.var_keepstate).pack(side="left", padx=12)
        self.var_force = tk.BooleanVar(value=False)
        ttk.Checkbutton(a3, text="跳过磁盘空间检查", variable=self.var_force).pack(side="left", padx=12)

        a4 = ttk.Frame(self.adv)
        a4.pack(fill="x", padx=6, pady=(4, 8))
        ttk.Label(a4, text="缓存文件").pack(side="left")
        self.var_cachefile = tk.StringVar()
        ttk.Entry(a4, textvariable=self.var_cachefile, width=50).pack(side="left", padx=(4, 4))
        ttk.Button(a4, text="浏览…", command=self._pick_cache, width=8).pack(side="left")
        ttk.Label(a4, text="留空使用默认位置").pack(side="left", padx=8)

        self.bar = ttk.Frame(self.inner)
        self.bar.pack(fill="x", **pad)
        self.pb = ttk.Progressbar(self.bar, mode="determinate", maximum=100.0)
        self.pb.pack(fill="x")
        self.var_status = tk.StringVar(value="就绪")
        ttk.Label(self.bar, textvariable=self.var_status, foreground="#333").pack(anchor="w", pady=(4, 0))

        self.btns = ttk.Frame(self.inner)
        self.btns.pack(fill="x", **pad)
        self.btn_probe = ttk.Button(self.btns, text="解析链接", command=self._probe, width=12)
        self.btn_probe.pack(side="left")
        self.btn_start = ttk.Button(self.btns, text="开始下载", command=self._start, width=12)
        self.btn_start.pack(side="left", padx=6)
        self.btn_stop = ttk.Button(self.btns, text="停止", command=self._stop, width=10, state="disabled")
        self.btn_stop.pack(side="left")
        ttk.Button(self.btns, text="打开目录", command=self._open_dir, width=10).pack(side="left", padx=6)
        ttk.Button(self.btns, text="清空日志", command=self._clear_log, width=10).pack(side="right")

        self.log = scrolledtext.ScrolledText(self.inner, height=12, state="disabled",
                                             relief="solid", borderwidth=1)
        self.log.pack(fill="both", expand=True, padx=8, pady=(0, 10))

    def _on_inner(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas(self, event):
        self.canvas.itemconfigure(self.win, width=event.width)

    def _on_wheel(self, event):
        if getattr(event, "num", None) == 4:
            self.canvas.yview_scroll(-3, "units")
        elif getattr(event, "num", None) == 5:
            self.canvas.yview_scroll(3, "units")
        else:
            delta = getattr(event, "delta", 0)
            if delta == 0:
                return "break"
            step = int(-delta / 40) if abs(delta) >= 120 else (-3 if delta > 0 else 3)
            if step == 0:
                step = -3 if delta > 0 else 3
            self.canvas.yview_scroll(step, "units")
        return "break"

    def _apply_mode(self):
        if self.var_mode.get() == "高级":
            self.adv.pack(fill="x", padx=8, pady=(4, 0), before=self.bar)
        else:
            self.adv.pack_forget()
        self.inner.update_idletasks()
        self._on_inner()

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
            self.var_mode.set(d.get("mode", "普通"))
            self.var_rate.set(d.get("rate", ""))
            self.var_proxy.set(d.get("proxy", ""))
            self.var_retries.set(int(d.get("retries", 8)))
            self.var_timeout.set(int(d.get("timeout", 30)))
            self.var_ua.set(d.get("ua", ""))
            self.var_logfile.set(d.get("logfile", ""))
            self.var_insecure.set(bool(d.get("insecure", False)))
            self.var_noresume.set(bool(d.get("no_resume", False)))
            self.var_keepstate.set(bool(d.get("keep_state", False)))
            self.var_force.set(bool(d.get("force", False)))
            self.var_nocache.set(bool(d.get("no_cache", False)))
            self.var_cachefile.set(d.get("cache_file", ""))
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
            "mode": self.var_mode.get(),
            "rate": self.var_rate.get().strip(),
            "proxy": self.var_proxy.get().strip(),
            "retries": self._int(self.var_retries, 8, 1, 50),
            "timeout": self._int(self.var_timeout, 30, 5, 300),
            "ua": self.var_ua.get().strip(),
            "logfile": self.var_logfile.get().strip(),
            "insecure": bool(self.var_insecure.get()),
            "no_resume": bool(self.var_noresume.get()),
            "keep_state": bool(self.var_keepstate.get()),
            "force": bool(self.var_force.get()),
            "no_cache": bool(self.var_nocache.get()),
            "cache_file": self.var_cachefile.get().strip(),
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

    def _clear_urls(self):
        self.txt_urls.delete("1.0", "end")

    def _jobs(self):
        jobs = []
        for line in self.txt_urls.get("1.0", "end").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            for i, tok in enumerate(parts):
                if not tok.startswith("http"):
                    continue
                pc = None
                if i + 1 < len(parts) and not parts[i + 1].startswith("http"):
                    pc = parts[i + 1]
                jobs.append((tok, pc))
        return jobs

    def _import_list(self):
        path = filedialog.askopenfilename(
            title="选择清单文件",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                content = f.read()
        except OSError as e:
            messagebox.showerror("读取失败", str(e))
            return
        if self.txt_urls.get("1.0", "end").strip():
            self.txt_urls.insert("end", "\n")
        self.txt_urls.insert("end", content.strip())
        self._log("已导入清单：%s" % path)

    def _pick_dir(self):
        path = filedialog.askdirectory(initialdir=self.var_dir.get() or ".")
        if path:
            self.var_dir.set(path)

    def _pick_log(self):
        path = filedialog.asksaveasfilename(
            title="选择日志文件",
            defaultextension=".log",
            filetypes=[("日志文件", "*.log"), ("所有文件", "*.*")])
        if path:
            self.var_logfile.set(path)

    def _pick_cache(self):
        path = filedialog.asksaveasfilename(
            title="选择缓存文件",
            defaultextension=".json",
            filetypes=[("JSON 文件", "*.json"), ("所有文件", "*.*")])
        if path:
            self.var_cachefile.set(path)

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
        args.no_cache = bool(self.var_nocache.get())
        args.cache_file = self.var_cachefile.get().strip() or core.CACHE_DEFAULT
        args.conns = self._int(self.var_conns, 2, 1, core.MAX_CONNS)
        args.chunk = self._int(self.var_chunk, 4, 1, 64)
        args.retries = self._int(self.var_retries, 8, 1, 50)
        args.carrier = CARRIERS.get(self.var_carrier.get(), 1)
        args.verify = VERIFY.get(self.var_verify.get(), "size")
        args.limit_rate = self.var_rate.get().strip()
        args.proxy = self.var_proxy.get().strip()
        args.user_agent = self.var_ua.get().strip() or args.user_agent
        args.timeout = self._int(self.var_timeout, 30, 5, 300)
        args.insecure = bool(self.var_insecure.get())
        args.no_resume = bool(self.var_noresume.get())
        args.keep_state = bool(self.var_keepstate.get())
        args.force = bool(self.var_force.get())
        args.quiet = True
        args.json = False
        args.log = None
        args.probe = False
        args.input = None
        return args

    def _log_path(self):
        return self.var_logfile.get().strip() or None

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        self.btn_start.configure(state=state)
        self.btn_probe.configure(state=state)
        self.btn_stop.configure(state="normal" if busy else "disabled")

    def _probe(self):
        jobs = self._jobs()
        if not jobs:
            messagebox.showinfo("提示", "请先填写分享链接。")
            return
        args = self._make_args()
        self._set_busy(True)
        self.var_status.set("正在解析链接…")
        self._log("—— 解析链接 ——")
        log_path = self._log_path()

        def work():
            log = GuiLog(self.q, log_path)
            client = core.Client(ua=args.user_agent, proxy=args.proxy,
                                 insecure=args.insecure, timeout=args.timeout)
            cache = core.TokenCache(path=args.cache_file, enabled=not args.no_cache, log=log)
            for url, pc in jobs:
                try:
                    share = core.Share(url, pc or args.passcode, args.access_pass, client, cache, log)
                    info = share.load()
                    self.q.put(("log", "[可下载] %s  %s  上传者 %s" % (
                        info["file_name"], core.human(int(info["file_size_bytes"])),
                        info.get("username", ""))))
                except Exception as e:
                    self.q.put(("log", "[失败] %s\n        %s" % (url, e)))
            log.close()
            self.q.put(("busy", False))
            self.q.put(("status", "解析完成"))

        threading.Thread(target=work, daemon=True).start()

    def _start(self):
        jobs = self._jobs()
        if not jobs:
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
        log_path = self._log_path()

        def work():
            client = core.Client(ua=args.user_agent, proxy=args.proxy,
                                 insecure=args.insecure, timeout=args.timeout)
            log = GuiLog(self.q, log_path)
            cache = core.TokenCache(path=args.cache_file, enabled=not args.no_cache, log=log)
            total = len(jobs)
            okc = 0
            for idx, (url, pc) in enumerate(jobs, 1):
                if self.stop_flag.is_set():
                    break
                self.q.put(("status", "(%d/%d) 解析中…" % (idx, total)))
                try:
                    share = core.Share(url, pc or args.passcode, args.access_pass, client, cache, log)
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
            log.close()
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
                if kind in ("log", "prog"):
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
