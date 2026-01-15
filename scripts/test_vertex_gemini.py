#!/usr/bin/env python3
"""
Vertex AI Gemini Provider 测试脚本

使用方法:
1. 设置环境变量 VERTEX_AI_API_KEY 为你的 Google Cloud API Key
2. 运行: python scripts/test_vertex_gemini.py
"""

import asyncio
import os
import sys

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.providers.vertex import VertexGeminiProvider, VertexGeminiConfig


async def test_vertex_gemini():
    """测试 Vertex AI Gemini Provider"""
    
    # 从环境变量获取 API Key
    api_key = os.environ.get("VERTEX_AI_API_KEY", "")
    
    if not api_key:
        print("❌ 请设置环境变量 VERTEX_AI_API_KEY")
        print("   例如: export VERTEX_AI_API_KEY='your-api-key'")
        return
    
    # 初始化 Provider
    config = VertexGeminiConfig(
        enabled=True,
        api_key=api_key,
        location="us-central1"
    )
    provider = VertexGeminiProvider(config)
    
    print(f"✅ Provider 初始化成功")
    print(f"   名称: {provider.display_name}")
    print(f"   支持模型: {[m.id for m in provider.supported_models]}")
    
    # 测试 API Key 有效性
    print("\n📡 测试 API Key 有效性...")
    try:
        is_valid = await provider.validate_token(api_key)
        print(f"   API Key 有效: {is_valid}")
    except Exception as e:
        print(f"   ❌ 验证失败: {e}")
        return
    
    # 测试简单对话
    print("\n💬 测试对话请求...")
    request = {
        "model": "gemini-2.0-flash",
        "messages": [
            {"role": "user", "content": "Say 'Hello from Vertex AI!' in exactly 5 words."}
        ],
        "max_tokens": 50
    }
    
    try:
        # 非流式请求
        response = await provider.chat_completion(request, stream=False)
        print(f"   ✅ 响应成功!")
        print(f"   模型: {response.get('model')}")
        print(f"   内容: {response['choices'][0]['message']['content']}")
        print(f"   Token 使用: {response.get('usage')}")
    except Exception as e:
        print(f"   ❌ 请求失败: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # 测试流式响应
    print("\n📡 测试流式响应...")
    request["messages"] = [{"role": "user", "content": "Count from 1 to 5."}]
    
    try:
        stream = await provider.chat_completion(request, stream=True)
        print("   响应: ", end="", flush=True)
        async for chunk in stream:
            if chunk.startswith("data: ") and not chunk.startswith("data: [DONE]"):
                import json
                data = json.loads(chunk[6:])
                if "choices" in data and data["choices"]:
                    content = data["choices"][0].get("delta", {}).get("content", "")
                    print(content, end="", flush=True)
        print("\n   ✅ 流式响应成功!")
    except Exception as e:
        print(f"\n   ❌ 流式请求失败: {e}")
        import traceback
        traceback.print_exc()
    
    print("\n🎉 所有测试完成!")


if __name__ == "__main__":
    asyncio.run(test_vertex_gemini())
