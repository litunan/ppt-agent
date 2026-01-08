#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
LangGraph 版本的大纲生成 Agent

功能：
1. 接收用户输入的 PPT 主题
2. 调用文档搜索工具获取相关资料
3. 生成结构化的 PPT 大纲（Markdown 格式）

对应原 ADK 版本: backend/simpleOutline/agent.py

Author: TrainPPTAgent Team
Date: 2026-01-07
"""

import os
import re
import json
import logging
from typing import Dict, Any, Literal

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode

from .state import OutlineState, create_initial_outline_state
from .models import create_chat_model
from .tools import OUTLINE_TOOLS, document_search_mock

logger = logging.getLogger(__name__)


# ==================== Prompt 定义 ====================

OUTLINE_SYSTEM_PROMPT = """你是一个专业的 PPT 大纲生成助手。根据用户提供的主题，生成一份结构完整、逻辑清晰的 PPT 大纲。

## 输出格式要求

请使用 Markdown 格式输出大纲，格式如下：

```markdown
# PPT 标题

## 第一章节标题
- 要点1
- 要点2
- 要点3

## 第二章节标题
- 要点1
- 要点2

...
```

## 注意事项

1. 大纲应包含 4-6 个主要章节
2. 每个章节包含 2-4 个要点
3. 内容应该有逻辑递进关系
4. 标题要简洁有力
5. 如果需要了解更多信息，可以使用搜索工具

## 可用工具

你可以使用 `document_search` 工具搜索相关资料来丰富内容。
"""

OUTLINE_SYSTEM_PROMPT_WITH_CONTENT = """你是一个专业的 PPT 大纲生成助手。用户已经提供了详细的内容，请根据这些内容生成 PPT 大纲。

## 输出格式要求

请使用 Markdown 格式输出大纲，格式如下：

```markdown
# PPT 标题

## 第一章节标题
- 要点1
- 要点2
- 要点3

## 第二章节标题
- 要点1
- 要点2

...
```

## 注意事项

1. 根据用户提供的内容提取关键信息
2. 大纲应包含 4-6 个主要章节
3. 保持内容的逻辑性和完整性
4. 不需要搜索，直接根据提供的内容生成

注意：用户已提供足够内容，无需使用搜索工具。
"""


# ==================== 节点函数 ====================

def should_search(state: OutlineState) -> Literal["search", "generate"]:
    """
    决定是否需要搜索
    如果用户提供的内容较短（<200字），则需要搜索
    """
    topic = state.get("topic", "")
    
    if len(topic) < 200:
        logger.info("[Outline] 内容较短，需要搜索补充")
        return "search"
    else:
        logger.info("[Outline] 内容充足，直接生成")
        return "generate"


def preprocess_node(state: OutlineState) -> Dict[str, Any]:
    """
    预处理节点
    - 初始化消息
    - 选择合适的 system prompt
    """
    topic = state["topic"]
    metadata = state.get("metadata", {})
    
    logger.info(f"[Outline] 预处理，主题长度: {len(topic)}")
    
    # 根据内容长度选择 prompt
    if len(topic) < 200:
        system_prompt = OUTLINE_SYSTEM_PROMPT
    else:
        system_prompt = OUTLINE_SYSTEM_PROMPT_WITH_CONTENT
    
    # 构建初始消息
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"请为以下主题生成 PPT 大纲：\n\n{topic}"}
    ]
    
    return {
        "messages": messages,
        "metadata": metadata,
    }


def search_node(state: OutlineState) -> Dict[str, Any]:
    """
    搜索节点
    - 调用文档搜索工具
    - 将搜索结果添加到消息中
    """
    topic = state["topic"]
    messages = state.get("messages", [])
    
    logger.info(f"[Outline] 执行搜索，主题: {topic[:50]}...")
    
    # 调用搜索工具（document_search 内部会根据配置决定使用 mock 还是真实搜索）
    try:
        from .tools import document_search
        search_result = document_search.invoke({"keyword": topic[:50]})
        
        search_results = [{"keyword": topic[:50], "content": search_result}]
        
        # 添加搜索结果到消息
        messages.append({
            "role": "assistant",
            "content": f"我搜索了相关资料，以下是找到的信息：\n\n{search_result}"
        })
        
        logger.info(f"[Outline] 搜索完成，结果长度: {len(search_result)}")
        
        return {
            "search_results": search_results,
            "messages": messages,
        }
    
    except Exception as e:
        logger.error(f"[Outline] 搜索失败: {e}")
        return {
            "search_results": [],
            "error_message": f"搜索失败: {str(e)}",
        }


def generate_node(state: OutlineState) -> Dict[str, Any]:
    """
    生成节点
    - 调用 LLM 生成大纲
    """
    messages = state.get("messages", [])
    search_results = state.get("search_results", [])
    
    logger.info("[Outline] 开始生成大纲")
    
    # 如果有搜索结果但还没添加到消息中，添加提示
    if search_results and not any("搜索" in str(m) for m in messages):
        search_content = "\n\n".join([r.get("content", "") for r in search_results])
        messages.append({
            "role": "user",
            "content": f"请参考以下搜索结果生成大纲：\n\n{search_content}"
        })
    
    try:
        # 创建模型
        provider = os.environ.get("MODEL_PROVIDER", "ali")
        model_name = os.environ.get("LLM_MODEL", "qwen-turbo-latest")
        llm = create_chat_model(model=model_name, provider=provider)
        
        # 转换消息格式
        langchain_messages = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                langchain_messages.append(SystemMessage(content=content))
            elif role == "user":
                langchain_messages.append(HumanMessage(content=content))
            elif role == "assistant":
                langchain_messages.append(AIMessage(content=content))
        
        # 调用 LLM
        response = llm.invoke(langchain_messages)
        outline_markdown = response.content
        
        logger.info(f"[Outline] 生成完成，大纲长度: {len(outline_markdown)}")
        
        # 添加到消息历史
        messages.append({
            "role": "assistant",
            "content": outline_markdown,
        })
        
        return {
            "outline_markdown": outline_markdown,
            "messages": messages,
        }
    
    except Exception as e:
        logger.error(f"[Outline] 生成失败: {e}")
        return {
            "error_message": f"大纲生成失败: {str(e)}",
        }


def parse_node(state: OutlineState) -> Dict[str, Any]:
    """
    解析节点
    - 将 Markdown 大纲解析为 JSON 结构
    """
    outline_markdown = state.get("outline_markdown", "")
    
    logger.info("[Outline] 解析大纲为 JSON")
    
    if not outline_markdown:
        return {
            "error_message": "大纲为空，无法解析",
            "is_complete": True,
        }
    
    try:
        outline_json = parse_markdown_to_json(outline_markdown)
        
        logger.info(f"[Outline] 解析完成，共 {len(outline_json)} 个章节")
        
        return {
            "outline_json": outline_json,
            "is_complete": True,
        }
    
    except Exception as e:
        logger.error(f"[Outline] 解析失败: {e}")
        return {
            "outline_json": [],
            "error_message": f"大纲解析失败: {str(e)}",
            "is_complete": True,
        }


def parse_markdown_to_json(markdown_text: str) -> list:
    """
    将 Markdown 大纲解析为 JSON 结构
    
    输入示例:
    ```
    # PPT 标题
    
    ## 第一章
    - 要点1
    - 要点2
    ```
    
    输出示例:
    [
        {"type": "title", "content": "PPT 标题"},
        {"type": "section", "title": "第一章", "points": ["要点1", "要点2"]}
    ]
    """
    lines = markdown_text.strip().split("\n")
    result = []
    current_section = None
    
    for line in lines:
        line = line.strip()
        
        if not line:
            continue
        
        # 一级标题 - PPT 总标题
        if line.startswith("# ") and not line.startswith("## "):
            title = line[2:].strip()
            result.append({
                "type": "title",
                "content": title,
            })
        
        # 二级标题 - 章节标题
        elif line.startswith("## "):
            if current_section:
                result.append(current_section)
            
            section_title = line[3:].strip()
            current_section = {
                "type": "section",
                "title": section_title,
                "points": [],
            }
        
        # 要点
        elif line.startswith("- ") or line.startswith("* "):
            point = line[2:].strip()
            if current_section:
                current_section["points"].append(point)
    
    # 添加最后一个章节
    if current_section:
        result.append(current_section)
    
    return result


# ==================== 构建图 ====================

def create_outline_graph():
    """
    创建大纲生成图
    
    图结构:
    
    [preprocess] --> (should_search?) --> [search] --> [generate] --> [parse] --> END
                              |                            ^
                              +----------------------------+
    """
    # 创建状态图
    graph = StateGraph(OutlineState)
    
    # 添加节点
    graph.add_node("preprocess", preprocess_node)
    graph.add_node("search", search_node)
    graph.add_node("generate", generate_node)
    graph.add_node("parse", parse_node)
    
    # 设置入口
    graph.set_entry_point("preprocess")
    
    # 添加条件边：预处理后决定是否搜索
    graph.add_conditional_edges(
        "preprocess",
        should_search,
        {
            "search": "search",
            "generate": "generate",
        }
    )
    
    # 搜索后进入生成
    graph.add_edge("search", "generate")
    
    # 生成后进入解析
    graph.add_edge("generate", "parse")
    
    # 解析后结束
    graph.add_edge("parse", END)
    
    # 编译图
    return graph.compile()


# ==================== 运行函数 ====================

async def run_outline_agent(
    topic: str,
    metadata: Dict[str, Any] = None,
    streaming: bool = True,
):
    """
    运行大纲生成 Agent
    
    Args:
        topic: PPT 主题
        metadata: 元数据
        streaming: 是否流式输出
    
    Yields:
        生成过程中的事件
    """
    # 创建初始状态
    initial_state = create_initial_outline_state(
        topic=topic,
        metadata=metadata,
    )
    
    # 创建图
    graph = create_outline_graph()
    
    # 运行
    if streaming:
        async for event in graph.astream(initial_state):
            yield event
    else:
        result = await graph.ainvoke(initial_state)
        yield result


def run_outline_agent_sync(
    topic: str,
    metadata: Dict[str, Any] = None,
) -> OutlineState:
    """
    同步运行大纲生成 Agent
    
    Args:
        topic: PPT 主题
        metadata: 元数据
    
    Returns:
        最终状态
    """
    # 创建初始状态
    initial_state = create_initial_outline_state(
        topic=topic,
        metadata=metadata,
    )
    
    # 创建图
    graph = create_outline_graph()
    
    # 同步运行
    result = graph.invoke(initial_state)
    
    return result


# ==================== 测试 ====================

if __name__ == "__main__":
    import asyncio
    
    logging.basicConfig(level=logging.INFO)
    
    # 设置环境变量（测试用）
    os.environ["USE_MOCK_TOOLS"] = "true"
    os.environ["MODEL_PROVIDER"] = "ali"
    os.environ["LLM_MODEL"] = "qwen-turbo-latest"
    
    async def test():
        topic = "人工智能在医疗领域的应用"
        
        print(f"主题: {topic}")
        print("-" * 50)
        
        async for event in run_outline_agent(topic):
            print(f"Event: {list(event.keys())}")
        
        print("-" * 50)
        print("完成!")
    
    asyncio.run(test())
