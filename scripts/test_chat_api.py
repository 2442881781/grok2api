#!/usr/bin/env python3
"""测试 Chat API 接口"""

from openai import OpenAI

client = OpenAI(base_url="http://localhost:8002/v1", api_key="sk-gemini")

response = client.chat.completions.create(
    model="gemini-2.5-flash",  # 使用正确的模型名
    messages=[{"role": "user", "content": "你好，请用一句话介绍你自己"}]
)

print("Response:")
print(response.choices[0].message.content)
