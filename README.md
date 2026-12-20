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

## 数据和内存

Redis、Chroma、SQLite、LangGraph 状态、上传文件、媒体、音频缓存和模型缓存保存在 Docker 命名卷中。BGE-M3 只在第一次使用知识库上传或语义检索时按需加载。

```bash
docker system df
docker volume ls
docker compose down
```

不要执行 `docker compose down -v`，它会删除数据库、知识库、上传文件和对话状态。`.env`、数据库、日志、模型缓存、`node_modules`、`.venv` 和构建产物不会提交到 Git。

## 本地验证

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
