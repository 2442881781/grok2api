#!/usr/bin/env python3
"""
测试 Gemini Web 调用

使用方法:
    python scripts/test_gemini_web_call.py
"""

import asyncio
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


async def test_gemini_web_call():
    """测试 Gemini Web 调用"""
    from app.core.credential_manager import credential_manager
    from app.services.providers.gemini.web_client import (
        GeminiWebClient,
        GeminiWebClientConfig,
    )
    
    print("=" * 60)
    print("Gemini Web 调用测试")
    print("=" * 60)
    
    # 获取存储
    storage = credential_manager.get_storage()
    
    # 查找 oauth-web-c 凭证
    credentials = await storage.list_by_provider("gemini")
    
    web_credential = None
    for cred in credentials:
        if cred.credential_type in ["oauth-web-c", "oauth-web-b"]:
            web_credential = cred
            break
    
    if not web_credential:
        print("❌ 没有找到 Gemini Web 凭证")
        print("   请先在前端添加 OAuth-web 消费者版凭证")
        return
    
    print(f"✅ 找到凭证: {web_credential.credential_type}")
    print(f"   Key: {web_credential.credential_key[:20]}...")
    
    # 获取凭证数据
    credential_data = web_credential.data
    if not credential_data:
        print("❌ 凭证数据为空")
        return
    
    print(f"   SNLM0E: {credential_data.get('SNLM0E', '')[:30]}...")
    print(f"   MODEL_IDS: {credential_data.get('MODEL_IDS', {})}")
    
    # 创建客户端配置
    config = GeminiWebClientConfig(
        secure_1psid=credential_data.get("SECURE_1PSID", web_credential.credential_key),
        snlm0e=credential_data.get("SNLM0E", ""),
        cookies_str=credential_data.get("FULL_COOKIE", ""),
        secure_1psidts=credential_data.get("SECURE_1PSIDTS", ""),
        sapisid=credential_data.get("SAPISID", ""),
        push_id=credential_data.get("PUSH_ID", ""),
        model_ids=credential_data.get("MODEL_IDS", {}),
        timeout=60.0,
        debug=True,
    )
    
    # 创建客户端
    client = GeminiWebClient(config)
    
    # 测试消息
    messages = [
        {"role": "user", "content": "你好，请用一句话介绍你自己"}
    ]
    
    print("\n" + "-" * 60)
    print("发送测试消息: 你好，请用一句话介绍你自己")
    print("-" * 60)
    
    try:
        result = await client.chat_completion(messages, model="gemini-3.0-flash", stream=False)
        
        print("\n✅ 调用成功!")
        print(f"   Model: {result.get('model')}")
        print(f"   Response: {result['choices'][0]['message']['content'][:200]}...")
        print(f"   Usage: {result.get('usage')}")
        
    except Exception as e:
        print(f"\n❌ 调用失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(test_gemini_web_call())
