#!/usr/bin/env python3
"""
对比 gemininixiang 和我们的实现在处理图片时的请求数据
"""

import sys
import json
import base64
import httpx

sys.path.insert(0, "gemininixiang")

CONFIG_FILE = "gemininixiang/config_data.json"

def load_config():
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def test_gemininixiang_image():
    """测试 gemininixiang 处理图片"""
    from client import GeminiClient
    
    config = load_config()
    
    client = GeminiClient(
        secure_1psid=config["SECURE_1PSID"],
        snlm0e=config["SNLM0E"],
        cookies_str=config.get("FULL_COOKIE", ""),
        push_id=config.get("PUSH_ID"),
        model_ids=config.get("MODEL_IDS"),
        debug=True,
    )
    
    # 下载测试图片
    img_url = "https://www.google.com/images/branding/googlelogo/2x/googlelogo_color_272x92dp.png"
    resp = httpx.get(img_url, timeout=30)
    img_data = resp.content
    img_b64 = base64.b64encode(img_data).decode()
    
    print("=" * 60)
    print("gemininixiang 图片上传测试")
    print("=" * 60)
    
    # 上传图片
    print(f"\n图片大小: {len(img_data)} bytes")
    
    try:
        image_path = client._upload_image(img_data, "image/png")
        print(f"上传成功，路径: {image_path}")
        print(f"路径长度: {len(image_path)}")
    except Exception as e:
        print(f"上传失败: {e}")
        return
    
    # 构建请求数据
    images = [{"mime_type": "image/png", "data": img_b64}]
    req_data = client._build_request_data("描述这张图片", images, [image_path], "gemini-3.0-flash")
    
    # 解析并打印
    outer = json.loads(req_data)
    inner = json.loads(outer[1])
    
    print(f"\n请求数据 inner[0]: {inner[0]}")
    print(f"\n完整 inner 数组长度: {len(inner)}")


if __name__ == "__main__":
    test_gemininixiang_image()
