# KnowBook GPT Handoff Context

> 用途：把本文件直接发给 GPT / Codex / 其他开发助手，让它快速理解 KnowBook 当前进度、项目结构、已完成内容、未完成任务和下一步应该做什么。

## 0. 一句话项目说明

KnowBook 是一个“课程资料智能辅导 Demo”：用户上传课程资料后，系统解析资料、抽取知识点、生成知识图谱，支持基于资料问答、引用来源、图谱高亮、自动出题、薄弱点诊断和学习路线生成。

目标链路：

```text
上传课程资料
-> RAGFlow 或本地 RAG 解析
-> 抽取知识点和关系
-> ECharts 展示知识图谱
-> 用户提问
-> 返回答案 + 引用来源
-> 图谱高亮相关知识路径
-> 生成 3 道针对性练习题
-> 根据答题结果标记薄弱节点
```

## 1. 项目根目录

当前 Git 仓库根目录：

```text
C:\PROJECT\KnowBook
```

GitHub 仓库：

```text
https://github.com/starsstreaming/KnowBook
```

默认分支：

```text
main
```

## 2. 当前技术栈

```yaml
frontend:
  type: static_page
  framework: vanilla_javascript
  chart: ECharts
  main_file: C:\PROJECT\KnowBook\frontend\index.html

backend:
  framework: Django
  api_host: http://127.0.0.1:5000
  manage_file: C:\PROJECT\KnowBook\backend\manage.py

rag:
  default_mode: local_mock_or_local_retrieval
  optional_real_engine: RAGFlow

llm:
  optional_provider: OpenAI-compatible API
  mode: local_retrieval_then_llm_answer

tests:
  frontend: Node test runner
  backend: Python unittest
```

重要判断：

- 项目已经从 Flask 改成 Django。
- 前端不应该再出现 Flask API 模式文案。
- 前端应该显示 Django API 模式。
- 前端只调用 Django API，不应该直接暴露 RAGFlow API Key。
- RAGFlow 和 LLM 的密钥只能放在后端环境变量里。

## 3. 目录结构

```text
KnowBook/
├─ backend/
│  ├─ manage.py
│  ├─ requirements.txt
│  ├─ .env.example
│  ├─ knowbook_api/
│  │  ├─ views.py
│  │  ├─ ragflow_client.py
│  │  └─ llm_client.py
│  └─ tests/
│     ├─ test_django_api.py
│     ├─ test_ragflow_client.py
│     └─ test_llm_client.py
├─ frontend/
│  ├─ index.html
│  ├─ styles.css
│  └─ src/
│     ├─ app.js
│     ├─ app-core.js
│     └─ api-client.js
├─ tests/
│  └─ core.test.mjs
├─ package.json
├─ README.md
├─ 用户故事.md
└─ PROJECT_PROGRESS.md
```

## 4. 可运行命令

在项目根目录执行：

```powershell
cd C:\PROJECT\KnowBook
```

启动 Django 后端：

```powershell
npm run api
```

等价于：

```powershell
python backend/manage.py runserver 127.0.0.1:5000
```

启动前端静态服务：

```powershell
npm run serve
```

前端访问地址：

```text
http://127.0.0.1:4173
```

运行前端测试：

```powershell
npm test
```

运行后端测试：

```powershell
python -m unittest discover -s backend/tests -v
```

## 5. 已实现功能

### 5.1 前端功能

已实现：

- 上传课程资料。
- 粘贴课程资料。
- 支持 TXT / Markdown / MDX / CSV / JSON / PDF 占位。
- 根据上传资料生成 chunk。
- 根据上传资料生成知识图谱。
- 用 ECharts 展示知识图谱。
- 资料问答。
- 展示引用来源。
- 根据问答结果高亮相关知识路径。
- 生成总结。
- 生成 3 道针对性练习题。
- 批改练习。
- 根据答题结果标记薄弱节点。
- 生成学习路线。
- 展示评测面板。
- 支持本地 mock 模式。
- 支持 Django API 模式。

### 5.2 后端功能

已实现 Django API：

```text
GET  /api/health
POST /api/ingest
GET  /api/graph
POST /api/ask
POST /api/practice/grade
```

接口含义：

```yaml
/api/health:
  purpose: 检测 Django 后端是否可用，并返回当前是否配置 RAGFlow 或 LLM

/api/ingest:
  purpose: 接收前端上传资料，建立本地知识库；如果配置了 RAGFlow，则上传到 RAGFlow dataset 并请求解析

/api/graph:
  purpose: 返回当前知识图谱 JSON

/api/ask:
  purpose: 基于资料回答问题，返回 answer、citations、retrieved、graphPath、exercises

/api/practice/grade:
  purpose: 批改练习题，并返回薄弱节点 weakNodes
```

### 5.3 上传资料读取问题

之前的问题：

```text
上传文件后，页面仍然使用硬编码的 TCP / DNS 示例内容。
问答、图谱、总结、练习、学习路线都没有真正跟随上传资料变化。
```

当前修复方向：

```text
前端使用 currentDocuments 作为资料源。
问答、引用、图谱、总结、练习、学习路线、评测面板都从 currentDocuments 派生。
```

现在预期行为：

- 上传光合作用资料，就应该出现光合作用相关图谱和题目。
- 上传 TCP 资料，才应该出现 TCP 相关图谱和题目。
- 不应该在未上传 TCP 资料时继续出现 TCP / DNS 默认内容。

## 6. RAGFlow 接入状态

后端已新增：

```text
C:\PROJECT\KnowBook\backend\knowbook_api\ragflow_client.py
```

环境变量：

```powershell
$env:RAGFLOW_BASE_URL="http://127.0.0.1:9380"
$env:RAGFLOW_API_KEY="你的 RAGFlow API Key"
$env:RAGFLOW_DATASET_ID="你的 Dataset ID"
$env:RAGFLOW_CHAT_ID="你的 Chat ID"
```

配置完整后，Django 后端应该这样工作：

```text
POST /api/ingest
-> 上传资料到 RAGFlow dataset
-> 请求 RAGFlow 解析 chunks

POST /api/ask
-> 调用 RAGFlow Chat Completions
-> 转换为前端需要的 answer / citations / retrieved 格式
```

前端不需要知道 RAGFlow 的 API Key。

## 7. LLM 接入状态

后端已新增：

```text
C:\PROJECT\KnowBook\backend\knowbook_api\llm_client.py
```

支持 OpenAI-compatible API：

```powershell
$env:LLM_BASE_URL="https://api.openai.com/v1"
$env:LLM_API_KEY="你的大模型 API Key"
$env:LLM_MODEL="你的模型名"
```

也支持：

```powershell
$env:OPENAI_BASE_URL="https://api.openai.com/v1"
$env:OPENAI_API_KEY="你的 API Key"
$env:OPENAI_MODEL="你的模型名"
```

问答优先级：

```text
1. 如果配置了 RAGFlow，优先走 RAGFlow Chat Completions。
2. 如果没有 RAGFlow，但配置了 LLM，走本地检索 + LLM 生成回答。
3. 如果二者都没配置，走本地 mock / 模板回答。
```

## 8. 当前本地未提交改动

这些文件当前已经修改或新增，但还没有提交和推送：

```text
README.md
backend/requirements.txt
backend/.env.example
backend/knowbook_api/views.py
backend/knowbook_api/ragflow_client.py
backend/knowbook_api/llm_client.py
backend/tests/test_django_api.py
backend/tests/test_ragflow_client.py
backend/tests/test_llm_client.py
frontend/index.html
frontend/src/app.js
tests/core.test.mjs
PROJECT_PROGRESS.md
```

下一位 GPT / Codex 接手时，应该先执行：

```powershell
cd C:\PROJECT\KnowBook
git status --short
```

确认工作区状态。

## 9. 已验证内容

最近一次已验证过：

```text
npm test
python -m unittest discover -s backend/tests -v
```

预期测试结果：

```text
前端测试全部通过
后端测试全部通过
```

注意：

- 如果继续开发，必须重新运行测试。
- 如果要声称“已完成”或“已修复”，必须先运行对应验证命令。

## 10. 当前最重要的问题

用户反馈的核心问题：

```text
我上传的文件不读，后续功能全匹配不上。
```

要重点检查：

```text
frontend/index.html
```

尤其检查：

- 上传文件是否进入 `currentDocuments`
- 本地问答是否从 `currentDocuments` 检索
- citations 是否来自上传文件
- 图谱是否调用 `buildGraphFromDocuments`
- 总结是否调用 `buildSummaryFromDocuments`
- 练习是否调用 `buildQuizFromDocuments`
- 学习路线是否调用 `buildStudyPlanFromDocuments`
- 页面是否仍残留 TCP / DNS 硬编码数据

## 11. 下一步任务清单

### P0：先保存当前成果

```text
目标：把当前本地改动提交并推送到 GitHub。
```

建议步骤：

```powershell
cd C:\PROJECT\KnowBook
git status --short
npm test
python -m unittest discover -s backend/tests -v
git add .
git commit -m "Improve document-driven KnowBook workflow"
git push origin main
```

### P1：重新完整跑一遍 Demo

```text
目标：确认上传资料后，所有功能都跟资料内容匹配。
```

建议测试资料：

```markdown
# 光合作用

光合作用发生在叶绿体中，叶绿素吸收光能。光反应产生 ATP 和 NADPH，卡尔文循环利用二氧化碳合成糖类。气孔影响二氧化碳进入叶片。
```

验证点：

- 图谱出现：光合作用、叶绿体、叶绿素、ATP、NADPH、卡尔文循环、二氧化碳、气孔。
- 问答能回答光合作用相关问题。
- 引用来源显示上传的 Markdown 文件。
- 练习题围绕光合作用生成。
- 学习路线围绕光合作用生成。
- 不应该出现 TCP / DNS 内容。

### P2：连接真实 RAGFlow

需要用户提供：

```text
RAGFLOW_BASE_URL
RAGFLOW_API_KEY
RAGFLOW_DATASET_ID
RAGFLOW_CHAT_ID
```

配置方式：

```powershell
cd C:\PROJECT\KnowBook

$env:RAGFLOW_BASE_URL="http://127.0.0.1:9380"
$env:RAGFLOW_API_KEY="你的 RAGFlow API Key"
$env:RAGFLOW_DATASET_ID="你的 Dataset ID"
$env:RAGFLOW_CHAT_ID="你的 Chat ID"

npm run api
```

前端继续使用：

```text
http://127.0.0.1:5000
```

### P3：接真实大模型

如果没有 RAGFlow，也可以先接 LLM：

```powershell
cd C:\PROJECT\KnowBook

$env:LLM_BASE_URL="https://api.openai.com/v1"
$env:LLM_API_KEY="你的大模型 API Key"
$env:LLM_MODEL="你的模型名"

npm run api
```

验证：

```text
用户提问后，回答应该不再是模板句，而是根据检索片段生成的自然语言回答。
回答仍然必须带引用来源。
```

### P4：增强知识图谱抽取

当前图谱是演示级关键词图谱。后续应该升级为：

```text
资料 chunk
-> 实体抽取
-> 概念关系抽取
-> 先修关系 / 包含关系 / 易错关系
-> JSON 图谱
-> ECharts 渲染
```

建议新增接口：

```text
POST /api/graph/extract
POST /api/graph/highlight
GET  /api/graph
```

建议图谱 JSON：

```json
{
  "nodes": [
    {
      "id": "photosynthesis",
      "name": "光合作用",
      "category": "核心概念",
      "mastery": 0.72,
      "weak": false
    }
  ],
  "links": [
    {
      "source": "photosynthesis",
      "target": "chloroplast",
      "relation": "发生位置"
    }
  ]
}
```

### P5：增强个性化辅导

参考 DeepTutor 的方向，把后端拆成多个智能体角色：

```text
资料解析 Agent：chunk、摘要、知识点抽取
导学 Agent：判断学生目标和基础
问答 Agent：基于资料回答并给引用
出题 Agent：生成针对性练习
诊断 Agent：根据答题结果判断薄弱点
路线 Agent：更新学习路径
```

前端仍然只展示一个 KnowBook 导师。

## 12. 给下一个 GPT 的明确指令

如果用户说“继续做”，优先执行：

```text
1. 进入 C:\PROJECT\KnowBook。
2. 查看 git status。
3. 运行 npm test。
4. 运行 python -m unittest discover -s backend/tests -v。
5. 如果测试通过，询问或直接按用户要求提交推送。
6. 如果用户说要继续优化，优先检查上传资料是否驱动所有下游功能。
```

如果用户说“上传到仓库”，执行：

```text
1. 确认 git status。
2. 运行测试。
3. git add .
4. git commit -m "Improve document-driven KnowBook workflow"
5. git push origin main
```

如果用户说“连接 RAGFlow”，执行：

```text
1. 确认用户有 RAGFlow 的 BASE_URL、API_KEY、DATASET_ID、CHAT_ID。
2. 设置环境变量。
3. 启动 npm run api。
4. 前端勾选 Django API 模式。
5. 上传资料，检查 /api/ingest 是否调用 RAGFlow。
6. 提问，检查 /api/ask 是否返回 RAGFlow answer 和 citations。
```

如果用户说“回答没有大模型味道”，执行：

```text
1. 检查是否配置 RAGFlow 或 LLM 环境变量。
2. 没配置时，说明当前是本地 mock/template。
3. 配置 LLM_BASE_URL、LLM_API_KEY、LLM_MODEL。
4. 重启 Django 后端。
5. 再问答测试。
```

## 13. 注意事项

- 不要把 RAGFlow Key 写进前端。
- 不要把 LLM Key 写进前端。
- 不要恢复 Flask 文案。
- 不要把 Git 根目录放回 `C:\PROJECT`。
- 不要把上传资料后的功能继续写死成 TCP / DNS 示例。
- 修改后必须测试。
- 用户主要想要一个能演示完整链路的 Demo，不是只要后端接口。

## 14. 当前状态总结

```text
状态：本地 Demo 已经基本成型。
主要完成：Django 后端、前后端通信、Markdown 上传、资料驱动问答/图谱/总结/练习/路线、RAGFlow 适配、LLM 适配。
主要风险：最新改动还未提交推送；真实 RAGFlow 还需要用户提供配置后实测。
下一步：先测试并推送当前改动，然后连接真实 RAGFlow 或 LLM。
```
