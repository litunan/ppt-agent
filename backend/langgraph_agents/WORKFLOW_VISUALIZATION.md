# LangGraph PPT Agent 工作流可视化

## 📊 系统架构总览

本项目包含 **3 个 LangGraph Agent**，按层级组织：

```
┌─────────────────────────────────────────────────────────────┐
│                    PPT Graph (顶层编排)                      │
│                      完整 PPT 生成流程                       │
└─────────────────────────────────────────────────────────────┘
                             │
                ┌────────────┴────────────┐
                │                         │
        ┌───────▼──────┐         ┌───────▼──────┐
        │ Outline Graph │  ────>  │ Content Graph│
        │   大纲生成    │  数据    │   内容生成   │
        └──────────────┘  传递    └──────────────┘
```

---

## 🎯 Agent 1: Outline Graph (大纲生成)

### 节点职责
| 节点 | 功能 | 输入 | 输出 |
|------|------|------|------|
| **preprocess** | 预处理主题 | topic | messages |
| **search** | 微信搜索 | topic | search_results (文章列表) |
| **generate** | LLM 生成大纲 | topic + search_results | outline_markdown |
| **parse** | Markdown → JSON | outline_markdown | outline_json |

### 流程图

```mermaid
graph TD;
    START([开始]) --> preprocess[预处理]
    preprocess --> |主题<200字| search[微信搜索]
    preprocess --> |主题≥200字| generate[生成大纲]
    search --> |7篇文章| generate
    generate --> |Markdown| parse[解析为JSON]
    parse --> END([结束])
    
    style START fill:#e1f5e1
    style END fill:#ffe1e1
    style search fill:#fff4e1
    style generate fill:#e1f0ff
```

### 关键代码位置

**搜索节点** ([outline_graph.py#L148-183](backend/langgraph_agents/outline_graph.py#L148-183)):
```python
def search_node(state: OutlineState):
    topic = state["topic"]
    
    # 调用微信搜索工具
    result = document_search.invoke({"keyword": topic[:50]})
    
    # 将搜索结果添加到消息
    return {
        "messages": [{"role": "user", "content": result}],
        "search_results": [...]
    }
```

**生成节点** ([outline_graph.py#L186-244](backend/langgraph_agents/outline_graph.py#L186-244)):
```python
def generate_node(state: OutlineState):
    messages = state["messages"]
    
    # 使用 LLM 生成 Markdown 大纲
    response = llm.invoke(messages)
    
    return {
        "outline_markdown": response.content
    }
```

**解析节点** ([outline_graph.py#L279-338](backend/langgraph_agents/outline_graph.py#L279-338)):
```python
def parse_markdown_to_json(markdown_text: str) -> list:
    # 输入: "# 标题\n## 章节1\n- 要点1"
    # 输出: [
    #   {"type": "title", "content": "标题"},
    #   {"type": "section", "title": "章节1", "points": ["要点1"]}
    # ]
```

### 输出示例

**outline_json**:
```json
[
  {
    "type": "title",
    "content": "AI Agent最新进展"
  },
  {
    "type": "section",
    "title": "第一章 技术突破",
    "points": [
      "GPT-5架构创新",
      "多模态能力提升",
      "推理能力增强"
    ]
  },
  {
    "type": "section",
    "title": "第二章 应用场景",
    "points": [
      "企业智能客服",
      "个人AI助理",
      "代码开发助手"
    ]
  }
]
```

---

## 🎨 Agent 2: Content Graph (内容生成)

### 节点职责
| 节点 | 功能 | 输入 | 输出 |
|------|------|------|------|
| **init** | 初始化 | outline_json | slides_plan_num, current_slide_index=0 |
| **writer** | 生成幻灯片 | outline_json[index] | last_written_raw (JSON字符串) |
| **checker** | 验证JSON | last_written_raw | is_valid_json |
| **search_image** | 搜索配图 | title关键词 | _image_url |
| **controller** | 控制循环 | 所有状态 | current_slide_index++ |
| **finalize** | 完成标记 | - | is_complete=True |

### 流程图

```mermaid
graph TD;
    START([接收 outline_json]) --> init[初始化]
    init --> |计算页数| check1{还有页面?}
    check1 --> |是| writer[生成第N页]
    check1 --> |否| finalize[标记完成]
    
    writer --> |LLM输出| checker[验证JSON]
    checker --> check2{格式正确?}
    
    check2 --> |是| search_image[搜索配图]
    check2 --> |否| controller1[控制器-重试]
    
    search_image --> |Pexels| controller2[控制器-保存]
    
    controller1 --> check3{重试<3次?}
    check3 --> |是| writer
    check3 --> |否| controller2
    
    controller2 --> |index++| check1
    
    finalize --> END([输出 generated_slides])
    
    style START fill:#e1f5e1
    style END fill:#ffe1e1
    style writer fill:#e1f0ff
    style checker fill:#fff4e1
    style search_image fill:#f0e1ff
```

### 关键代码位置

**写作节点** ([content_graph.py#L203-265](backend/langgraph_agents/content_graph.py#L203-265)):
```python
def writer_node(state: ContentState):
    outline_json = state["outline_json"]
    current_index = state["current_slide_index"]
    
    # 获取当前章节
    sections = [x for x in outline_json if x["type"] == "section"]
    current_section = sections[current_index]
    
    # 构造 Prompt
    prompt = f"""
    根据大纲生成幻灯片内容:
    标题: {current_section['title']}
    要点: {current_section['points']}
    
    要求: 每个要点扩展为20-50字，输出JSON格式
    """
    
    # LLM 生成
    response = llm.invoke(prompt)
    
    return {"last_written_raw": response.content}
```

**控制器节点** ([content_graph.py#L360-443](backend/langgraph_agents/content_graph.py#L360-443)):
```python
def controller_node(state: ContentState):
    is_valid = state["is_valid_json"]
    current_index = state["current_slide_index"]
    
    if is_valid:
        # ✅ 成功：保存幻灯片，推进索引
        slide_data = extract_json_from_text(state["last_written_raw"])
        slide_data["slide_index"] = current_index
        slide_data["image_url"] = state.get("_image_url")
        
        generated_slides = state["generated_slides"] + [slide_data]
        
        return {
            "current_slide_index": current_index + 1,
            "generated_slides": generated_slides,
            "is_valid_json": False,  # 重置
        }
    else:
        # ❌ 失败：增加重试次数
        retry_count = state["retry_count"] + 1
        
        if retry_count > 3:
            # 超过重试次数，跳过此页
            return {"current_slide_index": current_index + 1}
        
        return {"retry_count": retry_count}
```

### 输出示例

**generated_slides**:
```json
[
  {
    "slide_index": 0,
    "title": "第一章 技术突破",
    "content": {
      "type": "bullet_points",
      "items": [
        {
          "title": "GPT-5架构创新",
          "text": "OpenAI最新发布的GPT-5采用了全新的Mixture-of-Experts架构..."
        },
        {
          "title": "多模态能力提升",
          "text": "支持图像、语音、视频的统一理解与生成..."
        }
      ]
    },
    "image_url": "https://images.pexels.com/photos/xxx.jpg"
  }
]
```

---

## 🔗 Agent 3: PPT Graph (完整编排)

### 职责
将 Outline Graph 和 Content Graph **串联**，实现端到端的 PPT 生成。

### 完整流程图

```mermaid
graph TD;
    START([用户输入主题]) --> outline_preprocess[大纲-预处理]
    
    outline_preprocess --> search_check{主题长度?}
    search_check --> |<200字| outline_search[大纲-搜索微信]
    search_check --> |≥200字| outline_generate[大纲-生成]
    
    outline_search --> outline_generate
    outline_generate --> outline_parse[大纲-解析JSON]
    
    outline_parse --> |outline_json| content_init[内容-初始化]
    
    content_init --> continue1{有页面?}
    continue1 --> |是| content_writer[内容-写作]
    continue1 --> |否| finalize[完成]
    
    content_writer --> content_checker[内容-校验]
    content_checker --> valid{有效?}
    
    valid --> |是| content_image[内容-配图]
    valid --> |否| content_controller1[内容-控制器]
    
    content_image --> content_controller2[内容-控制器]
    
    content_controller1 --> retry{重试?}
    retry --> |<3次| content_writer
    retry --> |≥3次| content_controller2
    
    content_controller2 --> continue2{继续?}
    continue2 --> |是| content_writer
    continue2 --> |否| finalize
    
    finalize --> END([返回PPT数据])
    
    style START fill:#e1f5e1
    style END fill:#ffe1e1
    style outline_search fill:#fff4e1
    style outline_generate fill:#e1f0ff
    style content_writer fill:#e1f0ff
    style content_image fill:#f0e1ff
```

### 关键机制：适配器模式

PPT Graph 通过**适配器节点**整合两个子图：

```python
# 适配器示例 (ppt_graph.py)

def outline_preprocess_adapter(state: PPTState):
    """将 PPTState 转换为 OutlineState"""
    outline_state = {
        "topic": state["topic"],
        "metadata": state["metadata"],
        "messages": state.get("messages", []),
    }
    
    # 调用原始节点
    result = outline_preprocess(outline_state)
    
    # 返回更新（自动合并到 PPTState）
    return result

def content_init_adapter(state: PPTState):
    """将 PPTState 转换为 ContentState"""
    content_state = {
        "outline_json": state.get("outline_json", []),
    }
    
    result = content_init(content_state)
    return result
```

---

## 🔄 Agent 之间的数据交互

### 1️⃣ Outline → Content 数据传递

```
Outline Graph 输出:
{
  "outline_markdown": "# AI Agent\n## 第一章...",
  "outline_json": [
    {"type": "section", "title": "第一章", "points": [...]},
    ...
  ],
  "outline_complete": true
}
        ↓
    自动合并到 PPTState
        ↓
Content Graph 读取:
outline_json = state.get("outline_json", [])
sections = [x for x in outline_json if x["type"] == "section"]
slides_plan_num = len(sections)  # 计划生成页数
```

### 2️⃣ 状态共享机制

**PPTState** 是超集，包含两个子图的所有字段：

```python
PPTState = {
    # Outline 阶段
    "topic": "AI Agent最新进展",
    "search_results": [7篇文章...],
    "outline_markdown": "# AI Agent\n...",
    "outline_json": [...],
    "outline_complete": True,
    
    # Content 阶段
    "slides_plan_num": 3,
    "current_slide_index": 2,
    "generated_slides": [slide1, slide2],
    "content_complete": False,
    
    # 全局
    "is_complete": False,
}
```

### 3️⃣ 流式输出

每个节点执行完毕会产生一个事件：

```python
async for event in run_ppt_agent(topic="AI"):
    print(event)

# 输出示例：
{"outline_preprocess": {"messages": [...]}}
{"outline_search": {"search_results": [...]}}
{"outline_generate": {"outline_markdown": "..."}}
{"outline_parse": {"outline_json": [...]}}
{"content_init": {"slides_plan_num": 3}}
{"content_writer": {"last_written_raw": "{...}"}}
{"content_checker": {"is_valid_json": True}}
...
{"finalize": {"is_complete": True}}
```

---

## 📈 执行时序图

```
用户请求 "AI Agent最新进展"
    │
    ├─> outline_preprocess (0.1s)
    │        └─> 预处理主题
    │
    ├─> outline_search (2.5s)
    │        └─> 微信搜索 → 7篇文章
    │
    ├─> outline_generate (8.0s)
    │        └─> LLM 生成 Markdown
    │
    ├─> outline_parse (0.05s)
    │        └─> 解析为 JSON (3个section)
    │
    ├─> content_init (0.01s)
    │        └─> slides_plan_num = 3
    │
    ├─> [循环 3 次]
    │   ├─> content_writer (5.0s)
    │   │        └─> LLM 生成第1页
    │   ├─> content_checker (0.02s)
    │   ├─> content_image_search (1.5s)
    │   │        └─> Pexels 搜索
    │   └─> content_controller (0.01s)
    │            └─> 保存，index++
    │   
    │   [重复第2、3页...]
    │
    └─> finalize (0.01s)
             └─> 标记完成

总耗时: ~35秒 (3页PPT)
```

---

## 🛠️ 如何查看实时流程

### 方法1: 可视化图（Mermaid）

```bash
cd /Users/anthony/Desktop/my/TrainPPTAgent-main/backend

# 查看完整 PPT Graph
conda run -n trainppt python -c "
from langgraph_agents.ppt_graph import get_graph_mermaid
print(get_graph_mermaid())
"

# 查看 Outline Graph
conda run -n trainppt python -c "
from langgraph_agents.outline_graph import create_outline_graph
print(create_outline_graph().get_graph().draw_mermaid())
"

# 查看 Content Graph
conda run -n trainppt python -c "
from langgraph_agents.content_graph import create_content_graph
print(create_content_graph().get_graph().draw_mermaid())
"
```

### 方法2: 运行测试看事件流

```bash
cd /Users/anthony/Desktop/my/TrainPPTAgent-main/backend

conda run -n trainppt python -c "
import asyncio
from langgraph_agents.outline_graph import run_outline_agent

async def test():
    async for event in run_outline_agent('AI Agent', streaming=True):
        node = list(event.keys())[0]
        print(f'[{node}]')

asyncio.run(test())
"
```

### 方法3: 查看日志

```bash
tail -f /Users/anthony/Desktop/my/TrainPPTAgent-main/logs/langgraph_backend.log
```

---

## 💡 关键设计模式

| 模式 | 应用 | 优势 |
|------|------|------|
| **适配器模式** | PPT Graph 适配子图 | 复用代码，降低耦合 |
| **状态机模式** | LangGraph StateGraph | 清晰的状态转换 |
| **流式处理** | async generator | 实时反馈进度 |
| **重试机制** | controller_node | 提高稳定性 |
| **条件路由** | should_search/should_continue | 灵活控制流程 |

---

## 🎯 总结

### Agent 数量
- **3 个 LangGraph Agent**
  - Outline Graph (4个节点)
  - Content Graph (6个节点)
  - PPT Graph (10个适配器节点 + 1个finalize)

### 交互方式
1. **串行**：Outline → Content (通过 outline_json)
2. **适配器**：PPT Graph 统一管理两个子图
3. **状态共享**：PPTState 作为数据总线
4. **事件驱动**：流式输出，每个节点产生事件

### 数据流动
```
用户主题 → 微信搜索 → LLM大纲 → JSON解析 
    → outline_json (关键数据) 
    → 逐页LLM扩写 → JSON校验 → 图片搜索 
    → 保存幻灯片 → 循环直到完成
```
