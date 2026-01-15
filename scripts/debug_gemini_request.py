#!/usr/bin/env python3
"""
对比 gemininixiang 和 web_client.py 的请求差异
"""

import sys
import json
import httpx

# 从 gemininixiang 的配置文件读取
sys.path.insert(0, "gemininixiang")

CONFIG_FILE = "gemininixiang/config_data.json"

def load_config():
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def test_with_gemininixiang_client():
    """使用 gemininixiang 的 client 测试"""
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
    
    print("=" * 60)
    print("使用 gemininixiang client 测试")
    print("=" * 60)
    
    response = client.chat(message="你好，说一个字")
    print(f"\n响应: {response.choices[0].message.content}")


async def test_with_our_client():
    """使用我们的 web_client 测试"""
    sys.path.insert(0, ".")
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
    
    print("=" * 60)
    print("使用我们的 web_client 测试")
    print("=" * 60)
    
    messages = [{"role": "user", "content": "你好，说一个字"}]
    
    try:
        response = await client.chat_completion(messages, model="gemini-3.0-flash", stream=False)
        print(f"\n响应: {response}")
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()


def compare_request_building():
    """对比请求构建"""
    config = load_config()
    
    print("=" * 60)
    print("对比请求构建")
    print("=" * 60)
    
    # gemininixiang 的构建方式
    from client import GeminiClient
    
    gemini_client = GeminiClient(
        secure_1psid=config["SECURE_1PSID"],
        snlm0e=config["SNLM0E"],
        cookies_str=config.get("FULL_COOKIE", ""),
        push_id=config.get("PUSH_ID"),
        model_ids=config.get("MODEL_IDS"),
        debug=False,
    )
    
    gemini_req = gemini_client._build_request_data("测试", model="gemini-3.0-flash")
    
    # 我们的构建方式
    sys.path.insert(0, ".")
    from app.services.providers.gemini.web_client import GeminiWebClient, GeminiWebClientConfig
    
    our_config = GeminiWebClientConfig(
        secure_1psid=config["SECURE_1PSID"],
        snlm0e=config["SNLM0E"],
        cookies_str=config.get("FULL_COOKIE", ""),
        push_id=config.get("PUSH_ID", ""),
        model_ids=config.get("MODEL_IDS", {}),
        debug=False,
    )
    our_client = GeminiWebClient(our_config)
    our_req = our_client._build_request_data("测试", model="gemini-3.0-flash")
    
    print("\n--- gemininixiang 请求数据 (前500字符) ---")
    print(gemini_req[:500])
    
    print("\n--- 我们的请求数据 (前500字符) ---")
    print(our_req[:500])
    
    # 解析并对比
    gemini_outer = json.loads(gemini_req)
    our_outer = json.loads(our_req)
    
    gemini_inner = json.loads(gemini_outer[1])
    our_inner = json.loads(our_outer[1])
    
    print("\n--- 对比内部数组长度 ---")
    print(f"gemininixiang: {len(gemini_inner)}")
    print(f"我们的: {len(our_inner)}")
    
    print("\n--- 对比关键字段 ---")
    print(f"[0] 消息: gemini={gemini_inner[0]}, ours={our_inner[0]}")
    print(f"[1] 语言: gemini={gemini_inner[1]}, ours={our_inner[1]}")
    print(f"[2] 会话: gemini={gemini_inner[2]}, ours={our_inner[2]}")
    print(f"[3] SNlM0E: gemini={gemini_inner[3][:20]}..., ours={our_inner[3][:20]}...")
    print(f"[17] 模型代码: gemini={gemini_inner[17]}, ours={our_inner[17]}")
    
    # 找出差异
    print("\n--- 差异字段 ---")
    for i in range(min(len(gemini_inner), len(our_inner))):
        if gemini_inner[i] != our_inner[i]:
            print(f"[{i}] gemini={gemini_inner[i]}, ours={our_inner[i]}")


if __name__ == "__main__":
    import asyncio
    
    print("\n" + "=" * 60)
    print("1. 对比请求构建")
    print("=" * 60)
    compare_request_building()
    
    print("\n" + "=" * 60)
    print("2. 测试 gemininixiang client")
    print("=" * 60)
    test_with_gemininixiang_client()
    
    print("\n" + "=" * 60)
    print("3. 测试我们的 client")
    print("=" * 60)
    asyncio.run(test_with_our_client())
