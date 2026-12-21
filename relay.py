"""Relay desktop. Tk widgets live on the main thread; all I/O runs on a worker."""

import json
import os
import queue
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, font

from engine import RequestError
from provider import PORTS
from session import Session, prepare, DEMO_MODELS, EXAMPLES, VERSION

INK, GRAY, TEAL, DARK = "#142e39", "#526d78", "#007568", "#103c42"
BG, WHITE, MINT, LINE = "#eef4f5", "#ffffff", "#d6f6e9", "#d7e3e5"
RED, AMBER = "#aa3546", "#a35210"


def save_summary(name, summary):
    """Finish the JSON beside the destination before replacing an old export."""
    if os.path.lexists(name):
        if os.path.islink(name) or not os.path.isfile(name) or not os.access(name, os.W_OK):
            raise PermissionError("Select a writable regular file")
    directory = os.path.dirname(os.path.abspath(name))
    temp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory,
                                       prefix=".relay-", suffix=".tmp", delete=False)
    try:
        with temp as output:
            json.dump(summary, output, indent=2)
            output.flush()
            os.fsync(output.fileno())
        # Windows requires the temporary file to be closed before replacement.
        os.replace(temp.name, name)
    except BaseException:
        os.unlink(temp.name)
        raise


class Desktop:
    def __init__(self, root):
        self.root = root
        root.title("Relay   /   本地模型调度")
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        # Keep the controls reachable on compact, high-DPI displays.
        scale = float(root.tk.call("tk", "scaling"))
        root.tk.call("tk", "scaling", min(scale, max(1.0, (root.winfo_screenheight()-200)/390),
                                            max(1.0, root.winfo_screenwidth()/660)))
        families = set(font.families())
        family = next((x for x in ("Microsoft YaHei UI", "Microsoft YaHei",
                      "Noto Sans CJK SC", "PingFang SC") if x in families), "Arial")
        self.font = lambda size=10, weight="normal": (family, size, weight)
        root.option_add("*Font", self.font())
        root.option_add("*TCombobox*Listbox.font", self.font())
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TCombobox", padding=5, fieldbackground=WHITE,
                        foreground=INK, bordercolor=LINE, arrowsize=14, arrowcolor=TEAL)
        style.map("TCombobox", fieldbackground=[("readonly", WHITE), ("disabled", BG)],
                  foreground=[("disabled", GRAY)])
        style.configure("TProgressbar", background=TEAL, troughcolor=BG, borderwidth=0,
                        lightcolor=TEAL, darkcolor=TEAL)
        self.events = queue.Queue()
        self.active = self.summary = None
        self.batch = []
        self.finished = set()
        self.batch_local = False
        self.local = False
        self.models = []
        self.shell()
        self.switch(False)
        self.note("演示会模拟一次故障，随后由备用模型接手。")
        root.update_idletasks()
        w = max(980, root.winfo_reqwidth() + 125)
        h = max(710, root.winfo_reqheight() + 52)
        root.geometry(f"{min(w,root.winfo_screenwidth()-30)}x{min(h,root.winfo_screenheight()-78)}")
        root.minsize(min(820, root.winfo_screenwidth()-30), min(h-80,root.winfo_screenheight()-78))
        self.poll_job = root.after(60, self.poll)

    def label(self, parent, text, size=10, color=INK, bold=False, **kw):
        return tk.Label(parent, text=text, anchor="w", fg=color, bg=parent["bg"],
                        font=self.font(size, "bold" if bold else "normal"), **kw)

    def button(self, parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command, relief="flat", bd=0,
                         cursor="hand2", bg=TEAL if primary else BG,
                         fg=WHITE if primary else DARK, activebackground=MINT, activeforeground=DARK,
                         disabledforeground="#84999f", font=self.font(10, "bold"), padx=11, pady=6)

    def box(self, parent, values=(), width=17):
        widget = ttk.Combobox(parent, values=values, width=width, font=self.font())
        return widget

    def shell(self):
        bar = tk.Frame(self.root, bg=DARK, padx=22, pady=10)
        bar.pack(fill="x")
        icon = tk.Canvas(bar, width=34, height=34, bg=DARK, highlightthickness=0)
        icon.pack(side="left", padx=(0, 8))
        for off, fill in [(0, "#5ce1bd"), (11, "#dbfff4")]:
            icon.create_line(3+off, 6, 13+off, 17, 3+off, 28, width=5, fill=fill,
                             capstyle="round", joinstyle="round")
        self.label(bar, "Relay", 17, WHITE, True).pack(side="left")
        self.label(bar, "   /   本地模型调度", 10, "#b3d8d4").pack(side="left")
        self.label(bar, "v" + VERSION, 10, MINT).pack(side="right")
        self.footer = self.label(self.root, "", 10, GRAY, padx=20, pady=7)
        self.footer.pack(side="bottom", fill="x")
        body = tk.Frame(self.root, bg=BG, padx=18, pady=0)
        body.pack(expand=True, fill="both", pady=(16, 0))
        sidebar = tk.Frame(body, bg=WHITE, padx=16, pady=14)
        sidebar.pack(side="left", fill="y", padx=(0, 14))
        self.label(sidebar, "调度设置", 13, INK, True).pack(fill="x")
        modes = tk.Frame(sidebar, bg=WHITE)
        modes.pack(fill="x", pady=(10, 12))
        self.demo_btn = self.button(modes, "离线演示", lambda: self.switch(False))
        self.local_btn = self.button(modes, "本机服务", lambda: self.switch(True))
        self.demo_btn.pack(side="left", expand=True, fill="x", padx=(0, 2))
        self.local_btn.pack(side="right", expand=True, fill="x")
        self.label(sidebar, "本机端口  /  127.0.0.1", 9, GRAY).pack(fill="x")
        ports = tk.Frame(sidebar, bg=WHITE)
        ports.pack(fill="x", pady=(3, 5))
        self.port = self.box(ports, PORTS, 8)
        self.port.current(0)
        self.port.bind("<<ComboboxSelected>>", self.reset_names)
        self.port.pack(side="left", expand=True, fill="x")
        self.fetch = self.button(ports, "读取模型", self.discover)
        self.fetch.pack(side="right", padx=(6, 0))
        for caption in ("主模型", "备用模型 1  ·  可留空", "备用模型 2  ·  可留空"):
            self.label(sidebar, caption, 9, GRAY).pack(fill="x", pady=(5, 2))
            box = self.box(sidebar, width=26)
            box.pack(fill="x")
            self.models.append(box)
        self.label(sidebar, "每轮请求上限  ·  含失败次数", 9, GRAY).pack(fill="x", pady=(9, 2))
        self.limit = self.box(sidebar, (1, 3, 5, 10, 20, 50))
        self.limit.set("3")
        self.limit.pack(fill="x")
        self.hint = self.label(sidebar, "", 9, TEAL, justify="left")
        self.hint.pack(fill="x", pady=(9, 0))
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", expand=True, fill="both")
        panel = tk.Frame(right, bg=WHITE, padx=16, pady=12)
        panel.pack(fill="x")
        top = tk.Frame(panel, bg=WHITE)
        top.pack(fill="x")
        self.label(top, "任务队列", 13, INK, True).pack(side="left")
        self.label(top, "   每行一项，顺序执行", 9, GRAY).pack(side="left")
        self.reset = self.button(top, "填入示例", self.examples)
        self.reset.pack(side="right")
        self.tasks = self.text_area(panel, 4, True)
        self.examples()
        buttons = tk.Frame(panel, bg=WHITE)
        buttons.pack(fill="x", pady=(9, 0))
        self.start = self.button(buttons, "开始演示", self.run, True)
        self.start.pack(side="left")
        self.stop = self.button(buttons, "停止", self.cancel)
        self.stop.pack(side="left", padx=7)
        self.retry = self.button(buttons, "重试未完成", self.retry_unfinished)
        self.retry.pack(side="left")
        self.count = self.label(buttons, "", 9, GRAY)
        self.count.pack(side="right")
        self.tasks.bind("<<Modified>>", self.recount)
        self.tasks.edit_modified(False)
        self.recount()
        results = tk.Frame(right, bg=WHITE, padx=16, pady=12)
        results.pack(fill="both", expand=True, pady=(14, 0))
        row = tk.Frame(results, bg=WHITE)
        row.pack(fill="x")
        self.label(row, "运行记录", 13, INK, True).pack(side="left")
        self.export = self.button(row, "导出统计", self.save)
        self.export.pack(side="right")
        self.status = self.label(results, "准备就绪", 10, TEAL, True)
        self.status.pack(fill="x", pady=(6, 5))
        self.progress = ttk.Progressbar(results, maximum=3)
        self.progress.pack(fill="x")
        self.log = self.text_area(results, 6, False)
        for tag, color in (("ok", TEAL), ("error", AMBER), ("info", GRAY)):
            self.log.tag_configure(tag, foreground=color)
        self.write("点击「开始演示」即可体验，演示不会连接模型。", "info")

    def text_area(self, parent, height, editable):
        outer = tk.Frame(parent, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        outer.pack(fill="both", expand=True, pady=(8, 0))
        text = tk.Text(outer, height=height, width=38, bg="#fbfdfd", fg=INK,
                       wrap="word", padx=9, pady=6, spacing3=3, font=self.font(),
                       relief="flat", undo=editable, state="normal" if editable else "disabled")
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        return text

    def recount(self, event=None):
        total = sum(bool(s.strip()) for s in self.tasks.get("1.0", "end").splitlines())
        self.count.config(text=f"{total} / 50 项", fg=RED if total > 50 else GRAY)
        if self.tasks.edit_modified():
            self.tasks.edit_modified(False)

    def examples(self):
        self.tasks.delete("1.0", "end")
        self.tasks.insert("1.0", "\n".join(EXAMPLES))

    def note(self, text, error=False):
        self.footer.config(text=text, fg=RED if error else GRAY)

    def write(self, line, tag):
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n", tag)
        self.log.see("end-2c")
        self.log.configure(state="disabled")

    def controls(self):
        busy = self.active is not None
        for w in (self.demo_btn, self.local_btn, self.tasks, self.reset, self.limit, self.start):
            w.configure(state="disabled" if busy else "normal")
        self.stop.config(state="normal" if busy else "disabled")
        can_retry = (self.summary is not None and self.local == self.batch_local and
                     any(index not in self.finished for index, task in self.batch))
        self.retry.config(state="normal" if can_retry and not busy else "disabled")
        self.export.config(state="normal" if self.summary and not busy else "disabled")
        self.port.config(state="readonly" if self.local and not busy else "disabled")
        self.fetch.config(state="normal" if self.local and not busy else "disabled")
        for box in self.models:
            box.config(state="normal" if self.local and not busy else "disabled")

    def reset_names(self, event=None):
        self.suggest_primary = True
        for i, box in enumerate(self.models):
            box.config(values=())
            box.set("" if self.local or i >= len(DEMO_MODELS) else DEMO_MODELS[i])
        if self.local:
            self.note("选择可信的本机服务，再读取模型。任务将依次发给所选模型，直到成功。")

    def switch(self, local):
        if self.active:
            return
        if local != self.local or (not local and not self.models[0].get()):
            self.local = local
            self.reset_names()
        for w, chosen in ((self.demo_btn, not local), (self.local_btn, local)):
            w.config(bg=MINT if chosen else BG, fg=TEAL if chosen else GRAY)
        self.start.config(text="发送到本机" if local else "开始演示")
        self.hint.config(text="本机服务可能转发到云端。\n请求上限不能限制费用。" if local else
                         "演示使用预设回答。\n不联网，不消耗模型额度。")
        if not local:
            self.note("演示中第一次请求会故意失败。")
        self.controls()

    def launch(self, operation):
        self.controls()
        session = self.active

        def worker():
            try:
                event = operation(session)
            except RequestError as exc:
                event = ("problem", str(exc))
            except Exception:
                event = ("problem", "运行中断，请检查设置后重试。")
            self.events.put(event)

        threading.Thread(target=worker, daemon=True).start()

    def discover(self):
        if self.active or not self.local:
            return
        self.active = Session(int(self.port.get()), discover=True)
        self.note("正在读取本机模型…")
        self.launch(lambda s: ("models", s.client.models()))

    def run(self):
        if self.active:
            return
        port = int(self.port.get()) if self.local else None
        try:
            args = prepare(self.tasks.get("1.0", "end"), [b.get() for b in self.models],
                           self.limit.get(), port)
        except (ValueError, RequestError) as exc:
            self.note(str(exc), True)
            return
        self.start_batch(args, list(enumerate(args[0], 1)), port)

    def start_batch(self, args, batch, port, retry=False):
        self.active = Session(port)
        self.batch = batch
        self.finished = set()
        self.batch_local = self.local
        self.summary = None
        if retry:
            self.write("—— 仅重试上轮未完成任务 ——", "info")
        else:
            self.log.config(state="normal")
            self.log.delete("1.0", "end")
            self.log.config(state="disabled")
        self.status.config(text="正在启动…")
        self.progress.config(maximum=args[2], value=0)
        self.note("点击停止会取消后续调度。服务端可能继续已接收的任务。")

        def relay_event(item):
            item = dict(item)
            item["index"] = batch[item["index"] - 1][0]
            self.events.put(("event", item))

        self.launch(lambda s: ("result", s.run(*args, relay_event)))

    def retry_unfinished(self):
        if self.active or not self.summary or self.local != self.batch_local:
            return
        pending = [(index, task) for index, task in self.batch if index not in self.finished]
        if not pending:
            return
        port = int(self.port.get()) if self.local else None
        try:
            args = prepare("\n".join(task for index, task in pending),
                           [box.get() for box in self.models], self.limit.get(), port)
        except (ValueError, RequestError) as exc:
            self.note(str(exc), True)
            return
        self.start_batch(args, [(pending[i][0], task) for i, task in enumerate(args[0])],
                         port, retry=True)

    def cancel(self):
        if self.active:
            self.stop.config(state="disabled")
            self.note("正在停止…")
            self.active.stop()

    def close(self):
        if self.active:
            self.active.stop()
        if self.poll_job is not None:
            self.root.after_cancel(self.poll_job)
            self.poll_job = None
        self.root.destroy()

    def show_event(self, item):
        kind, index = item["type"], item["index"]
        if kind == "attempt":
            self.progress.config(value=item["used"])
            self.status.config(text=f"任务 {index}   ·   已请求 {item['used']} / {self.limit.get()} 次")
            self.write(f"{index:02d}   →   {item['model']}", "info")
        elif kind == "success":
            self.finished.add(index)
            self.write("完成   " + item["text"][:16000] +
                       ("  …（显示已截断）" if len(item["text"]) > 16000 else "") + "\n", "ok")
        elif kind == "error":
            self.write("失败   " + item["message"], "error")
        elif kind == "skipped":
            self.write(f"{index:02d}   已跳过", "info")

    def handle(self, kind, data):
        if kind == "event":
            self.show_event(data)
            return
        stopped = self.active.stopped.is_set()
        self.active = None
        if kind == "result":
            self.summary = data
            if data["mode"] == "demo" and data["total"] <= 2:
                self.log.yview_moveto(0)
            title = {"limit": "已达上限", "stopped": "已停止", "completed": "已结束"}[data["status"]]
            mode = "演示" if data["mode"] == "demo" else "本机"
            self.status.config(text=f"{mode}{title}    成功 {data['done']}    失败 {data['failed']}    "
                               f"跳过 {data['skipped']}    请求 {data['used']}/{data['limit']}")
            self.note("导出统计只保存次数、模式、版本、状态与耗时，不含任务、回答或模型名。")
        elif stopped:
            self.note("已停止读取。")
        elif kind == "models":
            previous = [box.get().strip() for box in self.models]
            if self.suggest_primary and data and not any(previous):
                self.models[0].set(data[0])
            if data or any(previous):
                self.suggest_primary = False
            for i, box in enumerate(self.models):
                box.configure(values=data if i == 0 else [""] + data)
                if previous[i] and previous[i] not in data:
                    box.set("")
            if not data:
                self.note("列表为空，请先在本机服务中加载模型，再重新选择。", True)
            elif not self.models[0].get().strip():
                self.note("请重新选择主模型，并核对备用模型。不会自动替换主模型。", True)
            elif any(name and name not in data for name in previous[1:]):
                self.note("已清除列表中找不到的备用模型，请核对后再发送。", True)
            else:
                self.note(f"找到 {len(data)} 个模型。请核对主模型，按需选择备用模型。")
        else:
            self.note(data, True)
        self.controls()

    def poll(self):
        for _ in range(32):
            try:
                item = self.events.get_nowait()
            except queue.Empty:
                break
            self.handle(*item)
        self.poll_job = self.root.after(60, self.poll)

    def save(self):
        if self.active or not self.summary:
            return
        name = filedialog.asksaveasfilename(parent=self.root, initialfile="relay-summary.json",
                                            defaultextension=".json", filetypes=[("JSON", "*.json")])
        if name:
            try:
                save_summary(name, self.summary)
                self.note("统计已保存到你选择的位置。")
            except OSError:
                self.note("无法保存统计。请检查剩余空间、文件占用和目录权限，或另存为新文件。", True)


def smoke_test(root, app):
    def wait():
        deadline = time.monotonic() + 8
        while app.active:
            root.update()
            if time.monotonic() > deadline:
                raise TimeoutError("GUI worker did not finish")
            time.sleep(.015)

    app.start.invoke()
    wait()
    assert app.summary["done"] == 2 and app.summary["used"] == 3
    assert app.retry["state"] == "disabled"
    app.limit.set("1")
    app.start.invoke()
    wait()
    assert app.summary["skipped"] == 2 and app.summary["status"] == "limit"
    assert app.retry["state"] == "normal"
    app.limit.set("3")
    app.retry.invoke()
    wait()
    assert app.summary["done"] == 2 and app.retry["state"] == "disabled"
    app.start.invoke()
    app.stop.invoke()
    wait()
    assert app.summary["status"] == "stopped"
    app.local_btn.invoke()
    app.start.invoke()
    assert app.active is None and app.footer["fg"] == RED
    app.close()
    print("Relay GUI smoke test passed")


if __name__ == "__main__":
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    window = tk.Tk()
    desktop = Desktop(window)
    if "--smoke-test" in sys.argv:
        smoke_test(window, desktop)
    else:
        window.mainloop()

