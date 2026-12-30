# 在 Mac 上用 DHwork 部署 MailPilot

适用于 Apple Silicon 和 Intel Mac。准备带图形桌面的 macOS、[Python 3.14 官方 universal2 安装包](https://www.python.org/downloads/macos/)（包含 Tk）、可访问 Google 的网络和自己的 Gmail 账号。使用原生架构的 Python。不要复制别人电脑上的虚拟环境、凭据或 MCP 配置。

## 给 DHwork 的部署指令

> 请按 https://github.com/RicardoXu2001/MailPilot-MCP 的 MACOS.md 帮我在本机部署。先检查 Python 3.14 和 Tk，再运行 bash setup-macos.command。需要 Google Cloud、浏览器或钥匙串确认时由我操作。使用我自己的桌面 OAuth JSON，默认 headers 和 manual。合并本机生成的 configs/mcp.json，保留其他 MCP 服务。若不能修改宿主配置，请告诉我具体的导入文件位置。重新加载后检查 10 个工具、mail_health 和 mail_policy_status。只测试查询最近一封邮件的邮件头。不要发送邮件、读取正文、启用自动发送或改动系统安全设置。

## 1. 安装

在「终端」中执行以下命令。也可以从 GitHub 下载 ZIP 并解压，在解压后的项目根目录只运行最后一行。请将项目存放在长期使用的目录，避免移动后绝对路径失效。

~~~bash
git clone https://github.com/RicardoXu2001/MailPilot-MCP.git
cd MailPilot-MCP
bash setup-macos.command
~~~

脚本会创建 `.venv`、安装依赖、生成本机配置、检查加密存储并打印配置路径。运行脚本不需要 sudo。检查时可能出现钥匙串访问提示，请核对调用方是你刚安装并运行的 Python。仅在信任该程序时允许访问。脚本不会改动 DHwork 设置或发送邮件。

## 2. 登录自己的 Gmail

按 [Google Cloud 设置](README.md#1-配置-google-cloud) 启用 Gmail API，添加自己的测试账号，并下载 **Desktop app** 类型的客户端 JSON 到仓库外。随后运行以下命令。

~~~bash
bash login-macos.command
~~~

首次登录会弹出文件选择器。选择 JSON 后，在系统默认浏览器中登录并授权。保持终端打开，直到出现 `Gmail connected` 且 `connected` 为 true。已有凭据时，脚本会恢复上次验证或复用原登录。要换账号或重新授权，显式提供文件路径。

~~~bash
bash login-macos.command "$HOME/Downloads/你的桌面客户端.json"
~~~

脚本默认选择 headers，允许查询邮件头。只有确实需要分析正文时才执行下方命令重新登录。宿主可能将邮件内容传给其云端模型。

~~~bash
.venv/bin/python mailpilot.py login --client "$HOME/Downloads/你的桌面客户端.json" --access full
~~~

## 3. 连接 DHwork

1. 执行 `open configs`，在 Finder 中找到 `mcp.json`。如果 DHwork 提供 MCP 配置导入功能，导入或合并其中的 mailpilot 项，保留其他服务。不要把 Google 客户端 JSON 导入 DHwork。
2. 如需手工录入，使用 stdio。command 填生成配置里指向 `.venv/bin/python` 的完整路径，args 是包含 `mailpilot.py` 完整路径的数组。路径即使有空格也不要在 JSON 字符串内部再加一层引号。
3. 重新载入 MCP 或新开会话。让 DHwork 调用 `mail_health` 和 `mail_policy_status`，确认 connected 为 true、mode 为 manual。若没有看到 10 个工具，先检查服务启动日志、目录权限和配置中的绝对路径。
4. 试用“只列最近一封来信的主题和日期，不发信”。需要分析工作流时再加载 [mail-assistant](skills/mail-assistant/SKILL.md)。
5. 可选的 `.venv/bin/python mailpilot.py self-test` 会打开确认窗口。点击确认后向自己**真实发送一封邮件**。只想检查连接时不要运行它。

如宿主只接受本机 Streamable HTTP，另开终端，运行以下命令并保持进程运行。将令牌作为宿主秘密变量使用，地址为 `http://127.0.0.1:18768/mcp`，请求头为 `Authorization: Bearer <令牌>`。不要共享该终端截图。

~~~bash
export MAILPILOT_HTTP_TOKEN="$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')"
printf '%s\n' "$MAILPILOT_HTTP_TOKEN"
.venv/bin/python mailpilot.py http
~~~

## 日常命令

从项目根目录执行。README 中的 Windows 命令前缀 `.\.env314\Scripts\python.exe` 在 Mac 上对应 `.venv/bin/python`。

~~~bash
.venv/bin/python mailpilot.py health
.venv/bin/python mailpilot.py policy
.venv/bin/python mailpilot.py history
~~~

默认逐封确认。需要自动化时先阅读[预授权规则与调度](README.md#自动发送)。用 `.venv/bin/python mailpilot.py policy-init` 创建并定位本机策略。先用 `.venv/bin/python mailpilot.py schedule --once` 演练。只有明确启用 auto 且已审核任务时才运行 `.venv/bin/python mailpilot.py schedule --execute`。调度器使用 Mac 本地时间，需保持进程、网络和钥匙串访问可用。电脑休眠时错过的分钟不会补发。当前不会安装开机启动项。

## 数据与排错

- 默认目录为 `~/Library/Application Support/MailPilot`。钥匙串中名为 `MailPilot MCP` 的条目保存加密密钥，OAuth 凭据和草稿通过 Fernet 加密。密钥与目录路径关联。勿将目录直接复制到其他机器。SQLite 中仍包含操作状态、时间及消息 ID。
- 如需退出，执行 `.venv/bin/python mailpilot.py logout`。它会移除本地登录文件，保留历史记录和读取旧草稿所需的钥匙串密钥。可在 [Google 账号](https://myaccount.google.com/connections) 撤销应用访问。
- `KEYCHAIN_UNAVAILABLE`：先解锁当前用户登录钥匙串，检查 Python 的访问请求。在本机终端运行安装检查。DHwork 和终端应使用同一 Mac 用户及同一虚拟环境。
- `KEYCHAIN_KEY_MISSING` 或 `KEYCHAIN_DECRYPT_FAILED`：检查是否更换了数据目录、用户或钥匙串。程序不会用明文继续，也不会主动覆盖已有密钥。若旧密钥丢失，请保留原目录备份，配置全新的数据目录后重新授权。
- Python 找不到 Tk 时请安装上面的官方 Python 3.14，确认 `python3.14 -m tkinter` 能打开窗口。若脚本文件无法直接双击，使用上面的终端命令，无须关闭 Gatekeeper。
- 网络断开、权限不足、异常提交等情况参考 [README 排错](README.md#排错)。不要把授权链接、客户端文件或密钥发给其他人。

本项目的 macOS 服务与 DHwork for Mac 是两个独立组件。实际使用前仍需在目标 Mac 上确认 DHwork 版本支持 stdio 导入、能启动本地进程，并能显示授权与发送窗口。
