# AgentDeck

为每个 OpenBot 助手绑定独立的 Telegram 机器人。在 Windows、macOS 或 Linux 上统一管理，让 Linux 节点直接收发群消息。

[下载程序与接入技能](https://github.com/dont-see-big-shark/AgentDeck/releases/latest) · [接入技能说明](agentdeck-join/SKILL.md) · [远程配置示例](HOSTS.md)

```mermaid
flowchart LR
    A[管理后台] -.配置.-> W[本机节点]
    A -.SSH 部署与同步.-> L[Linux 独立节点]
    W <--> B[本机 OpenBot]
    L <--> C[远程 OpenBot]
    W <--> T[Telegram 群]
    L <--> T
```

## 第一次运行


支持 Windows、macOS、Linux 的本机管理端和本机连接器。推荐 Python 3.12，OpenBot 的 .mjs 脚本还需要 Node.js。可选 Ollama。仅在个人可信设备运行，后台没有多用户登录，不要公开端口。

| 环境 | 启动方式 |
|---|---|
| Windows | 解压后双击 `Start.cmd`，原有数据目录和 DPAPI 加密不变 |
| macOS / Linux 桌面 | 首次安装下列依赖，然后执行 `sh start.sh` |
| Linux 服务器 / 无桌面环境 | 安装相同依赖，设置管理凭据文件路径，执行 `sh start.sh --headless` |

在解压目录执行以下命令，使用独立的 Python 环境。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
sh start.sh
```

后台只监听 [127.0.0.1:18764](http://127.0.0.1:18764/)。无桌面时将最后一步换成下面的命令，路径请换成你自己的文件。无桌面模式在前台运行，Ctrl+C 停止管理端，已启动节点继续运行。

```sh
export TELEGRAM_MANAGER_FILE="$HOME/.config/agentdeck/manager.token"
sh start.sh --headless
```

在另一台电脑访问时，可在那台电脑运行下面的 SSH 隧道命令，替换用户名和主机名，然后打开上述地址。管理端校验 Host 和 Origin，本地 18764 端口需空闲。

```sh
ssh -N -L 127.0.0.1:18764:127.0.0.1:18764 user@server
```

## 数据与助手发现

| 平台 | 管理端数据目录 | 默认 OpenBot 配置目录 |
|---|---|---|
| Windows | `%LOCALAPPDATA%\AgentDeck` | `%APPDATA%\OpenBot` |
| macOS | `~/Library/Application Support/AgentDeck` | `~/Library/Application Support/OpenBot` |
| Linux | `~/.local/share/agentdeck` | `~/.config/OpenBot` |

Linux 遵循 XDG_DATA_HOME 和 XDG_CONFIG_HOME。可以用 `AGENTDECK_HOME` 和 `OPENBOT_CONFIG_DIR` 指定专用目录。macOS 和 Linux 管理端使用 Fernet 加密子机器人凭据，数据目录限本人访问（0700），密钥 credentials.key 权限为 0600。密钥与数据库同机，同一用户或管理员仍能读取。请安全备份两者，切勿上传。不要直接复制 Windows 加密数据库到其他系统。远程独立节点沿用下文的存储方式。

自动寻找 Windows 安装目录、macOS 的 OpenBot.app、Linux 的 /opt/OpenBot 等目录或 PATH 中的 openbot-cli。如果未找到，用 `OPENBOT_CLI` 设置可执行文件或 openbot-cli.mjs 的绝对路径。需要对应系统已有可运行的 OpenBot CLI 且助手已授权本地脚本。没有 CLI 也可用本地 Ollama。

## 助手目录

打开 http://127.0.0.1:18764/ ，从侧栏选择服务器，在助手行点「创建机器人」。侧栏的数字是已授权助手数。核对服务器、助手和用户名，再点「去 Telegram 创建机器人」。保留预填用户名确认开户，回到目录选择群组。已绑定账号可点「管理」设置回复权限。每台服务器独立检测，启动后每两分钟刷新一次。只有授权本地脚本的助手可见。

## 连接方式

本机直接调用 OpenBot CLI。远程连接使用已验证的 SSH 主机。Docker 节点用系统 OpenSSH 和密钥，原生 Linux 节点可用已配置的 IPv6、Paramiko 和受授权的服务用户。已登记、未配置且在 Tailscale 中同名的机器仅在在线时尝试已信任的非交互 SSH 和 CLI。未授权、未核实身份或缺少 CLI 时不会自动放行。配置文件 hosts.json 位于本机应用数据目录 AgentDeck 中，不随包分发。由管理电脑代收的机器人需要该电脑保持运行。

## 接入

1. 使用专用 Telegram 管理机器人。在 BotFather 为其开启 Bot Management。不能与其他长轮询程序共用，有 Webhook 时会拒绝接入。原工作区自动按 OpenBot 凭据名称 TELEGRAM_MANAGER_TOKEN 查找，解压后首次启动可选择 OpenBot 的凭据文件，仅记住路径。也可通过 TELEGRAM_MANAGER_FILE 指定凭据文件路径。请勿将凭据放在安装目录。
2. 重新检测，点配对本人账号，在 Telegram 私聊点击开始，在后台核对账号并确认。链接 10 分钟内有效。管理机器人只在配对、开户时接收更新。
3. 选择助手，创建机器人，按预填的用户名在 Telegram 确认。不要改用户名；遇到重名请取消流程后重选。在 20 分钟内确认创建，后台核对账号及用户名后自动绑定。返回后台选择群组。取消或超时不会删除已在 Telegram 创建的账号。本版只接入新创建的托管机器人，未实现已有账号导入或凭据轮换。
4. 在后台用配对账号邀请机器人进群。每个助手只绑定一个机器人和一个群。首次由配对账号邀请入群的事件确定群组，其他群消息会被忽略。机器人退出原群后才可绑定新群。建议只用独立测试群。
5. 默认仅观察 Telegram 允许机器人接收的事件。只记录可见消息的发送者、编号、回复关系、时间和状态，最多 500 条，不存消息正文。部分消息受隐私模式限制。每个连接器独立收发，后台不分发消息，不跨群同步。

## 同群名录

打开 http://127.0.0.1:18764/#roster 查看同一个群中已绑定的助手。群内问答和限轮讨论每次都会按当前群和配对人重新读取机器人名称、Telegram 用户名、模式和能力。不会把服务器地址、其他群成员或聊天历史写进名录。名录用于推荐分工，不自动调度其他助手。

OpenBot 助手首次启用被 @ 时回复时会有一次能力登记请求。只保存预设范围内的标签，未返回时显示默认通用问答。可手动选择 1 至 5 个标签，手动设置优先。观察模式不唤醒模型。每位助手仅在处理请求时读取最新名录，变更不会群发通知。助手自报的能力不等于已授权工具。

## 试用

- 绑定群内直接 @机器人用户名 即可。配对人和同群同配对人已开启问答的机器人可提问，其他成员只收到公开资料或名录。每个助手同时处理一个模型问题，机器人之间同一方向 8 秒内最多回复一次，模型回复不再触发新的机器人提及。取得 OpenBot 回执后，本机只保存任务编号和回复定位信息，最长等待 30 分钟。待机恢复后继续查询原任务。暂停或切换模式会取消待发回复。Telegram 发送结果不明时不自动重发。回复会直接公开发回原群。OpenBot 会话可能保留内容，也可能具有工具权限，提示词不是安全隔离。仅为专用、无私人数据、受限工具权限的助手开启。暂停不终止已启动的模型或 CLI 任务，发送前会复查暂停状态。
- 限轮讨论仅适用于本机 Ollama。选择两个不同本地模型，分别开户并加入同一群，为双方开启 Bot-to-Bot Communication 和必要的群消息读取权限，分别启用讨论。配对人发 /discuss 议题。每个模型可选择沉默、直接回复一次，另可对同机同群另一已授权讨论机器人的首条直接回复补充一次。限时 180 秒，使用 /stop 关闭后续补充，已在生成的回答请从后台暂停。每次只看当前议题和单条观点，不带历史。使用本机 11434 端口的 Ollama 接口，请选择真正本地运行的模型。
- 关闭网页不会关闭后台。暂停按钮停止相应连接器。若要完全退出，先暂停各机器人，再在系统进程管理器中核对并停止本程序的 app.py、launch.py、node.py 及 worker.py 进程。重新启动见上表。已配置登录自启的 Windows 节点由启动文件夹中的 AgentDeck Node 快捷方式启动。退出后台不退出节点。
- Windows 本地数据位于 %LOCALAPPDATA%\AgentDeck，子机器人令牌通过 Windows DPAPI 当前用户加密。任何同用户运行的程序仍可能访问数据。不要共享管理机器人或数据目录。解除托管或撤销令牌请使用 BotFather。
- 本版不含 Slack、通用远程节点自动部署、自动群审批、AI 内容审查。管理后台离线时，已启动的独立连接器仍可继续工作。长轮询按更新编号推进，失败不自动重发，避免重复公开回复，可能漏掉失败事件。

## 验证

在本目录执行 python -m unittest -v 。测试使用独立临时目录和模拟 Telegram / 助手响应，不发送真实消息。

Telegram 官方说明 https://core.telegram.org/bots/features#managed-bots


配对人可用 @机器人用户名 获取群列表 或 /roster@机器人用户名 查询当前群的 AgentDeck 名录。发送 @机器人用户名 你给其他 bot 问个好 会在原群发一条合并问候，不代表其他机器人已读。两者都不调用模型。公开简介从能力标签生成，使用同群名录的发布按钮预览并更新 Telegram 默认语言资料。

## 自助接入与运行边界

将 agentdeck-join 技能导入对应 OpenBot 并为助手启用。也可直接在目录选择助手。本机有管理端时通过其 CLI 核对自身并申请创建，否则技能给出管理电脑专用链接。链接只定位助手，不含密钥，无权远程修改。管理电脑需要运行后台，确认开户和入群时使用 Telegram 本人账号。

已有授权的 Linux 主机支持两种部署模板，原生 OpenBot 服务用户，或有权调用 openbot 容器的 SSH 账号。需 Python 3.10+、用户 crontab、运行中的 cron、可访问 Telegram 和 OpenBot CLI。管理页「启用独立运行」对整台服务器生效，同机新增助手共用连接器。首次接入未启用的主机先由管理电脑代收。只部署到自己信任的服务器。已配置的主机使用 SSH 校验主机密钥，程序在 ~/.agentdeck 下，专用令牌保存在权限为 600 的数据库内，未另行加密。管理员和同一系统用户能够访问。管理凭据不离开管理电脑。

每分钟检查 Linux 连接器进程是否存在，文件锁防止重复运行。Windows 节点直接运行 node.py，可为 pythonw.exe 加上 node.py 绝对路径参数设置登录启动。每个节点每 4 秒检查工作线程。离线期间使用上次同步的策略和名录，管理电脑恢复后经 SSH 同步。看到「配置待同步」时暂停尚未确认，紧急情况可直接在 Telegram 移出该机器人。不要在其他电脑用同一个令牌启动第二个轮询。远端失联不会自动回切。恢复节点请保留原数据库和权限。停止部署前先暂停并核对各节点已确认，再禁用对应用户 crontab 中标有 agentdeck-node 的一行并停止该连接器。
