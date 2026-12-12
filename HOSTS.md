# 远程节点配置示例

仅使用本机助手时可跳过此步骤。先通过可信渠道核对 SSH 主机密钥。将以下示例按需修改，保存到 Windows 的 `%LOCALAPPDATA%\AgentDeck\hosts.json`，使用 UTF-8 无 BOM 编码。已有配置请合并，勿覆盖。

```json
{
  "lab": {"kind":"docker", "host":"lab.example.org", "user":"operator"}
}
```

- Docker 模板需要 Windows OpenSSH 密钥登录、远端账号有权运行 Docker、容器名为 openbot。Docker 权限很高，请使用受信任的主机。
- 原生 Linux 模板示例为 `{"lab":{"kind":"native","host":"2001:db8::1","user":"operator","node":"/usr/bin/node","key":"EXAMPLE_SSH_PASSWORD"}}`。使用 IPv6、Paramiko（管理端执行 `python -m pip install paramiko`）和能通过 sudo 切换到 openbot 用户的账号。key 是 OpenBot 凭据文件名，程序目录须放在对应助手工作区的直接下级目录。不要在配置里填写密码。
- 两种模板都要求目标环境中的 CLI 位于 `/opt/OpenBot/app/resources/cli/openbot-cli.mjs`。独立运行还需要主机安装 Python 3.10+ 和 cron。先确认目录能发现助手，再绑定和部署。
