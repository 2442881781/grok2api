#!/usr/bin/env python3
"""
从数据库读取 Gemini Cookie 并测试
"""

import httpx
import re
import json
import mysql.connector

# 数据库配置
DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "123456",
    "database": "grok2api"
}

# 代理配置 - 与系统配置一致
PROXY_URL = "http://127.0.0.1:7890"

def get_cookie_from_db():
    """从数据库获取 Gemini Cookie"""
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor(dictionary=True)
    
    cursor.execute("""
        SELECT credential_key, note 
        FROM credentials 
        WHERE provider = 'gemini' AND credential_type = 'oauth-web-c'
        LIMIT 1
    """)
    
    row = cursor.fetchone()
    cursor.close()
    conn.close()
    
    if row:
        # credential_key 就是完整的 cookie 字符串
        return row['credential_key']
    return None


def test_gemini_cookie(cookie_str: str, use_proxy: bool = True):
    """测试 Gemini Cookie"""
    
    url = "https://gemini.google.com"
    
    print(f"\n{'='*60}")
    print(f"测试 Gemini Cookie (消费者版)")
    print(f"URL: {url}")
    print(f"使用代理: {use_proxy}")
    if use_proxy:
        print(f"代理地址: {PROXY_URL}")
    print(f"{'='*60}\n")
    
    # 构建请求参数
    client_kwargs = {
        "timeout": 30.0,
        "follow_redirects": True,
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cookie": cookie_str,
        }
    }
    
    if use_proxy:
        client_kwargs["proxy"] = PROXY_URL
    
    try:
        with httpx.Client(**client_kwargs) as client:
            print("正在访问 Gemini...")
            resp = client.get(url)
            
            print(f"HTTP 状态码: {resp.status_code}")
            print(f"最终 URL: {resp.url}")
            
            html = resp.text
            print(f"页面长度: {len(html)} 字符")
            
            # 检查是否被重定向到登录页面
            login_indicators = [
                'href="https://accounts.google.com',
                "sign in",
                "登录",
            ]
            is_login_page = any(indicator.lower() in html.lower() for indicator in login_indicators)
            
            if is_login_page:
                print("\n⚠️  被重定向到登录页面，Cookie 可能无效")
                # 保存页面用于调试
                with open("/tmp/gemini_test_page.html", "w", encoding="utf-8") as f:
                    f.write(html)
                print("页面已保存到 /tmp/gemini_test_page.html")
            
            # 尝试提取 SNlM0e
            snlm0e_patterns = [
                r'"SNlM0e":"([^"]+)"',
                r'SNlM0e["\s:]+["\']([^"\']+)["\']',
                r'"at":"([^"]+)"',
            ]
            
            snlm0e = None
            for pattern in snlm0e_patterns:
                match = re.search(pattern, html)
                if match:
                    snlm0e = match.group(1)
                    break
            
            if snlm0e:
                print(f"\n✅ 成功获取 SNlM0e: {snlm0e[:30]}...")
                return True
            else:
                print("\n❌ 未找到 SNlM0e token")
                return False
                
    except Exception as e:
        print(f"\n❌ 请求失败: {e}")
        return False


def main():
    print("从数据库读取 Gemini Cookie...")
    cookie_str = get_cookie_from_db()
    
    if not cookie_str:
        print("❌ 数据库中没有找到 Gemini Cookie")
        return
    
    print(f"Cookie 长度: {len(cookie_str)} 字符")
    
    # 测试 1: 使用代理
    print("\n" + "="*60)
    print("测试 1: 使用代理")
    print("="*60)
    result_with_proxy = test_gemini_cookie(cookie_str, use_proxy=True)
    
    # 测试 2: 不使用代理
    print("\n" + "="*60)
    print("测试 2: 不使用代理")
    print("="*60)
    result_without_proxy = test_gemini_cookie(cookie_str, use_proxy=False)
    
    # 总结
    print("\n" + "="*60)
    print("测试结果总结")
    print("="*60)
    print(f"使用代理: {'✅ 成功' if result_with_proxy else '❌ 失败'}")
    print(f"不使用代理: {'✅ 成功' if result_without_proxy else '❌ 失败'}")


if __name__ == "__main__":
    main()
