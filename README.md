# KnowBook Demo

一个可直接运行的 CoursePilot AI 网页 Demo，用静态前端模拟 RAG 学习产品闭环。

## 功能

- 上传或粘贴 TXT / Markdown 资料
- 自动切分 chunk 并建立本地关键词检索索引
- 基于资料问答，展示引用来源和检索片段
- 生成结构化总结、核心知识点、可能考点
- 自动生成题目，支持简易批改和反馈
- 根据目标、天数和基础生成学习路线
- 展示 RAG 评测指标、token 估算和安全设计点

## 运行

直接打开 `index.html` 可以使用大部分功能。

也可以启动本地服务：

```bash
npm run serve
```

然后访问 `http://127.0.0.1:4173`。

## 可选 Flask / RAGFlow 风格 API

前端默认用浏览器本地逻辑模拟 RAG。若要展示后端架构，可以启动 Flask mock API：

```bash
cd backend
pip install -r requirements.txt
python app.py
```

API:

- `GET /api/health`
- `POST /api/ingest`
- `GET /api/graph`
- `POST /api/ask`
- `POST /api/practice/grade`

这个后端模拟 RAGFlow 的资料解析、GraphRAG JSON、问答引用、路径高亮和针对性练习流程，方便后续替换为真实 RAGFlow 服务。

## 测试

```bash
npm test
```
