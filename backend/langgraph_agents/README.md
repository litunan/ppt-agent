# LangGraph PPT Agent

这是 TrainPPTAgent 项目的 **LangGraph 版本**实现，用于替代原有的 Google ADK 框架。

## 📊 架构对比

| 特性 | Google ADK 版本 | LangGraph 版本 |
|:-----|:---------------|:--------------|
| Agent 组合 | SequentialAgent + LoopAgent | StateGraph + 条件边 |
| 循环控制 | `EventActions(escalate=True)` | `add_conditional_edges` |
| 状态管理 | `CallbackContext.state` | `TypedDict` State |
| 回调系统 | `before/after_model_callback` | 前置/后置节点 |
| 流式输出 | `StreamingMode.SSE` | `graph.astream()` |

## 📁 文件结构

```
langgraph_agents/
├── __init__.py          # 包初始化
├── state.py             # 状态定义（TypedDict）
├── models.py            # 多模型工厂
├── tools.py             # 工具定义（@tool）
├── outline_graph.py     # 大纲生成图
├── content_graph.py     # 内容生成图（含循环）
├── ppt_graph.py         # 完整 PPT 生成图
├── main_api.py          # FastAPI 入口
├── requirements.txt     # 依赖
└── README.md            # 本文件
```

## 🚀 快速开始

### 1. 安装依赖

```bash
cd backend/langgraph_agents
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
# 复制项目根目录的 .env 或手动配置
export MODEL_PROVIDER=ali
export LLM_MODEL=qwen-turbo-latest
export ALI_API_KEY=your_api_key
```

### 3. 启动服务

```bash
# 方式一：直接运行
python -m backend.langgraph_agents.main_api

# 方式二：使用 uvicorn
uvicorn backend.langgraph_agents.main_api:app --host 0.0.0.0 --port 10002 --reload
```

### 4. 测试 API

```bash
# 健康检查
curl http://localhost:10002/health

# 生成大纲（非流式）
curl -X POST http://localhost:10002/api/outline \
  -H "Content-Type: application/json" \
  -d '{"topic": "人工智能简介", "streaming": false}'

# 生成大纲（流式 SSE）
curl -X POST http://localhost:10002/api/outline/stream \
  -H "Content-Type: application/json" \
  -d '{"topic": "人工智能简介"}'

# 生成完整 PPT
curl -X POST http://localhost:10002/api/ppt \
  -H "Content-Type: application/json" \
  -d '{"topic": "人工智能简介", "streaming": false}'
```

## 📐 图结构可视化

### 大纲生成图

```mermaid
graph LR
    A[preprocess] --> B{需要搜索?}
    B -->|是| C[search]
    B -->|否| D[generate]
    C --> D
    D --> E[parse]
    E --> F((END))
```

### 内容生成图（含循环）

```mermaid
graph TD
    A[init] --> B{有页面?}
    B -->|否| G[finalize]
    B -->|是| C[writer]
    C --> D[checker]
    D --> E{有效?}
    E -->|是| F1[search_image]
    E -->|否| F2[controller]
    F1 --> F2
    F2 --> H{继续?}
    H -->|是| C
    H -->|否| G
    G --> I((END))
```

### 完整 PPT 生成图

```mermaid
graph TB
    subgraph 大纲阶段
        O1[outline_preprocess] --> O2{搜索?}
        O2 -->|是| O3[outline_search]
        O2 -->|否| O4[outline_generate]
        O3 --> O4
        O4 --> O5[outline_parse]
    end
    
    subgraph 内容阶段
        C1[content_init] --> C2{有页面?}
        C2 -->|是| C3[content_writer]
        C3 --> C4[content_checker]
        C4 --> C5{有效?}
        C5 -->|是| C6[content_image_search]
        C5 -->|否| C7[content_controller]
        C6 --> C7
        C7 --> C8{继续?}
        C8 -->|是| C3
        C8 -->|否| C9[finalize]
        C2 -->|否| C9
    end
    
    O5 --> C1
    C9 --> END((END))
```

## 🔧 API 接口

| 接口 | 方法 | 说明 |
|:-----|:-----|:-----|
| `/health` | GET | 健康检查 |
| `/api/outline` | POST | 生成大纲 |
| `/api/outline/stream` | POST | 流式生成大纲 |
| `/api/content` | POST | 生成内容 |
| `/api/content/stream` | POST | 流式生成内容 |
| `/api/ppt` | POST | 完整生成 PPT |
| `/api/ppt/stream` | POST | 流式生成 PPT |
| `/api/graph/mermaid` | GET | 获取图可视化代码 |

## 🆚 与 ADK 版本的对应关系

| ADK 组件 | LangGraph 对应 | 文件位置 |
|:---------|:--------------|:---------|
| `OutlineAgent` (LlmAgent) | `outline_graph.py` | outline_graph.py |
| `SequentialAgent` | `StateGraph` + edges | ppt_graph.py |
| `LoopAgent` | 条件边 + `should_continue` | content_graph.py |
| `PPTWriterSubAgent` | `writer_node` | content_graph.py |
| `CheckerAgent` | `checker_node` | content_graph.py |
| `ControllerAgent` | `controller_node` | content_graph.py |
| `before_model_callback` | 节点内前置逻辑 | 各图文件 |
| `after_model_callback` | 节点内后置逻辑 | 各图文件 |
| `InMemorySessionService` | State 传递 | state.py |
| `Runner.run_async` | `graph.astream()` | 各图文件 |

## ⚠️ 注意事项

1. **这是独立版本**：不会修改原有 ADK 代码，可以并行运行
2. **端口不同**：默认使用 10002 端口，与原服务不冲突
3. **API 兼容**：API 接口设计与原版类似，便于切换
4. **环境变量**：复用项目根目录的 `.env` 配置

## 🔍 调试

```python
# 查看图结构
from backend.langgraph_agents.ppt_graph import get_graph_mermaid
print(get_graph_mermaid())

# 同步测试运行
from backend.langgraph_agents.outline_graph import run_outline_agent_sync
result = run_outline_agent_sync("AI 简介")
print(result)
```

## 📝 TODO

- [ ] 集成 LangSmith 追踪
- [ ] 添加 Checkpointer 持久化
- [ ] 支持人机交互断点
- [ ] 并行生成多页内容
