#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
LangGraph 状态定义模块

定义整个 PPT 生成工作流的状态结构，包括：
- OutlineState: 大纲生成状态
- ContentState: 内容生成状态
- PPTState: 完整 PPT 生成状态

Author: TrainPPTAgent Team
Date: 2026-01-07
"""

from typing import TypedDict, List, Optional, Dict, Any, Annotated
from operator import add


def merge_messages(left: List[Dict], right: List[Dict]) -> List[Dict]:
    """
    合并消息列表，支持清空操作
    如果 right 的第一条消息包含 __clear__ 标记，则清空历史
    """
    if right and len(right) > 0 and right[0].get("__clear__"):
        # 清空历史，只保留新消息（去掉 __clear__ 标记）
        return [msg for msg in right if not msg.get("__clear__")]
    return left + right


class OutlineState(TypedDict):
    """大纲生成 Agent 的状态"""
    
    # 用户输入
    topic: str  # PPT 主题
    
    # 元数据
    metadata: Dict[str, Any]  # 包含 session_id, user_id 等
    
    # 消息历史
    messages: Annotated[List[Dict[str, Any]], merge_messages]
    
    # 搜索结果
    search_results: List[Dict[str, Any]]  # 文档搜索结果
    
    # 输出
    outline_markdown: str  # 生成的大纲 Markdown
    outline_json: List[Dict[str, Any]]  # 解析后的 JSON 结构
    
    # 状态标记
    is_complete: bool  # 是否完成
    error_message: Optional[str]  # 错误信息


class SlideContent(TypedDict):
    """单页 PPT 内容结构"""
    slide_index: int  # 页码
    title: str  # 标题
    content: Dict[str, Any]  # 内容 JSON
    image_url: Optional[str]  # 配图 URL
    is_valid: bool  # 是否通过校验


class ContentState(TypedDict):
    """内容生成 Agent 的状态"""
    
    # 输入
    outline_json: List[Dict[str, Any]]  # 大纲 JSON
    template_id: str  # 模板 ID
    
    # 元数据
    metadata: Dict[str, Any]
    
    # 消息历史
    messages: Annotated[List[Dict[str, Any]], merge_messages]
    
    # 进度控制
    slides_plan_num: int  # 计划生成的页数
    current_slide_index: int  # 当前处理的页码
    
    # 生成内容
    last_written_raw: Optional[str]  # 最后一次生成的原始内容
    is_valid_json: bool  # 当前内容是否为有效 JSON
    
    # 工具调用支持 (RAG 知识库搜索)
    pending_tool_calls: List[Dict[str, Any]]  # 待执行的工具调用
    tool_messages: List[Any]  # 工具调用结果消息
    last_ai_message: Any  # 最后一次 AI 响应（可能包含工具调用）
    
    # 重试控制
    retry_count: int  # 当前页重试次数
    max_retries: int  # 最大重试次数
    retry_count_map: Dict[int, int]  # 每页的重试次数映射
    
    # 输出
    generated_slides: List[SlideContent]  # 已生成的 PPT 页
    
    # 状态标记
    is_complete: bool
    error_message: Optional[str]


class PPTState(TypedDict):
    """完整 PPT 生成工作流的状态"""
    
    # 用户输入
    topic: str
    template_id: str
    
    # 元数据
    metadata: Dict[str, Any]
    session_id: str
    user_id: str
    
    # 消息历史（用于对话）
    messages: Annotated[List[Dict[str, Any]], merge_messages]
    
    # 大纲阶段
    search_results: List[Dict[str, Any]]
    outline_markdown: str
    outline_json: List[Dict[str, Any]]
    outline_complete: bool
    
    # 内容生成阶段
    slides_plan_num: int
    current_slide_index: int
    last_written_raw: Optional[str]
    is_valid_json: bool
    retry_count: int
    max_retries: int
    retry_count_map: Dict[int, int]
    generated_slides: List[SlideContent]
    content_complete: bool
    
    # 全局状态
    is_complete: bool
    error_message: Optional[str]
    
    # 流式输出缓冲
    stream_buffer: List[str]


def create_initial_outline_state(
    topic: str,
    metadata: Optional[Dict[str, Any]] = None
) -> OutlineState:
    """创建初始大纲状态"""
    return OutlineState(
        topic=topic,
        metadata=metadata or {},
        messages=[],
        search_results=[],
        outline_markdown="",
        outline_json=[],
        is_complete=False,
        error_message=None,
    )


def create_initial_content_state(
    outline_json: List[Dict[str, Any]],
    template_id: str,
    metadata: Optional[Dict[str, Any]] = None,
    max_retries: int = 3,
) -> ContentState:
    """创建初始内容生成状态"""
    return ContentState(
        outline_json=outline_json,
        template_id=template_id,
        metadata=metadata or {},
        messages=[],
        slides_plan_num=len(outline_json),
        current_slide_index=0,
        last_written_raw=None,
        is_valid_json=False,
        pending_tool_calls=[],
        tool_messages=[],
        last_ai_message=None,
        retry_count=0,
        max_retries=max_retries,
        retry_count_map={},
        generated_slides=[],
        is_complete=False,
        error_message=None,
    )


def create_initial_ppt_state(
    topic: str,
    template_id: str,
    session_id: str,
    user_id: str = "default",
    metadata: Optional[Dict[str, Any]] = None,
    max_retries: int = 3,
) -> PPTState:
    """创建初始 PPT 生成状态"""
    return PPTState(
        topic=topic,
        template_id=template_id,
        metadata=metadata or {},
        session_id=session_id,
        user_id=user_id,
        messages=[],
        search_results=[],
        outline_markdown="",
        outline_json=[],
        outline_complete=False,
        slides_plan_num=0,
        current_slide_index=0,
        last_written_raw=None,
        is_valid_json=False,
        retry_count=0,
        max_retries=max_retries,
        retry_count_map={},
        generated_slides=[],
        content_complete=False,
        is_complete=False,
        error_message=None,
        stream_buffer=[],
    )
