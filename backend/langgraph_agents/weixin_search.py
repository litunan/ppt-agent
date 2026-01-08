#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
微信公众号文章搜索模块

通过搜狗微信搜索获取微信公众号文章内容

工作流程：
1. 搜狗微信搜索 -> 获取文章列表和搜狗链接
2. 解析搜狗链接 -> 获取真实的微信文章 URL
3. 抓取文章内容 -> 提取正文

Author: TrainPPTAgent Team (基于原 simpleOutline/weixin_search.py)
Date: 2026-01-08
"""

import time
import logging
from typing import List, Dict
import requests
from lxml import html
from urllib.parse import quote

# 导入缓存工具
try:
    from .cache_utils import cache_decorator
except ImportError:
    # 如果作为主模块运行，使用绝对导入
    from cache_utils import cache_decorator

logger = logging.getLogger(__name__)


@cache_decorator
def sogou_weixin_search(query: str) -> List[Dict[str, str]]:
    """
    在搜狗微信搜索中搜索指定关键词并返回结果列表
    
    Args:
        query: 搜索关键词
    
    Returns:
        搜索结果列表，每项包含 title, link, publish_time
    """
    headers = {
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
        'Cache-Control': 'no-cache',
        'Connection': 'keep-alive',
        'Pragma': 'no-cache',
        'Referer': f'https://weixin.sogou.com/weixin?query={quote(query)}',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36 Edg/137.0.0.0',
    }

    params = {
        'type': '2',
        's_from': 'input',
        'query': query,
        'ie': 'utf8',
        '_sug_': 'n',
        '_sug_type_': '',
    }

    try:
        logger.info(f"[WeixinSearch] 搜狗搜索关键词: {query}")
        response = requests.get(
            'https://weixin.sogou.com/weixin',
            params=params,
            headers=headers,
            timeout=30
        )

        if response.status_code == 200:
            tree = html.fromstring(response.text)
            results = []

            # 提取文章标题和链接
            elements = tree.xpath("//a[contains(@id, 'sogou_vr_11002601_title_')]")
            # 提取发布时间
            publish_time = tree.xpath(
                "//li[contains(@id, 'sogou_vr_11002601_box_')]/div[@class='txt-box']/div[@class='s-p']/span[@class='s2']"
            )

            for element, time_elem in zip(elements, publish_time):
                title = element.text_content().strip()
                link = element.get('href')
                if link and not link.startswith('http'):
                    link = 'https://weixin.sogou.com' + link
                results.append({
                    'title': title,
                    'link': link,
                    'publish_time': time_elem.text_content().strip()
                })

            logger.info(f"[WeixinSearch] 找到 {len(results)} 篇文章")
            return results
        else:
            logger.warning(f"[WeixinSearch] 搜索失败，状态码: {response.status_code}")
            return []
    except Exception as e:
        logger.error(f"[WeixinSearch] 搜索异常: {e}")
        return []


@cache_decorator
def get_real_url(sogou_url: str) -> str:
    """
    从搜狗微信链接获取真实的微信公众号文章链接
    
    Args:
        sogou_url: 搜狗搜索结果中的链接
    
    Returns:
        真实的微信文章 URL
    """
    headers = {
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
        'Cache-Control': 'no-cache',
        'Connection': 'keep-alive',
        'Pragma': 'no-cache',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36 Edg/137.0.0.0',
        'Cookie': 'ABTEST=7|1750756616|v1; SUID=0A5BF4788E52A20B00000000685A6D08; IPLOC=CN1100; SUID=605BF4783954A20B00000000685A6D08; SUV=006817F578F45BFE685A6D0B913DA642; SNUID=B3E34CC0B8BF80F5737E3561B9B78454; ariaDefaultTheme=undefined',
    }

    try:
        response = requests.get(sogou_url, headers=headers, timeout=30)

        script_content = response.text
        start_index = script_content.find("url += '") + len("url += '")
        url_parts = []
        
        while True:
            part_start = script_content.find("url += '", start_index)
            if part_start == -1:
                break
            part_end = script_content.find("'", part_start + len("url += '"))
            part = script_content[part_start + len("url += '"):part_end]
            url_parts.append(part)
            start_index = part_end + 1

        full_url = ''.join(url_parts).replace("@", "")
        real_url = "https://mp." + full_url
        logger.debug(f"[WeixinSearch] 解析真实URL: {real_url}")
        return real_url
    except Exception as e:
        logger.error(f"[WeixinSearch] 获取真实URL失败: {e}")
        return ""


@cache_decorator
def get_article_content(real_url: str, referer: str) -> str:
    """
    获取微信公众号文章的正文内容
    
    Args:
        real_url: 真实的微信文章 URL
        referer: 请求来源（搜狗链接）
    
    Returns:
        文章正文内容
    """
    headers = {
        'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
        'cache-control': 'no-cache',
        'pragma': 'no-cache',
        'priority': 'u=0, i',
        'referer': referer,
        'sec-ch-ua': '"Microsoft Edge";v="137", "Chromium";v="137", "Not/A)Brand";v="24"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"Windows"',
        'sec-fetch-dest': 'document',
        'sec-fetch-mode': 'navigate',
        'sec-fetch-site': 'cross-site',
        'sec-fetch-user': '?1',
        'upgrade-insecure-requests': '1',
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36 Edg/137.0.0.0',
    }

    try:
        response = requests.get(real_url, headers=headers, timeout=30)
        tree = html.fromstring(response.text)
        
        # 提取正文内容
        content_elements = tree.xpath("//div[@id='js_content']//text()")
        cleaned_content = [text.strip() for text in content_elements if text.strip()]
        main_content = '\n'.join(cleaned_content)
        
        logger.debug(f"[WeixinSearch] 获取文章内容，长度: {len(main_content)}")
        return main_content
    except Exception as e:
        logger.error(f"[WeixinSearch] 获取文章内容失败: {e}")
        return f"获取文章内容失败: {str(e)}"


def get_wechat_articles(query: str, number: int = 3) -> List[Dict[str, str]]:
    """
    获取微信公众号文章（完整流程）
    
    Args:
        query: 搜索关键词
        number: 获取文章数量（默认3篇，避免内容过长）
    
    Returns:
        文章列表，每项包含 title, publish_time, real_url, content
    """
    start_time = time.time()
    
    # 1. 搜索文章列表
    results = sogou_weixin_search(query)
    if not results:
        logger.warning(f"[WeixinSearch] 没有搜索到 '{query}' 相关的文章")
        return []
    
    # 2. 获取前 N 篇文章
    articles = []
    results = results[:number]
    
    for idx, every_result in enumerate(results, 1):
        try:
            logger.info(f"[WeixinSearch] 正在获取第 {idx}/{len(results)} 篇文章: {every_result['title'][:30]}...")
            
            # 获取真实 URL
            sogou_link = every_result["link"]
            real_url = get_real_url(sogou_link)
            
            if not real_url:
                logger.warning(f"[WeixinSearch] 无法获取真实URL，跳过文章: {every_result['title']}")
                continue
            
            # 获取文章内容
            content = get_article_content(real_url, referer=sogou_link)
            
            article = {
                "title": every_result["title"],
                "publish_time": every_result["publish_time"],
                "real_url": real_url,
                "content": content[:2000] if len(content) > 2000 else content  # 截断过长内容
            }
            articles.append(article)
            
        except Exception as e:
            logger.error(f"[WeixinSearch] 处理文章失败: {e}")
            continue
    
    end_time = time.time()
    logger.info(f"[WeixinSearch] 关键词 '{query}' 搜索完成，获取到 {len(articles)} 篇文章，耗时 {end_time - start_time:.2f} 秒")
    
    return articles


def format_articles_for_llm(articles: List[Dict[str, str]]) -> str:
    """
    将文章列表格式化为适合 LLM 阅读的文本
    
    Args:
        articles: 文章列表
    
    Returns:
        格式化后的文本
    """
    if not articles:
        return "未找到相关文章"
    
    formatted_parts = []
    for i, article in enumerate(articles, 1):
        formatted_parts.append(f"""
【文章{i}】{article['title']}
发布时间: {article.get('publish_time', '未知')}
链接: {article.get('real_url', '')}

{article['content'][:1000]}...
""")
    
    return "\n\n".join(formatted_parts)


# ==================== 测试代码 ====================

if __name__ == '__main__':
    # 测试搜索
    logging.basicConfig(level=logging.INFO)
    
    query = "人工智能"
    articles = get_wechat_articles(query, number=2)
    
    if articles:
        print(f"\n找到 {len(articles)} 篇文章：\n")
        for idx, article in enumerate(articles, 1):
            print(f"{idx}. {article['title']}")
            print(f"   发布: {article['publish_time']}")
            print(f"   URL: {article['real_url']}")
            print(f"   内容预览: {article['content'][:100]}...\n")
    else:
        print("未找到文章")
