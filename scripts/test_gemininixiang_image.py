#!/usr/bin/env python3
"""
直接测试 gemininixiang 的图片识别功能
"""

import sys
import os
import json
import base64

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gemininixiang.client import GeminiClient

def main():
    # 读取配置
    config_path = "gemininixiang/config_data.json"
    with open(config_path, 'r') as f:
        config = json.load(f)
    
    print("配置信息:")
    print(f"  SNLM0E: {config.get('SNLM0E', '')[:50]}...")
    print(f"  SECURE_1PSID: {config.get('SECURE_1PSID', '')[:50]}...")
    print(f"  PUSH_ID: {config.get('PUSH_ID', '')}")
    print(f"  FULL_COOKIE 长度: {len(config.get('FULL_COOKIE', ''))}")
    print()
    
    # 创建客户端
    client = GeminiClient(
        secure_1psid=config.get("SECURE_1PSID", ""),
        secure_1psidts=config.get("SECURE_1PSIDTS", ""),
        snlm0e=config.get("SNLM0E", ""),
        cookies_str=config.get("FULL_COOKIE", ""),
        push_id=config.get("PUSH_ID", ""),
        model_ids=config.get("MODEL_IDS", {}),
        debug=True,
    )
    
    # 创建一个简单的测试图片 (红色方块)
    try:
        from PIL import Image
        import io
        img = Image.new('RGB', (100, 100), color='red')
        img_buffer = io.BytesIO()
        img.save(img_buffer, format='JPEG')
        image_data = img_buffer.getvalue()
        image_base64 = base64.b64encode(image_data).decode()
        print(f"创建测试图片: {len(image_data)} bytes")
    except ImportError:
        print("PIL 未安装，使用预设的测试图片")
        # 最小的有效 JPEG
        image_base64 = "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAABAAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAn/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAAAAX/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEAPwCwAB//2Q=="
    
    # 构建 OpenAI 格式消息
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "这是什么颜色的图片？"},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{image_base64}"
                    }
                }
            ]
        }
    ]
    
    print("\n发送图片识别请求...")
    try:
        response = client.chat(messages=messages)
        print(f"\n响应: {response.to_dict()}")
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
