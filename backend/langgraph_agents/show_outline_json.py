"""展示 outline_json 的真实格式"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langgraph_agents.outline_graph import parse_markdown_to_json
import json

# 模拟真实的 Markdown 大纲（这是 Outline Agent 生成的格式）
markdown_example = """# AI驱动的智慧教育

## 第一章 技术背景与发展
- 教育信息化发展历程
- 人工智能技术在教育领域的应用现状
- 智慧教育的核心技术支撑

## 第二章 应用场景探索
- 个性化学习路径规划
- 智能作业批改与评测
- 虚拟教学助手与互动课堂

## 第三章 挑战与展望
- 数据隐私与安全问题
- 教师角色的转变
- 未来教育模式的变革方向
"""

print("=" * 60)
print("📄 Markdown 大纲 (Outline Agent 输出):")
print("=" * 60)
print(markdown_example)

print("\n" + "=" * 60)
print("📦 outline_json (传给 Content Agent 的数据):")
print("=" * 60)

result = parse_markdown_to_json(markdown_example)
print(json.dumps(result, ensure_ascii=False, indent=2))

print("\n" + "=" * 60)
print("📊 数据统计:")
print("=" * 60)
print(f"总节点数: {len(result)}")
print(f"标题节点: {len([x for x in result if x.get('type') == 'title'])}")
print(f"章节数: {len([x for x in result if x.get('type') == 'section'])}")

print("\n" + "=" * 60)
print("🔍 每个节点的详细信息:")
print("=" * 60)
for i, item in enumerate(result, 1):
    print(f"\n节点 {i}:")
    print(f"  类型: {item.get('type')}")
    if item.get('type') == 'title':
        print(f"  内容: {item.get('content')}")
    elif item.get('type') == 'section':
        print(f"  标题: {item.get('title')}")
        print(f"  要点数: {len(item.get('points', []))}")
        print(f"  要点列表:")
        for point in item.get('points', []):
            print(f"    - {point}")
