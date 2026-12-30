# MailPilot for Mac · 安装与 DHwork 接入

普通用户请下载下方 **DMG 安装包**，不需要终端、Git、Xcode、Python 或 Homebrew。请使用 beta.2 或更新版本。beta.1 在全新电脑上可能因配置目录不存在而启动失败。

## 第一步 · 选择安装包

打开左上角苹果菜单 → 关于本机，按“芯片”或“处理器”选择。

| 关于本机显示 | 点击下载 |
| --- | --- |
| Apple M 系列，例如 M1、M2、M3、M4 | [MailPilot · Apple 芯片](https://github.com/RicardoXu2001/MailPilot-MCP/releases/download/mac-v0.4.0-beta.2/MailPilot-macOS-arm64.dmg) |
| Intel | [MailPilot · Intel](https://github.com/RicardoXu2001/MailPilot-MCP/releases/download/mac-v0.4.0-beta.2/MailPilot-macOS-x86_64.dmg) |

在 [GitHub 预发布页](https://github.com/RicardoXu2001/MailPilot-MCP/releases/tag/mac-v0.4.0-beta.2) 可查看 SHA-256 文件。不要下载 Source code。只从本项目发布页下载。测试版使用本地临时签名，尚无 Apple Developer ID 签名和公证。macOS 可能阻止打开，遇到警告请参阅 [Apple 官方说明](https://support.apple.com/zh-cn/102445)，公司设备请先确认 IT 政策。不要关闭系统安全防护。

1. 打开 DMG，将 **MailPilot** 拖入同一窗口的 **Applications（应用程序）**。
2. 推出安装盘，再从“应用程序”双击 MailPilot。不要从安装盘直接运行。
3. 程序会自动生成适用于这台 Mac 的 MCP 配置。应用移到新位置后需要重新打开并重新导入配置。

## 第二步 · 连接自己的 Gmail

安装包内置运行环境和配置生成器，不含任何人的 Google 身份。首次使用还需要**一个 Google 桌面应用 OAuth 客户端 JSON**。如果团队已有批准的客户端，请向管理员取得文件。个人用户可按 [Google Cloud 设置步骤](README.md#1-配置-google-cloud) 在自己的项目中启用 Gmail API、添加测试用户、创建桌面客户端并下载 JSON。不要把文件发到聊天中。

1. 在 MailPilot 中点击 **选择 JSON 并登录**，选择该文件。按需允许应用使用本机登录钥匙串。
2. 在默认浏览器里选择自己的账号。程序申请 Gmail 只读和发信权限。若组织不允许，请勿授权。完成后回到 MailPilot 查看连接状态。
3. 显示“Gmail 已连接”即完成。如果授权已保存但网络暂时中断，点击 **继续验证**。下次打开会复用授权，失效时再登录。

首次登录默认只向宿主开放邮件头，除非已有预授权策略，否则发信需本机确认。安装不会自动发信，也不会建立后台定时任务。升级安装会沿用已有数据目录中的策略，使用前请核对界面显示的模式。

## 第三步 · 在 DHwork 中接入

点击 **在 Finder 中显示配置**，在 DHwork 的 MCP 设置里导入选中的 `mcp.json`，或使用 **复制配置** 合并到已有服务中。如果你的版本没有导入按钮，请让 DHwork 在“本地电脑”会话中按下面的说明操作。请勿把 OAuth JSON 当作 MCP 配置导入。

> 请接入我已经装好的 MailPilot for Mac。使用本机 `~/Library/Application Support/MailPilot/configs/mcp.json` 中的 mailpilot 条目，保留其他服务。使用 stdio，不需要安装任何开发工具，也不需要重新下载源码。重新加载后请检查 10 个工具、mail_health 和 mail_policy_status，告诉我是否连接成功、读取范围及发信模式。不要发送邮件，不要改变自动发送策略。

如果手动填写，默认命令为 `/Applications/MailPilot.app/Contents/MacOS/MailPilot`，参数为单独一项 `stdio`。请以生成配置中的实际路径为准。MCP 客户端启动独立的服务进程，日常可以关闭设置窗口。

## 常见问题

- **两份 JSON 怎么区分？** Google 下载的文件只在 MailPilot 里选择。MailPilot 生成的 mcp.json 只给 DHwork。
- **看不到工具？** 检查是否在“本地电脑”会话中，确认已将应用复制到应用程序目录，重新导入配置并新开会话。手动添加时不要漏掉 stdio 参数。
- **钥匙串提示？** 请核对请求来自刚安装的 MailPilot。用户拒绝或钥匙串锁定时，软件不会改用明文保存。退出账号只清除本地登录文件，完整撤销请到 [Google 账号](https://myaccount.google.com/connections)。
- **要先试发吗？** 不需要。只检查连接不会发信。系统测试不包含真实 Gmail 授权及 DHwork for Mac 界面验收。

---

## 开发者选项 · 从源码安装

已安装 DMG 的用户到这里就完成了。以下内容只适用于需要修改项目源码的人。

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
