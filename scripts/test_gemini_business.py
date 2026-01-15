#!/usr/bin/env python3
"""
测试商业版 Gemini Web 客户端

使用方法:
    python scripts/test_gemini_business.py

需要先在 data/token.json 中配置 oauth-web-b 类型的凭证

凭证数据格式 (JSON):
{
    "SECURE_C_SES": "xxx",
    "CSESIDX": "xxx",
    "CONFIG_ID": "xxx",
    "HOST_C_OSES": "xxx"  // 可选
}
"""

import asyncio
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.providers.gemini.web_client import (
    GeminiBusinessWebClient,
    GeminiBusinessWebClientConfig,
    create_gemini_web_client,
)


async def test_with_params(secure_c_ses: str, csesidx: str, config_id: str, host_c_oses: str = ""):
    """使用参数测试商业版"""
    print("=" * 60)
    print("🔍 测试商业版 Gemini Web 客户端")
    print("=" * 60)
    
    config = GeminiBusinessWebClientConfig(
        secure_c_ses=secure_c_ses,
        csesidx=csesidx,
        config_id=config_id,
        host_c_oses=host_c_oses,
        timeout=120.0,
        debug=True,
    )
    
    client = GeminiBusinessWebClient(config)
    
    try:
        # 测试非流式请求
        print("\n📤 发送测试消息...")
        messages = [
            {"role": "user", "content": "你好，请用一句话介绍你自己"}
        ]
        
        result = await client.chat_completion(messages, model="gemini-2.5-flash", stream=False)
        
        print("\n✅ 响应成功!")
        print(f"   ID: {result.get('id')}")
        print(f"   Model: {result.get('model')}")
        print(f"   Content: {result['choices'][0]['message']['content'][:200]}...")
        print(f"   Usage: {result.get('usage')}")
        
        return True
        
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_from_credential_storage():
    """从凭证存储中获取商业版凭证进行测试"""
    print("=" * 60)
    print("🔍 从凭证存储测试商业版")
    print("=" * 60)
    
    try:
        from app.core.credential_manager import credential_manager
        
        storage = credential_manager.get_storage()
        
        # 获取商业版凭证
        credentials = await storage.get_all_by_type("gemini", "oauth-web-b")
        
        if not credentials:
            print("❌ 未找到商业版凭证 (oauth-web-b)")
            print("   请先在管理界面添加商业版凭证")
            print()
            print("   凭证数据格式 (JSON):")
            print('   {')
            print('       "SECURE_C_SES": "xxx",')
            print('       "CSESIDX": "xxx",')
            print('       "CONFIG_ID": "xxx",')
            print('       "HOST_C_OSES": "xxx"  // 可选')
            print('   }')
            return False
        
        print(f"✅ 找到 {len(credentials)} 个商业版凭证")
        
        # 使用第一个凭证测试
        cred = credentials[0]
        print(f"   使用凭证: {cred.credential_key[:20]}...")
        
        # 解析凭证数据
        import json
        credential_data = json.loads(cred.note) if cred.note and cred.note.startswith("{") else {}
        
        # 检查必需字段
        required_fields = ["SECURE_C_SES", "CSESIDX", "CONFIG_ID"]
        missing_fields = [f for f in required_fields if not credential_data.get(f)]
        
        if missing_fields:
            print(f"❌ 凭证数据中缺少必需字段: {', '.join(missing_fields)}")
            print()
            print("   凭证数据格式 (JSON):")
            print('   {')
            print('       "SECURE_C_SES": "xxx",')
            print('       "CSESIDX": "xxx",')
            print('       "CONFIG_ID": "xxx",')
            print('       "HOST_C_OSES": "xxx"  // 可选')
            print('   }')
            return False
        
        # 创建客户端
        client = create_gemini_web_client(
            credential_type="oauth-web-b",
            credential_data=credential_data,
            timeout=120.0,
            debug=True,
        )
        
        # 测试
        print("\n📤 发送测试消息...")
        messages = [
            {"role": "user", "content": "你好，请用一句话介绍你自己"}
        ]
        
        result = await client.chat_completion(messages, model="gemini-2.5-flash", stream=False)
        
        print("\n✅ 响应成功!")
        print(f"   ID: {result.get('id')}")
        print(f"   Model: {result.get('model')}")
        print(f"   Content: {result['choices'][0]['message']['content'][:200]}...")
        
        return True
        
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    print("🧪 Gemini 商业版 Web 客户端测试")
    print()
    
    # 检查是否提供了参数
    if len(sys.argv) >= 4:
        # 命令行参数: secure_c_ses csesidx config_id [host_c_oses]
        secure_c_ses = sys.argv[1]
        csesidx = sys.argv[2]
        config_id = sys.argv[3]
        host_c_oses = sys.argv[4] if len(sys.argv) > 4 else ""
        await test_with_params(secure_c_ses, csesidx, config_id, host_c_oses)
    else:
        # 从凭证存储测试
        await test_from_credential_storage()


if __name__ == "__main__":
    asyncio.run(main())
