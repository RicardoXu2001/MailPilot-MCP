"""Finder launches the assistant. MCP hosts invoke the same executable with stdio."""
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from threading import Thread

import gmail
import mailpilot


def validate_client(path):
    try:
        info = json.loads(Path(path).read_text(encoding="utf-8-sig"))["installed"]
        if (not info.get("client_id") or not info.get("client_secret")
                or info.get("token_uri") != gmail.TOKEN_URL
                or info.get("auth_uri") not in ("https://accounts.google.com/o/oauth2/auth",
                                                "https://accounts.google.com/o/oauth2/v2/auth")):
            raise ValueError
    except (KeyError, OSError, ValueError, TypeError, AttributeError):
        raise gmail.Problem("INVALID_CLIENT") from None


def diagnostics():
    """Offline check for the built app, including its platform resources."""
    import tkinter as tk
    import certifi
    import confirm
    import ssl
    ssl.create_default_context(cafile=certifi.where())
    gmail.check_storage()
    assert Path(mailpilot.__file__).with_name("automation.example.toml").is_file()
    assert tk.Tcl().eval("info patchlevel")
    assert callable(confirm.main)
    mailpilot.config()


def desktop(smoke=False):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    root = tk.Tk()
    root.title("MailPilot")
    root.geometry("630x530")
    root.minsize(610, 520)
    root.configure(bg="#F4F6FA")
    root.columnconfigure(0, weight=1)
    events = Queue()
    buttons = []
    font = "PingFang SC"
    status = tk.StringVar(value="正在检查本机配置…")
    account = tk.StringVar(value="首次使用需选择 Google 桌面客户端 JSON。")
    policy = tk.StringVar(value="读取范围 · 邮件头    /    发送方式 · 默认手动确认")
    moved = any(x in sys.executable for x in ("/AppTranslocation/", "/Volumes/"))
    if moved and not smoke:
        root.withdraw()
        messagebox.showinfo("请先安装 MailPilot",
            "请将 MailPilot 拖到「应用程序」文件夹，推出安装盘，再从「应用程序」打开。", parent=root)
        root.destroy()
        return

    header = tk.Frame(root, bg="#132E42", padx=26, pady=16)
    header.grid(row=0, column=0, sticky="ew")
    tk.Label(header, text="MailPilot", font=(font, 25, "bold"), fg="white", bg="#132E42").pack(side="left")
    tk.Label(header, text="Gmail  /  MCP", font=(font, 14), fg="#91E0CE", bg="#132E42").pack(side="right")

    def section(index, title):
        panel = tk.Frame(root, bg="white", padx=18, pady=12)
        panel.grid(row=index, column=0, padx=20, pady=(14, 0), sticky="ew")
        tk.Label(panel, text=title, bg="white", fg="#132E42",
                 font=(font, 17, "bold")).pack(anchor="w")
        return panel

    def line(frame, value):
        opts = {"textvariable": value} if isinstance(value, tk.StringVar) else {"text": value}
        tk.Label(frame, bg="white", fg="#405566", font=(font, 13), justify="left",
                 wraplength=540, **opts).pack(anchor="w", pady=3)

    def button(frame, text, command):
        b = ttk.Button(frame, text=text, command=command)
        b.pack(side="left", padx=(0, 6))
        buttons.append(b)
        return b

    def run(action):
        for b in buttons:
            b.state(["disabled"])

        def worker():
            try:
                result = action()
                events.put(("ok", result))
            except gmail.Problem as exc:
                events.put(("error", str(exc).split(":")[0]))
            except Exception as exc:
                events.put(("error", type(exc).__name__))

        Thread(target=worker, daemon=True).start()

    def poll():
        try:
            kind, result = events.get_nowait()
        except Empty:
            root.after(150, poll)
            return
        for b in buttons:
            b.state(["!disabled"])
        if kind == "ok" and result.get("connected"):
            local = mailpilot.mail_policy_status()
            mode = local.get("mode", "配置异常")
            account.set("Gmail 已连接  ·  " + result["account"])
            policy.set(f"读取范围 · {result['read_policy']}    /    发送策略 · {mode}")
            status.set("连接正常。请将配置导入 DHwork，再检查 MailPilot 的 10 个工具。")
        else:
            code = result if kind == "error" else result.get("reason") or result.get("error")
            tips = {
                "LOGIN_REQUIRED": "请选择自己的 Google 桌面客户端 JSON，按浏览器提示完成授权。",
                "INVALID_CLIENT": "文件不匹配。请从 Google Cloud 下载桌面应用类型的客户端 JSON。",
                "PROFILE_PENDING": "已保存授权，请点击「继续验证」，无需再次选择文件。",
                "REAUTHORIZE": "授权已失效，请重新选择 JSON 登录。",
                "KEYCHAIN_UNAVAILABLE": "请解锁登录钥匙串并允许 MailPilot 访问，再重试。",
                "WSGITimeoutError": "等待浏览器超时，请重新登录。",
            }
            status.set(tips.get(code, f"暂未连通，请检查网络和钥匙串。错误代码 {code}"))
            account.set("连接尚未验证")
        resume.state(["!disabled"] if gmail.PENDING.exists() else ["disabled"])
        root.after(150, poll)

    def check():
        status.set("正在验证授权及 Gmail 连接…")
        run(mailpilot.mail_health)

    def login(retry=False):
        chosen = None if retry else filedialog.askopenfilename(
            parent=root, title="选择 Google 桌面应用 OAuth JSON", filetypes=[("JSON", "*.json")])
        if not chosen and not retry:
            return
        status.set("正在验证已保存的授权…" if retry else "请在浏览器中选择 Google 账号并授权，完成前保留此窗口。")

        def start():
            if chosen:
                validate_client(chosen)
            gmail.login(chosen, "headers", resume=retry)
            return mailpilot.mail_health()
        run(start)

    def logout():
        if messagebox.askyesno("退出账号", "移除本机保存的 Gmail 登录凭据？操作历史将保留。", parent=root):
            mailpilot.logout()
            policy.set("未连接 Gmail")
            check()

    def reveal():
        subprocess.run(["/usr/bin/open", "-R", str(mailpilot.config())], check=True)

    def copy():
        root.clipboard_clear()
        root.clipboard_append(mailpilot.config().read_text(encoding="utf8"))
        status.set("已复制 mcpServers 配置。合并时请保留其他服务。")

    p = section(1, "1   连接 Gmail")
    line(p, account)
    line(p, policy)
    actions = tk.Frame(p, bg="white")
    actions.pack(anchor="w", pady=(6, 0))
    button(actions, "选择 JSON 并登录", login)
    resume = button(actions, "继续验证", lambda: login(True))
    button(actions, "检查连接", check)
    button(actions, "退出账号", logout)
    p = section(2, "2   添加到 DHwork")
    line(p, "在 DHwork 的 MCP 设置中导入 mcp.json。应用关闭后，宿主仍可独立启动服务。")
    actions = tk.Frame(p, bg="white")
    actions.pack(anchor="w", pady=(6, 0))
    button(actions, "在 Finder 中显示配置", reveal)
    button(actions, "复制配置", copy)
    button(actions, "查看部署手册", lambda: subprocess.run(
        ["/usr/bin/open", "https://github.com/RicardoXu2001/MailPilot-MCP/blob/main/MACOS.md"]))
    tk.Label(root, textvariable=status, anchor="w", wraplength=560, justify="left",
             fg="#155E57", bg="#F4F6FA", font=(font, 14)).grid(row=3, column=0, sticky="ew", padx=27, pady=15)
    root.bind("<Command-w>", lambda _: root.destroy())
    mailpilot.config()
    if smoke:
        root.update_idletasks()
        assert root.winfo_reqheight() <= 530, root.winfo_reqheight()
        root.after(150, root.destroy)
    else:
        root.after(100, poll)
        check()
    root.mainloop()


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    os.umask(0o077)
    if sys.argv[1:] == ["--confirm"]:
        import confirm
        confirm.main()
    elif sys.argv[1:] == ["--diagnostics"]:
        diagnostics()
    elif sys.argv[1:] == ["--ui-test"]:
        desktop(smoke=True)
    elif not sys.argv[1:] or sys.argv[1].startswith("-psn_"):
        desktop()
    else:
        mailpilot.main()
