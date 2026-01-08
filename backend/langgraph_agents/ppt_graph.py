#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
LangGraph 版本的完整 PPT 生成图

将大纲生成和内容生成组合成完整的工作流

Author: TrainPPTAgent Team
Date: 2026-01-07
"""

import os
import logging
from typing import Dict, Any, List, Literal

from langgraph.graph import StateGraph, END

from .state import PPTState, create_initial_ppt_state
from .outline_graph import (
    preprocess_node as outline_preprocess,
    search_node as outline_search,
    generate_node as outline_generate,
    parse_node as outline_parse,
    should_search,
)
from .content_graph import (
    init_node as content_init,
    writer_node as content_writer,
    checker_node as content_checker,
    image_search_node as content_image_search,
    controller_node as content_controller,
    should_continue,
    check_result,
)

logger = logging.getLogger(__name__)


# ==================== 适配节点（将子图状态映射到主状态） ====================

def outline_preprocess_adapter(state: PPTState) -> Dict[str, Any]:
    """适配器：将 PPTState 转换为 OutlineState 格式"""
    from .state import OutlineState
    
    # 调用原始节点
    outline_state = {
        "topic": state["topic"],
        "metadata": state["metadata"],
        "messages": state.get("messages", []),
        "search_results": [],
    }
    
    result = outline_preprocess(outline_state)
    
    return result


def outline_search_adapter(state: PPTState) -> Dict[str, Any]:
    """适配器：搜索节点"""
    outline_state = {
        "topic": state["topic"],
        "metadata": state["metadata"],
        "messages": state.get("messages", []),
        "search_results": state.get("search_results", []),
    }
    
    result = outline_search(outline_state)
    
    return result


def outline_generate_adapter(state: PPTState) -> Dict[str, Any]:
    """适配器：生成大纲节点"""
    outline_state = {
        "topic": state["topic"],
        "metadata": state["metadata"],
        "messages": state.get("messages", []),
        "search_results": state.get("search_results", []),
    }
    
    result = outline_generate(outline_state)
    
    return result


def outline_parse_adapter(state: PPTState) -> Dict[str, Any]:
    """适配器：解析大纲节点"""
    outline_state = {
        "outline_markdown": state.get("outline_markdown", ""),
    }
    
    result = outline_parse(outline_state)
    
    # 映射结果
    return {
        "outline_json": result.get("outline_json", []),
        "outline_complete": result.get("is_complete", True),
    }


def content_init_adapter(state: PPTState) -> Dict[str, Any]:
    """适配器：内容初始化节点"""
    content_state = {
        "outline_json": state.get("outline_json", []),
    }
    
    result = content_init(content_state)
    
    return result


def content_writer_adapter(state: PPTState) -> Dict[str, Any]:
    """适配器：内容写作节点"""
    content_state = {
        "outline_json": state.get("outline_json", []),
        "current_slide_index": state.get("current_slide_index", 0),
        "slides_plan_num": state.get("slides_plan_num", 0),
        "messages": state.get("messages", []),
    }
    
    result = content_writer(content_state)
    
    return result


def content_checker_adapter(state: PPTState) -> Dict[str, Any]:
    """适配器：校验节点"""
    content_state = {
        "last_written_raw": state.get("last_written_raw"),
        "current_slide_index": state.get("current_slide_index", 0),
    }
    
    result = content_checker(content_state)
    
    return result


def content_image_search_adapter(state: PPTState) -> Dict[str, Any]:
    """适配器：图片搜索节点"""
    content_state = {
        "last_written_raw": state.get("last_written_raw"),
        "current_slide_index": state.get("current_slide_index", 0),
    }
    
    result = content_image_search(content_state)
    
    return result


def content_controller_adapter(state: PPTState) -> Dict[str, Any]:
    """适配器：控制节点"""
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


def finalize_node(state: PPTState) -> Dict[str, Any]:
    """完成节点"""
    generated_slides = state.get("generated_slides", [])
    
    logger.info(f"[PPT] 生成完成，共 {len(generated_slides)} 页")
    
    return {
        "content_complete": True,
        "is_complete": True,
    }


# ==================== 路由函数 ====================

def outline_should_search(state: PPTState) -> Literal["outline_search", "outline_generate"]:
    """决定是否需要搜索"""
    topic = state.get("topic", "")
    
    if len(topic) < 200:
        return "outline_search"
    return "outline_generate"


def content_should_continue(state: PPTState) -> Literal["content_writer", "finalize"]:
    """决定是否继续生成内容"""
    current_index = state.get("current_slide_index", 0)
    slides_plan_num = state.get("slides_plan_num", 0)
    
    if current_index >= slides_plan_num:
        return "finalize"
    return "content_writer"


def content_check_result(state: PPTState) -> Literal["content_image_search", "content_controller"]:
    """检查校验结果"""
    is_valid = state.get("is_valid_json", False)
    
    if is_valid:
        return "content_image_search"
    return "content_controller"


# ==================== 构建完整图 ====================

def create_ppt_graph():
    """
    创建完整的 PPT 生成图
    
    图结构:
    
    ┌─────────────────────────────────────────────────────────────────────┐
    │                          大纲生成阶段                                │
    ├─────────────────────────────────────────────────────────────────────┤
    │                                                                     │
    │  [outline_preprocess] --> (search?) --> [outline_search]            │
    │           │                                   │                     │
    │           +-----------> [outline_generate] <--+                     │
    │                               │                                     │
    │                        [outline_parse]                              │
    │                               │                                     │
    ├─────────────────────────────────────────────────────────────────────┤
    │                          内容生成阶段                                │
    ├─────────────────────────────────────────────────────────────────────┤
    │                               │                                     │
    │                        [content_init]                               │
    │                               │                                     │
    │  ┌─────────────────> [content_writer]                               │
    │  │                           │                                      │
    │  │                    [content_checker]                             │
    │  │                      /         \                                 │
    │  │           (valid)   /           \   (invalid)                    │
    │  │                    /             \                               │
    │  │   [content_image_search]    [content_controller]                 │
    │  │            │                      │                              │
    │  │            +-------> [content_controller]                        │
    │  │                           │                                      │
    │  │                    (continue?)                                   │
    │  │                      /      \                                    │
    │  +─────────────────────+        +──> [finalize] ──> END            │
    │                                                                     │
    └─────────────────────────────────────────────────────────────────────┘
    """
    graph = StateGraph(PPTState)
    
    # ========== 大纲生成阶段 ==========
    graph.add_node("outline_preprocess", outline_preprocess_adapter)
    graph.add_node("outline_search", outline_search_adapter)
    graph.add_node("outline_generate", outline_generate_adapter)
    graph.add_node("outline_parse", outline_parse_adapter)
    
    # ========== 内容生成阶段 ==========
    graph.add_node("content_init", content_init_adapter)
    graph.add_node("content_writer", content_writer_adapter)
    graph.add_node("content_checker", content_checker_adapter)
    graph.add_node("content_image_search", content_image_search_adapter)
    graph.add_node("content_controller", content_controller_adapter)
    graph.add_node("finalize", finalize_node)
    
    # ========== 边定义 ==========
    
    # 入口
    graph.set_entry_point("outline_preprocess")
    
    # 大纲阶段
    graph.add_conditional_edges(
        "outline_preprocess",
        outline_should_search,
        {
            "outline_search": "outline_search",
            "outline_generate": "outline_generate",
        }
    )
    graph.add_edge("outline_search", "outline_generate")
    graph.add_edge("outline_generate", "outline_parse")
    
    # 大纲 -> 内容
    graph.add_edge("outline_parse", "content_init")
    
    # 内容阶段
    graph.add_conditional_edges(
        "content_init",
        content_should_continue,
        {
            "content_writer": "content_writer",
            "finalize": "finalize",
        }
    )
    
    graph.add_edge("content_writer", "content_checker")
    
    graph.add_conditional_edges(
        "content_checker",
        content_check_result,
        {
            "content_image_search": "content_image_search",
            "content_controller": "content_controller",
        }
    )
    
    graph.add_edge("content_image_search", "content_controller")
    
    graph.add_conditional_edges(
        "content_controller",
        content_should_continue,
        {
            "content_writer": "content_writer",
            "finalize": "finalize",
        }
    )
    
    graph.add_edge("finalize", END)
    
    return graph.compile()


# ==================== 运行函数 ====================

async def run_ppt_agent(
    topic: str,
    template_id: str = "default",
    session_id: str = None,
    user_id: str = "default",
    metadata: Dict[str, Any] = None,
    max_retries: int = 3,
    streaming: bool = True,
):
    """
    运行完整的 PPT 生成 Agent
    
    Args:
        topic: PPT 主题
        template_id: 模板 ID
        session_id: 会话 ID
        user_id: 用户 ID
        metadata: 元数据
        max_retries: 最大重试次数
        streaming: 是否流式输出
    
    Yields:
        生成过程中的事件
    """
    import uuid
    
    if session_id is None:
        session_id = str(uuid.uuid4())
    
    # 创建初始状态
    initial_state = create_initial_ppt_state(
        topic=topic,
        template_id=template_id,
        session_id=session_id,
        user_id=user_id,
        metadata=metadata,
        max_retries=max_retries,
    )
    
    # 创建图
    graph = create_ppt_graph()
    
    # 运行
    if streaming:
        async for event in graph.astream(initial_state):
            yield event
    else:
        result = await graph.ainvoke(initial_state)
        yield result


def run_ppt_agent_sync(
    topic: str,
    template_id: str = "default",
    session_id: str = None,
    user_id: str = "default",
    metadata: Dict[str, Any] = None,
    max_retries: int = 3,
) -> PPTState:
    """
    同步运行完整的 PPT 生成 Agent
    """
    import uuid
    
    if session_id is None:
        session_id = str(uuid.uuid4())
    
    initial_state = create_initial_ppt_state(
        topic=topic,
        template_id=template_id,
        session_id=session_id,
        user_id=user_id,
        metadata=metadata,
        max_retries=max_retries,
    )
    
    graph = create_ppt_graph()
    result = graph.invoke(initial_state)
    
    return result


# ==================== 可视化 ====================

def get_graph_mermaid() -> str:
    """获取图的 Mermaid 可视化代码"""
    graph = create_ppt_graph()
    return graph.get_graph().draw_mermaid()


def save_graph_image(output_path: str = "ppt_graph.png"):
    """保存图的可视化图片"""
    try:
        graph = create_ppt_graph()
        graph.get_graph().draw_mermaid_png(output_path=output_path)
        logger.info(f"图已保存到: {output_path}")
    except Exception as e:
        logger.error(f"保存图片失败: {e}")


# ==================== 测试 ====================

if __name__ == "__main__":
    import asyncio
    
    logging.basicConfig(level=logging.INFO)
    
    async def test():
        topic = "人工智能在医疗领域的应用"
        
        print(f"主题: {topic}")
        print("=" * 60)
        
        async for event in run_ppt_agent(topic):
            node_name = list(event.keys())[0] if event else "unknown"
            print(f"[Event] {node_name}")
        
        print("=" * 60)
        print("完成!")
    
    asyncio.run(test())
