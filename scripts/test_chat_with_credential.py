#!/usr/bin/env python3
"""测试带凭证选择的 Chat API 接口"""

import httpx

# 测试带 X-Credential 请求头的请求
url = "http://localhost:8002/v1/chat/completions"
headers = {
    "Authorization": "Bearer sk-gemini",
    "Content-Type": "application/json",
    # "X-Credential": "your-credential-key-here"  # 可选：指定凭证
}

data = {
    "model": "gemini-2.5-flash",
    "messages": [{"role": "user", "content": "你好，请用一句话介绍你自己"}],
    "stream": False
}

response = httpx.post(url, headers=headers, json=data, timeout=30)
print(f"Status: {response.status_code}")
print(f"Response: {response.json()}")
