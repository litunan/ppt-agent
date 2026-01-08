#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
LangGraph 版本的模型工厂

支持多种 LLM 提供商：
- 阿里云 Qwen
- OpenAI GPT
- Claude
- DeepSeek
- GLM (智谱)
- 硅基流动
- ModelScope

Author: TrainPPTAgent Team
Date: 2026-01-07
"""

import os
import logging
from typing import Optional
from dotenv import load_dotenv

from langchain_openai import ChatOpenAI

# Claude 依赖是可选的
try:
    from langchain_anthropic import ChatAnthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

load_dotenv()
logger = logging.getLogger(__name__)


def create_chat_model(
    model: str,
    provider: str,
    temperature: float = 0.7,
    streaming: bool = True,
):
    """
    创建 LangChain ChatModel 实例
    
    Args:
        model: 模型名称，如 "qwen-turbo-latest"
        provider: 提供商，如 "ali", "openai", "claude"
        temperature: 温度参数
        streaming: 是否启用流式输出
    
    Returns:
        ChatModel 实例
    """
    logger.info(f"创建模型, provider: {provider}, 模型: {model}")
    
    if provider == "google":
        # Google 模型使用 langchain-google-genai
        from langchain_google_genai import ChatGoogleGenerativeAI
        
        api_key = os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("GOOGLE_API_KEY is not set")
        
        return ChatGoogleGenerativeAI(
            model=model,
            google_api_key=api_key,
            temperature=temperature,
            streaming=streaming,
        )
    
    elif provider == "claude":
        if not HAS_ANTHROPIC:
            raise ImportError("请安装 langchain-anthropic: pip install langchain-anthropic")
        
        api_key = os.environ.get("CLAUDE_API_KEY")
        if not api_key:
            raise ValueError("CLAUDE_API_KEY is not set")
        
        return ChatAnthropic(
            model=model,
            anthropic_api_key=api_key,
            temperature=temperature,
            streaming=streaming,
        )
    
    elif provider == "openai":
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY is not set")
        
        return ChatOpenAI(
            model=model,
            openai_api_key=api_key,
            temperature=temperature,
            streaming=streaming,
        )
    
    elif provider == "deepseek":
        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            raise ValueError("DEEPSEEK_API_KEY is not set")
        
        return ChatOpenAI(
            model=model,
            openai_api_key=api_key,
            openai_api_base="https://api.deepseek.com/v1",
            temperature=temperature,
            streaming=streaming,
        )
    
    elif provider == "glm":
        api_key = os.environ.get("GLM_API_KEY")
        if not api_key:
            raise ValueError("GLM_API_KEY is not set")
        
        return ChatOpenAI(
            model=model,
            openai_api_key=api_key,
            openai_api_base="https://open.bigmodel.cn/api/paas/v4",
            temperature=temperature,
            streaming=streaming,
        )
    
    elif provider == "ali":
        api_key = os.environ.get("ALI_API_KEY")
        if not api_key:
            raise ValueError("ALI_API_KEY is not set")
        
        return ChatOpenAI(
            model=model,
            openai_api_key=api_key,
            openai_api_base="https://dashscope.aliyuncs.com/compatible-mode/v1",
            temperature=temperature,
            streaming=streaming,
        )
    
    elif provider == "silicon":
        api_key = os.environ.get("SILICON_API_KEY")
        if not api_key:
            raise ValueError("SILICON_API_KEY is not set")
        
        return ChatOpenAI(
            model=model,
            openai_api_key=api_key,
            openai_api_base="https://api.siliconflow.cn/v1",
            temperature=temperature,
            streaming=streaming,
        )
    
    elif provider == "modelscope":
        api_key = os.environ.get("MODELSCOPE_API_KEY")
        if not api_key:
            raise ValueError("MODELSCOPE_API_KEY is not set")
        
        return ChatOpenAI(
            model=model,
            openai_api_key=api_key,
            openai_api_base="https://api-inference.modelscope.cn/v1",
            temperature=temperature,
            streaming=streaming,
        )
    
    elif provider == "vllm":
        # 本地 vLLM 服务
        api_base = os.environ.get("VLLM_API_BASE", "http://localhost:8000/v1")
        api_key = os.environ.get("VLLM_API_KEY", "EMPTY")
        
        return ChatOpenAI(
            model=model,
            openai_api_key=api_key,
            openai_api_base=api_base,
            temperature=temperature,
            streaming=streaming,
        )
    
    else:
        raise ValueError(f"不支持的 provider: {provider}")


def get_default_model():
    """获取默认模型配置"""
    provider = os.environ.get("MODEL_PROVIDER", "ali")
    model = os.environ.get("LLM_MODEL", "qwen-turbo-latest")
    return create_chat_model(model=model, provider=provider)
