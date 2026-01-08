"""测试内容扩写效果"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json
import asyncio
from langgraph_agents.content_graph import run_content_agent

# 测试大纲（要点很简短）
test_outline = [
    {
        "type": "title",
        "content": "AI驱动的智慧教育"
    },
    {
        "type": "section",
        "title": "技术背景",
        "points": [
            "教育信息化现状",
            "AI技术发展",
            "智慧教育机遇"
        ]
    },
    {
        "type": "section",
        "title": "应用场景",
        "points": [
            "个性化学习",
            "智能评测",
            "虚拟助手"
        ]
    }
]

async def main():
    print("=" * 80)
    print("📝 测试内容扩写效果")
    print("=" * 80)
    
    print("\n原始大纲要点（很简短）:")
    for section in test_outline:
        if section.get("type") == "section":
            print(f"\n【{section['title']}】")
            for point in section['points']:
                print(f"  - {point} (长度: {len(point)} 字)")
    
    print("\n" + "=" * 80)
    print("🤖 开始生成内容...")
    print("=" * 80)
    
    generated_count = 0
    
    async for event in run_content_agent(
        outline_json=test_outline,
        streaming=True,
        max_retries=2,
    ):
        node_name = list(event.keys())[0] if event else "unknown"
        node_data = event.get(node_name, {})
        
        # 只显示关键节点
        if node_name == "writer":
            print(f"\n✍️  Writer节点完成")
            raw = node_data.get("last_written_raw", "")
            if raw:
                print(f"   生成内容长度: {len(raw)} 字符")
        
        elif node_name == "checker":
            is_valid = node_data.get("is_valid_json", False)
            if is_valid:
                print(f"   ✅ 校验通过")
            else:
                error = node_data.get("error_message", "")
                print(f"   ❌ 校验失败: {error}")
        
        elif node_name == "controller":
            slides = node_data.get("generated_slides", [])
            if len(slides) > generated_count:
                generated_count = len(slides)
                latest_slide = slides[-1]
                
                print(f"\n{'='*80}")
                print(f"📄 第 {latest_slide['slide_index'] + 1} 页生成完成")
                print(f"{'='*80}")
                print(f"标题: {latest_slide['title']}")
                print(f"\n内容:")
                
                content = latest_slide['content']
                if content.get('type') == 'bullet_points':
                    items = content.get('items', [])
                    for i, item in enumerate(items, 1):
                        print(f"  {i}. {item}")
                        print(f"      ↑ 长度: {len(item)} 字")
                        
                        # 检查是否真的扩写了
                        if len(item) < 15:
                            print(f"      ⚠️  太短！可能没有扩写")
                        elif len(item) >= 20:
                            print(f"      ✅ 已扩写")
    
    print("\n" + "=" * 80)
    print("✅ 测试完成")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(main())
