# PPT Graph 编排细节深度解析

## 🎯 核心问题：如何整合两个独立的 Agent？

**挑战**：
- Outline Graph 使用 `OutlineState`（包含 topic, search_results, outline_markdown...）
- Content Graph 使用 `ContentState`（包含 outline_json, current_slide_index, generated_slides...）
- 需要一个统一的状态管理这两个阶段

**解决方案**：
1. 创建 `PPTState` 作为超集状态（包含两个子状态的所有字段）
2. 使用**适配器模式**将原始节点包装成适配 PPTState 的新节点
3. 通过边（Edge）定义数据流动路径

---

## 📦 1. 状态设计：PPTState（超集状态）

### PPTState 结构

```python
# state.py

class PPTState(TypedDict):
    """完整 PPT 生成的统一状态"""
    
    # ========== 全局字段 ==========
    topic: str                    # 用户输入的主题
    template_id: str              # 模板ID
    session_id: str               # 会话ID
    user_id: str                  # 用户ID
    metadata: Dict[str, Any]      # 元数据
    messages: List[Dict]          # LLM对话历史（跨阶段共享）
    
    # ========== Outline Graph 专属字段 ==========
    search_results: List[Dict]    # 微信搜索结果
    outline_markdown: str         # Markdown格式大纲
    outline_json: List[Dict]      # JSON格式大纲 ⭐ 传递给Content
    outline_complete: bool        # 大纲阶段是否完成
    
    # ========== Content Graph 专属字段 ==========
    slides_plan_num: int          # 计划生成页数
    current_slide_index: int      # 当前页索引
    last_written_raw: str         # 最后生成的原始内容
    is_valid_json: bool           # JSON是否有效
    retry_count: int              # 重试次数
    max_retries: int              # 最大重试次数
    retry_count_map: Dict[int,int]# 每页的重试记录
    generated_slides: List[SlideContent]  # 已生成的幻灯片 ⭐ 最终输出
    content_complete: bool        # 内容阶段是否完成
    
    # ========== 全局控制 ==========
    is_complete: bool             # 整体是否完成
    error_message: str            # 错误信息
    stream_buffer: List[str]      # 流式输出缓冲
```

**关键设计**：
- ✅ 包含 OutlineState 的所有字段
- ✅ 包含 ContentState 的所有字段
- ✅ 两个阶段共享 `messages`（LLM对话历史）
- ✅ `outline_json` 是阶段间的**关键传递数据**

---

## 🔧 2. 适配器模式：包装原始节点

### 问题：原始节点不兼容 PPTState

```python
# outline_graph.py - 原始节点
def preprocess_node(state: OutlineState) -> Dict[str, Any]:
    """原始节点期望 OutlineState"""
    topic = state["topic"]  # OutlineState 有 topic 字段
    # ...
    return {"messages": [...]}
```

如果直接在 PPT Graph 中使用：
```python
graph.add_node("preprocess", preprocess_node)  # ❌ 类型不匹配
# PPTState 传入，但函数期望 OutlineState
```

### 解决：创建适配器函数

```python
# ppt_graph.py

def outline_preprocess_adapter(state: PPTState) -> Dict[str, Any]:
    """适配器：PPTState → OutlineState → 调用原函数 → 返回更新"""
    
    # 步骤1: 从 PPTState 提取 OutlineState 需要的字段
    outline_state = {
        "topic": state["topic"],
        "metadata": state["metadata"],
        "messages": state.get("messages", []),
        "search_results": [],
    }
    
    # 步骤2: 调用原始节点函数
    result = outline_preprocess(outline_state)
    # result = {"messages": [...]}
    
    # 步骤3: 返回结果（LangGraph 自动合并到 PPTState）
    return result
```

**数据流动**：
```
PPTState 输入
    ↓
适配器提取字段 → outline_state
    ↓
调用原始函数 outline_preprocess(outline_state)
    ↓
返回 {"messages": [...]}
    ↓
LangGraph 自动合并: PPTState["messages"] = [...]
```

---

## 🎨 3. 完整的适配器示例

### Outline 阶段适配器

```python
# ppt_graph.py

# ========== Outline Graph 适配器 ==========

def outline_preprocess_adapter(state: PPTState) -> Dict[str, Any]:
    """步骤1: 预处理主题"""
    outline_state = {
        "topic": state["topic"],
        "metadata": state["metadata"],
        "messages": state.get("messages", []),
        "search_results": [],
    }
    result = outline_preprocess(outline_state)
    return result  # {"messages": [...]}


def outline_search_adapter(state: PPTState) -> Dict[str, Any]:
    """步骤2: 微信搜索"""
    outline_state = {
        "topic": state["topic"],
        "metadata": state["metadata"],
        "messages": state.get("messages", []),
        "search_results": state.get("search_results", []),
    }
    result = outline_search(outline_state)
    return result  # {"search_results": [...], "messages": [...]}


def outline_generate_adapter(state: PPTState) -> Dict[str, Any]:
    """步骤3: LLM生成Markdown大纲"""
    outline_state = {
        "topic": state["topic"],
        "metadata": state["metadata"],
        "messages": state.get("messages", []),
        "search_results": state.get("search_results", []),
    }
    result = outline_generate(outline_state)
    return result  # {"outline_markdown": "# 标题\n## 章节..."}


def outline_parse_adapter(state: PPTState) -> Dict[str, Any]:
    """步骤4: 解析Markdown为JSON"""
    outline_state = {
        "outline_markdown": state.get("outline_markdown", ""),
    }
    result = outline_parse(outline_state)
    
    # ⭐ 重要：字段映射
    return {
        "outline_json": result.get("outline_json", []),
        "outline_complete": result.get("is_complete", True),
    }
    # 原始返回 is_complete，映射为 outline_complete
```

### Content 阶段适配器

```python
# ppt_graph.py

# ========== Content Graph 适配器 ==========

def content_init_adapter(state: PPTState) -> Dict[str, Any]:
    """步骤5: 初始化内容生成"""
    content_state = {
        "outline_json": state.get("outline_json", []),  # ⭐ 接收大纲
    }
    result = content_init(content_state)
    return result  # {"slides_plan_num": 3, "current_slide_index": 0}


def content_writer_adapter(state: PPTState) -> Dict[str, Any]:
    """步骤6: 生成幻灯片内容"""
    content_state = {
        "outline_json": state.get("outline_json", []),      # 大纲数据
        "current_slide_index": state.get("current_slide_index", 0),
        "slides_plan_num": state.get("slides_plan_num", 0),
        "messages": state.get("messages", []),
    }
    result = content_writer(content_state)
    return result  # {"last_written_raw": "{...JSON...}"}


def content_checker_adapter(state: PPTState) -> Dict[str, Any]:
    """步骤7: 验证JSON格式"""
    content_state = {
        "last_written_raw": state.get("last_written_raw"),
        "current_slide_index": state.get("current_slide_index", 0),
    }
    result = content_checker(content_state)
    return result  # {"is_valid_json": True/False}


def content_image_search_adapter(state: PPTState) -> Dict[str, Any]:
    """步骤8: 搜索配图"""
    content_state = {
        "last_written_raw": state.get("last_written_raw"),
        "current_slide_index": state.get("current_slide_index", 0),
    }
    result = content_image_search(content_state)
    return result  # {"_image_url": "https://..."}


def content_controller_adapter(state: PPTState) -> Dict[str, Any]:
    """步骤9: 控制循环，保存幻灯片"""
    content_state = {
        "current_slide_index": state.get("current_slide_index", 0),
        "slides_plan_num": state.get("slides_plan_num", 0),
        "is_valid_json": state.get("is_valid_json", False),
        "retry_count": state.get("retry_count", 0),
        "max_retries": state.get("max_retries", 3),
        "retry_count_map": state.get("retry_count_map", {}),
        "generated_slides": state.get("generated_slides", []),
        "last_written_raw": state.get("last_written_raw"),
        "_image_url": state.get("_image_url"),
    }
    result = content_controller(content_state)
    return result  
    # {"current_slide_index": 1, "generated_slides": [...], ...}
```

---

## 🏗️ 4. 构建 PPT Graph

### 图的构建代码

```python
# ppt_graph.py

def create_ppt_graph():
    """创建完整的 PPT 生成图"""
    
    # 创建状态图（使用 PPTState）
    graph = StateGraph(PPTState)
    
    # ========== 添加所有适配器节点 ==========
    
    # Outline 阶段节点
    graph.add_node("outline_preprocess", outline_preprocess_adapter)
    graph.add_node("outline_search", outline_search_adapter)
    graph.add_node("outline_generate", outline_generate_adapter)
    graph.add_node("outline_parse", outline_parse_adapter)
    
    # Content 阶段节点
    graph.add_node("content_init", content_init_adapter)
    graph.add_node("content_writer", content_writer_adapter)
    graph.add_node("content_checker", content_checker_adapter)
    graph.add_node("content_image_search", content_image_search_adapter)
    graph.add_node("content_controller", content_controller_adapter)
    graph.add_node("finalize", finalize_node)
    
    # ========== 定义边（流程控制） ==========
    
    # 1. 设置入口点
    graph.set_entry_point("outline_preprocess")
    
    # 2. Outline 阶段的边
    graph.add_conditional_edges(
        "outline_preprocess",
        outline_should_search,  # 路由函数：判断是否搜索
        {
            "outline_search": "outline_search",   # 主题短 → 搜索
            "outline_generate": "outline_generate",  # 主题长 → 直接生成
        }
    )
    graph.add_edge("outline_search", "outline_generate")
    graph.add_edge("outline_generate", "outline_parse")
    
    # 3. ⭐ 关键：Outline → Content 的桥接
    graph.add_edge("outline_parse", "content_init")
    # outline_parse 输出 outline_json
    # content_init 读取 outline_json
    
    # 4. Content 阶段的边
    graph.add_conditional_edges(
        "content_init",
        content_should_continue,  # 判断是否有页面要生成
        {
            "content_writer": "content_writer",  # 有 → 开始生成
            "finalize": "finalize",              # 无 → 直接结束
        }
    )
    
    graph.add_edge("content_writer", "content_checker")
    
    graph.add_conditional_edges(
        "content_checker",
        content_check_result,  # 判断JSON是否有效
        {
            "content_image_search": "content_image_search",  # 有效 → 搜图
            "content_controller": "content_controller",      # 无效 → 重试
        }
    )
    
    graph.add_edge("content_image_search", "content_controller")
    
    graph.add_conditional_edges(
        "content_controller",
        content_should_continue,  # 判断是否继续下一页
        {
            "content_writer": "content_writer",  # 继续 → 生成下一页
            "finalize": "finalize",              # 完成 → 结束
        }
    )
    
    # 5. 结束边
    graph.add_edge("finalize", END)
    
    # ========== 编译图 ==========
    return graph.compile()
```

---

## 🔄 5. 执行流程详解

### 初始化和运行

```python
# ppt_graph.py

async def run_ppt_agent(topic: str, ...):
    """运行完整的 PPT 生成"""
    
    # 1. 创建初始 PPTState
    initial_state = create_initial_ppt_state(
        topic=topic,
        template_id="default",
        session_id=str(uuid.uuid4()),
        user_id="user123",
        metadata={},
        max_retries=3,
    )
    # initial_state = {
    #     "topic": "AI Agent",
    #     "outline_json": [],
    #     "generated_slides": [],
    #     "is_complete": False,
    #     ... (所有字段初始化)
    # }
    
    # 2. 创建图
    graph = create_ppt_graph()
    
    # 3. 流式运行
    async for event in graph.astream(initial_state):
        yield event
        # event = {"outline_preprocess": {"messages": [...]}}
        # event = {"outline_search": {"search_results": [...]}}
        # ...
```

### 状态传递全流程

```python
# 执行开始
state = {
    "topic": "AI Agent最新进展",
    "outline_json": [],
    "generated_slides": [],
    ...
}

# ========== Outline 阶段 ==========

# 节点1: outline_preprocess_adapter
state = {...state, "messages": [{"role": "user", "content": "主题: AI Agent"}]}

# 节点2: outline_search_adapter
state = {...state, "search_results": [7篇文章...]}

# 节点3: outline_generate_adapter
state = {...state, "outline_markdown": "# AI Agent\n## 第一章..."}

# 节点4: outline_parse_adapter ⭐ 产生关键数据
state = {...state, 
    "outline_json": [
        {"type": "section", "title": "第一章", "points": [...]},
        {"type": "section", "title": "第二章", "points": [...]},
    ],
    "outline_complete": True
}

# ========== Content 阶段 ==========

# 节点5: content_init_adapter ⭐ 读取 outline_json
# 从 state["outline_json"] 提取章节数量
state = {...state, 
    "slides_plan_num": 2,
    "current_slide_index": 0
}

# 节点6: content_writer_adapter (第1页)
# 读取 state["outline_json"][0]
state = {...state, 
    "last_written_raw": '{"title": "第一章", "content": {...}}'
}

# 节点7: content_checker_adapter
state = {...state, "is_valid_json": True}

# 节点8: content_image_search_adapter
state = {...state, "_image_url": "https://pexels.com/..."}

# 节点9: content_controller_adapter ⭐ 保存第1页，推进索引
state = {...state,
    "current_slide_index": 1,
    "generated_slides": [
        {
            "slide_index": 0,
            "title": "第一章",
            "content": {...},
            "image_url": "https://..."
        }
    ]
}

# 循环：回到 content_writer_adapter 生成第2页...

# 节点10: finalize_node
state = {...state, 
    "is_complete": True,
    "content_complete": True
}

# 最终返回 state，包含 generated_slides
```

---

## 📊 6. 关键数据传递点

### outline_json 的生命周期

```
生成 (outline_parse_adapter):
    outline_state = {"outline_markdown": "..."}
    result = outline_parse(outline_state)
    return {
        "outline_json": [
            {"type": "section", "title": "...", "points": [...]},
            ...
        ]
    }
    ↓
自动合并到 PPTState:
    PPTState["outline_json"] = [...]
    ↓
传递给下一阶段 (content_init_adapter):
    content_state = {
        "outline_json": state.get("outline_json", [])
    }
    sections = [x for x in outline_json if x["type"] == "section"]
    return {"slides_plan_num": len(sections)}
    ↓
逐页消费 (content_writer_adapter):
    outline_json = state.get("outline_json", [])
    current_section = outline_json[current_slide_index]
    
    # 提取标题和要点
    title = current_section["title"]
    points = current_section["points"]
    
    # 传给 LLM 扩写
    prompt = f"标题: {title}, 要点: {points}"
```

---

## 🎯 7. 为什么这样设计？

### 优势

| 设计点 | 优势 | 示例 |
|--------|------|------|
| **适配器模式** | 复用原有节点，无需修改 | outline_preprocess 既可单独用，也可在PPT Graph中用 |
| **统一状态** | 数据自动传递，无需手动管理 | outline_json 自动从 Outline 流向 Content |
| **声明式边** | 流程清晰可视化 | `graph.add_edge("parse", "init")` 明确数据流向 |
| **类型安全** | TypedDict 确保字段一致 | PPTState 明确所有字段类型 |
| **独立测试** | 每个 Agent 可单独运行 | 可以只测试 Outline Graph |

### 对比：如果不用适配器

```python
# ❌ 不好的做法：直接修改原节点
def preprocess_node(state: Union[OutlineState, PPTState]):
    if isinstance(state, PPTState):
        # PPT Graph 专用逻辑
        ...
    else:
        # Outline Graph 专用逻辑
        ...
```

**问题**：
- 节点逻辑混乱
- 难以单独测试
- 违反单一职责原则

```python
# ✅ 好的做法：适配器分离关注点
def preprocess_node(state: OutlineState):
    """纯粹的 Outline 逻辑"""
    ...

def outline_preprocess_adapter(state: PPTState):
    """PPT Graph 专用适配器"""
    outline_state = extract_fields(state)
    return preprocess_node(outline_state)
```

---

## 💡 总结

### PPT Graph 编排的核心机制

1. **PPTState** = OutlineState ∪ ContentState（超集状态）
2. **适配器函数** = 包装器，提取子状态 + 调用原函数 + 返回更新
3. **边定义** = 明确数据流向（outline_parse → content_init）
4. **自动合并** = LangGraph 将节点返回值合并到主状态
5. **流式输出** = 每个节点产生事件，前端实时监听

### 数据流动路径

```
用户主题 
  → outline_preprocess (messages)
  → outline_search (search_results)
  → outline_generate (outline_markdown)
  → outline_parse (outline_json) ⭐
      ↓ 自动传递
  → content_init (读取 outline_json, 输出 slides_plan_num)
  → content_writer (读取 outline_json[index])
  → content_checker (验证)
  → content_image_search (配图)
  → content_controller (保存 generated_slides)
  → 循环直到所有页生成
  → finalize (标记完成)
```

### 可视化验证

查看完整流程图：
```bash
cd /Users/anthony/Desktop/my/TrainPPTAgent-main/backend
conda run -n trainppt python -c "
from langgraph_agents.ppt_graph import get_graph_mermaid
print(get_graph_mermaid())
"
```

这就是 PPT Graph 如何优雅地编排两个独立 Agent 的完整细节！
