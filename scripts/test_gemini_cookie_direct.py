#!/usr/bin/env python3
"""
直接测试 Gemini Cookie（使用 gemininixiang 项目的方式）
"""

import httpx
import re

# 代理配置
PROXY_URL = "http://127.0.0.1:10808"

# 从数据库获取的 Cookie
COOKIE_STR = """__Secure-ENID=25.SE=KE3yXE-D_89_LuvF03B4OM-X_DktuQFXkEmWk46Ih6MXtcyGIHlAuFmlMXrl9QFvzDIqhF22xgOWidsDYxgx3iWArfU26tSUXPBcKCeFWvVbsgemruOECOZUt3NH-LF3TzTS8lBZoyOpCKmmU6hqEslPLB1TwmBLSJ351dJzlXBH60L6-hkExqFD3XzYqMt9UMDqLpm5PhkyzjFaqTjmPlTLevOcelo_bpIV9N8gzVWcVXwrSp6aposFH5FRDuHCLlPyoJXz3k-fu7eRa_yZaGqdWEPDFa7_fkN_pbFmy6BtBIMk44llpmTDf-7KLiDD-MD0S5h6EqsefFpXSs_rmNCM-Atzog; _ga=GA1.1.805480482.1743396482; _gcl_au=1.1.1260195250.1764559880; __Secure-BUCKET=CBU; SEARCH_SAMESITE=CgQI358B; AEC=AaJma5ueIgc8zNazp-J5x_NhiaDdIMn9RB1jvkppKRGjvDb0ZSPlDdNgCck; SID=g.a0004gieEcCdfpixRvz0k78U_OSdAhMqBDqm2gjp-ptY5Ok_GanixLiJq-8ym7iFlZeZHeagMAACgYKATcSARcSFQHGX2MiXyBFRLRly5e7JfgYulLZjxoVAUF8yKoH1MEZzyWCnqrrupcgjpuC0076; __Secure-1PSID=g.a0004gieEcCdfpixRvz0k78U_OSdAhMqBDqm2gjp-ptY5Ok_GaniSICTCRmb1nPIu_YrsTWidQACgYKAYESARcSFQHGX2Mi_UVcIPWtWsNGqQPAcEk4PBoVAUF8yKrXyFOVRLxVPxi1YhYo6gUj0076; __Secure-3PSID=g.a0004gieEcCdfpixRvz0k78U_OSdAhMqBDqm2gjp-ptY5Ok_GaniUMsmjUAcxvwvmact5xco9wACgYKAZoSARcSFQHGX2MiJ9SExmQwZo8tJgHXHlFvnxoVAUF8yKqjEYoO9vyCLcl4kNLRhCsa0076; HSID=AR70sWCkk_1WdgsiV; SSID=A6MtMdRnOn9trBD_z; APISID=zkkjfVwAZti-DZtq/A9ZlbajbUSdCYSQuS; SAPISID=eSMstG_6WzcUddq8/A7S7k1e2_LmBZbi0h; __Secure-1PAPISID=eSMstG_6WzcUddq8/A7S7k1e2_LmBZbi0h; __Secure-3PAPISID=eSMstG_6WzcUddq8/A7S7k1e2_LmBZbi0h; GOOGLE_ABUSE_EXEMPTION=ID=a6feabed267c62ef:TM=1766711510:C=>:IP=154.217.240.148-:S=lpyEIzrIkYJG62jSSYjzjg; COMPASS=gemini-pd=CjwACWuJV93jFYb_b6k1ZbZc5AVi75OXfwVJx6huPFdJgLZgT-iphNSBtyIyTho-2Gurv4U86El7hPmdVFUQ1-S8ygYaXQAJa4lXbKppHVVUssJdQfx_MNLFpg9b14BA-Seqvwc8Zq5GMjFLEP_Y2Lu7R9iWYdEd0mG2noC_97LciYld_xYfQ-gbdnVktYUQdG9vXVOYlfUx39EVUthl0zH4PSABMAE; NID=527=QYzOemvTmGUArTsO-MviY3adxz9EucgWeEtxnyffzFAvoAa9jXH8ZnFG2QYI8cGzORuf5Zs1_pOL2lV9BMwY1zg-q0o4TptEQwZAFsWMRj28ujCj1aWRTl8hWaVi7bDDDX8TEXwo2BTAsyPwJugFJWcNa8pcZ5Ma50Q4Y3Q6b7chVNnCXIckEvScqjvYA_843m-XYKFdmb8OC68hsK5Lj9Pdu8-fD9UZGrBm7IqNmf4GeMhsskqL6ApeMwqAkLGzzR9z0RBBFvEXW_4NVZfLVU7SU0G5XAbuskB8eSorKEsuplSETEdluJCTxhUHCUy4Q6nYPmE5C1Jc1OUSlnsTPrgQdGA9wn5VUksrX67YZl0EHC1geWvZblzWtCGo2L1N3jDaKyn5R5iRJhgIFz0nViM3akUDm9OSisIH5KQas9WHYebFeyxrgryzD0mhEzZIRpq1rLDA74q9VdiZYYsjIkkP3Go4huYCE5OqVc42OZ9WcmbjK6g40gYp6XyzSwskkZYwo3OGhf3nlvH0cZV0HVx3Hz3BSMcDBZXfQ80SOuRRRQBoXm7FXgA5-JviX8ZlVk5x5ZMKZ2E3YMs3KioccW4k_RbcqsVOtjWDV4YY8_m_1A7wrmkUh30wtCY-EEkfpAxomaRLeFfU3o1GEIWSDnV1FDWLOfYt6hOQdUcKnByn6MVDC7sQPUW6cE8GKUoV4hEP8tg_KthnisHeQez0jZFBnxES0a_sWqoWA6SEIicrFbIDSqoavUuGkElb9uQ2PuIHAPa-DARHtJjC4C2C2qJ9Z8lFdPkIQcwgjrPzh7doT2Mn3upsZKj17UrfuQab31XPcGSI9Oj7Y3Ra6zZ6izp1mbBcJ-oT0L4IhXGIeBPyTH1faGuIqt6N80u9nV7dRui3E4dpuW8WkdzJ5UZVM-rwVYfICdII4156s86waoHhw2zAqxNW1IC5bwBFsvAafJ2aupjwlIf4B-QoYEjlzs59bej0Y4Cye7H3azh9YKXCNjDCZDDthm5fYnm8K-DhLC3hR889Uo3HfdlvSUC75tt8bk_RKM1v3p6AVOpO2O7m48rXIz9_qDiSUzMFfW3rj4C5bjS1SaofubRqQt73eyoxfLT7sk2LkpNbIg5xc4pwTWe1PG3CBIhekMBZ7lf4Q0hurvRPzCXYlcwj8Jzdf09QSEqDPVr0AbNRG3kwJ8E_-1QqAShTRZmHJWJi-qEkzu42fYiwQ_8OJ9qjWJfmHDNizsRjRkA; S=billing-ui-v3=ee5tACceuuKpbYHpySHDeoLLZbg687LB:billing-ui-v3-efe=ee5tACceuuKpbYHpySHDeoLLZbg687LB; __Secure-1PSIDTS=sidts-CjEBflaCdU6NKA0UUlPBcv1LLigO1IAIFuiJT9XucvqFiswK82Ae2AdahJA-lOCUgyXoEAA; __Secure-3PSIDTS=sidts-CjEBflaCdU6NKA0UUlPBcv1LLigO1IAIFuiJT9XucvqFiswK82Ae2AdahJA-lOCUgyXoEAA; _ga_BF8Q35BMLM=GS2.1.s1766711510$o7$g1$t1766715029$j60$l0$h0; _ga_WC57KJ50ZZ=GS2.1.s1766711508$o18$g1$t1766715033$j53$l0$h0; SIDCC=AKEyXzU2zHe8kCMe3Jf1d_cYoNfJizJnIWauTA5VdTbJavxli501Uffk7hVEohOz9tQoL2S0sA; __Secure-1PSIDCC=AKEyXzXAXIumqY2x7HPseTEYyFgtjoquuxxpNAI99DrizhNapK-6QgUhKG-hYXuw9lJLBp0Wizg; __Secure-3PSIDCC=AKEyXzXTiAaDPRq9aJz3M8ovTtQtNQFnlxZ0wPPerkcyjndSBD32f4DCAevoJiBTdnma73oMP5E"""


def test_with_session_cookies(use_proxy: bool = True):
    """使用 session.cookies.set() 方式（gemininixiang 项目的方式）"""
    print(f"\n{'='*60}")
    print(f"测试方式: session.cookies.set() (gemininixiang 方式)")
    print(f"使用代理: {use_proxy}")
    print(f"{'='*60}\n")
    
    client_kwargs = {
        "timeout": 30.0,
        "follow_redirects": True,
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
    }
    
    if use_proxy:
        client_kwargs["proxy"] = PROXY_URL
    
    try:
        with httpx.Client(**client_kwargs) as client:
            # 逐个设置 cookies（gemininixiang 的方式）
            cookie_count = 0
            for item in COOKIE_STR.split(";"):
                item = item.strip()
                if "=" in item:
                    eq_index = item.index("=")
                    key = item[:eq_index].strip()
                    value = item[eq_index + 1:].strip()
                    client.cookies.set(key, value, domain=".google.com")
                    cookie_count += 1
            
            print(f"设置了 {cookie_count} 个 Cookie")
            
            resp = client.get("https://gemini.google.com")
            print(f"HTTP 状态码: {resp.status_code}")
            print(f"最终 URL: {resp.url}")
            
            html = resp.text
            print(f"页面长度: {len(html)} 字符")
            
            # 检查是否被重定向到登录页面
            if "accounts.google.com" in html.lower() or "sign in" in html.lower():
                print("⚠️  被重定向到登录页面")
                with open("/tmp/gemini_session_test.html", "w") as f:
                    f.write(html)
                print("页面已保存到 /tmp/gemini_session_test.html")
            
            # 提取 SNlM0e
            snlm0e_patterns = [
                r'"SNlM0e":"([^"]+)"',
                r'SNlM0e["\s:]+["\']([^"\']+)["\']',
                r'"at":"([^"]+)"',
            ]
            
            for pattern in snlm0e_patterns:
                match = re.search(pattern, html)
                if match:
                    snlm0e = match.group(1)
                    print(f"✅ 找到 SNlM0e: {snlm0e[:40]}...")
                    return True
            
            print("❌ 未找到 SNlM0e")
            return False
            
    except Exception as e:
        print(f"❌ 请求失败: {e}")
        return False


def test_with_header_cookie(use_proxy: bool = True):
    """使用 headers["Cookie"] 方式"""
    print(f"\n{'='*60}")
    print(f"测试方式: headers['Cookie']")
    print(f"使用代理: {use_proxy}")
    print(f"{'='*60}\n")
    
    client_kwargs = {
        "timeout": 30.0,
        "follow_redirects": True,
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cookie": COOKIE_STR,
        }
    }
    
    if use_proxy:
        client_kwargs["proxy"] = PROXY_URL
    
    try:
        with httpx.Client(**client_kwargs) as client:
            resp = client.get("https://gemini.google.com")
            print(f"HTTP 状态码: {resp.status_code}")
            print(f"最终 URL: {resp.url}")
            
            html = resp.text
            print(f"页面长度: {len(html)} 字符")
            
            # 检查是否被重定向到登录页面
            if "accounts.google.com" in html.lower() or "sign in" in html.lower():
                print("⚠️  被重定向到登录页面")
                with open("/tmp/gemini_header_test.html", "w") as f:
                    f.write(html)
                print("页面已保存到 /tmp/gemini_header_test.html")
            
            # 提取 SNlM0e
            snlm0e_patterns = [
                r'"SNlM0e":"([^"]+)"',
                r'SNlM0e["\s:]+["\']([^"\']+)["\']',
                r'"at":"([^"]+)"',
            ]
            
            for pattern in snlm0e_patterns:
                match = re.search(pattern, html)
                if match:
                    snlm0e = match.group(1)
                    print(f"✅ 找到 SNlM0e: {snlm0e[:40]}...")
                    return True
            
            print("❌ 未找到 SNlM0e")
            return False
            
    except Exception as e:
        print(f"❌ 请求失败: {e}")
        return False


def main():
    print("=" * 60)
    print("Gemini Cookie 测试")
    print("=" * 60)
    print(f"Cookie 长度: {len(COOKIE_STR)} 字符")
    
    # 测试 1: session.cookies.set() + 代理
    result1 = test_with_session_cookies(use_proxy=True)
    
    # 测试 2: session.cookies.set() + 无代理
    result2 = test_with_session_cookies(use_proxy=False)
    
    # 测试 3: headers["Cookie"] + 代理
    result3 = test_with_header_cookie(use_proxy=True)
    
    # 测试 4: headers["Cookie"] + 无代理
    result4 = test_with_header_cookie(use_proxy=False)
    
    # 总结
    print("\n" + "=" * 60)
    print("测试结果总结")
    print("=" * 60)
    print(f"session.cookies.set() + 代理: {'✅' if result1 else '❌'}")
    print(f"session.cookies.set() + 无代理: {'✅' if result2 else '❌'}")
    print(f"headers['Cookie'] + 代理: {'✅' if result3 else '❌'}")
    print(f"headers['Cookie'] + 无代理: {'✅' if result4 else '❌'}")


if __name__ == "__main__":
    main()
