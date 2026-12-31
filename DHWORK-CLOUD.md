# DHwork 云电脑试用版

先验证关机后能运行，再考虑邮箱授权。DHwork 0.0.41 客户端包含云端定时提示词任务和本地 MCP 两个入口。本地 MCP 仍依赖用户电脑。这里使用云电脑里的命令行，由定时任务调用，不要求云端支持注册 stdio，不开公网服务。实际租户的系统、权限、持久化和调度行为需要现场验证。

## 先把这一段发到 DHwork 的云电脑会话

> 请在 DHwork 云电脑里按 https://github.com/RicardoXu2001/MailPilot-MCP/blob/main/DHWORK-CLOUD.md 做第一阶段离线验收。禁止调用本地电脑、读取邮箱、上传凭据、发送邮件或启用正式任务。检查系统、Python、持久目录和定时任务是否能在同一云电脑执行命令。请安装并安排一次 10 分钟后的 check，给我预定时间、时区和 storage_id。若需要我在界面确认请提示。不要把安装完成当作关机测试通过。

### 第一阶段 · 无邮箱验收

1. 先确认是个人隔离的 Linux 云环境，可以在持久目录中使用 Python 3.11–3.14、venv、pip 和时区数据库。若云任务只能对话、需要逐次人工批准命令、只有本地电脑工具或不能持久化，请停止并说明限制。不要自行改用本地电脑。
2. 在云端持久目录获取仓库，已有部署直接复用。下例假定用户主目录持久。没有 Git 可通过 GitHub 下载源码 ZIP，在解压目录执行安装脚本。

```bash
git clone https://github.com/RicardoXu2001/MailPilot-MCP.git "$HOME/MailPilot-MCP"
cd "$HOME/MailPilot-MCP"
bash setup-dhwork-cloud.sh
.cloud/bin/python dhwork_cloud.py check
```

3. 保存输出中的 python 和 runner 绝对路径及随机 storage_id。创建一次性云端定时任务，选择云电脑，明确时区，提示词按下面填写。替换两个路径，保留引号。不会创建常驻进程。

> 在本次云电脑里只执行一次命令 `"<python>" "<runner>" check`，返回实际退出码、时间和输出。不要模拟结果，不要重新安装或初始化，不要访问本地电脑或邮箱。如命令失败请原样报告错误。

4. 确认任务已保存后关闭本地电脑，到点后再开机查看 DHwork 的云端执行记录。核对真实工具执行时间在关机期间、退出码为 0 且 storage_id 与安装时一致。这个测试只证明该次触发能复用云端文件及密钥。不会检查 Gmail。若目录或密钥丢失，请停止，不能通过重新初始化来通过检查。

## 第二阶段 · 仅在允许托管邮箱且用户决定继续时

- 先确认云端工作区及自动化助手可以被信任。默认密钥在 ~/.config/mailpilot/storage.key，权限 0600，凭据与 SQLite 在 ~/.local/share/mailpilot。可通过 MAILPILOT_KEY_FILE 指定独立挂载的私有 Fernet 密钥，MAILPILOT_HOME 指定持久数据目录，所有任务必须保持一致。同一云用户能访问密钥及数据，策略文件本身含明文模板。不要将凭据存入仓库、任务提示词或聊天。
- 必须能在同一云电脑上由本人使用浏览器完成 Google 回调，且可以访问 Google。使用组织允许的桌面 OAuth 客户端，在云端私人终端中操作。只有本机浏览器、没有私有终端或组织不允许时请停在第一阶段。不要复制本机加密凭据。授权会申请 Gmail 只读及发送权限。
- 在仓库目录执行以下操作。将示例路径换成本人云端文件，登录时不要共享终端输出。

```bash
.cloud/bin/python mailpilot.py login --client "/private/path/client.json" --access headers
.cloud/bin/python mailpilot.py health
.cloud/bin/python mailpilot.py policy-init
```

检查 health 返回 connected=true。按 policy-init 输出路径编辑 automation.toml。仅使用本人确认过的模板，以下为示意，替换两个地址。禁用本地同名任务，独立机器不共享去重记录。

```toml
mode = "auto"
account = "sender@example.com"
daily_limit = 1

[[jobs]]
name = "daily"
to = "sender@example.com"
weekdays = [1, 2, 3, 4, 5]
at = "09:00"
grace_minutes = 5
subject = "每日提醒 {date}"
body = "请查看今天的工作安排。"
```

## 第三阶段 · 定时演练和上线

设 DHwork 云端任务为周一至周五 09:00，时区 Asia/Shanghai。用第一阶段得到的路径，指令只执行以下命令一次，不允许模型自行发送或补发。

```bash
"<python>" "<runner>" run --job daily --tz Asia/Shanghai
```

默认只演练，ELIGIBLE 表示符合规则。演练会固定当日草稿。仅在用户明确批准正式发送后，才可在命令结尾追加 `--execute`。不要同时启动其他调度器。时间窗口默认仅当分钟，可配置延迟 0–15 分钟，不跨日补发。超窗返回 2，错误返回 1。只有 SENT_VERIFIED 表示已核验发送记录，不能证明收件箱投递。结果不明时检查状态，禁止重发。停用时先关闭 DHwork 定时任务并把 mode 改成 manual。

定时提示词可能延迟或未执行，云端资源回收、环境重置、网络故障、Google 授权过期也可能导致停发。请检查平台任务历史。此版本只支持固定模板，未验证 DHwork 托管远程 MCP 或无人值守浏览器授权。
