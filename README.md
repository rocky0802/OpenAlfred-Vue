# OpenAlfred Vue

Vue 3 学习助手，包含 AI 对话、知识库、学习任务、提醒、个人记忆、学习工具、邮件、通话记录和账户设置。

模型 API Key 不写入部署文件。服务启动后，在网页“设置 → AI 模型服务”中填写，密钥由服务端加密保存。

## Windows 部署

安装 Docker Desktop for Windows 和 Git，启动 Docker Desktop 并使用 Linux containers。

```powershell
git clone <你的仓库地址> OpenAlfred-Vue
cd OpenAlfred-Vue
python deploy/init-env.py
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

访问 `http://127.0.0.1:13000`，注册账号后进入“设置 → AI 模型服务”配置模型。

局域网访问时，在 `.env` 中设置 `WEB_BIND=0.0.0.0`、`WEB_PORT=13000`，执行 `docker compose up -d --force-recreate web`，并在 Windows 防火墙放行 TCP 13000。之后访问 `http://本机IP:13000`。

## Ubuntu 部署

安装 Docker Engine、Docker Compose v2 和 Git。已有项目时：

```bash
cd /home/jing/docker/OpenAlfred-Vue
```

从远程仓库获取项目时：

```bash
cd /home/jing/docker
git clone <你的仓库地址> OpenAlfred-Vue
cd OpenAlfred-Vue
```

启动：

```bash
python3 deploy/init-env.py
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

Docker 没有当前用户权限时，在命令前加 `sudo`。

默认网页只绑定服务器本机。通过 SSH 隧道访问：

```powershell
ssh -N -L 13000:127.0.0.1:13000 用户名@服务器IP
```

保持 SSH 窗口运行，在本机打开 `http://127.0.0.1:13000`。

局域网直接访问时，在 `.env` 设置 `WEB_BIND=0.0.0.0`、`WEB_PORT=13000`，然后执行：

```bash
sudo docker compose up -d --force-recreate web
sudo ufw allow from 192.168.1.0/24 to any port 13000 proto tcp
```

更新服务器：

```bash
cd /home/jing/docker/OpenAlfred-Vue
git pull --rebase origin main
sudo docker compose up -d --build
sudo docker compose ps
```

查看日志：

```bash
sudo docker compose logs --tail=100 backend
sudo docker compose logs --tail=100 web
```

## 模型配置

官方 DeepSeek 地址是 `https://api.deepseek.com/v1`。OpenAI 兼容 New API 地址填写 `http://New-API地址:端口/v1`。API 地址只填写到 `/v1`，不要填写 `/chat/completions`。

## 手机通话、Bark 和天气

注册或登录后，页面会显示 SIP 软电话配置（分机、密码和服务器地址）。在手机安装 Zoiper 或 Linphone，使用该 SIP 账号注册后拨 `*62` 呼入 Alfred。提醒设为“电话呼叫”时，Alfred 会通过 LiveKit SIP trunk 呼叫用户分机。

手机通过 Tailscale 远程注册时，在 Linux 服务器的 `.env` 中将 `SIP_SERVER` 设置为该服务器的 Tailscale IPv4 地址，`SIP_PORT` 设置为 `5060`，然后执行 `docker compose --profile sip up -d --build asterisk`。Asterisk 使用主机网络，仅在该 Tailscale 地址监听 SIP UDP 端口，每五秒同步一次数据库中的分机凭证。注册服务目前支持 Linux Docker 主机。若启用了防火墙，需要允许 Tailscale 网卡上的 SIP UDP 端口及 RTP UDP `10000–10100`。手机连接同一 Tailscale 网络后，在 Zoiper 或 Linphone 的第三方 SIP 账号中填写服务器地址、分机号、同号认证用户名和 SIP 密码，传输选择 UDP。

此 SIP profile 提供分机注册。`*62` 在 LiveKit 桥接未配置时返回服务不可用。部署语音 Worker 前，在 `.env` 配置 `LIVEKIT_URL`、`LIVEKIT_API_KEY`、`LIVEKIT_API_SECRET` 和 `LIVEKIT_SIP_TRUNK_ID`，并在 SIP 服务端配置呼入和外呼到 LiveKit 的路由。随后启动 Worker：

```bash
docker compose --profile voice up -d voice-worker
docker compose logs --tail=100 voice-worker
```

该 Worker 连接已配置的 LiveKit 服务；它不会自动创建 LiveKit 服务、SIP trunk 或电话运营商线路。电话呼叫到普通手机号还需要 SIP 服务商提供 PSTN 外呼能力。语音 Worker 还需要可访问的语音识别和语音合成服务，可通过 `SENSEVOICE_STT_URL` 和 `TTS_URL` 配置。

在“设置”里可配置 Bark URL、发测试推送、查看最近推送记录和失败状态。天气位置保存后，设置页会显示当前天气和今日预报；天气依赖 Open-Meteo 服务。

屏幕监督需要 Windows 本机 Screenpipe 和 Supervisor 进程，不能由 Linux 容器直接采集 Windows 桌面。请在运行项目的 Windows 主机上启动本机监督进程并完成页面里的设备绑定。

## 数据和内存

Redis、Chroma、SQLite、LangGraph 状态、上传文件、媒体、音频缓存和模型缓存保存在 Docker 命名卷中。BGE-M3 只在第一次使用知识库上传或语义检索时按需加载。

```bash
docker system df
docker volume ls
docker compose down
```

不要执行 `docker compose down -v`，它会删除数据库、知识库、上传文件和对话状态。`.env`、数据库、日志、模型缓存、`node_modules`、`.venv` 和构建产物不会提交到 Git。

## 本地验证

本地开发环境需要 Python 3.13 和 Node.js 22（npm 随 Node.js 安装）。

```bash
cd frontend
npm ci
npm test
npm run build
```

```bash
cd backend
uv sync
python -m unittest discover -s tests -p "test_*.py"
```
