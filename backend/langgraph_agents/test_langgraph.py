#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
LangGraph PPT Agent 测试脚本

测试内容：
1. 模型连接测试
2. 大纲生成测试
3. 内容生成测试
4. 完整 PPT 生成测试

Author: TrainPPTAgent Team
Date: 2026-01-07
"""

import os
import sys
import asyncio
import logging

# 添加项目根目录到 path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from dotenv import load_dotenv

# 加载环境变量
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), '.env'))

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def print_separator(title: str):
    """打印分隔线"""
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60 + "\n")


def test_env():
    """测试环境变量"""
    print_separator("1. 环境变量检查")
    
    required_vars = ["MODEL_PROVIDER", "LLM_MODEL", "ALI_API_KEY"]
    
    for var in required_vars:
        value = os.environ.get(var, "")
        if value:
            # 隐藏敏感信息
            display_value = value[:10] + "..." if "KEY" in var else value
            print(f"  ✅ {var}: {display_value}")
        else:
            print(f"  ❌ {var}: 未设置")
            return False
    
    return True


def test_model_connection():
    """测试模型连接"""
    print_separator("2. 模型连接测试")
    
    try:
        from backend.langgraph_agents.models import create_chat_model
        
        provider = os.environ.get("MODEL_PROVIDER", "ali")
        model_name = os.environ.get("LLM_MODEL", "qwen-turbo-latest")
        
        print(f"  Provider: {provider}")
        print(f"  Model: {model_name}")
        
        llm = create_chat_model(model=model_name, provider=provider, streaming=False)
        
        # 简单测试
        from langchain_core.messages import HumanMessage
        response = llm.invoke([HumanMessage(content="请回复'测试成功'")])
        
        print(f"  响应: {response.content[:50]}...")
        print("  ✅ 模型连接成功!")
        return True
        
    except Exception as e:
        print(f"  ❌ 模型连接失败: {e}")
        return False


def test_outline_graph():
    """测试大纲生成图"""
    print_separator("3. 大纲生成测试")
    
    try:
        from backend.langgraph_agents.outline_graph import run_outline_agent_sync
        
        topic = "人工智能简介"
        print(f"  主题: {topic}")
        print("  正在生成大纲...")
        
        result = run_outline_agent_sync(topic=topic)
        
        outline_markdown = result.get("outline_markdown", "")
        outline_json = result.get("outline_json", [])
        is_complete = result.get("is_complete", False)
        error = result.get("error_message")
        
        if error:
            print(f"  ❌ 错误: {error}")
            return False
        
        print(f"  大纲长度: {len(outline_markdown)} 字符")
        print(f"  解析结果: {len(outline_json)} 个节点")
        print(f"  完成状态: {is_complete}")
        
        # 打印大纲预览
        print("\n  大纲预览:")
        print("  " + "-" * 40)
        for line in outline_markdown.split("\n")[:10]:
            print(f"  {line}")
        if len(outline_markdown.split("\n")) > 10:
            print("  ...")
        print("  " + "-" * 40)
        
        print("  ✅ 大纲生成成功!")
        return result
        
    except Exception as e:
        print(f"  ❌ 大纲生成失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_content_graph(outline_json: list):
    """测试内容生成图"""
    print_separator("4. 内容生成测试")
    
    if not outline_json:
        print("  ⚠️ 跳过：没有大纲数据")
        return False
    
    try:
        from backend.langgraph_agents.content_graph import run_content_agent_sync
        
        # 只测试前 2 页
        sections = [item for item in outline_json if item.get("type") == "section"][:2]
        if not sections:
            print("  ⚠️ 大纲中没有 section")
            return False
        
        test_outline = [{"type": "title", "content": "测试"}] + sections
        
        print(f"  测试页数: {len(sections)}")
        print("  正在生成内容...")
        
        result = run_content_agent_sync(
            outline_json=test_outline,
            template_id="default",
            max_retries=2,
        )
        
        generated_slides = result.get("generated_slides", [])
        is_complete = result.get("is_complete", False)
        error = result.get("error_message")
        
        if error:
            print(f"  ❌ 错误: {error}")
        
        print(f"  生成页数: {len(generated_slides)}")
        print(f"  完成状态: {is_complete}")
        
        # 打印生成内容预览
        for i, slide in enumerate(generated_slides):
            print(f"\n  第 {i+1} 页:")
            print(f"    标题: {slide.get('title', 'N/A')}")
            print(f"    有效: {slide.get('is_valid', False)}")
        
        print("\n  ✅ 内容生成成功!")
        return True
        
    except Exception as e:
        print(f"  ❌ 内容生成失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_streaming():
    """测试流式输出"""
    print_separator("5. 流式输出测试")
    
    try:
        from backend.langgraph_agents.outline_graph import run_outline_agent
        
        topic = "Python 编程入门"
        print(f"  主题: {topic}")
        print("  流式事件:")
        
        event_count = 0
        async for event in run_outline_agent(topic=topic, streaming=True):
            node_name = list(event.keys())[0] if event else "unknown"
            event_count += 1
            print(f"    [{event_count}] {node_name}")
        
        print(f"\n  共接收 {event_count} 个事件")
        print("  ✅ 流式输出测试成功!")
        return True
        
    except Exception as e:
        print(f"  ❌ 流式输出测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_graph_visualization():
    """测试图可视化"""
    print_separator("6. 图可视化测试")
    
    try:
        from backend.langgraph_agents.ppt_graph import get_graph_mermaid
        
        mermaid_code = get_graph_mermaid()
        
        print("  Mermaid 代码预览:")
        print("  " + "-" * 40)
        for line in mermaid_code.split("\n")[:15]:
            print(f"  {line}")
        if len(mermaid_code.split("\n")) > 15:
            print("  ...")
        print("  " + "-" * 40)
        
        print("  ✅ 图可视化测试成功!")
        return True
        
    except Exception as e:
        print(f"  ❌ 图可视化测试失败: {e}")
        return False


def main():
    """主测试函数"""
    print("\n" + "🧪" * 30)
    print("  LangGraph PPT Agent 测试")
    print("🧪" * 30)
    
    results = {}
    
    # 1. 环境变量检查
    results["env"] = test_env()
    
    if not results["env"]:
        print("\n❌ 环境变量未配置，请先设置 .env 文件")
        return
    
    # 2. 模型连接测试
    results["model"] = test_model_connection()
    
    if not results["model"]:
        print("\n❌ 模型连接失败，请检查 API Key")
        return
    
    # 3. 大纲生成测试
    outline_result = test_outline_graph()
    results["outline"] = bool(outline_result)
    
    # 4. 内容生成测试
    if outline_result:
        outline_json = outline_result.get("outline_json", [])
        results["content"] = test_content_graph(outline_json)
    else:
        results["content"] = False
    
    # 5. 流式输出测试
    results["streaming"] = asyncio.run(test_streaming())
    
    # 6. 图可视化测试
    results["visualization"] = test_graph_visualization()
    
    # 汇总
    print_separator("测试结果汇总")
    
    for test_name, passed in results.items():
        status = "✅ 通过" if passed else "❌ 失败"
        print(f"  {test_name}: {status}")
    
    passed_count = sum(1 for v in results.values() if v)
    total_count = len(results)
    
    print(f"\n  总计: {passed_count}/{total_count} 通过")
    
    if passed_count == total_count:
        print("\n🎉 所有测试通过！LangGraph 版本可以正常使用。")
    else:
        print("\n⚠️ 部分测试失败，请检查错误信息。")


if __name__ == "__main__":
    main()
