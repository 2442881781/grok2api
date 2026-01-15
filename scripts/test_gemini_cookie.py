#!/usr/bin/env python3
"""
测试 Gemini Cookie 是否有效

使用方法:
    python scripts/test_gemini_cookie.py "你的完整Cookie字符串"
    
或者交互式输入:
    python scripts/test_gemini_cookie.py
"""

import sys
import asyncio
import re

# 添加项目根目录到路径
sys.path.insert(0, ".")

from app.services.oauth.gemini_web import (
    GeminiWebOAuthService,
    GeminiWebVersion,
    COOKIE_FIELD_MAP,
    mask_cookie,
)


def parse_and_show_cookie(cookie_str: str) -> dict:
    """解析并显示 Cookie 内容"""
    result = {}
    
    print("\n" + "=" * 60)
    print("📋 Cookie 解析结果")
    print("=" * 60)
    
    for item in cookie_str.split(";"):
        item = item.strip()
        if "=" in item:
            eq_index = item.index("=")
            key = item[:eq_index].strip()
            value = item[eq_index + 1:].strip()
            
            if key in COOKIE_FIELD_MAP:
                field_name = COOKIE_FIELD_MAP[key]
                result[field_name] = value
                print(f"  ✅ {key}: {mask_cookie(value, 8)}")
            else:
                # 显示其他字段但标记为未使用
                if len(value) > 20:
                    print(f"  ⚪ {key}: {value[:20]}... (未使用)")
    
    print()
    
    # 检查必需字段
    required_fields = ["SECURE_1PSID"]
    missing = [f for f in required_fields if not result.get(f)]
    
    if missing:
        print("❌ 缺少必需字段:")
        for f in missing:
            if f == "SECURE_1PSID":
                print("   - __Secure-1PSID 或 __Secure-3PSID")
        print()
        print("💡 提示: 请确保从浏览器复制完整的 Cookie")
        print("   1. 打开 https://gemini.google.com 并登录")
        print("   2. F12 → Application → Cookies → gemini.google.com")
        print("   3. 复制所有 Cookie (右键 → Copy all as cURL 或手动复制)")
        return None
    
    return result


async def test_consumer_version(cookie_str: str):
    """测试消费者版 (gemini.google.com)"""
    print("\n" + "=" * 60)
    print("🔍 测试消费者版 (gemini.google.com)")
    print("=" * 60)
    
    service = GeminiWebOAuthService(GeminiWebVersion.CONSUMER)
    
    try:
        tokens = await service.fetch_tokens_from_page(cookie_str)
        
        if tokens.get("snlm0e"):
            print(f"  ✅ SNlM0e: {mask_cookie(tokens['snlm0e'], 10)}")
        else:
            print("  ❌ 未找到 SNlM0e Token")
            print("     Cookie 可能已过期或无效")
            return False
        
        if tokens.get("push_id"):
            print(f"  ✅ PUSH_ID: {tokens['push_id']}")
        else:
            print("  ⚠️  未找到 PUSH_ID (图片功能可能不可用)")
        
        if tokens.get("models"):
            print(f"  ✅ 可用模型: {', '.join(tokens['models'][:5])}")
        
        print("\n✅ 消费者版 Cookie 有效!")
        return True
        
    except Exception as e:
        print(f"  ❌ 测试失败: {e}")
        return False


async def test_business_version(cookie_str: str):
    """测试商业版 (business.gemini.google)"""
    print("\n" + "=" * 60)
    print("🔍 测试商业版 (business.gemini.google)")
    print("=" * 60)
    
    service = GeminiWebOAuthService(GeminiWebVersion.BUSINESS)
    
    try:
        tokens = await service.fetch_tokens_from_page(cookie_str)
        
        if tokens.get("snlm0e"):
            print(f"  ✅ SNlM0e: {mask_cookie(tokens['snlm0e'], 10)}")
        else:
            print("  ❌ 未找到 SNlM0e Token")
            print("     可能没有商业版访问权限，或 Cookie 无效")
            return False
        
        if tokens.get("push_id"):
            print(f"  ✅ PUSH_ID: {tokens['push_id']}")
        else:
            print("  ⚠️  未找到 PUSH_ID")
        
        print("\n✅ 商业版 Cookie 有效!")
        return True
        
    except Exception as e:
        print(f"  ❌ 测试失败: {e}")
        return False


async def main():
    print("=" * 60)
    print("🧪 Gemini Cookie 测试工具")
    print("=" * 60)
    
    # 获取 Cookie
    if len(sys.argv) > 1:
        cookie_str = sys.argv[1]
    else:
        print("\n请输入完整的 Cookie 字符串 (按 Enter 两次结束):")
        lines = []
        while True:
            line = input()
            if not line:
                break
            lines.append(line)
        cookie_str = " ".join(lines)
    
    if not cookie_str.strip():
        print("❌ Cookie 不能为空")
        return
    
    # 解析 Cookie
    parsed = parse_and_show_cookie(cookie_str)
    if not parsed:
        return
    
    # 测试两个版本
    consumer_ok = await test_consumer_version(cookie_str)
    business_ok = await test_business_version(cookie_str)
    
    # 总结
    print("\n" + "=" * 60)
    print("📊 测试总结")
    print("=" * 60)
    print(f"  消费者版 (oauth-web-c): {'✅ 可用' if consumer_ok else '❌ 不可用'}")
    print(f"  商业版 (oauth-web-b):   {'✅ 可用' if business_ok else '❌ 不可用'}")
    print()


if __name__ == "__main__":
    asyncio.run(main())
