"""Separate local UI. No MCP method can approve a draft."""
import sys
import tkinter as tk
from tkinter.scrolledtext import ScrolledText

def main():
    preview = sys.stdin.buffer.read().decode("utf-8")
    root = tk.Tk()
    root.title("MailPilot · Gmail 发送确认")
    root.geometry("770x580")
    if sys.platform == "darwin":
        root.lift()
        root.attributes("-topmost", True)
        root.after(800, lambda: root.attributes("-topmost", False))
    tk.Label(root, text="请核对全部地址和正文。点击发送将立即提交 Gmail。5 分钟后失效。").pack()
    actions = tk.Frame(root)
    actions.pack(side="bottom", pady=12)
    font = ("PingFang SC", 14) if sys.platform == "darwin" else ("Microsoft YaHei UI", 11)
    view = ScrolledText(root, wrap="word", font=font)
    view.insert("1.0", preview)
    view.configure(state="disabled")
    view.pack(fill="both", expand=True)
    approved = False

    def approve():
        global approved
        approved = True
        root.destroy()

    tk.Button(actions, text="取消", command=root.destroy, width=16).pack(side="left", padx=20)
    tk.Button(actions, text="确认发送", command=approve, width=16).pack(side="left", padx=20)
    root.bind("<Escape>", lambda event: root.destroy())
    if sys.platform == "darwin":
        root.bind("<Command-w>", lambda event: root.destroy())
    root.after(300000, root.destroy)
    root.mainloop()
    sys.exit(0 if approved else 2)


if __name__ == "__main__":
    main()
