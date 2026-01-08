#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
LangGraph 版本的内容生成 Agent

功能：
1. 接收大纲 JSON，逐页生成 PPT 内容
2. 使用图片搜索和知识库工具
3. 校验生成的 JSON 格式
4. 失败重试机制

对应原 ADK 版本: backend/slide_agent/slide_agent/

架构说明:
- 原 ADK 使用 SequentialAgent + LoopAgent + 多个子 Agent
- LangGraph 使用条件边实现同样的循环和控制流

Author: TrainPPTAgent Team
Date: 2026-01-07
"""

import os
import re
import json
import logging
from typing import Dict, Any, Literal, List, Optional

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, ToolMessage
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode

from .state import ContentState, SlideContent, create_initial_content_state
from .models import create_chat_model
from .tools import search_image, knowledge_base_search

# 内容生成阶段可用的工具列表
CONTENT_TOOLS = [knowledge_base_search]

logger = logging.getLogger(__name__)


# ==================== Prompt 定义 ====================

WRITER_SYSTEM_PROMPT = """你是一个专业的 PPT 内容撰写专家。根据大纲生成每一页 PPT 的详细内容。

## 核心任务：内容扩写

⚠️ **关键要求**：你收到的大纲要点都是精简的短句（5-10字），你必须将每个要点扩写为详细、专业、有信息量的描述（20-50字）。

**扩写示例：**
- 原始要点："教育信息化现状" (7字)
- 扩写后："当前我国教育信息化建设已进入深化应用阶段，数字化教学资源覆盖率达85%，但区域发展不均衡问题仍需关注" (48字)

## 输出格式要求

你必须输出严格的 JSON 格式，结构如下：

```json
{
    "slide_index": 1,
    "title": "页面标题",
    "content": {
        "type": "bullet_points",
        "items": [
            "这里是扩写后的详细内容，包含具体数据、案例或解释，不是简单复制原要点",
            "另一个扩写后的要点，补充了背景信息和专业见解，字数在20-50字之间",
            "第三个要点同样经过充分扩写，内容丰富且有价值"
        ]
    },
    "speaker_notes": "演讲者备注",
    "image_keyword": "用于搜索配图的英文关键词"
}
```

## 内容类型 (content.type)

- `bullet_points`: 要点列表
- `paragraph`: 段落文字
- `two_columns`: 两栏布局
- `chart`: 图表描述

## 注意事项

1. 输出必须是有效的 JSON
2. 不要添加 markdown 代码块标记
3. **重要：必须对每个要点进行扩写，每个要点扩展为 20-50 字的详细描述**
4. 不要只复制大纲中的简短要点，要补充具体内容、案例、数据等细节
5. image_keyword 使用英文，便于搜索配图

## 可用工具

你可以使用以下工具来丰富内容：

- `knowledge_base_search(query: str, top_k: int = 5)`: 从用户上传的知识库中搜索相关内容。
  - 如果用户提供了知识库，**请主动调用此工具**搜索与当前页面主题相关的内容
  - 将搜索到的内容整合到 PPT 中，让内容更加专业和有深度

## 工作流程

1. **首先**：如果可能，调用 `knowledge_base_search` 工具搜索与页面主题相关的内容
2. **然后**：根据搜索结果和大纲要点，生成详细的 PPT 内容 JSON
3. **最终**：输出有效的 JSON 格式
"""

WRITER_USER_PROMPT_TEMPLATE = """当前任务：生成第 {slide_index}/{total_slides} 页 PPT

## 页面信息

章节标题：{section_title}
要点：
{points}

## 步骤

1. **搜索知识库**（如果可用）：使用 `knowledge_base_search` 工具搜索与「{section_title}」相关的内容
2. **扩写内容**：根据搜索结果和大纲要点，扩写每个要点为 20-50 字的详细描述
3. **输出 JSON**：按照系统提示的格式输出有效的 JSON

## 重要要求

⚠️ **不要只复制上面的简短要点！**

你必须对每个要点进行充分扩写：
1. 每个要点扩展为 20-50 字的详细描述
2. 补充具体的解释、案例、数据或背景信息（优先使用知识库搜索结果）
3. 让内容更加丰富和专业

## 输出格式

当你完成搜索后，请输出符合要求的 JSON 内容（参考系统提示中的格式）。
"""


# ==================== 工具类节点 ====================

def extract_json_from_text(text: str) -> Optional[Dict[str, Any]]:
    """
    从文本中提取 JSON 对象
    支持处理被 markdown 代码块包裹的情况
    """
    # 移除 markdown 代码块标记
    text = text.strip()
    
    # 尝试匹配 ```json ... ``` 或 ``` ... ```
    json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
    if json_match:
        text = json_match.group(1)
    
    # 尝试直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    
    # 尝试找到 JSON 对象的起止位置
    start = text.find('{')
    end = text.rfind('}')
    
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass
    
    return None


def validate_slide_json(data: Dict[str, Any]) -> tuple[bool, str]:
    """
    验证 PPT 页面 JSON 格式
    
    Returns:
        (is_valid, error_message)
    """
    required_fields = ["slide_index", "title", "content"]
    
    for field in required_fields:
        if field not in data:
            return False, f"缺少必填字段: {field}"
    
    if not isinstance(data.get("content"), dict):
        return False, "content 必须是对象"
    
    content = data["content"]
    if "type" not in content:
        return False, "content 缺少 type 字段"
    
    valid_types = ["bullet_points", "paragraph", "two_columns", "chart"]
    if content["type"] not in valid_types:
        return False, f"无效的 content.type: {content['type']}"
    
    return True, ""


# ==================== 节点函数 ====================

def init_node(state: ContentState) -> Dict[str, Any]:
    """
    初始化节点
    - 设置初始状态
    - 准备第一页的生成
    """
    outline_json = state.get("outline_json", [])
    
    # 过滤出 section 类型（跳过 title）
    sections = [item for item in outline_json if item.get("type") == "section"]
    
    slides_plan_num = len(sections)
    
    logger.info(f"[Content] 初始化，计划生成 {slides_plan_num} 页 PPT")
    
    return {
        "slides_plan_num": slides_plan_num,
        "current_slide_index": 0,
        "retry_count": 0,
        "generated_slides": [],
        "retry_count_map": {},
    }


def writer_node(state: ContentState) -> Dict[str, Any]:
    """
    写作节点
    - 生成当前页的 PPT 内容
    - 支持工具调用（如知识库搜索）
    """
    outline_json = state.get("outline_json", [])
    current_index = state.get("current_slide_index", 0)
    slides_plan_num = state.get("slides_plan_num", 0)
    tool_messages = state.get("tool_messages", [])
    
    # 获取 sections
    sections = [item for item in outline_json if item.get("type") == "section"]
    
    if current_index >= len(sections):
        logger.warning(f"[Content] 索引越界: {current_index} >= {len(sections)}")
        return {"error_message": "页码索引越界"}
    
    current_section = sections[current_index]
    section_title = current_section.get("title", "")
    points = current_section.get("points", [])
    
    logger.info(f"[Content] 生成第 {current_index + 1}/{slides_plan_num} 页: {section_title}")
    
    # 构建 prompt
    points_text = "\n".join([f"- {p}" for p in points])
    user_prompt = WRITER_USER_PROMPT_TEMPLATE.format(
        slide_index=current_index + 1,
        total_slides=slides_plan_num,
        section_title=section_title,
        points=points_text,
    )
    
    try:
        # 创建模型并绑定工具
        provider = os.environ.get("MODEL_PROVIDER", "ali")
        model_name = os.environ.get("LLM_MODEL", "qwen-turbo-latest")
        llm = create_chat_model(model=model_name, provider=provider)
        
        # 绑定知识库搜索工具，使 LLM 可以主动调用
        llm_with_tools = llm.bind_tools(CONTENT_TOOLS)
        
        # 构建消息列表
        langchain_messages = [
            SystemMessage(content=WRITER_SYSTEM_PROMPT),
            HumanMessage(content=user_prompt),
        ]
        
        # 如果有之前的工具调用结果，追加到消息中
        if tool_messages:
            langchain_messages.extend(tool_messages)
        
        # 调用 LLM（可能返回工具调用请求或最终内容）
        response = llm_with_tools.invoke(langchain_messages)
        
        # 检查是否有工具调用
        if response.tool_calls:
            logger.info(f"[Content] LLM 请求调用工具: {[tc['name'] for tc in response.tool_calls]}")
            return {
                "pending_tool_calls": response.tool_calls,
                "last_ai_message": response,
                "messages": [
                    {"role": "system", "content": WRITER_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            }
        
        # 没有工具调用，直接获取内容
        raw_content = response.content
        
        logger.info(f"[Content] 生成完成，长度: {len(raw_content)}")
        
        return {
            "last_written_raw": raw_content,
            "pending_tool_calls": [],
            "tool_messages": [],  # 清空工具消息
            "messages": [
                {"role": "system", "content": WRITER_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
                {"role": "assistant", "content": raw_content},
            ],
        }
    
    except Exception as e:
        logger.error(f"[Content] 生成失败: {e}")
        return {
            "error_message": f"内容生成失败: {str(e)}",
            "last_written_raw": None,
            "pending_tool_calls": [],
        }


def tool_executor_node(state: ContentState) -> Dict[str, Any]:
    """
    工具执行节点
    - 执行 LLM 请求的工具调用
    - 将结果返回给 LLM
    """
    pending_tool_calls = state.get("pending_tool_calls", [])
    last_ai_message = state.get("last_ai_message")
    
    if not pending_tool_calls:
        logger.warning("[Content] 没有待执行的工具调用")
        return {}
    
    # 构建工具映射
    tool_map = {tool.name: tool for tool in CONTENT_TOOLS}
    
    tool_results = []
    
    for tool_call in pending_tool_calls:
        tool_name = tool_call["name"]
        tool_args = tool_call["args"]
        tool_id = tool_call.get("id", tool_name)
        
        logger.info(f"[Content] 执行工具: {tool_name}, 参数: {tool_args}")
        
        if tool_name in tool_map:
            try:
                result = tool_map[tool_name].invoke(tool_args)
                logger.info(f"[Content] 工具结果长度: {len(str(result))}")
            except Exception as e:
                logger.error(f"[Content] 工具执行失败: {e}")
                result = f"工具执行失败: {str(e)}"
        else:
            result = f"未知工具: {tool_name}"
        
        # 创建 ToolMessage
        tool_results.append(ToolMessage(
            content=str(result),
            tool_call_id=tool_id,
            name=tool_name,
        ))
    
    # 返回工具结果，准备让 writer_node 继续处理
    return {
        "tool_messages": [last_ai_message] + tool_results if last_ai_message else tool_results,
        "pending_tool_calls": [],  # 清空待处理的工具调用
    }


def checker_node(state: ContentState) -> Dict[str, Any]:
    """
    校验节点
    - 验证生成的内容是否为有效 JSON
    - 不调用 LLM，纯规则校验
    """
    raw_content = state.get("last_written_raw", "")
    current_index = state.get("current_slide_index", 0)
    
    logger.info(f"[Content] 校验第 {current_index + 1} 页内容")
    
    if not raw_content:
        return {
            "is_valid_json": False,
            "error_message": "生成内容为空",
        }
    
    # 尝试解析 JSON
    parsed = extract_json_from_text(raw_content)
    
    if parsed is None:
        logger.warning(f"[Content] JSON 解析失败")
        return {
            "is_valid_json": False,
            "error_message": "无法解析为 JSON",
        }
    
    # 验证结构
    is_valid, error_msg = validate_slide_json(parsed)
    
    if not is_valid:
        logger.warning(f"[Content] JSON 结构无效: {error_msg}")
        return {
            "is_valid_json": False,
            "error_message": error_msg,
        }
    
    logger.info(f"[Content] 校验通过")
    
    return {
        "is_valid_json": True,
        "error_message": None,
    }


def image_search_node(state: ContentState) -> Dict[str, Any]:
    """
    图片搜索节点
    - 为通过校验的页面搜索配图
    """
    raw_content = state.get("last_written_raw", "")
    current_index = state.get("current_slide_index", 0)
    
    logger.info(f"[Content] 为第 {current_index + 1} 页搜索配图")
    
    parsed = extract_json_from_text(raw_content)
    
    if not parsed:
        return {}
    
    # 获取图片关键词
    image_keyword = parsed.get("image_keyword", "")
    
    if not image_keyword:
        # 使用标题作为关键词
        image_keyword = parsed.get("title", "presentation")
    
    # 搜索图片
    try:
        image_url = search_image.invoke({"keyword": image_keyword})
        
        if image_url:
            logger.info(f"[Content] 找到配图: {image_url[:50]}...")
        else:
            logger.info(f"[Content] 未找到配图")
        
        return {"_image_url": image_url}
    
    except Exception as e:
        logger.error(f"[Content] 图片搜索失败: {e}")
        return {"_image_url": ""}


def controller_node(state: ContentState) -> Dict[str, Any]:
    """
    控制节点
    - 决定下一步操作：继续生成、重试、或结束
    - 更新页码和重试计数
    """
    current_index = state.get("current_slide_index", 0)
    slides_plan_num = state.get("slides_plan_num", 0)
    is_valid = state.get("is_valid_json", False)
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)
    retry_count_map = state.get("retry_count_map", {}).copy()
    generated_slides = state.get("generated_slides", []).copy()
    raw_content = state.get("last_written_raw", "")
    
    logger.info(f"[Content] 控制器 - 页码: {current_index + 1}/{slides_plan_num}, 有效: {is_valid}, 重试: {retry_count}")
    
    if is_valid:
        # 校验通过，保存结果并推进到下一页
        parsed = extract_json_from_text(raw_content)
        
        if parsed:
            slide_content = SlideContent(
                slide_index=current_index,
                title=parsed.get("title", ""),
                content=parsed,
                image_url=state.get("_image_url"),
                is_valid=True,
            )
            generated_slides.append(slide_content)
        
        # 推进页码
        new_index = current_index + 1
        
        logger.info(f"[Content] 保存第 {current_index + 1} 页，推进到第 {new_index + 1} 页")
        
        return {
            "current_slide_index": new_index,
            "retry_count": 0,
            "generated_slides": generated_slides,
            "is_valid_json": False,  # 重置
            "last_written_raw": None,
        }
    
    else:
        # 校验失败，判断是否重试
        new_retry_count = retry_count + 1
        retry_count_map[current_index] = new_retry_count
        
        if new_retry_count > max_retries:
            # 超过最大重试次数，跳过当前页
            logger.warning(f"[Content] 第 {current_index + 1} 页超过最大重试次数，跳过")
            
            # 添加一个空占位
            slide_content = SlideContent(
                slide_index=current_index,
                title=f"[生成失败] 第 {current_index + 1} 页",
                content={"type": "paragraph", "text": "内容生成失败"},
                image_url=None,
                is_valid=False,
            )
            generated_slides.append(slide_content)
            
            return {
                "current_slide_index": current_index + 1,
                "retry_count": 0,
                "retry_count_map": retry_count_map,
                "generated_slides": generated_slides,
            }
        
        else:
            # 重试
            logger.info(f"[Content] 第 {current_index + 1} 页重试 ({new_retry_count}/{max_retries})")
            
            return {
                "retry_count": new_retry_count,
                "retry_count_map": retry_count_map,
            }


def finalize_node(state: ContentState) -> Dict[str, Any]:
    """
    完成节点
    - 设置完成标记
    """
    generated_slides = state.get("generated_slides", [])
    slides_plan_num = state.get("slides_plan_num", 0)
    
    logger.info(f"[Content] 生成完成，共 {len(generated_slides)}/{slides_plan_num} 页")
    
    return {
        "is_complete": True,
    }


# ==================== 路由函数 ====================

def should_continue(state: ContentState) -> Literal["writer", "end"]:
    """
    判断是否继续生成
    """
    current_index = state.get("current_slide_index", 0)
    slides_plan_num = state.get("slides_plan_num", 0)
    
    if current_index >= slides_plan_num:
        logger.info(f"[Content] 所有页面生成完成")
        return "end"
    
    return "writer"


def check_result(state: ContentState) -> Literal["search_image", "retry"]:
    """
    检查校验结果，决定下一步
    """
    is_valid = state.get("is_valid_json", False)
    
    if is_valid:
        return "search_image"
    else:
        return "retry"


def should_call_tools(state: ContentState) -> Literal["tool_executor", "checker"]:
    """
    判断是否需要执行工具调用
    - 如果 LLM 返回了工具调用请求，先执行工具
    - 否则直接进入校验
    """
    pending_tool_calls = state.get("pending_tool_calls", [])
    
    if pending_tool_calls:
        logger.info(f"[Content] 需要执行 {len(pending_tool_calls)} 个工具调用")
        return "tool_executor"
    
    return "checker"


# ==================== 构建图 ====================

def create_content_graph():
    """
    创建内容生成图（支持 RAG 知识库工具调用）
    
    图结构:
    
    [init] --> [writer] --> (tools?) --> [tool_executor] --> [writer]
                  |                            
                  +-------> [checker] --> (valid?) --> [search_image] --> [controller] --> (continue?) --> [writer]
                                  |                                                              |
                                  +---> [controller] (retry) ------------------------------------+
                                                                                                 |
                                                                                           [finalize] --> END
    """
    # 创建状态图
    graph = StateGraph(ContentState)
    
    # 添加节点
    graph.add_node("init", init_node)
    graph.add_node("writer", writer_node)
    graph.add_node("tool_executor", tool_executor_node)  # 新增：工具执行节点
    graph.add_node("checker", checker_node)
    graph.add_node("search_image", image_search_node)
    graph.add_node("controller", controller_node)
    graph.add_node("finalize", finalize_node)
    
    # 设置入口
    graph.set_entry_point("init")
    
    # init -> writer（如果有页面要生成）
    graph.add_conditional_edges(
        "init",
        should_continue,
        {
            "writer": "writer",
            "end": "finalize",
        }
    )
    
    # writer -> (tools?) -> tool_executor or checker
    graph.add_conditional_edges(
        "writer",
        should_call_tools,
        {
            "tool_executor": "tool_executor",
            "checker": "checker",
        }
    )
    
    # tool_executor -> writer (继续生成，带上工具结果)
    graph.add_edge("tool_executor", "writer")
    
    # checker -> (valid?) -> search_image or controller(retry)
    graph.add_conditional_edges(
        "checker",
        check_result,
        {
            "search_image": "search_image",
            "retry": "controller",
        }
    )
    
    # search_image -> controller
    graph.add_edge("search_image", "controller")
    
    # controller -> (continue?) -> writer or finalize
    graph.add_conditional_edges(
        "controller",
        should_continue,
        {
            "writer": "writer",
            "end": "finalize",
        }
    )
    
    # finalize -> END
    graph.add_edge("finalize", END)
    
    # 编译图
    return graph.compile()


# ==================== 运行函数 ====================

async def run_content_agent(
    outline_json: List[Dict[str, Any]],
    template_id: str = "default",
    metadata: Dict[str, Any] = None,
    max_retries: int = 3,
    streaming: bool = True,
):
    """
    运行内容生成 Agent
    
    Args:
        outline_json: 大纲 JSON
        template_id: 模板 ID
        metadata: 元数据
        max_retries: 最大重试次数
        streaming: 是否流式输出
    
    Yields:
        生成过程中的事件
    """
    # 创建初始状态
    initial_state = create_initial_content_state(
        outline_json=outline_json,
        template_id=template_id,
        metadata=metadata,
        max_retries=max_retries,
    )
    
    # 创建图
    graph = create_content_graph()
    
    # 配置：增加递归限制
    config = {"recursion_limit": 100}
    
    # 运行
    if streaming:
        async for event in graph.astream(initial_state, config=config):
            yield event
    else:
        result = await graph.ainvoke(initial_state, config=config)
        yield result


def run_content_agent_sync(
    outline_json: List[Dict[str, Any]],
    template_id: str = "default",
    metadata: Dict[str, Any] = None,
    max_retries: int = 3,
) -> ContentState:
    """
    同步运行内容生成 Agent
    """
    initial_state = create_initial_content_state(
        outline_json=outline_json,
        template_id=template_id,
        metadata=metadata,
        max_retries=max_retries,
    )
    
    graph = create_content_graph()
    
    # 配置：增加递归限制
    config = {"recursion_limit": 100}
    result = graph.invoke(initial_state, config=config)
    
    return result


# ==================== 测试 ====================

if __name__ == "__main__":
    import asyncio
    
    logging.basicConfig(level=logging.INFO)
    
    # 测试大纲
    test_outline = [
        {"type": "title", "content": "人工智能简介"},
        {"type": "section", "title": "什么是人工智能", "points": ["定义", "发展历史", "主要分类"]},
        {"type": "section", "title": "AI 的应用场景", "points": ["医疗", "金融", "教育"]},
        {"type": "section", "title": "未来展望", "points": ["技术趋势", "挑战与机遇"]},
    ]
    
    async def test():
        print("开始测试内容生成...")
        print("-" * 50)
        
        async for event in run_content_agent(test_outline):
            node_name = list(event.keys())[0] if event else "unknown"
            print(f"Event: {node_name}")
        
        print("-" * 50)
        print("完成!")
    
    asyncio.run(test())
