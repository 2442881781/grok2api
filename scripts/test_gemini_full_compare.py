#!/usr/bin/env python3
"""
完整对比 gemininixiang 和我们的实现
"""

import sys
import json
import base64
import httpx
import asyncio

sys.path.insert(0, "gemininixiang")
sys.path.insert(0, ".")

CONFIG_FILE = "gemininixiang/config_data.json"

def load_config():
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def test_gemininixiang():
    """测试 gemininixiang"""
    from client import GeminiClient
    
    config = load_config()
    
    client = GeminiClient(
        secure_1psid=config["SECURE_1PSID"],
        snlm0e=config["SNLM0E"],
        cookies_str=config.get("FULL_COOKIE", ""),
        push_id=config.get("PUSH_ID"),
        model_ids=config.get("MODEL_IDS"),
        debug=True,
    )
    
    # 下载测试图片
    img_url = "https://www.google.com/images/branding/googlelogo/2x/googlelogo_color_272x92dp.png"
    resp = httpx.get(img_url, timeout=30)
    img_data = resp.content
    img_b64 = base64.b64encode(img_data).decode()
    
    print("=" * 60)
    print("gemininixiang 完整测试")
    print("=" * 60)
    
    # 构建 OpenAI 格式消息
    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": "描述这张图片"},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}}
        ]
    }]
    
    try:
        response = client.chat(messages=messages, model="gemini-3.0-flash")
        print(f"\n响应成功: {response.choices[0].message.content[:100]}...")
    except Exception as e:
        print(f"\n请求失败: {e}")
        import traceback
        traceback.print_exc()


async def test_our_client():
    """测试我们的 client"""
    from app.services.providers.gemini.web_client import GeminiWebClient, GeminiWebClientConfig
    
    config = load_config()
    
    client_config = GeminiWebClientConfig(
        secure_1psid=config["SECURE_1PSID"],
        snlm0e=config["SNLM0E"],
        cookies_str=config.get("FULL_COOKIE", ""),
        push_id=config.get("PUSH_ID", ""),
        model_ids=config.get("MODEL_IDS", {}),
        debug=True,
    )
    
    client = GeminiWebClient(client_config)
    
    # 下载测试图片
    img_url = "https://www.google.com/images/branding/googlelogo/2x/googlelogo_color_272x92dp.png"
    async with httpx.AsyncClient() as http_client:
        resp = await http_client.get(img_url, timeout=30)
        img_data = resp.content
    img_b64 = base64.b64encode(img_data).decode()
    
    print("\n" + "=" * 60)
    print("我们的 client 完整测试")
    print("=" * 60)
    
    # 构建 OpenAI 格式消息
    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": "描述这张图片"},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}}
        ]
    }]
    
    try:
        response = await client.chat_completion(messages, model="gemini-3.0-flash", stream=False)
        print(f"\n响应: {response}")
    except Exception as e:
        print(f"\n请求失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    print("\n1. 测试 gemininixiang")
    test_gemininixiang()
    
    print("\n2. 测试我们的 client")
    asyncio.run(test_our_client())
