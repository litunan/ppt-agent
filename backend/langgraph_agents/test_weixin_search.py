#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试微信搜索功能

运行方式：
    python test_weixin_search.py

Author: TrainPPTAgent Team
Date: 2026-01-08
"""

import sys
import logging
from pathlib import Path

# 添加当前目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def test_weixin_search():
    """测试微信搜索功能"""
    from weixin_search import get_wechat_articles, format_articles_for_llm
    
    print("=" * 60)
    print("测试微信搜索功能")
    print("=" * 60)
    
    # 测试关键词
    query = "人工智能"
    number = 2
    
    print(f"\n搜索关键词: {query}")
    print(f"获取数量: {number} 篇\n")
    
    try:
        # 执行搜索
        articles = get_wechat_articles(query, number=number)
        
        if not articles:
            print("❌ 未找到文章")
            return False
        
        print(f"✅ 成功获取 {len(articles)} 篇文章\n")
        
        # 显示文章列表
        for idx, article in enumerate(articles, 1):
            print(f"【文章{idx}】")
            print(f"  标题: {article['title']}")
            print(f"  发布: {article.get('publish_time', '未知')}")
            print(f"  URL: {article.get('real_url', '')}")
            print(f"  内容长度: {len(article.get('content', ''))} 字")
            print(f"  预览: {article.get('content', '')[:100]}...\n")
        
        # 测试格式化
        print("=" * 60)
        print("格式化后的文本（供 LLM 使用）:")
        print("=" * 60)
        formatted = format_articles_for_llm(articles)
        print(formatted[:500])
        print("...")
        
        return True
    
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_document_search_tool():
    """测试 document_search 工具"""
    from tools import document_search
    import os
    
    print("\n" + "=" * 60)
    print("测试 document_search 工具")
    print("=" * 60)
    
    # 设置环境变量（使用真实搜索）
    os.environ["USE_MOCK_TOOLS"] = "false"
    
    keyword = "量子计算"
    print(f"\n搜索关键词: {keyword}\n")
    
    try:
        # 调用工具
        result = document_search.invoke({"keyword": keyword})
        
        print(f"✅ 搜索成功")
        print(f"结果长度: {len(result)} 字\n")
        print("结果预览:")
        print("-" * 60)
        print(result[:800])
        print("...")
        
        return True
    
    except Exception as e:
        print(f"❌ 工具调用失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """主函数"""
    print("\n🚀 开始测试\n")
    
    # 测试1: 微信搜索基础功能
    test1_passed = test_weixin_search()
    
    # 测试2: document_search 工具
    test2_passed = test_document_search_tool()
    
    # 总结
    print("\n" + "=" * 60)
    print("测试总结")
    print("=" * 60)
    print(f"微信搜索基础功能: {'✅ 通过' if test1_passed else '❌ 失败'}")
    print(f"document_search 工具: {'✅ 通过' if test2_passed else '❌ 失败'}")
    
    if test1_passed and test2_passed:
        print("\n🎉 所有测试通过！")
        return 0
    else:
        print("\n⚠️ 部分测试失败，请检查配置")
        return 1


if __name__ == '__main__':
    exit(main())
