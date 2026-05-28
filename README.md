# KnowBook Demo

一个可直接运行的 CoursePilot AI 网页 Demo，用静态前端模拟 RAG 学习产品闭环。

## 功能

- 上传或粘贴 TXT / Markdown / MDX 资料
- 自动切分 chunk 并建立本地关键词检索索引
- 基于资料问答，展示引用来源和检索片段
- 生成结构化总结、核心知识点、可能考点
- 自动生成题目，支持简易批改和反馈
- 根据目标、天数和基础生成学习路线
- 展示 RAG 评测指标、token 估算和安全设计点

## 运行

直接打开 `frontend/index.html` 可以使用本地演示能力。

也可以启动本地服务：

```bash
npm run serve
```

然后访问 `http://127.0.0.1:4173`。

启动 Django API：

```bash
npm run api
```

`npm run api` 会自动在 `python`、`py`、`python3` 中选择可用命令，避免不同系统 Python 命令名不一致。

## 目录结构

```text
KnowBook/
├─ frontend/              # 静态网页、ECharts 图谱、前端 RAG mock
│  ├─ index.html
│  ├─ styles/main.css
│  └─ src/
│     ├─ app.js           # UI 控制器
│     ├─ app-core.js      # 核心业务逻辑
│     └─ api-client.js    # Django API 客户端
├─ backend/               # Django + RAGFlow-style mock API
│  ├─ knowbook_api/
│  │  ├─ views.py         # API 视图
│  │  ├─ services.py      # 业务逻辑、状态管理
│  │  ├─ serializers.py   # 请求解析、响应序列化
│  │  ├─ middleware.py     # CORS 中间件
│  │  ├─ llm_client.py    # LLM 客户端
│  │  └─ ragflow_client.py # RAGFlow 客户端
│  └─ ragflow_mock.py     # 本地 mock 引擎
├─ tests/                 # Node 自动化测试
├─ Dockerfile             # Docker 部署
├─ docker-compose.yml     # Docker Compose 编排
├─ package.json           # 前端服务、测试、API 启动脚本
└─ README.md
```

## 可选 Django / RAGFlow API

前端默认用浏览器本地逻辑模拟 RAG。若要展示后端架构，可以启动 Django API：

```bash
pip install -r requirements.txt
npm run api
```

再打开前端页面，勾选顶部的 `Django API 模式`，点击 `检测后端`。开启后：

- 建立知识库会请求 `POST /api/ingest`
- 结构化总结会优先使用 `GET /api/summary` 或 ingest 返回的 `summaryMd`
- 自动出题会优先请求 `POST /api/practice/generate`
- 资料问答会请求 `POST /api/ask`
- 针对性练习批改会请求 `POST /api/practice/grade`
- 后端不可用时，前端会自动退回本地模拟模式

如果要连接真实 RAGFlow，在启动 Django 前设置环境变量：

```powershell
cd C:\PROJECT\KnowBook

$env:RAGFLOW_BASE_URL="http://127.0.0.1:9380"
$env:RAGFLOW_API_KEY="你的 RAGFlow API Key"
$env:RAGFLOW_DATASET_ID="你的 Dataset ID"
$env:RAGFLOW_CHAT_ID="你的 Chat ID"

npm run api
```

现在也可以直接把这些变量写进 `backend/.env`，后端启动时会自动读取；终端里手动设置的同名环境变量仍然优先。可参考 `backend/.env.example` 或仓库中的 `backend/.env` 模板。配置完整时：

- `POST /api/ingest` 会把前端资料上传到 RAGFlow dataset，并请求 RAGFlow 开始解析
- `POST /api/ask` 会调用 RAGFlow Chat Completions，并把回答和引用转成前端需要的格式
- 图谱路径和针对性练习仍由 KnowBook 后端补齐，前端接口不需要改
- 未配置 RAGFlow 环境变量时，会自动使用本地 mock，方便离线演示

API:

- `GET /api/health`
- `POST /api/ingest`
- `GET /api/graph`
- `GET /api/summary`
- `GET /api/keywords`
- `GET /api/qa`
- `POST /api/graph/explain`
- `POST /api/ask`
- `POST /api/practice/generate`
- `POST /api/practice/grade`

真实 RAGFlow HTTP API 使用：

- `POST /api/v1/datasets/{dataset_id}/documents`
- `POST /api/v1/datasets/{dataset_id}/chunks`
- `POST /api/v1/chats_openai/{chat_id}/chat/completions`

KnowBook 的 Django 后端会作为代理层保存 API Key，前端不会直接访问 RAGFlow。

## 可选大模型回答

如果暂时不接 RAGFlow，也可以给本地 RAG 检索结果接一个 OpenAI-compatible 大模型。配置后，`POST /api/ask` 会先检索课程片段，再把片段交给大模型生成自然回答，而不是使用模板回答。

```powershell
cd C:\PROJECT\KnowBook

$env:LLM_BASE_URL="https://api.openai.com/v1"
$env:LLM_API_KEY="你的大模型 API Key"
$env:LLM_MODEL="你的模型名"

npm run api
```

如果不想每次重新输入，直接编辑：

```text
C:\PROJECT\KnowBook\backend\.env
```

填写好后重新运行 `npm run api` 即可。

兼容本地模型网关、OneAPI、OpenAI-compatible 服务。也可以使用：

```powershell
$env:OPENAI_BASE_URL="https://api.openai.com/v1"
$env:OPENAI_API_KEY="你的 API Key"
$env:OPENAI_MODEL="你的模型名"
```

优先级：

1. 配置 RAGFlow 时，问答走 RAGFlow Chat Completions
2. 未配置 RAGFlow 但配置 LLM 时，问答走本地检索 + 大模型生成
3. 都未配置时，保留本地离线演示回答

## 测试

```bash
npm test
npm run test:backend
npm run test:all
```

## Docker 部署

```bash
# 复制并填写环境变量
cp backend/.env.example backend/.env

# 构建并启动
docker compose up --build -d

# 访问 http://localhost:5000
```

