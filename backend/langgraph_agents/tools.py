#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
LangGraph 版本的工具定义

包含：
- DocumentSearch: 微信文章搜索
- SearchImage: Pexels 图片搜索
- KnowledgeBaseSearch: 知识库搜索

Author: TrainPPTAgent Team
Date: 2026-01-07
"""

import os
import logging
import httpx
from typing import Optional, List, Dict, Any

from langchain_core.tools import tool

logger = logging.getLogger(__name__)

# 导入微信搜索模块
try:
    from .weixin_search import get_wechat_articles, format_articles_for_llm
    WEIXIN_SEARCH_AVAILABLE = True
except ImportError:
    logger.warning("[Tools] 微信搜索模块导入失败，将使用 mock 数据")
    WEIXIN_SEARCH_AVAILABLE = False


# ==================== 文档搜索工具 ====================

@tool
def document_search(keyword: str) -> str:
    """
    根据关键词搜索微信公众号文章，获取相关资料用于 PPT 内容生成。
    
    Args:
        keyword: 搜索的关键词，应该与 PPT 主题相关
    
    Returns:
        搜索到的文章内容摘要，包含标题、内容片段等
    """
    logger.info(f"[DocumentSearch] 搜索关键词: {keyword}")
    
    # 检查是否使用 mock 模式
    use_mock = os.environ.get("USE_MOCK_TOOLS", "true").lower() == "true"
    
    if use_mock:
        # 使用 mock 数据
        return _mock_search_result(keyword)
    
    try:
        # 尝试调用微信搜索服务（独立实现，不依赖 ADK）
        search_result = _real_weixin_search(keyword)
        
        if not search_result:
            return f"未找到与 '{keyword}' 相关的文章"
        
        return search_result
    
    except Exception as e:
        logger.error(f"[DocumentSearch] 搜索失败: {e}")
        # 搜索失败时返回 mock 数据，保证流程继续
        logger.info("[DocumentSearch] 使用 mock 数据作为备选")
        return _mock_search_result(keyword)


def _mock_search_result(keyword: str) -> str:
    """生成 mock 搜索结果"""
    return f"""
【文章1】{keyword}的发展现状
{keyword}是当前社会关注的重要话题。近年来，随着技术的发展和应用场景的拓展，
{keyword}领域取得了显著进展。专家指出，未来五年将是{keyword}发展的关键时期。

【文章2】如何理解{keyword}
{keyword}的核心概念包括多个方面。首先，需要了解其基本原理；
其次，要掌握实际应用方法；最后，还需关注最新发展趋势。

【文章3】{keyword}最新研究进展
根据最新研究报告，{keyword}在多个领域展现出巨大潜力。
研究人员正在探索更多创新应用，预计将带来革命性变化。
"""


def _real_weixin_search(keyword: str, max_results: int = 3) -> str:
    """
    真实的微信搜索实现
    
    直接调用搜狗微信搜索获取文章
    
    Args:
        keyword: 搜索关键词
        max_results: 最大结果数（默认3篇，避免内容过长）
    
    Returns:
        格式化的搜索结果文本
    """
    if not WEIXIN_SEARCH_AVAILABLE:
        logger.warning("[DocumentSearch] 微信搜索模块不可用")
        return ""
    
    try:
        # 调用微信搜索
        articles = get_wechat_articles(keyword, number=max_results)
        
        if not articles:
            logger.warning(f"[DocumentSearch] 未找到关键词 '{keyword}' 的相关文章")
            return ""
        
        # 格式化为 LLM 可读文本
        formatted_result = format_articles_for_llm(articles)
        
        logger.info(f"[DocumentSearch] 成功获取 {len(articles)} 篇文章")
        return formatted_result
    
    except Exception as e:
        logger.error(f"[DocumentSearch] 微信搜索失败: {e}")
        return ""


@tool
def document_search_mock(keyword: str) -> str:
    """
    模拟文档搜索（用于测试）
    
    Args:
        keyword: 搜索关键词
    
    Returns:
        模拟的搜索结果
    """
    logger.info(f"[DocumentSearch Mock] 搜索关键词: {keyword}")
    
    return f"""
【文章1】{keyword}的发展现状
{keyword}是当前社会关注的重要话题。近年来，随着技术的发展和应用场景的拓展，
{keyword}领域取得了显著进展。专家指出，未来五年将是{keyword}发展的关键时期。

【文章2】如何理解{keyword}
{keyword}的核心概念包括多个方面。首先，需要了解其基本原理；
其次，要掌握实际应用方法；最后，还需关注最新发展趋势。

【文章3】{keyword}最新研究进展
根据最新研究报告，{keyword}在多个领域展现出巨大潜力。
研究人员正在探索更多创新应用，预计将带来革命性变化。
"""


# ==================== 图片搜索工具 ====================

@tool
def search_image(keyword: str) -> str:
    """
    根据关键词搜索配图，返回图片 URL。用于为 PPT 页面配图。
    
    Args:
        keyword: 图片搜索关键词，建议使用英文
    
    Returns:
        图片 URL 或错误信息
    """
    logger.info(f"[SearchImage] 搜索关键词: {keyword}")
    
    pexels_api_key = os.environ.get("PEXELS_API_KEY")
    
    if not pexels_api_key:
        logger.warning("PEXELS_API_KEY 未设置，返回空结果")
        return ""
    
    try:
        headers = {"Authorization": pexels_api_key}
        url = f"https://api.pexels.com/v1/search?query={keyword}&per_page=1"
        
        with httpx.Client(timeout=10) as client:
            response = client.get(url, headers=headers)
            response.raise_for_status()
            data = response.json()
        
        photos = data.get("photos", [])
        if photos:
            image_url = photos[0].get("src", {}).get("large", "")
            logger.info(f"[SearchImage] 找到图片: {image_url}")
            return image_url
        
        return ""
    
    except Exception as e:
        logger.error(f"[SearchImage] 搜索失败: {e}")
        return ""


# ==================== 知识库搜索工具 ====================

@tool
def knowledge_base_search(
    query: str,
    top_k: int = 5,
) -> str:
    """
    从用户上传的知识库中搜索相关内容。支持 PDF、Word、PPT 等文档。
    
    Args:
        query: 搜索查询内容
        top_k: 返回结果数量，默认 5
    
    Returns:
        知识库中的相关内容片段
    """
    logger.info(f"[KnowledgeBaseSearch] 查询: {query}, top_k: {top_k}")
    
    # 知识库服务地址
    kb_service_url = os.environ.get("KNOWLEDGE_BASE_URL", "http://127.0.0.1:9100")
    
    try:
        with httpx.Client(timeout=30) as client:
            response = client.post(
                f"{kb_service_url}/search",
                json={"query": query, "top_k": top_k}
            )
            response.raise_for_status()
            data = response.json()
        
        results = data.get("results", [])
        
        if not results:
            return "知识库中未找到相关内容"
        
        # 格式化输出
        result_parts = []
        for i, item in enumerate(results, 1):
            content = item.get("content", "")
            source = item.get("source", "未知来源")
            result_parts.append(f"【片段{i}】来源: {source}\n{content}\n")
        
        return "\n".join(result_parts)
    
    except httpx.ConnectError:
        logger.warning("知识库服务未启动")
        return "知识库服务暂不可用"
    except Exception as e:
        logger.error(f"[KnowledgeBaseSearch] 搜索失败: {e}")
        return f"知识库搜索失败: {str(e)}"


# ==================== 工具列表 ====================

# 大纲生成阶段使用的工具
OUTLINE_TOOLS = [document_search]

# 内容生成阶段使用的工具
CONTENT_TOOLS = [search_image, knowledge_base_search]

# 全部工具
ALL_TOOLS = [document_search, search_image, knowledge_base_search]

# 测试用工具（mock 版本）
MOCK_TOOLS = [document_search_mock]
