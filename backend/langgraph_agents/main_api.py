#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
LangGraph 版本的 API 入口

提供与原 ADK 版本兼容的 API 接口

Author: TrainPPTAgent Team
Date: 2026-01-07
"""

import os
import json
import uuid
import logging
from pathlib import Path
from typing import Optional, Dict, Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# 导入 LangGraph 图
from .outline_graph import run_outline_agent, run_outline_agent_sync
from .content_graph import run_content_agent
from .ppt_graph import run_ppt_agent, run_ppt_agent_sync, get_graph_mermaid

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 模板目录
TEMPLATE_DIR = Path(__file__).parent.parent / "mock_api" / "template"


# ==================== Pydantic 模型 ====================

class OutlineRequest(BaseModel):
    """大纲生成请求"""
    topic: str = Field(..., description="PPT 主题")
    streaming: bool = Field(True, description="是否流式输出")
    metadata: Optional[Dict[str, Any]] = Field(None, description="元数据")


class ContentRequest(BaseModel):
    """内容生成请求"""
    outline_json: list = Field(..., description="大纲 JSON")
    template_id: str = Field("default", description="模板 ID")
    streaming: bool = Field(True, description="是否流式输出")
    max_retries: int = Field(3, description="最大重试次数")
    metadata: Optional[Dict[str, Any]] = Field(None, description="元数据")


class PPTRequest(BaseModel):
    """完整 PPT 生成请求"""
    topic: str = Field(..., description="PPT 主题")
    template_id: str = Field("default", description="模板 ID")
    streaming: bool = Field(True, description="是否流式输出")
    max_retries: int = Field(3, description="最大重试次数")
    session_id: Optional[str] = Field(None, description="会话 ID")
    metadata: Optional[Dict[str, Any]] = Field(None, description="元数据")


class OutlineResponse(BaseModel):
    """大纲生成响应"""
    outline_markdown: str
    outline_json: list
    is_complete: bool
    error_message: Optional[str] = None


class ContentResponse(BaseModel):
    """内容生成响应"""
    generated_slides: list
    is_complete: bool
    error_message: Optional[str] = None


class PPTResponse(BaseModel):
    """完整 PPT 生成响应"""
    outline_markdown: str
    outline_json: list
    generated_slides: list
    is_complete: bool
    error_message: Optional[str] = None


# ==================== 应用初始化 ====================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    logger.info("LangGraph PPT Agent 服务启动")
    yield
    logger.info("LangGraph PPT Agent 服务关闭")


app = FastAPI(
    title="LangGraph PPT Agent API",
    description="基于 LangGraph 的智能 PPT 生成服务",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==================== SSE 流式响应 ====================

async def sse_generator(async_gen):
    """
    SSE 事件流生成器
    """
    try:
        async for event in async_gen:
            # 获取节点名称
            node_name = list(event.keys())[0] if event else "unknown"
            node_data = event.get(node_name, {})
            
            # 构建 SSE 事件
            sse_data = {
                "node": node_name,
                "data": node_data,
            }
            
            yield f"data: {json.dumps(sse_data, ensure_ascii=False)}\n\n"
        
        # 发送结束事件
        yield f"data: {json.dumps({'node': 'END', 'data': {}})}\n\n"
    
    except Exception as e:
        logger.error(f"SSE 生成错误: {e}")
        error_data = {"node": "ERROR", "data": {"error": str(e)}}
        yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"


# ==================== API 路由 ====================

@app.get("/")
async def root():
    """健康检查"""
    return {
        "status": "ok",
        "service": "LangGraph PPT Agent",
        "version": "1.0.0",
    }


@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "healthy"}


@app.get("/data/{filename}")
async def get_template_file(filename: str):
    """
    提供模板相关的静态文件（如预览图）
    
    注意：前端 Vite 代理会把 /api 前缀去掉，所以这里路由是 /data 而不是 /api/data
    """
    file_path = TEMPLATE_DIR / filename
    if file_path.exists():
        # 根据文件扩展名确定 MIME 类型
        suffix = file_path.suffix.lower()
        media_type_map = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".json": "application/json",
        }
        media_type = media_type_map.get(suffix, "application/octet-stream")
        return FileResponse(file_path, media_type=media_type)
    else:
        raise HTTPException(status_code=404, detail=f"文件不存在: {filename}")


@app.post("/api/outline", response_model=OutlineResponse)
async def generate_outline(request: OutlineRequest):
    """
    生成 PPT 大纲
    
    - **topic**: PPT 主题
    - **streaming**: 是否流式输出（当前仅支持非流式）
    """
    try:
        if request.streaming:
            # 流式输出
            return StreamingResponse(
                sse_generator(run_outline_agent(
                    topic=request.topic,
                    metadata=request.metadata,
                    streaming=True,
                )),
                media_type="text/event-stream",
            )
        else:
            # 非流式输出
            result = run_outline_agent_sync(
                topic=request.topic,
                metadata=request.metadata,
            )
            
            return OutlineResponse(
                outline_markdown=result.get("outline_markdown", ""),
                outline_json=result.get("outline_json", []),
                is_complete=result.get("is_complete", True),
                error_message=result.get("error_message"),
            )
    
    except Exception as e:
        logger.error(f"大纲生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/outline/stream")
async def generate_outline_stream(request: OutlineRequest):
    """
    流式生成 PPT 大纲（SSE）
    """
    return StreamingResponse(
        sse_generator(run_outline_agent(
            topic=request.topic,
            metadata=request.metadata,
            streaming=True,
        )),
        media_type="text/event-stream",
    )


@app.post("/api/content", response_model=ContentResponse)
async def generate_content(request: ContentRequest):
    """
    根据大纲生成 PPT 内容
    
    - **outline_json**: 大纲 JSON 结构
    - **template_id**: 模板 ID
    - **streaming**: 是否流式输出
    """
    try:
        if request.streaming:
            return StreamingResponse(
                sse_generator(run_content_agent(
                    outline_json=request.outline_json,
                    template_id=request.template_id,
                    metadata=request.metadata,
                    max_retries=request.max_retries,
                    streaming=True,
                )),
                media_type="text/event-stream",
            )
        else:
            # 非流式需要收集所有结果
            final_state = None
            async for event in run_content_agent(
                outline_json=request.outline_json,
                template_id=request.template_id,
                metadata=request.metadata,
                max_retries=request.max_retries,
                streaming=True,
            ):
                final_state = event
            
            if final_state:
                node_data = list(final_state.values())[0] if final_state else {}
                return ContentResponse(
                    generated_slides=node_data.get("generated_slides", []),
                    is_complete=node_data.get("is_complete", True),
                    error_message=node_data.get("error_message"),
                )
            else:
                return ContentResponse(
                    generated_slides=[],
                    is_complete=True,
                    error_message="生成失败",
                )
    
    except Exception as e:
        logger.error(f"内容生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/content/stream")
async def generate_content_stream(request: ContentRequest):
    """
    流式生成 PPT 内容（SSE）
    """
    return StreamingResponse(
        sse_generator(run_content_agent(
            outline_json=request.outline_json,
            template_id=request.template_id,
            metadata=request.metadata,
            max_retries=request.max_retries,
            streaming=True,
        )),
        media_type="text/event-stream",
    )


@app.post("/api/ppt", response_model=PPTResponse)
async def generate_ppt(request: PPTRequest):
    """
    一键生成完整 PPT（大纲 + 内容）
    
    - **topic**: PPT 主题
    - **template_id**: 模板 ID
    - **streaming**: 是否流式输出
    """
    try:
        session_id = request.session_id or str(uuid.uuid4())
        
        if request.streaming:
            return StreamingResponse(
                sse_generator(run_ppt_agent(
                    topic=request.topic,
                    template_id=request.template_id,
                    session_id=session_id,
                    metadata=request.metadata,
                    max_retries=request.max_retries,
                    streaming=True,
                )),
                media_type="text/event-stream",
            )
        else:
            result = run_ppt_agent_sync(
                topic=request.topic,
                template_id=request.template_id,
                session_id=session_id,
                metadata=request.metadata,
                max_retries=request.max_retries,
            )
            
            return PPTResponse(
                outline_markdown=result.get("outline_markdown", ""),
                outline_json=result.get("outline_json", []),
                generated_slides=result.get("generated_slides", []),
                is_complete=result.get("is_complete", True),
                error_message=result.get("error_message"),
            )
    
    except Exception as e:
        logger.error(f"PPT 生成失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/ppt/stream")
async def generate_ppt_stream(request: PPTRequest):
    """
    流式生成完整 PPT（SSE）
    """
    session_id = request.session_id or str(uuid.uuid4())
    
    return StreamingResponse(
        sse_generator(run_ppt_agent(
            topic=request.topic,
            template_id=request.template_id,
            session_id=session_id,
            metadata=request.metadata,
            max_retries=request.max_retries,
            streaming=True,
        )),
        media_type="text/event-stream",
    )


@app.get("/api/graph/mermaid")
async def get_graph_visualization():
    """
    获取图的 Mermaid 可视化代码
    """
    try:
        mermaid_code = get_graph_mermaid()
        return {"mermaid": mermaid_code}
    except Exception as e:
        logger.error(f"获取图可视化失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 前端兼容接口 ====================
# 这些端点与原 main_api 保持一致，方便前端无缝切换

class AipptRequest(BaseModel):
    """前端大纲请求格式"""
    content: str
    language: str = "chinese"
    model: str = "qwen-turbo-latest"
    stream: bool = True


class AipptContentRequest(BaseModel):
    """前端内容请求格式"""
    content: str  # Markdown 大纲
    language: str = "chinese"
    sessionId: str = ""
    generateFromUploadedFile: bool = False
    generateFromWebSearch: bool = True
    style: str = ""
    model: str = "qwen-turbo-latest"
    stream: bool = True


async def stream_outline_for_frontend(topic: str, language: str = "chinese"):
    """
    为前端生成大纲的流式输出（纯文本格式）
    """
    try:
        async for event in run_outline_agent(topic=topic, streaming=True):
            node_name = list(event.keys())[0] if event else "unknown"
            node_data = event.get(node_name, {})
            
            # 当生成节点完成时，输出 Markdown 大纲
            if node_name == "generate" and "outline_markdown" in node_data:
                markdown = node_data["outline_markdown"]
                # 移除 markdown 代码块标记
                if markdown.startswith("```markdown"):
                    markdown = markdown[len("```markdown"):].strip()
                if markdown.endswith("```"):
                    markdown = markdown[:-3].strip()
                yield markdown
    except Exception as e:
        logger.error(f"大纲生成错误: {e}")
        yield f"生成大纲时出错: {str(e)}"


async def stream_content_for_frontend(
    markdown_outline: str,
    language: str = "chinese",
    generate_from_web_search: bool = True,
    generate_from_uploaded_file: bool = False,
    user_id: str = "",
):
    """
    为前端生成内容的流式输出（SSE 格式）
    
    输出格式需要与原 content agent 保持一致，前端期望的格式：
    {"type": "cover", "data": {"title": "...", "text": "..."}}
    {"type": "content", "data": {"title": "...", "items": [...]}}
    """
    import re
    import asyncio
    
    # 提取大纲中的章节
    match = re.search(r"(# .*)", markdown_outline, flags=re.DOTALL)
    clean_outline = markdown_outline[match.start():] if match else markdown_outline
    
    # 解析大纲为 JSON
    from .outline_graph import parse_markdown_to_json
    outline_json = parse_markdown_to_json(clean_outline)
    
    if not outline_json:
        yield 'data: {"error": "无法解析大纲"}\n\n'.encode("utf-8")
        return
    
    last_flush = asyncio.get_event_loop().time()
    slide_count = 0
    sent_slides = set()  # 跟踪已发送的幻灯片
    
    # 首先生成封面页
    title_item = next((item for item in outline_json if item.get("type") == "title"), None)
    if title_item:
        cover_slide = {
            "type": "cover",
            "data": {
                "title": title_item.get("content", "演示文稿"),
                "text": f"基于 {language} 生成的专业演示文稿"
            }
        }
        import json
        yield f"data: {json.dumps(cover_slide, ensure_ascii=False)}\n\n".encode("utf-8")
    
    # 生成目录页
    sections = [item for item in outline_json if item.get("type") == "section"]
    if sections:
        contents_slide = {
            "type": "contents",
            "data": {
                "items": [s.get("title", "") for s in sections]
            }
        }
        import json
        yield f"data: {json.dumps(contents_slide, ensure_ascii=False)}\n\n".encode("utf-8")
    
    try:
        async for event in run_content_agent(
            outline_json=outline_json,
            streaming=True,
            metadata={
                "user_id": user_id,
                "language": language,
                "generate_from_web_search": generate_from_web_search,
                "generate_from_uploaded_file": generate_from_uploaded_file,
            },
        ):
            node_name = list(event.keys())[0] if event else "unknown"
            node_data = event.get(node_name, {})
            
            # 心跳：每10秒发一次注释
            now = asyncio.get_event_loop().time()
            if now - last_flush > 10:
                yield b": keep-alive\n\n"
                last_flush = now
            
            # 当有新的幻灯片生成时，输出
            if node_name in ["controller", "finalize"]:
                slides = node_data.get("generated_slides", [])
                for slide in slides:
                    slide_idx = slide.get("slide_index", 0)
                    if slide_idx in sent_slides:
                        continue
                    sent_slides.add(slide_idx)
                    
                    # 记录原始幻灯片数据用于调试
                    import json
                    logger.info(f"[SSE] 原始幻灯片: {json.dumps(slide, ensure_ascii=False)[:300]}")
                    
                    # 转换为前端期望的格式
                    frontend_slide = convert_to_frontend_format(slide)
                    logger.info(f"[SSE] 转换后: {json.dumps(frontend_slide, ensure_ascii=False)[:300]}")
                    
                    payload = json.dumps(frontend_slide, ensure_ascii=False)
                    yield f"data: {payload}\n\n".encode("utf-8")
        
        # 生成结束页
        end_slide = {"type": "end"}
        import json
        yield f"data: {json.dumps(end_slide, ensure_ascii=False)}\n\n".encode("utf-8")
        
        # 发送结束标记
        yield b"data: [DONE]\n\n"
    
    except Exception as e:
        logger.error(f"内容生成错误: {e}")
        import json
        error_payload = json.dumps({"error": str(e)}, ensure_ascii=False)
        yield f"data: {error_payload}\n\n".encode("utf-8")


def convert_to_frontend_format(slide: dict) -> dict:
    """
    将 LangGraph 生成的幻灯片转换为前端期望的格式
    
    输入格式可能嵌套:
    {
        "slide_index": 0,
        "title": "...",
        "content": {
            "slide_index": 1,
            "title": "...",
            "content": {"type": "bullet_points", "items": [...]}
        }
    }
    
    输出格式:
    {
        "type": "content",
        "data": {"title": "...", "items": [{"title": "要点", "text": "内容"}]}
    }
    """
    # 处理嵌套结构：content 可能包含另一个 slide_index
    content = slide.get("content", {})
    
    # 如果 content 本身包含 slide_index，说明是嵌套结构
    if isinstance(content, dict) and "slide_index" in content:
        # 使用嵌套的 content 作为实际内容
        actual_content = content.get("content", {})
        title = content.get("title", slide.get("title", ""))
        image_url = content.get("image_url") or slide.get("image_url")
    else:
        # 正常结构
        actual_content = content
        title = slide.get("title", "")
        image_url = slide.get("image_url")
    
    # 获取 items
    items = actual_content.get("items", []) if isinstance(actual_content, dict) else []
    
    # 转换 items 格式
    formatted_items = []
    for i, item in enumerate(items):
        if isinstance(item, str):
            formatted_items.append({
                "title": f"要点 {i + 1}",
                "text": item
            })
        elif isinstance(item, dict):
            formatted_items.append({
                "title": item.get("title", f"要点 {i + 1}"),
                "text": item.get("text", str(item))
            })
    
    result = {
        "type": "content",
        "data": {
            "title": title,
            "items": formatted_items
        }
    }
    
    # 如果有图片，添加到结果中
    if image_url:
        result["images"] = [{
            "id": str(slide.get("slide_index", 0)),
            "src": image_url,
            "alt": title
        }]
    
    return result


@app.post("/tools/aippt_outline")
async def aippt_outline_frontend(request: AipptRequest):
    """
    前端兼容的大纲生成接口
    
    与原 main_api 的 /tools/aippt_outline 保持一致
    """
    logger.info(f"[前端兼容] 大纲生成请求: content={request.content[:50]}..., language={request.language}")
    
    if not request.stream:
        # 非流式：同步生成
        result = run_outline_agent_sync(topic=request.content)
        return {"outline": result.get("outline_markdown", "")}
    
    # 流式输出
    return StreamingResponse(
        stream_outline_for_frontend(request.content, request.language),
        media_type="text/plain",
    )


@app.post("/tools/aippt")
async def aippt_content_frontend(request: AipptContentRequest):
    """
    前端兼容的内容生成接口
    
    与原 main_api 的 /tools/aippt 保持一致
    """
    logger.info(f"[前端兼容] 内容生成请求: content长度={len(request.content)}, language={request.language}")
    
    return StreamingResponse(
        stream_content_for_frontend(
            markdown_outline=request.content,
            language=request.language,
            generate_from_web_search=request.generateFromWebSearch,
            generate_from_uploaded_file=request.generateFromUploadedFile,
            user_id=request.sessionId,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@app.get("/templates")
async def get_templates():
    """
    获取模板列表（前端兼容）
    
    返回格式与前端 store 中的默认模板一致
    """
    return {
        "data": [
            {"name": "红色通用", "id": "template_1", "cover": "/api/data/template_1.jpg"},
            {"name": "蓝色通用", "id": "template_2", "cover": "/api/data/template_2.jpg"},
            {"name": "紫色通用", "id": "template_3", "cover": "/api/data/template_3.jpg"},
            {"name": "莫兰迪配色", "id": "template_4", "cover": "/api/data/template_4.jpg"},
        ]
    }


# ==================== 主入口 ====================

def main():
    """运行服务"""
    import uvicorn
    
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", 10002))
    
    logger.info(f"启动 LangGraph PPT Agent 服务: {host}:{port}")
    
    uvicorn.run(
        "backend.langgraph_agents.main_api:app",
        host=host,
        port=port,
        reload=True,
    )


if __name__ == "__main__":
    main()
