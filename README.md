# OpenAlfred Vue

基于原始 OpenAlfred 后端和 FastAPI 接口实现的 Vue 3 学习助手。项目包含对话、知识库、任务与提醒、个人记忆、学习工具、邮件和账户设置页面，并提供 Docker Compose 部署配置。

## Ubuntu 部署

服务器需要安装 Docker Engine 和 Docker Compose v2 插件。先进入项目目录并生成独立的服务密钥：

```bash
python3 deploy/init-env.py
```

首次运行会创建 `.env`，并生成随机的 `JWT_SECRET` 和 `EMAIL_ENCRYPTION_KEY`。模型服务不需要在 `.env` 里填写，启动网站后在“设置 → AI 模型服务”中选择提供商、填写模型名和 API Key。不要把模型 API Key 写进部署文件。

支持 OpenAI、DeepSeek、Google Gemini、小米 MiMo、Cerebras 和 Ollama。API Key 会在服务端使用 `EMAIL_ENCRYPTION_KEY` 加密后保存，浏览器不会读取已保存的密钥。

启动或验证部署：

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose logs -f backend
```

首次构建会下载 Python、PyTorch CPU 版和前端依赖。第一次使用知识库上传或语义检索时才会加载默认的 `BAAI/bge-m3` 向量模型。该模型会占用约 1～2 GiB 内存，未使用知识库时不会常驻加载。模型下载失败时，可检查服务器到 PyPI、npm、PyTorch 和 Hugging Face 的网络连接。

Web 服务默认只监听服务器本机 `127.0.0.1:13000`。可以让服务器现有的 Caddy、Nginx 或其他 HTTPS 反向代理转发到 `127.0.0.1:13000`，然后从浏览器访问 HTTPS 域名。不要在公网直接开放 HTTP 登录入口。若确实需要在内网测试，可以用 `WEB_BIND=0.0.0.0` 和 `WEB_PORT=13000` 配置监听地址，但这不会替代 HTTPS 和防火墙规则。

首次打开网站时注册账号。`/api/auth/register` 默认开放注册，如果服务面对公网，应在服务器访问控制层限制注册入口或只向受信任的人开放网站。

## 配置和数据

- 需要 AI 问答时，登录网页并在“设置 → AI 模型服务”中保存一个实际可用的提供商配置。
- 不使用云模型时，可以在服务器上运行 Ollama，并将 `OLLAMA_BASE_URL` 指向服务地址。容器内访问 Ubuntu 宿主机的 Ollama 时可使用 `http://host.docker.internal:11434`。
- 语义检索依赖 `BAAI/bge-m3`。需要支持文档里的图片描述时，另外配置支持图像输入的模型服务。
- `.env` 包含服务密钥，不要提交或分享。
- SQLite、Chroma、Redis、模型缓存、上传文件、向量索引、学习记忆、生成图片和 LangGraph 对话状态保存在 Docker 命名卷中。通常的 `docker compose down` 和镜像更新会保留这些数据。对话检查点由当前单机运行时周期性写入磁盘，异常退出可能丢失最近一轮刷盘间隔内的状态。
- 当前后端按原项目的本地 LangGraph API 开发运行方式启动，适用于单台 Ubuntu 服务器上的演示与自托管运行。不要把它横向扩展为多个后端副本。
- 更新版本前，先备份 Docker 命名卷以及 `.env`。`docker compose down -v` 会删除命名卷及其中的数据。

停止服务：

```bash
docker compose down
```

检查前端和后端对接时，可以查看 `frontend/src`、`frontend/nginx.conf`、`backend/src/routers` 和 `backend/langgraph.json`。

## 本地前端验证

```bash
cd frontend
npm ci
npm test
npm run build
```

`npm run dev` 会通过 Vite 将 `/api` 和 `/static` 请求代理至 `http://127.0.0.1:7788`。如果本地 FastAPI 地址不同，可以通过 `API_PROXY_TARGET` 调整。
