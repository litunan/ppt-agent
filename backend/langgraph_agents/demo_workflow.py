#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
LangGraph 工作流可视化演示脚本

展示三个 Agent 的执行流程和数据交互
"""

import asyncio
import logging
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)


def print_header(title: str, width: int = 80):
    """打印标题"""
    print("\n" + "=" * width)
    print(f"{title:^{width}}")
    print("=" * width)


def print_node(node_name: str, description: str, data: str = None):
    """打印节点执行信息"""
    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    print(f"\n[{timestamp}] 🔹 {node_name}")
    print(f"   └─ {description}")
    if data:
        print(f"   📦 {data}")


async def demo_outline_graph():
    """演示 Outline Graph 执行流程"""
    print_header("🎯 Agent 1: Outline Graph (大纲生成)")
    
    print("\n节点流程:")
    print("  START → preprocess → search/skip → generate → parse → END")
    
    print("\n开始执行...")
    
    # 导入真实的 Outline Graph
    from outline_graph import run_outline_agent
    
    topic = "人工智能在医疗中的应用"
    print(f"\n📌 输入主题: {topic}")
    
    outline_json = []
    
    async for event in run_outline_agent(topic=topic, streaming=True):
        node_name = list(event.keys())[0] if event else "unknown"
        node_data = event.get(node_name, {})
        
        if node_name == "preprocess":
            print_node(
                "preprocess",
                "预处理主题，准备消息",
                f"messages 数量: {len(node_data.get('messages', []))}"
            )
        
        elif node_name == "search":
            search_results = node_data.get("search_results", [])
            print_node(
                "search",
                "调用微信搜索工具",
                f"找到 {len(search_results)} 篇文章"
            )
        
        elif node_name == "generate":
            markdown = node_data.get("outline_markdown", "")
            lines = markdown.split('\n')
            preview = '\n'.join(lines[:5])
            print_node(
                "generate",
                "LLM 生成 Markdown 大纲",
                f"大纲长度: {len(markdown)} 字符\n   预览:\n{preview}\n   ..."
            )
        
        elif node_name == "parse":
            outline_json = node_data.get("outline_json", [])
            sections = [x for x in outline_json if x.get("type") == "section"]
            print_node(
                "parse",
                "解析 Markdown 为 JSON",
                f"解析出 {len(sections)} 个章节"
            )
    
    print("\n✅ Outline Graph 完成!")
    print(f"📤 输出: outline_json (共 {len(outline_json)} 个节点)")
    
    return outline_json


async def demo_content_graph(outline_json: list):
    """演示 Content Graph 执行流程"""
    print_header("🎨 Agent 2: Content Graph (内容生成)")
    
    print("\n节点流程:")
    print("  START → init → [writer → checker → search_image → controller]×N → finalize → END")
    
    if not outline_json:
        print("\n⚠️  没有大纲数据，跳过演示")
        return
    
    # 只测试前 2 页
    sections = [x for x in outline_json if x.get("type") == "section"][:2]
    test_outline = [{"type": "title", "content": "演示"}] + sections
    
    print(f"\n📌 输入: outline_json (测试 {len(sections)} 页)")
    print("\n开始执行...")
    
    from content_graph import run_content_agent
    
    slide_count = 0
    
    async for event in run_content_agent(
        outline_json=test_outline,
        streaming=True,
        max_retries=2,
    ):
        node_name = list(event.keys())[0] if event else "unknown"
        node_data = event.get(node_name, {})
        
        if node_name == "init":
            plan_num = node_data.get("slides_plan_num", 0)
            print_node(
                "init",
                "初始化内容生成",
                f"计划生成 {plan_num} 页幻灯片"
            )
        
        elif node_name == "writer":
            current_idx = node_data.get("current_slide_index", 0)
            raw = node_data.get("last_written_raw", "")
            print_node(
                "writer",
                f"生成第 {current_idx + 1} 页内容",
                f"LLM 输出: {len(raw)} 字符"
            )
        
        elif node_name == "checker":
            is_valid = node_data.get("is_valid_json", False)
            status = "✅ 有效" if is_valid else "❌ 无效"
            print_node(
                "checker",
                "验证 JSON 格式",
                f"结果: {status}"
            )
        
        elif node_name == "search_image":
            image_url = node_data.get("_image_url", "")
            print_node(
                "search_image",
                "搜索配图",
                f"图片: {image_url[:50]}..." if image_url else "未找到"
            )
        
        elif node_name == "controller":
            current_idx = node_data.get("current_slide_index", 0)
            slides = node_data.get("generated_slides", [])
            if len(slides) > slide_count:
                slide_count = len(slides)
                print_node(
                    "controller",
                    f"保存第 {slide_count} 页，推进索引",
                    f"当前进度: {slide_count}/{current_idx}"
                )
        
        elif node_name == "finalize":
            slides = node_data.get("generated_slides", [])
            print_node(
                "finalize",
                "标记完成",
                f"共生成 {len(slides)} 页"
            )
    
    print("\n✅ Content Graph 完成!")
    print(f"📤 输出: generated_slides (共 {slide_count} 页)")


async def demo_ppt_graph():
    """演示完整的 PPT Graph"""
    print_header("🔗 Agent 3: PPT Graph (完整编排)")
    
    print("\n节点流程:")
    print("  大纲阶段: outline_preprocess → outline_search → outline_generate → outline_parse")
    print("  数据传递: outline_json ↓")
    print("  内容阶段: content_init → [content_writer → ... → content_controller]×N → finalize")
    
    print("\n🔍 这是顶层编排器，将上面两个 Agent 串联")
    print("   通过适配器模式整合两个子图到统一的 PPTState")
    
    print("\n完整流程图已保存到:")
    print("   📄 backend/langgraph_agents/WORKFLOW_VISUALIZATION.md")


def show_data_flow():
    """展示数据在 Agent 之间的流动"""
    print_header("🔄 Agent 之间的数据交互")
    
    print("""
┌──────────────────────────────────────────────────────────────────┐
│                        数据流动图                                 │
└──────────────────────────────────────────────────────────────────┘

1️⃣ Outline Graph 输出:
   {
     "outline_markdown": "# AI医疗\\n## 第一章 诊断...",
     "outline_json": [
       {"type": "title", "content": "AI医疗"},
       {"type": "section", "title": "第一章", "points": [...]}
     ]
   }
        │
        │ (自动合并到 PPTState)
        │
        ▼
2️⃣ PPTState (统一状态):
   {
     // Outline 阶段
     "topic": "人工智能在医疗中的应用",
     "search_results": [7篇文章...],
     "outline_markdown": "...",
     "outline_json": [...],           ◄── 关键传递数据
     "outline_complete": True,
     
     // Content 阶段
     "slides_plan_num": 0,
     "current_slide_index": 0,
     "generated_slides": [],
     ...
   }
        │
        │ (Content Graph 读取)
        │
        ▼
3️⃣ Content Graph 读取:
   outline_json = state.get("outline_json", [])
   sections = [x for x in outline_json if x["type"] == "section"]
   
   for section in sections:
       title = section["title"]       # "第一章 诊断应用"
       points = section["points"]     # ["影像识别", "病理分析", ...]
       
       ↓ 传给 LLM
       
       generated_slide = {
         "title": title,
         "content": {...}  # LLM 扩写的详细内容
       }

┌──────────────────────────────────────────────────────────────────┐
│                      关键机制说明                                 │
└──────────────────────────────────────────────────────────────────┘

📍 适配器模式 (PPT Graph):
   - outline_preprocess_adapter: PPTState → OutlineState
   - content_init_adapter: PPTState → ContentState
   
📍 状态合并:
   - LangGraph 自动将节点返回值合并到主状态
   - 子图输出自动成为下个阶段的输入

📍 流式输出:
   - 每个节点执行完产生一个事件
   - 前端监听事件实时显示进度
    """)


async def main():
    """主函数"""
    print("\n" + "🚀" * 40)
    print_header("LangGraph PPT Agent 工作流可视化演示", 80)
    print("🚀" * 40)
    
    print("\n本项目包含 3 个 LangGraph Agent:")
    print("  1. Outline Graph - 大纲生成 (4个节点)")
    print("  2. Content Graph - 内容生成 (6个节点)")
    print("  3. PPT Graph - 完整编排 (适配器整合)")
    
    # 1. 演示 Outline Graph
    outline_json = await demo_outline_graph()
    
    await asyncio.sleep(1)
    
    # 2. 演示 Content Graph
    await demo_content_graph(outline_json)
    
    await asyncio.sleep(1)
    
    # 3. 演示 PPT Graph
    await demo_ppt_graph()
    
    await asyncio.sleep(1)
    
    # 4. 展示数据流动
    show_data_flow()
    
    print("\n" + "=" * 80)
    print("✅ 演示完成!")
    print("=" * 80)
    
    print("\n📚 更多信息:")
    print("   - 详细文档: backend/langgraph_agents/WORKFLOW_VISUALIZATION.md")
    print("   - 代码位置:")
    print("     • Outline Graph: backend/langgraph_agents/outline_graph.py")
    print("     • Content Graph: backend/langgraph_agents/content_graph.py")
    print("     • PPT Graph:     backend/langgraph_agents/ppt_graph.py")


if __name__ == "__main__":
    asyncio.run(main())
