#!/usr/bin/env python3
"""WeRead Book Exporter GUI (gui.py)

可视化外壳：输入书籍链接 -> 点击开始 -> 实时查看日志 -> 可随时终止 -> 换书继续。

实现要点：
1. 实际抓取在独立子进程中执行（复用 main.cli），GUI 不会被阻塞。
2. 子进程把日志写入 cache/logs/*.log，GUI 实时增量读取显示。
3. 终止时结束整个进程树（含 Playwright 启动的浏览器），每页已落盘，下次自动续传。
"""
import codecs
import json
import os
import subprocess
import sys
import time
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

from app_paths import APP_DIR

WORKER_FLAG = "--worker"
OUTPUT_DIR = os.path.join(APP_DIR, "output")
LOG_DIR = os.path.join(APP_DIR, "cache", "logs")
SETTINGS_FILE = os.path.join(APP_DIR, "cache", "gui_settings.json")
CREATE_NO_WINDOW = 0x08000000


def load_last_url():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            return str(json.load(f).get("last_url", ""))
    except Exception:
        return ""


def save_last_url(url):
    try:
        os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump({"last_url": url}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def kill_tree(pid):
    """强制结束进程树：Windows 下连同 Playwright 启动的浏览器一起清理"""
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
            )
        else:
            os.kill(pid, 9)
    except Exception:
        pass


def run_worker(url, log_path):
    """子进程入口：先把标准输出重定向到日志文件，再执行完整抓取 + 导出流程"""
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    log_file = open(log_path, "a", encoding="utf-8", errors="replace", buffering=1)
    sys.stdout = log_file
    sys.stderr = log_file
    try:
        import main

        main.cli([url])
    finally:
        try:
            log_file.flush()
        except Exception:
            pass


class App:
    def __init__(self, root):
        self.root = root
        self.proc = None
        self.log_handle = None
        self.decoder = None
        self.stopped = False

        root.title("微信读书全书导出工具")
        root.geometry("960x660")
        root.minsize(720, 480)

        frm = ttk.Frame(root, padding=12)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="书籍链接 / ID").grid(row=0, column=0, sticky="w")
        self.url_var = tk.StringVar(value=load_last_url())
        self.entry = ttk.Entry(frm, textvariable=self.url_var)
        self.entry.grid(row=1, column=0, sticky="ew", pady=(4, 10))

        self.start_btn = ttk.Button(frm, text="开始抓取", command=self.start)
        self.start_btn.grid(row=1, column=1, padx=(8, 0), pady=(4, 10))
        self.stop_btn = ttk.Button(frm, text="终止抓取", command=self.stop, state="disabled")
        self.stop_btn.grid(row=1, column=2, padx=(8, 0), pady=(4, 10))

        bar = ttk.Frame(frm)
        bar.grid(row=2, column=0, columnspan=3, sticky="ew")
        bar.columnconfigure(1, weight=1)
        ttk.Button(bar, text="打开输出目录", command=self.open_output).grid(row=0, column=0, sticky="w")
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(bar, textvariable=self.status_var).grid(row=0, column=1, sticky="e")

        self.log_text = scrolledtext.ScrolledText(
            frm,
            wrap="word",
            state="disabled",
            font=("Microsoft YaHei UI", 9),
            background="#1e1e1e",
            foreground="#dcdcdc",
            insertbackground="#dcdcdc",
        )
        self.log_text.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=(10, 0))

        ttk.Label(frm, text=f"输出目录：{OUTPUT_DIR}", foreground="#666666").grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(6, 0)
        )

        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(3, weight=1)

        self.entry.bind("<Return>", lambda _e: self.start())
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.append_log(
            "欢迎使用微信读书全书导出工具。\n"
            "① 粘贴书籍链接或 ID  ② 点击「开始抓取」  ③ 浏览器弹出后扫码登录\n"
            "抓取全程实时显示在下方；可随时「终止抓取」，已抓页面会自动保留，下次续传。\n"
        )

    # ---------- 日志 ----------
    def append_log(self, text):
        self.log_text.configure(state="normal")
        self.log_text.insert(tk.END, text)
        self.log_text.see(tk.END)
        self.log_text.configure(state="disabled")

    def _drain_log(self):
        if not self.log_handle:
            return
        try:
            data = self.log_handle.read()
        except Exception:
            return
        if data:
            self.append_log(self.decoder.decode(data))

    def _close_log(self):
        if self.log_handle:
            try:
                self.log_handle.close()
            except Exception:
                pass
        self.log_handle = None

    # ---------- 抓取控制 ----------
    def start(self):
        if self.proc is not None and self.proc.poll() is None:
            return
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("提示", "请先粘贴微信读书书籍链接或书籍 ID。")
            return
        save_last_url(url)

        os.makedirs(LOG_DIR, exist_ok=True)
        log_path = os.path.join(LOG_DIR, time.strftime("run_%Y%m%d_%H%M%S.log"))
        try:
            self.log_handle = open(log_path, "a+b")
        except Exception as e:
            self.append_log(f"❌ 无法创建日志文件：{e}\n")
            return
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.stopped = False

        if getattr(sys, "frozen", False):
            cmd = [sys.executable, WORKER_FLAG, url, log_path]
        else:
            cmd = [sys.executable, os.path.join(APP_DIR, "gui.py"), WORKER_FLAG, url, log_path]

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        self.append_log(f"\n{'=' * 70}\n▶ {time.strftime('%H:%M:%S')} 开始抓取：{url}\n{'=' * 70}\n")

        try:
            self.proc = subprocess.Popen(
                cmd,
                cwd=APP_DIR,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except Exception as e:
            self.append_log(f"❌ 启动抓取进程失败：{e}\n")
            self._close_log()
            self.proc = None
            return

        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.status_var.set("抓取中…")
        self.root.after(150, self.tick)

    def tick(self):
        if self.proc is None:
            return
        self._drain_log()
        code = self.proc.poll()
        if code is None:
            self.root.after(150, self.tick)
            return

        self._drain_log()
        self._close_log()
        self.proc = None
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        if self.stopped:
            self.status_var.set("已终止（可输入其他书籍继续）")
            self.append_log("\n⏹ 抓取已终止，已抓页面已保留，重新开始会自动续传。\n")
        elif code == 0:
            self.status_var.set("✅ 完成")
            self.append_log(f"\n✅ 全部完成，文件已输出到：{OUTPUT_DIR}\n")
        else:
            self.status_var.set(f"❌ 失败（退出码 {code}）")
            self.append_log(f"\n❌ 流程异常结束（退出码 {code}），请查看上方日志。\n")

    def stop(self):
        if self.proc is None or self.proc.poll() is not None:
            return
        self.stopped = True
        self.stop_btn.configure(state="disabled")
        self.status_var.set("正在终止…")
        self.append_log("\n⏹ 正在终止抓取进程与浏览器…\n")
        kill_tree(self.proc.pid)

    def open_output(self):
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        try:
            os.startfile(OUTPUT_DIR)
        except Exception as e:
            messagebox.showerror("错误", f"无法打开输出目录：{e}")

    def on_close(self):
        if self.proc is not None and self.proc.poll() is None:
            if not messagebox.askyesno("正在抓取", "抓取仍在进行，退出将立即终止抓取。确定退出吗？"):
                return
            kill_tree(self.proc.pid)
            try:
                self.proc.wait(timeout=10)
            except Exception:
                pass
        self._close_log()
        self.root.destroy()


def launch_gui():
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == WORKER_FLAG:
        run_worker(sys.argv[2], sys.argv[3])
    else:
        launch_gui()
