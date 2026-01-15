#!/usr/bin/env python3
"""
使用 gemininixiang 项目测试 Gemini Cookie
"""

import sys
sys.path.insert(0, "/Users/xiangfeng/obj/aiObj/gemininixiang")

from client import GeminiClient

# 当前 Cookie
COOKIE_STR = """__Secure-ENID=25.SE=KE3yXE-D_89_LuvF03B4OM-X_DktuQFXkEmWk46Ih6MXtcyGIHlAuFmlMXrl9QFvzDIqhF22xgOWidsDYxgx3iWArfU26tSUXPBcKCeFWvVbsgemruOECOZUt3NH-LF3TzTS8lBZoyOpCKmmU6hqEslPLB1TwmBLSJ351dJzlXBH60L6-hkExqFD3XzYqMt9UMDqLpm5PhkyzjFaqTjmPlTLevOcelo_bpIV9N8gzVWcVXwrSp6aposFH5FRDuHCLlPyoJXz3k-fu7eRa_yZaGqdWEPDFa7_fkN_pbFmy6BtBIMk44llpmTDf-7KLiDD-MD0S5h6EqsefFpXSs_rmNCM-Atzog; _ga=GA1.1.805480482.1743396482; _gcl_au=1.1.1260195250.1764559880; __Secure-BUCKET=CBU; SEARCH_SAMESITE=CgQI358B; AEC=AaJma5ueIgc8zNazp-J5x_NhiaDdIMn9RB1jvkppKRGjvDb0ZSPlDdNgCck; SID=g.a0004gieEcCdfpixRvz0k78U_OSdAhMqBDqm2gjp-ptY5Ok_GanixLiJq-8ym7iFlZeZHeagMAACgYKATcSARcSFQHGX2MiXyBFRLRly5e7JfgYulLZjxoVAUF8yKoH1MEZzyWCnqrrupcgjpuC0076; __Secure-1PSID=g.a0004gieEcCdfpixRvz0k78U_OSdAhMqBDqm2gjp-ptY5Ok_GaniSICTCRmb1nPIu_YrsTWidQACgYKAYESARcSFQHGX2Mi_UVcIPWtWsNGqQPAcEk4PBoVAUF8yKrXyFOVRLxVPxi1YhYo6gUj0076; __Secure-3PSID=g.a0004gieEcCdfpixRvz0k78U_OSdAhMqBDqm2gjp-ptY5Ok_GaniUMsmjUAcxvwvmact5xco9wACgYKAZoSARcSFQHGX2MiJ9SExmQwZo8tJgHXHlFvnxoVAUF8yKqjEYoO9vyCLcl4kNLRhCsa0076; HSID=AR70sWCkk_1WdgsiV; SSID=A6MtMdRnOn9trBD_z; APISID=zkkjfVwAZti-DZtq/A9ZlbajbUSdCYSQuS; SAPISID=eSMstG_6WzcUddq8/A7S7k1e2_LmBZbi0h; __Secure-1PAPISID=eSMstG_6WzcUddq8/A7S7k1e2_LmBZbi0h; __Secure-3PAPISID=eSMstG_6WzcUddq8/A7S7k1e2_LmBZbi0h; GOOGLE_ABUSE_EXEMPTION=ID=a6feabed267c62ef:TM=1766711510:C=>:IP=154.217.240.148-:S=lpyEIzrIkYJG62jSSYjzjg; COMPASS=gemini-pd=CjwACWuJV93jFYb_b6k1ZbZc5AVi75OXfwVJx6huPFdJgLZgT-iphNSBtyIyTho-2Gurv4U86El7hPmdVFUQ1-S8ygYaXQAJa4lXbKppHVVUssJdQfx_MNLFpg9b14BA-Seqvwc8Zq5GMjFLEP_Y2Lu7R9iWYdEd0mG2noC_97LciYld_xYfQ-gbdnVktYUQdG9vXVOYlfUx39EVUthl0zH4PSABMAE; NID=527=QYzOemvTmGUArTsO-MviY3adxz9EucgWeEtxnyffzFAvoAa9jXH8ZnFG2QYI8cGzORuf5Zs1_pOL2lV9BMwY1zg-q0o4TptEQwZAFsWMRj28ujCj1aWRTl8hWaVi7bDDDX8TEXwo2BTAsyPwJugFJWcNa8pcZ5Ma50Q4Y3Q6b7chVNnCXIckEvScqjvYA_843m-XYKFdmb8OC68hsK5Lj9Pdu8-fD9UZGrBm7IqNmf4GeMhsskqL6ApeMwqAkLGzzR9z0RBBFvEXW_4NVZfLVU7SU0G5XAbuskB8eSorKEsuplSETEdluJCTxhUHCUy4Q6nYPmE5C1Jc1OUSlnsTPrgQdGA9wn5VUksrX67YZl0EHC1geWvZblzWtCGo2L1N3jDaKyn5R5iRJhgIFz0nViM3akUDm9OSisIH5KQas9WHYebFeyxrgryzD0mhEzZIRpq1rLDA74q9VdiZYYsjIkkP3Go4huYCE5OqVc42OZ9WcmbjK6g40gYp6XyzSwskkZYwo3OGhf3nlvH0cZV0HVx3Hz3BSMcDBZXfQ80SOuRRRQBoXm7FXgA5-JviX8ZlVk5x5ZMKZ2E3YMs3KioccW4k_RbcqsVOtjWDV4YY8_m_1A7wrmkUh30wtCY-EEkfpAxomaRLeFfU3o1GEIWSDnV1FDWLOfYt6hOQdUcKnByn6MVDC7sQPUW6cE8GKUoV4hEP8tg_KthnisHeQez0jZFBnxES0a_sWqoWA6SEIicrFbIDSqoavUuGkElb9uQ2PuIHAPa-DARHtJjC4C2C2qJ9Z8lFdPkIQcwgjrPzh7doT2Mn3upsZKj17UrfuQab31XPcGSI9Oj7Y3Ra6zZ6izp1mbBcJ-oT0L4IhXGIeBPyTH1faGuIqt6N80u9nV7dRui3E4dpuW8WkdzJ5UZVM-rwVYfICdII4156s86waoHhw2zAqxNW1IC5bwBFsvAafJ2aupjwlIf4B-QoYEjlzs59bej0Y4Cye7H3azh9YKXCNjDCZDDthm5fYnm8K-DhLC3hR889Uo3HfdlvSUC75tt8bk_RKM1v3p6AVOpO2O7m48rXIz9_qDiSUzMFfW3rj4C5bjS1SaofubRqQt73eyoxfLT7sk2LkpNbIg5xc4pwTWe1PG3CBIhekMBZ7lf4Q0hurvRPzCXYlcwj8Jzdf09QSEqDPVr0AbNRG3kwJ8E_-1QqAShTRZmHJWJi-qEkzu42fYiwQ_8OJ9qjWJfmHDNizsRjRkA; S=billing-ui-v3=ee5tACceuuKpbYHpySHDeoLLZbg687LB:billing-ui-v3-efe=ee5tACceuuKpbYHpySHDeoLLZbg687LB; __Secure-1PSIDTS=sidts-CjEBflaCdU6NKA0UUlPBcv1LLigO1IAIFuiJT9XucvqFiswK82Ae2AdahJA-lOCUgyXoEAA; __Secure-3PSIDTS=sidts-CjEBflaCdU6NKA0UUlPBcv1LLigO1IAIFuiJT9XucvqFiswK82Ae2AdahJA-lOCUgyXoEAA; _ga_BF8Q35BMLM=GS2.1.s1766711510$o7$g1$t1766715029$j60$l0$h0; _ga_WC57KJ50ZZ=GS2.1.s1766711508$o18$g1$t1766715033$j53$l0$h0; SIDCC=AKEyXzU2zHe8kCMe3Jf1d_cYoNfJizJnIWauTA5VdTbJavxli501Uffk7hVEohOz9tQoL2S0sA; __Secure-1PSIDCC=AKEyXzXAXIumqY2x7HPseTEYyFgtjoquuxxpNAI99DrizhNapK-6QgUhKG-hYXuw9lJLBp0Wizg; __Secure-3PSIDCC=AKEyXzXTiAaDPRq9aJz3M8ovTtQtNQFnlxZ0wPPerkcyjndSBD32f4DCAevoJiBTdnma73oMP5E"""


def extract_secure_1psid(cookie_str: str) -> str:
    """从 Cookie 字符串中提取 __Secure-1PSID"""
    for item in cookie_str.split(";"):
        item = item.strip()
        if item.startswith("__Secure-1PSID="):
            return item.split("=", 1)[1]
    return ""


def fetch_tokens_from_page(cookie_str: str) -> dict:
    """从 Gemini 页面自动获取 SNLM0E、PUSH_ID (参考 gemininixiang 项目)"""
    import httpx
    import re
    
    result = {"snlm0e": "", "push_id": ""}
    
    session = httpx.Client(
        timeout=30.0,
        follow_redirects=True,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
        proxy="http://127.0.0.1:10808",  # 使用代理
    )
    
    # 设置 cookies
    for item in cookie_str.split(";"):
        item = item.strip()
        if "=" in item:
            key, value = item.split("=", 1)
            session.cookies.set(key.strip(), value.strip(), domain=".google.com")
    
    resp = session.get("https://gemini.google.com")
    print(f"HTTP 状态码: {resp.status_code}")
    print(f"页面长度: {len(resp.text)} 字符")
    
    html = resp.text
    
    # 检查是否登录
    if "登录" in html or "Sign in" in html:
        print("⚠️  页面显示登录按钮，可能未登录")
    
    # 获取 SNLM0E (AT Token) - 使用 gemininixiang 的模式
    snlm0e_patterns = [
        r'"SNlM0e":"([^"]+)"',
        r'SNlM0e["\s:]+["\']([^"\']+)["\']',
        r'"at":"([^"]+)"',
    ]
    for pattern in snlm0e_patterns:
        match = re.search(pattern, html)
        if match:
            result["snlm0e"] = match.group(1)
            break
    
    # 获取 PUSH_ID - 使用 gemininixiang 的模式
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
            break
    
    # 保存页面用于调试
    with open("debug_gemini_page.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("📄 页面已保存到 debug_gemini_page.html")
    
    return result


def main():
    print("=" * 60)
    print("使用 gemininixiang 项目测试 Gemini Cookie")
    print("=" * 60)
    
    # 提取必要的值
    secure_1psid = extract_secure_1psid(COOKIE_STR)
    print(f"\n__Secure-1PSID: {secure_1psid[:50]}...")
    
    # 获取 SNlM0e 和 PUSH_ID
    print("\n正在获取 SNlM0e 和 PUSH_ID...")
    tokens = fetch_tokens_from_page(COOKIE_STR)
    
    snlm0e = tokens.get("snlm0e", "")
    push_id = tokens.get("push_id", "")
    
    if not snlm0e:
        print("❌ 无法获取 SNlM0e token，Cookie 可能已过期")
        return
    
    print(f"✅ SNlM0e: {snlm0e[:50]}...")
    if push_id:
        print(f"✅ PUSH_ID: {push_id}")
    else:
        print("⚠️  未获取到 PUSH_ID（图片上传可能不可用）")
    
    # 创建客户端
    print("\n正在创建 GeminiClient...")
    try:
        client = GeminiClient(
            secure_1psid=secure_1psid,
            snlm0e=snlm0e,
            cookies_str=COOKIE_STR,
            push_id=push_id or None,
            debug=True,
        )
        print("✅ 客户端创建成功")
    except Exception as e:
        print(f"❌ 客户端创建失败: {e}")
        return
    
    # 发送测试消息
    print("\n正在发送测试消息...")
    try:
        response = client.chat(message="你好，请用一句话介绍你自己")
        print(f"\n✅ 响应成功!")
        print(f"回复: {response.choices[0].message.content}")
    except Exception as e:
        print(f"❌ 请求失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
