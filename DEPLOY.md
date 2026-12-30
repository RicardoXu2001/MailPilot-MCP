# 在当前 Mac 的本地助手中接入 MailPilot

目标是让当前助手能调用 MailPilot。仓库地址用于获取安装说明，不能填入远程 MCP URL。请在用户登录的 Mac 上执行，云端会话请先切换到本地。无需 Git、Xcode、Python、Homebrew 或源代码测试。

## 1 · 下载并打开应用

先检查当前助手已有的 mailpilot 服务。如果能调用 mail_health，直接进入第 3 步。否则在同一 Bash 会话中下载并检查[安装脚本](install-mac.sh)，确认来自本仓库后执行。不要使用 sudo。

```bash
work=$(mktemp -d) &&
curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 \
  https://raw.githubusercontent.com/RicardoXu2001/MailPilot-MCP/main/install-mac.sh \
  -o "$work/install-mac.sh"
```

```bash
/bin/bash "$work/install-mac.sh"
```

脚本下载固定版本的通用 DMG，核对 SHA-256 和本地签名，安装到 ~/Applications，已有用户版或系统版会复用。应用使用临时签名，未公证。若系统或公司策略阻止启动，请告知用户具体提示，遵循 [Apple 说明](https://support.apple.com/zh-cn/102445) 和组织政策，不要删除隔离属性或关闭安全防护。网络受限时可按[手动指南](MACOS.md)安装，之后继续第 2 步。

## 2 · 现在就注册，不用等待 Google 授权

首次启动会生成 `~/Library/Application Support/MailPilot/configs/mcp.json`。请等待文件出现，确认 command 与脚本打印的应用内可执行文件绝对路径一致，唯一参数为 `stdio`。不要上传配置。按宿主实际支持的方式选择一项。

1. 优先通过当前助手的本地 MCP 管理功能添加名为 mailpilot 的 stdio 服务。导入生成文件里的 mailpilot 条目，保留其他服务。若界面只能由用户操作，打开 Finder 定位文件并请她导入。
2. 如果已确认当前助手使用可直接编辑的标准 JSON 文件，且已有顶层 mcpServers 对象，可设置 HOST_JSON 为该文件的绝对路径，然后运行下方命令。脚本会保留备份。若同名服务不同会停止。不要猜测路径、修改应用内部数据库或将 Google 客户端 JSON 作为宿主配置。
3. 其他宿主可参考同目录生成的 vscode.json 或 codex.toml。不要覆盖整份宿主配置。

```bash
/bin/bash "$work/install-mac.sh" --merge "$HOST_JSON"
```

若终端会话已切换，请使用先前下载的脚本绝对路径。重新加载 MCP，必要时请用户新开本地会话，然后继续验收。

## 3 · 从宿主实际调用工具

- 确认发现 10 个 MailPilot 工具，并调用 mail_health。返回 LOGIN_REQUIRED 说明服务已启动，Gmail 尚未连接。
- 登录由用户本人在 MailPilot 窗口选择 Google 桌面应用客户端 JSON，再在浏览器确认授权。若没有文件，请参照 [Google Cloud 配置](README.md#1-配置-google-cloud) 或向管理员申请。不要读取客户端密钥、令牌或授权链接。即使默认只读邮件头、发信需确认，Google 仍会请求 Gmail 只读与发信权限。
- 授权后再次调用 mail_health 和 mail_policy_status。仅在宿主工具返回 connected=true 时报告邮箱连接成功，说明实际读取及发信策略。不要修改策略、读取邮件、创建草稿、发送邮件或启动调度任务。已有策略可能允许自动发信。
- 若无法调用，分别报告应用安装、宿主注册、Gmail 授权三个状态和下一步。命令行测试通过不代表当前助手已成功接入。
