"""展示真实的微信搜索后生成的 outline_json"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
import json
from langgraph_agents.outline_graph import run_outline_agent_sync

# 测试主题
topic = "AI Agent最新进展"

print("=" * 60)
print(f"🔍 主题: {topic}")
print("=" * 60)
print("正在搜索微信文章并生成大纲...\n")

result = run_outline_agent_sync(topic=topic)

outline_markdown = result.get("outline_markdown", "")
outline_json = result.get("outline_json", [])
is_complete = result.get("is_complete", False)

print("\n" + "=" * 60)
print("📄 生成的 Markdown 大纲:")
print("=" * 60)
print(outline_markdown)

print("\n" + "=" * 60)
print("📦 outline_json 数据结构:")
print("=" * 60)
print(json.dumps(outline_json, ensure_ascii=False, indent=2))

print("\n" + "=" * 60)
print("📊 数据分析:")
print("=" * 60)
print(f"完成状态: {is_complete}")
print(f"总节点数: {len(outline_json)}")
print(f"章节数: {len([x for x in outline_json if x.get('type') == 'section'])}")

# 展示每个章节的要点数量
sections = [x for x in outline_json if x.get('type') == 'section']
for i, section in enumerate(sections, 1):
    points_count = len(section.get('points', []))
    print(f"  章节{i}: {section.get('title')} - {points_count} 个要点")

print("\n" + "=" * 60)
print("💡 这就是传递给 Content Agent 的数据!")
print("=" * 60)
