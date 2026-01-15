#!/usr/bin/env python3
"""
直接使用 gemininixiang 项目的方式测试 Cookie
"""

import httpx
import re
import sys

def fetch_tokens_from_page(cookies_str: str) -> dict:
    """从 Gemini 页面自动获取 SNLM0E、PUSH_ID（完全复制 gemininixiang 的实现）"""
    result = {"snlm0e": "", "push_id": "", "models": []}
    try:
        session = httpx.Client(
            timeout=30.0,
            follow_redirects=True,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            }
        )
        
        # 设置 cookies（完全按照 gemininixiang 的方式）
        for item in cookies_str.split(";"):
            item = item.strip()
            if "=" in item:
                key, value = item.split("=", 1)
                session.cookies.set(key.strip(), value.strip(), domain=".google.com")
        
        print(f"设置了 {len(session.cookies)} 个 Cookie")
        
        resp = session.get("https://gemini.google.com")
        print(f"HTTP 状态码: {resp.status_code}")
        print(f"最终 URL: {resp.url}")
        
        if resp.status_code != 200:
            return result
        
        html = resp.text
        print(f"页面长度: {len(html)} 字符")
        
        # 检查是否被重定向到登录页面
        if "accounts.google.com" in html.lower() or "sign in" in html.lower():
            print("⚠️  被重定向到登录页面")
            with open("/tmp/gemini_direct_test.html", "w") as f:
                f.write(html)
            print("页面已保存到 /tmp/gemini_direct_test.html")
        
        # 获取 SNLM0E (AT Token)
        snlm0e_patterns = [
            r'"SNlM0e":"([^"]+)"',
            r'SNlM0e["\s:]+["\']([^"\']+)["\']',
            r'"at":"([^"]+)"',
        ]
        for pattern in snlm0e_patterns:
            match = re.search(pattern, html)
            if match:
                result["snlm0e"] = match.group(1)
                print(f"✅ 找到 SNlM0e: {result['snlm0e'][:30]}...")
                break
        
        if not result["snlm0e"]:
            print("❌ 未找到 SNlM0e")
        
        # 获取 PUSH_ID
        push_id_patterns = [
            r'"push[_-]?id["\s:]+["\'](feeds/[a-z0-9]+)["\']',
            r'push[_-]?id["\s:=]+["\'](feeds/[a-z0-9]+)["\']',
            r'feedName["\s:]+["\'](feeds/[a-z0-9]+)["\']',
            r'clientId["\s:]+["\'](feeds/[a-z0-9]+)["\']',
            r'(feeds/[a-z0-9]{14,})',
        ]
        for pattern in push_id_patterns:
            matches = re.findall(pattern, html, re.IGNORECASE)
            if matches:
                result["push_id"] = matches[0]
                print(f"✅ 找到 PUSH_ID: {result['push_id']}")
                break
        
        return result
    except Exception as e:
        print(f"❌ 错误: {e}")
        return result


if __name__ == "__main__":
    if len(sys.argv) > 1:
        cookie_str = sys.argv[1]
    else:
        print("请提供 Cookie 字符串作为参数")
        sys.exit(1)
    
    print("=" * 60)
    print("直接使用 gemininixiang 方式测试")
    print("=" * 60)
    
    result = fetch_tokens_from_page(cookie_str)
    
    print("\n结果:")
    print(f"  SNlM0e: {'✅' if result['snlm0e'] else '❌'}")
    print(f"  PUSH_ID: {'✅' if result['push_id'] else '❌'}")
