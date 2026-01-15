#!/usr/bin/env python3
"""
添加 Gemini Web 消费者版凭证到 token.json

使用方法:
1. 从浏览器获取完整 cookie (DevTools -> Network -> 任意请求 -> Headers -> Cookie)
2. 从页面源码获取 SNlM0E (查看源代码 -> 搜索 SNlM0e)
3. 从 Network 面板获取 push-id (上传图片请求的 push-id 头)
4. 运行此脚本
"""

import json
import os

def main():
    # 从 gemininixiang/config_data.json 读取配置作为参考
    config_path = "gemininixiang/config_data.json"
    if os.path.exists(config_path):
        with open(config_path, 'r') as f:
            ref_config = json.load(f)
        print("从 gemininixiang/config_data.json 读取配置:")
        print(f"  SNLM0E: {ref_config.get('SNLM0E', '')[:50]}...")
        print(f"  SECURE_1PSID: {ref_config.get('SECURE_1PSID', '')[:50]}...")
        print(f"  PUSH_ID: {ref_config.get('PUSH_ID', '')}")
        print(f"  FULL_COOKIE 长度: {len(ref_config.get('FULL_COOKIE', ''))}")
        print()
    else:
        print("未找到 gemininixiang/config_data.json")
        ref_config = {}
    
    # 读取现有 token.json
    token_path = "data/token.json"
    if os.path.exists(token_path):
        with open(token_path, 'r') as f:
            tokens = json.load(f)
    else:
        tokens = {}
    
    # 确保 gemini 结构存在
    if "gemini" not in tokens:
        tokens["gemini"] = {}
    if "oauth-web-c" not in tokens["gemini"]:
        tokens["gemini"]["oauth-web-c"] = {}
    
    # 使用 gemininixiang 的配置
    if ref_config:
        credential_key = ref_config.get("SECURE_1PSID", "")[:20] + "..."
        credential_data = {
            "SECURE_1PSID": ref_config.get("SECURE_1PSID", ""),
            "SECURE_1PSIDTS": ref_config.get("SECURE_1PSIDTS", ""),
            "SNLM0E": ref_config.get("SNLM0E", ""),
            "PUSH_ID": ref_config.get("PUSH_ID", ""),
            "FULL_COOKIE": ref_config.get("FULL_COOKIE", ""),
            "SAPISID": ref_config.get("SAPISID", ""),
            "SID": ref_config.get("SID", ""),
            "HSID": ref_config.get("HSID", ""),
            "SSID": ref_config.get("SSID", ""),
            "APISID": ref_config.get("APISID", ""),
            "MODEL_IDS": ref_config.get("MODEL_IDS", {}),
            "status": "active",
            "note": "从 gemininixiang 导入"
        }
        
        # 使用 SECURE_1PSID 作为 key
        key = ref_config.get("SECURE_1PSID", "default")
        tokens["gemini"]["oauth-web-c"][key] = credential_data
        
        # 保存
        with open(token_path, 'w') as f:
            json.dump(tokens, f, indent=2, ensure_ascii=False)
        
        print(f"✅ 已添加凭证到 {token_path}")
        print(f"   Key: {key[:30]}...")
    else:
        print("❌ 无法添加凭证，请先配置 gemininixiang/config_data.json")

if __name__ == "__main__":
    main()
