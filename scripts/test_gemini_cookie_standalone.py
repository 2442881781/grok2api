#!/usr/bin/env python3
"""
独立的 Gemini Cookie 测试脚本 (无项目依赖)
"""

import sys
import re
import hashlib
import time
import urllib.request
import urllib.error
import ssl

# Cookie 字段映射
COOKIE_FIELD_MAP = {
    "__Secure-1PSID": "SECURE_1PSID",
    "__Secure-3PSID": "SECURE_1PSID",  # 3PSID 也映射到同一字段
    "__Secure-1PSIDTS": "SECURE_1PSIDTS",
    "__Secure-3PSIDTS": "SECURE_1PSIDTS",
    "SAPISID": "SAPISID",
    "HSID": "HSID",
    "SSID": "SSID",
    "APISID": "APISID",
    "__Secure-1PAPISID": "SECURE_1PAPISID",
    "__Secure-3PAPISID": "SECURE_1PAPISID",
    "SID": "SID",
    "NID": "NID",
}


def mask_cookie(value: str, visible_chars: int = 6) -> str:
    """遮蔽 Cookie 值"""
    if len(value) <= visible_chars * 2:
        return value
    return f"{value[:visible_chars]}...{value[-visible_chars:]}"


def parse_cookie(cookie_str: str) -> dict:
    """解析 Cookie 字符串"""
    result = {}
    for item in cookie_str.split(";"):
        item = item.strip()
        if "=" in item:
            eq_index = item.index("=")
            key = item[:eq_index].strip()
            value = item[eq_index + 1:].strip()
            if key in COOKIE_FIELD_MAP:
                field_name = COOKIE_FIELD_MAP[key]
                result[field_name] = value
    return result


def generate_sapisidhash(sapisid: str, origin: str) -> str:
    """生成 SAPISIDHASH"""
    timestamp = int(time.time())
    hash_input = f"{timestamp} {sapisid} {origin}"
    hash_value = hashlib.sha1(hash_input.encode()).hexdigest()
    return f"SAPISIDHASH {timestamp}_{hash_value}"


def test_consumer_version(cookie_str: str) -> bool:
    """测试消费者版 (gemini.google.com)"""
    print("\n" + "=" * 60)
    print("🔍 测试消费者版 (gemini.google.com)")
    print("=" * 60)
    
    url = "https://gemini.google.com/app"
    origin = "https://gemini.google.com"
    
    parsed = parse_cookie(cookie_str)
    sapisid = parsed.get("SAPISID")
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Cookie": cookie_str,
        "Origin": origin,
        "Referer": f"{origin}/",
    }
    
    if sapisid:
        headers["Authorization"] = generate_sapisidhash(sapisid, origin)
    
    try:
        # 创建不验证 SSL 的上下文 (仅用于测试)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, context=ctx, timeout=30) as response:
            html = response.read().decode("utf-8")
            
            # 提取 SNlM0e
            snlm0e_patterns = [
                r'"SNlM0e":"([^"]+)"',
                r"SNlM0e\\x22:\\x22([^\\]+)",
                r'name="SNlM0e"\s+value="([^"]+)"',
            ]
            
            snlm0e = None
            for pattern in snlm0e_patterns:
                match = re.search(pattern, html)
                if match:
                    snlm0e = match.group(1)
                    break
            
            if snlm0e:
                print(f"  ✅ SNlM0e: {mask_cookie(snlm0e, 10)}")
            else:
                print("  ❌ 未找到 SNlM0e Token")
                print("     Cookie 可能已过期或无效")
                return False
            
            # 提取 PUSH_ID
            push_patterns = [
                r'"cfb2h":"([^"]+)"',
                r'cfb2h\\x22:\\x22([^\\]+)',
            ]
            
            push_id = None
            for pattern in push_patterns:
                match = re.search(pattern, html)
                if match:
                    push_id = match.group(1)
                    break
            
            if push_id:
                print(f"  ✅ PUSH_ID: {push_id}")
            else:
                print("  ⚠️  未找到 PUSH_ID (图片功能可能不可用)")
            
            print("\n✅ 消费者版 Cookie 有效!")
            return True
            
    except urllib.error.HTTPError as e:
        print(f"  ❌ HTTP 错误: {e.code} {e.reason}")
        return False
    except Exception as e:
        print(f"  ❌ 测试失败: {e}")
        return False


def test_business_version(cookie_str: str) -> bool:
    """测试商业版 (business.gemini.google)"""
    print("\n" + "=" * 60)
    print("🔍 测试商业版 (business.gemini.google)")
    print("=" * 60)
    
    url = "https://business.gemini.google/app"
    origin = "https://business.gemini.google"
    
    parsed = parse_cookie(cookie_str)
    sapisid = parsed.get("SAPISID")
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Cookie": cookie_str,
        "Origin": origin,
        "Referer": f"{origin}/",
    }
    
    if sapisid:
        headers["Authorization"] = generate_sapisidhash(sapisid, origin)
    
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, context=ctx, timeout=30) as response:
            html = response.read().decode("utf-8")
            
            snlm0e_patterns = [
                r'"SNlM0e":"([^"]+)"',
                r"SNlM0e\\x22:\\x22([^\\]+)",
                r'name="SNlM0e"\s+value="([^"]+)"',
            ]
            
            snlm0e = None
            for pattern in snlm0e_patterns:
                match = re.search(pattern, html)
                if match:
                    snlm0e = match.group(1)
                    break
            
            if snlm0e:
                print(f"  ✅ SNlM0e: {mask_cookie(snlm0e, 10)}")
                print("\n✅ 商业版 Cookie 有效!")
                return True
            else:
                print("  ❌ 未找到 SNlM0e Token")
                print("     可能没有商业版访问权限，或 Cookie 无效")
                return False
            
    except urllib.error.HTTPError as e:
        print(f"  ❌ HTTP 错误: {e.code} {e.reason}")
        if e.code == 403:
            print("     可能没有商业版访问权限")
        return False
    except Exception as e:
        print(f"  ❌ 测试失败: {e}")
        return False


def main():
    print("=" * 60)
    print("🧪 Gemini Cookie 测试工具 (独立版)")
    print("=" * 60)
    
    if len(sys.argv) > 1:
        cookie_str = sys.argv[1]
    else:
        print("\n请输入完整的 Cookie 字符串:")
        cookie_str = input().strip()
    
    if not cookie_str:
        print("❌ Cookie 不能为空")
        return
    
    # 解析并显示 Cookie
    print("\n" + "=" * 60)
    print("📋 Cookie 解析结果")
    print("=" * 60)
    
    parsed = parse_cookie(cookie_str)
    for key, value in parsed.items():
        print(f"  ✅ {key}: {mask_cookie(value, 8)}")
    
    if not parsed.get("SECURE_1PSID"):
        print("\n❌ 缺少必需字段: __Secure-1PSID 或 __Secure-3PSID")
        print("💡 提示: 请确保从浏览器复制完整的 Cookie")
        return
    
    # 测试两个版本
    consumer_ok = test_consumer_version(cookie_str)
    business_ok = test_business_version(cookie_str)
    
    # 总结
    print("\n" + "=" * 60)
    print("📊 测试总结")
    print("=" * 60)
    print(f"  消费者版 (oauth-web-c): {'✅ 可用' if consumer_ok else '❌ 不可用'}")
    print(f"  商业版 (oauth-web-b):   {'✅ 可用' if business_ok else '❌ 不可用'}")
    print()


if __name__ == "__main__":
    main()
