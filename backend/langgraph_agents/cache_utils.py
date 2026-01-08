#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
缓存工具模块

提供函数结果缓存功能，减少重复的网络请求

Author: TrainPPTAgent Team
Date: 2026-01-08
"""

import os
import hashlib
import pickle
from functools import wraps


def cal_md5(content: str) -> str:
    """计算字符串的 MD5 值"""
    content = str(content)
    result = hashlib.md5(content.encode())
    return result.hexdigest()


def cache_decorator(func):
    """
    缓存装饰器，将函数调用结果缓存到文件
    
    Args:
        func: 需要缓存的函数
    
    Returns:
        包装后的函数
    """
    cache_path = "cache"
    if not os.path.exists(cache_path):
        os.mkdir(cache_path)

    @wraps(func)
    def wrapper(*args, **kwargs):
        # 支持通过 usecache 参数控制是否使用缓存
        usecache = kwargs.get("usecache", True)
        if "usecache" in kwargs:
            del kwargs["usecache"]

        # 生成缓存 key
        if len(args) > 0:
            if isinstance(args[0], (int, float, str, list, tuple, dict)):
                key = str(args) + str(kwargs) + func.__name__
            else:
                # 跳过第一个参数（通常是 self）
                key = str(args[1:]) + str(kwargs) + func.__name__
        else:
            key = str(args) + str(kwargs) + func.__name__

        key_file = os.path.join(cache_path, cal_md5(key) + "_cache.pkl")

        # 尝试从缓存读取
        if os.path.exists(key_file) and usecache:
            print(f"[Cache] 缓存命中，读取: {key_file}")
            try:
                with open(key_file, 'rb') as f:
                    result = pickle.load(f)
                    return result
            except Exception as e:
                print(f"[Cache] 读取缓存失败: {e}，重新执行")

        # 执行函数
        result = func(*args, **kwargs)

        # 保存到缓存
        try:
            with open(key_file, 'wb') as f:
                pickle.dump(result, f)
            print(f"[Cache] 已缓存结果到: {key_file}")
        except Exception as e:
            print(f"[Cache] 保存缓存失败: {e}")

        return result

    return wrapper
