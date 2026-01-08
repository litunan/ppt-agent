# LangGraph PPT Agent 工作流详解

## 🎯 整体架构

这个项目使用 LangGraph 实现了一个**三阶段 PPT 生成工作流**：

```
用户输入主题 → Outline Graph → Content Graph → PPT Graph → 完整PPT
                (生成大纲)     (生成内容)     (组装PPT)
```

---

## 📁 核心文件结构

```
backend/langgraph_agents/
├── main_api.py         # FastAPI 入口，提供 HTTP 接口
├── state.py            # 状态定义（OutlineState, ContentState, PPTState）
├── models.py           # LLM 模型配置（支持通义千问、Deepseek等）
├── tools.py            # Agent 工具（文档搜索等）
├── outline_graph.py    # 阶段1：大纲生成图
├── content_graph.py    # 阶段2：内容生成图
└── ppt_graph.py        # 阶段3：完整流程编排图
```

---

## 🔄 阶段一：Outline Graph（大纲生成）

### 文件位置
`backend/langgraph_agents/outline_graph.py`

### 工作流程图
```
                    ┌─────────────┐
                    │   START     │
                    └──────┬──────┘
                           │
                           ▼
                    ┌──────────────┐
                    │ preprocess   │ ◄─── 初始化消息，选择 system prompt
                    └──────┬───────┘
                           │
                           ▼
                  ┌────────────────────┐
                  │  should_search?    │ ◄─── 判断主题长度
                  └────────┬───────────┘
                           │
            ┌──────────────┼──────────────┐
            │              │               │
       (< 200字)        (>= 200字)         │
            │              │               │
            ▼              ▼               │
     ┌──────────┐   ┌──────────────┐      │
     │  search  │   │   generate   │ ◄────┘
     └────┬─────┘   └──────┬───────┘
          │                │
          │                │
          └────────┬───────┘
                   │
                   ▼
            ┌──────────────┐
            │   generate   │ ◄─── 调用 LLM 生成 Markdown 大纲
            └──────┬───────┘
                   │
                   ▼
            ┌──────────────┐
            │    parse     │ ◄─── 解析 Markdown → JSON
            └──────┬───────┘
                   │
                   ▼
                 [ END ]
```

### 关键节点说明

#### 1. `preprocess_node` - 预处理
**作用**：初始化对话，设置 system prompt

**代码位置**：第 119-145 行
```python
def preprocess_node(state: OutlineState) -> Dict[str, Any]:
    topic = state["topic"]
    
    # 根据主题长度选择不同的 prompt
    if len(topic) < 200:
        system_prompt = OUTLINE_SYSTEM_PROMPT        # 需要搜索
    else:
        system_prompt = OUTLINE_SYSTEM_PROMPT_WITH_CONTENT  # 直接生成
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"请为以下主题生成 PPT 大纲：\n\n{topic}"}
    ]
    
    return {"messages": messages, "metadata": metadata}
```

**输出**：
- `messages`: 初始对话消息列表
- `metadata`: 元数据（会话ID等）

---

#### 2. `should_search` - 条件路由
**作用**：判断是否需要搜索补充材料

**代码位置**：第 106-117 行
```python
def should_search(state: OutlineState) -> Literal["search", "generate"]:
    topic = state.get("topic", "")
    
    if len(topic) < 200:
        return "search"    # 主题太短，需要搜索
    else:
        return "generate"  # 内容充足，直接生成
```

**决策逻辑**：
- **主题 < 200 字**：返回 `"search"` → 进入搜索节点
- **主题 >= 200 字**：返回 `"generate"` → 直接生成大纲

---

#### 3. `search_node` - 文档搜索
**作用**：调用搜索工具获取相关资料

**代码位置**：第 148-183 行
```python
def search_node(state: OutlineState) -> Dict[str, Any]:
    topic = state["topic"]
    
    # 调用搜索工具
    from .tools import document_search
    search_result = document_search.invoke({"keyword": topic[:50]})
    
    # 将搜索结果添加到消息历史
    messages.append({
        "role": "assistant",
        "content": f"我搜索了相关资料，以下是找到的信息：\n\n{search_result}"
    })
    
    return {
        "search_results": search_results,
        "messages": messages,
    }
```

**输出**：
- `search_results`: 搜索到的文档列表
- `messages`: 更新后的消息（包含搜索结果）

---

#### 4. `generate_node` - 生成大纲
**作用**：调用 LLM 生成 Markdown 格式的大纲

**代码位置**：第 186-238 行
```python
def generate_node(state: OutlineState) -> Dict[str, Any]:
    messages = state.get("messages", [])
    
    # 创建 LLM 模型
    provider = os.environ.get("MODEL_PROVIDER", "ali")
    model_name = os.environ.get("LLM_MODEL", "qwen-turbo-latest")
    llm = create_chat_model(model=model_name, provider=provider)
    
    # 转换消息格式
    langchain_messages = []
    for msg in messages:
        if msg["role"] == "system":
            langchain_messages.append(SystemMessage(content=msg["content"]))
        elif msg["role"] == "user":
            langchain_messages.append(HumanMessage(content=msg["content"]))
        # ...
    
    # 调用 LLM
    response = llm.invoke(langchain_messages)
    outline_markdown = response.content
    
    return {
        "outline_markdown": outline_markdown,
        "messages": messages,
    }
```

**输出示例**（Markdown格式）：
```markdown
# 人工智能在教育领域的应用

## 智能辅导系统
- 个性化学习路径
- 实时答疑反馈
- 学习进度追踪

## 自动批改作业
- 客观题自动评分
- 主观题智能分析
```

---

#### 5. `parse_node` - 解析大纲
**作用**：将 Markdown 大纲解析为结构化 JSON

**代码位置**：第 241-276 行
```python
def parse_node(state: OutlineState) -> Dict[str, Any]:
    outline_markdown = state.get("outline_markdown", "")
    
    outline_json = parse_markdown_to_json(outline_markdown)
    
    return {
        "outline_json": outline_json,
        "is_complete": True,
    }
```

**解析函数**（第 279-338 行）：
```python
def parse_markdown_to_json(markdown_text: str) -> list:
    """
    将 Markdown 解析为 JSON
    
    输入:
    # PPT 标题
    ## 章节1
    - 要点1
    - 要点2
    
    输出:
    [
        {"type": "title", "content": "PPT 标题"},
        {"type": "section", "title": "章节1", "points": ["要点1", "要点2"]}
    ]
    """
    result = []
    current_section = None
    
    for line in lines:
        # 一级标题 (# )
        if line.startswith("# "):
            result.append({"type": "title", "content": title})
        
        # 二级标题 (## )
        elif line.startswith("## "):
            current_section = {
                "type": "section",
                "title": section_title,
                "points": [],
            }
        
        # 要点 (- 或 *)
        elif line.startswith("- ") or line.startswith("* "):
            current_section["points"].append(point)
    
    return result
```

**输出**：
- `outline_json`: 结构化的大纲数组
- `is_complete`: 标记完成

---

### 状态定义（OutlineState）

**文件位置**：`backend/langgraph_agents/state.py` 第 31-52 行

```python
class OutlineState(TypedDict):
    # 输入
    topic: str                          # PPT 主题
    metadata: Dict[str, Any]            # 元数据（session_id, user_id等）
    
    # 中间过程
    messages: List[Dict[str, Any]]      # 对话消息历史
    search_results: List[Dict]          # 搜索结果
    
    # 输出
    outline_markdown: str               # Markdown 格式大纲
    outline_json: List[Dict[str, Any]]  # JSON 结构大纲
    
    # 状态标记
    is_complete: bool                   # 是否完成
    error_message: Optional[str]        # 错误信息
```

---

### API 调用示例

**端点**：`POST /api/outline`

**请求**：
```json
{
  "topic": "人工智能的发展历程",
  "streaming": false
}
```

**响应**：
```json
{
  "outline_markdown": "# 人工智能的发展历程\n\n## 起源阶段\n- ...",
  "outline_json": [
    {"type": "title", "content": "人工智能的发展历程"},
    {"type": "section", "title": "起源阶段", "points": ["..."]}
  ],
  "is_complete": true,
  "error_message": null
}
```

---

## 🎨 阶段二：Content Graph（内容生成）

### 文件位置
`backend/langgraph_agents/content_graph.py`

### 工作流程图
```
                    ┌─────────────┐
                    │   START     │
                    └──────┬──────┘
                           │
                           ▼
                    ┌──────────────┐
                    │     init     │ ◄─── 初始化：解析大纲，计算总页数
                    └──────┬───────┘
                           │
                           ▼
                    ┌──────────────┐
                    │   writer     │ ◄─── 根据当前页生成内容（JSON格式）
                    └──────┬───────┘
                           │
                           ▼
                  ┌────────────────────┐
                  │     checker        │ ◄─── 校验 JSON 格式
                  └────────┬───────────┘
                           │
                  ┌────────┴────────┐
                  │                 │
            (JSON有效)         (JSON无效)
                  │                 │
                  ▼                 ▼
          ┌──────────────┐   ┌──────────────┐
          │search_image  │   │ controller   │ ◄─── 重试判断
          └──────┬───────┘   └──────┬───────┘
                 │                  │
                 │                  ▼
                 │            (重试 < max)
                 │                  │
                 │                  └─────────┐
                 │                            │
                 ▼                            │
          ┌──────────────┐                   │
          │ controller   │ ◄─── 判断是否继续  │
          └──────┬───────┘                   │
                 │                            │
        ┌────────┴────────┐                  │
        │                 │                  │
   (未完成)           (已完成)               │
        │                 │                  │
        ▼                 ▼                  │
   [ writer ]         [ finalize ] ────────→ END
      ▲                                      
      │                                      
      └──────────────────────────────────────┘
```

### 关键节点说明

#### 1. `init_node` - 初始化
**作用**：解析大纲，计算需要生成的页数

**代码位置**：`content_graph.py` 约第 150-200 行
```python
def init_node(state: ContentState) -> Dict[str, Any]:
    outline_json = state["outline_json"]
    
    # 计算总页数
    slides_plan_num = 1  # 封面
    
    for item in outline_json:
        if item["type"] == "section":
            slides_plan_num += 1  # 章节过渡页
            slides_plan_num += len(item.get("points", []))  # 内容页
    
    return {
        "slides_plan_num": slides_plan_num,
        "current_slide_index": 0,
        "generated_slides": [],
        "retry_count": 0,
        "retry_count_map": {},
    }
```

**输出**：
- `slides_plan_num`: 计划生成的总页数
- `current_slide_index`: 当前页码（从0开始）
- `generated_slides`: 已生成的页面列表（初始为空）

---

#### 2. `writer_node` - 内容生成
**作用**：为当前页生成 JSON 格式的内容

**代码位置**：约第 210-280 行
```python
def writer_node(state: ContentState) -> Dict[str, Any]:
    current_index = state["current_slide_index"]
    outline_json = state["outline_json"]
    template_id = state.get("template_id", "default")
    
    # 确定当前页的类型和内容要求
    slide_info = get_slide_info_by_index(outline_json, current_index)
    
    # 构建 prompt
    prompt = f"""
    请为第 {current_index + 1} 页生成内容，类型：{slide_info['type']}
    
    要求：
    1. 输出 JSON 格式
    2. 包含 title, items 等字段
    3. 每个 item 包含 title 和 text
    """
    
    # 调用 LLM
    llm = create_chat_model(...)
    response = llm.invoke([HumanMessage(content=prompt)])
    
    return {
        "last_written_raw": response.content,
    }
```

**输出示例**（JSON字符串）：
```json
{
  "title": "智能辅导系统",
  "items": [
    {
      "title": "个性化学习路径",
      "text": "根据学生水平定制课程..."
    },
    {
      "title": "实时答疑",
      "text": "AI助手24小时在线..."
    }
  ]
}
```

---

#### 3. `checker_node` - 格式校验
**作用**：验证生成的内容是否为有效 JSON

**代码位置**：约第 285-320 行
```python
def checker_node(state: ContentState) -> Dict[str, Any]:
    last_written = state.get("last_written_raw", "")
    
    try:
        # 尝试提取 JSON（去除 markdown 代码块标记）
        json_str = extract_json_from_markdown(last_written)
        content_json = json.loads(json_str)
        
        # 验证必需字段
        if "title" not in content_json:
            raise ValueError("缺少 title 字段")
        
        return {
            "is_valid_json": True,
            "retry_count": 0,  # 成功后重置重试计数
        }
    
    except Exception as e:
        logger.error(f"JSON 校验失败: {e}")
        return {
            "is_valid_json": False,
        }
```

**输出**：
- `is_valid_json`: True/False
- `retry_count`: 重试次数（成功时重置）

---

#### 4. `should_retry` - 重试判断
**作用**：决定是否需要重新生成

**代码位置**：约第 325-345 行
```python
def should_retry(state: ContentState) -> Literal["retry", "continue"]:
    is_valid = state.get("is_valid_json", False)
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)
    
    if not is_valid and retry_count < max_retries:
        return "retry"  # 返回 writer 重新生成
    else:
        return "continue"  # 继续下一页或结束
```

---

#### 5. `search_image_node` - 图片搜索
**作用**：为内容页查找配图

**代码位置**：约第 350-390 行
```python
def search_image_node(state: ContentState) -> Dict[str, Any]:
    last_written = state.get("last_written_raw", "")
    content_json = json.loads(extract_json_from_markdown(last_written))
    
    # 根据标题搜索图片
    title = content_json.get("title", "")
    image_url = search_image(title)
    
    return {
        "last_image_url": image_url,
    }
```

---

#### 6. `controller_node` - 流程控制
**作用**：判断是否继续生成下一页

**代码位置**：约第 395-440 行
```python
def controller_node(state: ContentState) -> Dict[str, Any]:
    current_index = state["current_slide_index"]
    slides_plan_num = state["slides_plan_num"]
    last_written = state.get("last_written_raw", "")
    is_valid = state.get("is_valid_json", False)
    
    # 如果当前页有效，保存到 generated_slides
    if is_valid:
        content_json = json.loads(extract_json_from_markdown(last_written))
        generated_slides.append({
            "slide_index": current_index,
            "title": content_json.get("title", ""),
            "content": content_json,
            "image_url": state.get("last_image_url"),
            "is_valid": True,
        })
    
    # 移动到下一页
    next_index = current_index + 1
    
    return {
        "current_slide_index": next_index,
        "generated_slides": generated_slides,
        "last_written_raw": None,  # 清空
    }
```

---

#### 7. `should_continue` - 结束判断
**作用**：判断是否所有页都已生成

**代码位置**：约第 445-455 行
```python
def should_continue(state: ContentState) -> Literal["writer", "finalize"]:
    current_index = state["current_slide_index"]
    slides_plan_num = state["slides_plan_num"]
    
    if current_index < slides_plan_num:
        return "writer"  # 继续生成
    else:
        return "finalize"  # 进入收尾
```

---

#### 8. `finalize_node` - 收尾
**作用**：标记完成，整理最终输出

**代码位置**：约第 460-480 行
```python
def finalize_node(state: ContentState) -> Dict[str, Any]:
    generated_slides = state["generated_slides"]
    
    logger.info(f"[Content] 生成完成，共 {len(generated_slides)} 页")
    
    return {
        "is_complete": True,
        "error_message": None,
    }
```

---

### 状态定义（ContentState）

**文件位置**：`state.py` 第 62-93 行

```python
class ContentState(TypedDict):
    # 输入
    outline_json: List[Dict[str, Any]]  # 大纲 JSON（来自 Outline Graph）
    template_id: str                    # 模板 ID
    metadata: Dict[str, Any]            # 元数据
    
    # 进度控制
    slides_plan_num: int                # 计划生成的总页数
    current_slide_index: int            # 当前处理的页码
    
    # 生成内容
    last_written_raw: Optional[str]     # 最后一次生成的原始文本
    is_valid_json: bool                 # 是否为有效 JSON
    
    # 重试控制
    retry_count: int                    # 当前页重试次数
    max_retries: int                    # 最大重试次数（默认3）
    retry_count_map: Dict[int, int]     # 每页的重试次数映射
    
    # 输出
    generated_slides: List[SlideContent]  # 已生成的页面列表
    
    # 状态标记
    is_complete: bool
    error_message: Optional[str]
```

**SlideContent 结构**（第 55-60 行）：
```python
class SlideContent(TypedDict):
    slide_index: int            # 页码
    title: str                  # 标题
    content: Dict[str, Any]     # 内容 JSON
    image_url: Optional[str]    # 配图 URL
    is_valid: bool              # 是否通过校验
```

---

## 🎭 阶段三：PPT Graph（完整流程编排）

### 文件位置
`backend/langgraph_agents/ppt_graph.py`

### 工作流程图
```
┌─────────────┐
│   START     │
└──────┬──────┘
       │
       ▼
┌──────────────┐
│ outline_step │ ◄─── 调用 Outline Graph
└──────┬───────┘
       │
       ▼
┌──────────────┐
│ content_step │ ◄─── 调用 Content Graph
└──────┬───────┘
       │
       ▼
┌──────────────┐
│  finalize    │ ◄─── 整合结果
└──────┬───────┘
       │
       ▼
    [ END ]
```

这是一个**线性编排图**，串联了前两个子图。

---

## 📊 完整数据流示例

### 用户输入
```json
{
  "topic": "人工智能的发展",
  "template_id": "template_1",
  "streaming": true
}
```

### 第一阶段输出（Outline Graph）
```json
{
  "outline_markdown": "# 人工智能的发展\n\n## 起源阶段\n- 图灵测试\n- 达特茅斯会议",
  "outline_json": [
    {"type": "title", "content": "人工智能的发展"},
    {"type": "section", "title": "起源阶段", "points": ["图灵测试", "达特茅斯会议"]}
  ]
}
```

### 第二阶段输出（Content Graph）
```json
{
  "generated_slides": [
    {
      "slide_index": 0,
      "title": "人工智能的发展",
      "content": {"type": "cover", "title": "人工智能的发展", "subtitle": "..."},
      "is_valid": true
    },
    {
      "slide_index": 1,
      "title": "起源阶段",
      "content": {"type": "transition", "title": "起源阶段"},
      "is_valid": true
    },
    {
      "slide_index": 2,
      "title": "图灵测试",
      "content": {
        "type": "content",
        "title": "图灵测试",
        "items": [
          {"title": "提出时间", "text": "1950年由艾伦·图灵提出"},
          {"title": "核心思想", "text": "机器能否模仿人类思维"}
        ]
      },
      "image_url": "https://example.com/turing.jpg",
      "is_valid": true
    }
  ]
}
```

---

## 🛠️ 关键技术点

### 1. 状态管理
- 使用 `TypedDict` 定义强类型状态
- 通过 `Annotated` 支持状态合并（如消息历史）

### 2. 条件路由
```python
graph.add_conditional_edges(
    "preprocess",
    should_search,  # 路由函数
    {
        "search": "search",
        "generate": "generate",
    }
)
```

### 3. 重试机制
- `retry_count`: 当前页重试次数
- `max_retries`: 最大重试次数（默认3次）
- `retry_count_map`: 记录每页的重试历史

### 4. 递归限制
在 `content_graph.py` 中设置：
```python
config = {"recursion_limit": 100}  # 支持100次循环
app.invoke(state, config=config)
```

---

## 🔌 API 接口总结

| 端点 | 方法 | 功能 | 对应 Graph |
|------|------|------|------------|
| `/api/outline` | POST | 生成大纲 | Outline Graph |
| `/api/content` | POST | 生成内容 | Content Graph |
| `/api/ppt` | POST | 完整流程 | PPT Graph |
| `/tools/aippt` | POST | 流式输出（前端用） | PPT Graph |
| `/templates` | GET | 获取模板列表 | - |

---

## 📝 下一步学习建议

1. **运行调试**：在 `main_api.py` 中添加日志，观察状态流转
2. **自定义节点**：修改 `writer_node` 的 prompt，看输出变化
3. **添加工具**：在 `tools.py` 中新增搜索源（如 Wikipedia）
4. **优化重试**：调整 `max_retries` 参数，观察失败处理

---

**总结**：
- **Outline Graph** = 主题 → 大纲（Markdown + JSON）
- **Content Graph** = 大纲 → 逐页内容（JSON + 图片）
- **PPT Graph** = 串联以上两步，输出完整 PPT 数据

每个 Graph 都是独立的状态机，通过节点函数和条件边组成工作流。
