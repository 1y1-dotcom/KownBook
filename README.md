# KnowBook

KnowBook 是一个课程资料智能辅导 Demo。用户上传课程资料后，系统会进行资料解析、知识点抽取、知识图谱展示、资料问答、引用溯源、练习生成和薄弱点诊断。

当前项目重点是跑通完整学习闭环：

```text
上传资料 -> 切分 chunk -> 抽取知识点 -> 生成知识图谱
-> 资料问答 -> 返回答案和引用 -> 高亮相关路径
-> 生成练习题 -> 批改并标记薄弱节点
```

## 当前技术栈

```text
前端：HTML + CSS + JavaScript + ECharts
后端：Django
数据库：SQLite
RAG：本地 mock / 本地检索，可接 RAGFlow
大模型：可选 OpenAI-compatible LLM
资料格式：TXT / Markdown / MDX / CSV / JSON
```

说明：

- 默认不依赖真实 RAGFlow，也能本地演示。
- 配置 RAGFlow 后，资料上传和问答会优先走 RAGFlow。
- 配置 LLM 后，本地检索结果可以交给大模型生成自然语言回答。
- API Key 只放在 Django 后端环境变量中，前端不直接访问 RAGFlow 或大模型。

## 已实现功能

- 上传或粘贴课程资料
- 支持 Markdown / TXT 等文本资料
- 自动切分资料 chunk
- 本地关键词检索
- 知识点抽取
- ECharts 知识图谱展示
- 基于资料问答
- 回答引用来源展示
- 图谱相关路径高亮
- 自动生成练习题
- 练习批改和薄弱节点标记
- 学习路线展示
- Django API 模式
- RAGFlow 接入预留
- OpenAI-compatible LLM 接入预留

## 项目结构

```text
KnowBook/
├─ frontend/
│  ├─ index.html              # 前端入口
│  ├─ styles/main.css         # 页面样式
│  └─ src/
│     ├─ app.js               # 页面交互
│     ├─ app-core.js          # 前端核心逻辑
│     └─ api-client.js        # Django API 客户端
├─ backend/
│  ├─ manage.py               # Django 启动入口
│  ├─ requirements.txt        # Python 依赖
│  ├─ db.sqlite3              # SQLite 开发数据库
│  ├─ ragflow_mock.py         # 本地 RAG / 图谱 / 出题 mock 引擎
│  ├─ graph.py                # 后端图谱构建逻辑
│  ├─ chunking.py             # 文档切分和检索逻辑
│  ├─ learning_route.py       # 学习路径逻辑
│  └─ knowbook_api/
│     ├─ views.py             # API 入口
│     ├─ services.py          # 状态管理和业务编排
│     ├─ serializers.py       # 请求和响应处理
│     ├─ ragflow_client.py    # RAGFlow 客户端
│     └─ llm_client.py        # LLM 客户端
├─ scripts/
│  ├─ run-python.mjs          # 自动选择 Python 命令
│  └─ static-server.mjs       # 前端静态服务
├─ tests/                     # 前端 Node 测试
├─ Dockerfile
├─ docker-compose.yml
├─ package.json
└─ PROJECT_PROGRESS.md        # 给 GPT / Codex 的项目交接文档
```

## 快速运行

进入项目目录：

```powershell
cd C:\PROJECT\KnowBook
```

安装后端依赖：

```powershell
pip install -r backend/requirements.txt
```

启动 Django 后端：

```powershell
npm run api
```

访问：

```text
http://127.0.0.1:5000
```

也可以单独启动前端静态服务：

```powershell
npm run serve
```

访问：

```text
http://127.0.0.1:4173
```

如果使用前端静态服务，需要在页面顶部勾选 `Django API 模式`，后端地址填：

```text
http://127.0.0.1:5000
```

`npm run api` 会自动在 `python`、`py`、`python3` 中选择可用命令，避免不同系统 Python 命令名不一致。

## npm 脚本

```text
npm run api          启动 Django API，端口 5000
npm run serve        启动前端静态服务，端口 4173
npm test             运行前端核心测试
npm run test:backend 运行后端测试
npm run test:all     运行全部测试
npm run docker:up    Docker Compose 启动
npm run docker:down  Docker Compose 停止
```

## 后端 API

| 接口 | 功能 |
|---|---|
| `GET /api/health` | 检测后端、RAGFlow、LLM 状态 |
| `POST /api/ingest` | 上传资料并建立知识库 |
| `GET /api/graph` | 获取知识图谱 |
| `GET /api/summary` | 获取资料总结 |
| `GET /api/keywords` | 获取关键词索引 |
| `GET /api/qa` | 获取示例问答 |
| `POST /api/graph/explain` | 解释图谱节点 |
| `POST /api/ask` | 基于资料问答 |
| `POST /api/practice/generate` | 生成练习题 |
| `POST /api/practice/grade` | 批改练习并返回薄弱节点 |

## 知识图谱算法

当前图谱算法是轻量级规则算法：

```text
文档切分 -> 关键词/短语抽取 -> 节点生成 -> chunk 共现建边 -> 图谱展示
```

核心逻辑：

- 把课程资料切成 chunk。
- 从 chunk 中抽取高频词、短语和预设专业概念。
- 将知识点作为图谱节点。
- 如果两个知识点出现在同一个 chunk 中，则建立关系边。
- 如果关系过少，补充同类概念关系和兜底关联。
- 配置 LLM 后，可进一步增强节点解释、关系类型和学习路径。

复杂度：

```text
总体约为 O(N + K log K + M*N)
```

其中：

- `N`：文档文本规模
- `K`：候选关键词数量
- `M`：最终图谱节点数量

由于 `M` 在 Demo 中有限制，实际运行接近线性复杂度 `O(N)`。

## 数据库说明

当前项目使用 Django 默认 SQLite：

```text
backend/db.sqlite3
```

当前 Demo 主要使用本地状态和 JSON 数据结构处理资料、图谱、问答和练习结果。SQLite 主要作为 Django 默认开发数据库保留。

正式扩展时，建议增加：

```text
course_material      课程资料
document_chunk       文档片段
knowledge_graph      知识图谱 JSON
qa_record            问答记录
exercise_record      练习记录
weak_point           薄弱知识点
learning_path        学习路线
```

## 连接 RAGFlow

复制环境变量模板：

```powershell
copy backend\.env.example backend\.env
```

编辑：

```text
backend/.env
```

填写：

```text
RAGFLOW_BASE_URL=http://127.0.0.1:9380
RAGFLOW_API_KEY=你的 RAGFlow API Key
RAGFLOW_DATASET_ID=你的 Dataset ID
RAGFLOW_CHAT_ID=你的 Chat ID
RAGFLOW_MODEL=你的 RAGFlow Chat Model
```

终端里手动设置的同名环境变量优先级高于 `backend/.env`。

重新启动：

```powershell
npm run api
```

配置完整后：

- `/api/ingest` 会把资料上传到 RAGFlow dataset。
- `/api/ask` 会调用 RAGFlow Chat Completions。
- 前端仍然只调用 Django API。

## 连接大模型

如果暂时不接 RAGFlow，可以接 OpenAI-compatible LLM：

```text
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=你的大模型 API Key
LLM_MODEL=你的模型名
```

也支持：

```text
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=你的 API Key
OPENAI_MODEL=你的模型名
```

填写好 `backend/.env` 后重新运行 `npm run api` 即可。兼容本地模型网关、OneAPI、OpenAI-compatible 服务。

问答优先级：

```text
RAGFlow -> 本地检索 + LLM -> 本地 mock
```

## 测试

```powershell
npm test
npm run test:backend
npm run test:all
```

## Docker

```powershell
copy backend\.env.example backend\.env
npm run docker:up
```

访问：

```text
http://127.0.0.1:5000
```

停止：

```powershell
npm run docker:down
```

## 当前状态

KnowBook 当前已经具备可运行的前后端 Demo。默认使用本地 RAG mock 完成演示；如果配置 RAGFlow 或 LLM，可以切换到真实后端能力。项目下一步重点是接入真实 RAGFlow 数据集、持久化用户学习记录，并提升知识图谱的语义关系抽取质量。
