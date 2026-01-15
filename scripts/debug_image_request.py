#!/usr/bin/env python3
"""
调试 Gemini 图片请求
直接测试图片上传和请求格式
"""

import json
import base64
import httpx
import re
import random
import uuid
import time
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# from app.core.config import settings

def get_credentials():
    """获取凭证"""
    # 从数据库获取凭证
    import sqlite3
    conn = sqlite3.connect("data/credentials.db")
    cursor = conn.cursor()
    cursor.execute("SELECT credentials FROM credentials WHERE provider = 'gemini' AND type = 'oauth-web-c'")
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return json.loads(row[0])
    return None

def upload_image(session: httpx.Client, image_data: bytes, push_id: str, mime_type: str = "image/jpeg") -> str:
    """上传图片"""
    upload_url = "https://push.clients6.google.com/upload/"
    filename = f"image_{random.randint(100000, 999999)}.png"
    
    browser_headers = {
        "accept": "*/*",
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
        "origin": "https://gemini.google.com",
        "referer": "https://gemini.google.com/",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-site",
        "x-browser-channel": "stable",
        "x-browser-copyright": "Copyright 2025 Google LLC. All Rights reserved.",
        "x-browser-validation": "Aj9fzfu+SaGLBY9Oqr3S7RokOtM=",
        "x-browser-year": "2025",
        "x-client-data": "CIa2yQEIpbbJAQipncoBCNvaygEIk6HLAQiFoM0BCJaMzwEIkZHPAQiSpM8BGOyFzwEYsobPAQ==",
    }
    
    # 第一步：获取 upload_id
    init_headers = {
        **browser_headers,
        "content-type": "application/x-www-form-urlencoded;charset=utf-8",
        "push-id": push_id,
        "x-goog-upload-command": "start",
        "x-goog-upload-header-content-length": str(len(image_data)),
        "x-goog-upload-protocol": "resumable",
        "x-tenant-id": "bard-storage",
    }
    
    print(f"[1] 初始化上传...")
    init_resp = session.post(upload_url, data={"File name": filename}, headers=init_headers)
    print(f"    状态: {init_resp.status_code}")
    
    upload_id = init_resp.headers.get("x-guploader-uploadid")
    if not upload_id:
        print(f"    错误: 未获取到 upload_id")
        print(f"    响应头: {dict(init_resp.headers)}")
        return None
    
    print(f"    Upload ID: {upload_id[:50]}...")
    
    # 第二步：上传图片数据
    final_upload_url = f"{upload_url}?upload_id={upload_id}&upload_protocol=resumable"
    
    upload_headers = {
        **browser_headers,
        "content-type": "application/x-www-form-urlencoded;charset=utf-8",
        "push-id": push_id,
        "x-goog-upload-command": "upload, finalize",
        "x-goog-upload-offset": "0",
        "x-tenant-id": "bard-storage",
        "x-client-pctx": "CgcSBWjK7pYx",
    }
    
    print(f"[2] 上传图片数据 ({len(image_data)} bytes)...")
    upload_resp = session.post(final_upload_url, headers=upload_headers, content=image_data)
    print(f"    状态: {upload_resp.status_code}")
    print(f"    响应: {upload_resp.text[:500] if len(upload_resp.text) > 500 else upload_resp.text}")
    
    # 提取图片路径
    response_text = upload_resp.text
    image_path = None
    
    try:
        response_json = json.loads(response_text)
        # 递归查找路径
        def find_path(data):
            if isinstance(data, str) and data.startswith("/contrib_service/"):
                return data
            elif isinstance(data, dict):
                for v in data.values():
                    r = find_path(v)
                    if r: return r
            elif isinstance(data, list):
                for item in data:
                    r = find_path(item)
                    if r: return r
            return None
        image_path = find_path(response_json)
    except:
        match = re.search(r'/contrib_service/[^\s"\']+', response_text)
        if match:
            image_path = match.group(0)
    
    print(f"    图片路径: {image_path}")
    return image_path

def build_request_data(text: str, image_path: str, mime_type: str, snlm0e: str) -> str:
    """构建请求数据"""
    session_id = str(uuid.uuid4()).upper()
    timestamp = int(time.time() * 1000)
    
    # 图片数据结构
    image_data = None
    if image_path:
        filename = f"image_{random.randint(100000, 999999)}.png"
        image_data = [[[image_path, 1, None, mime_type], filename]]
    
    inner_data = [
        [text, 0, None, image_data, None, None, 0],
        ["zh-CN"],
        ["", "", "", None, None, None, None, None, None, ""],
        snlm0e,
        None,
        None,
        [1],
        1,
        None,
        None,
        1,
        0,
        None,
        None,
        None,
        None,
        None,
        [[1]],  # 模型选择
        0,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        1,
        None,
        None,
        [4],
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        [1],
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        0,
        None,
        None,
        None,
        None,
        None,
        session_id,
        None,
        [],
        None,
        None,
        None,
        None,
        [timestamp // 1000, (timestamp % 1000) * 1000000]
    ]
    
    inner_json = json.dumps(inner_data, ensure_ascii=False, separators=(',', ':'))
    outer_data = [None, inner_json]
    return json.dumps(outer_data, ensure_ascii=False, separators=(',', ':'))

def send_chat_request(session: httpx.Client, text: str, image_path: str, mime_type: str, snlm0e: str, bl: str):
    """发送聊天请求"""
    url = "https://gemini.google.com/_/BardChatUi/data/assistant.lamda.BardFrontendService/StreamGenerate"
    
    params = {
        "bl": bl,
        "f.sid": "",
        "hl": "zh-CN",
        "_reqid": str(random.randint(100000, 999999)),
        "rt": "c",
    }
    
    req_data = build_request_data(text, image_path, mime_type, snlm0e)
    
    form_data = {
        "f.req": req_data,
        "at": snlm0e,
    }
    
    model_id = "56fdd199312815e2"  # flash
    model_headers = {
        "x-goog-ext-525001261-jspb": json.dumps([1, None, None, None, model_id, None, None, 0, [4], None, None, 2], separators=(',', ':')),
    }
    
    print(f"\n[3] 发送聊天请求...")
    print(f"    文本: {text}")
    print(f"    图片路径: {image_path}")
    
    # 打印请求数据中的图片部分
    try:
        outer = json.loads(req_data)
        inner = json.loads(outer[1])
        print(f"    inner[0] (消息+图片): {json.dumps(inner[0], ensure_ascii=False)}")
    except Exception as e:
        print(f"    解析请求数据失败: {e}")
    
    resp = session.post(url, params=params, data=form_data, headers=model_headers, timeout=60.0)
    print(f"    状态: {resp.status_code}")
    print(f"    响应长度: {len(resp.text)}")
    
    # 保存完整响应
    with open("debug_image_response.txt", "w", encoding="utf-8") as f:
        f.write(resp.text)
    print(f"    完整响应已保存到 debug_image_response.txt")
    
    # 解析响应
    lines = resp.text.split("\n")
    for line in lines:
        line = line.strip()
        if not line or line.startswith(")]}'") or line.isdigit():
            continue
        try:
            data = json.loads(line)
            if isinstance(data, list) and len(data) > 0 and isinstance(data[0], list):
                actual_data = data[0]
                if len(actual_data) >= 3 and actual_data[0] == "wrb.fr" and actual_data[2]:
                    inner_json = json.loads(actual_data[2])
                    print(f"\n    解析的 inner_json 结构:")
                    print(f"    - inner_json[0]: {inner_json[0] if len(inner_json) > 0 else 'N/A'}")
                    print(f"    - inner_json[1] (会话ID): {inner_json[1] if len(inner_json) > 1 else 'N/A'}")
                    print(f"    - inner_json[4] (候选回复): {inner_json[4] if len(inner_json) > 4 else 'N/A'}")
                    
                    # 检查最后一个元素 (true/false)
                    if len(inner_json) > 0:
                        last_elem = inner_json[-1]
                        print(f"    - 最后元素: {last_elem}")
                    
                    if inner_json[4]:
                        candidates = inner_json[4]
                        if candidates and len(candidates) > 0:
                            candidate = candidates[0]
                            if candidate and len(candidate) > 1 and candidate[1]:
                                text = candidate[1][0] if isinstance(candidate[1], list) else candidate[1]
                                print(f"\n    ✅ 成功获取回复: {text[:200]}...")
                    else:
                        print(f"\n    ❌ inner_json[4] 为空，无候选回复")
        except Exception as e:
            continue
    
    return resp.text

def main():
    print("=" * 60)
    print("Gemini 图片请求调试")
    print("=" * 60)
    
    # 获取凭证
    creds = get_credentials()
    if not creds:
        print("错误: 未找到 oauth-web-c 凭证")
        return
    
    print(f"\n凭证信息:")
    print(f"  SECURE_1PSID: {creds.get('SECURE_1PSID', '')[:30]}...")
    print(f"  SNLM0E: {creds.get('SNLM0E', '')[:30]}...")
    print(f"  PUSH_ID: {creds.get('PUSH_ID', '')}")
    
    # 创建会话
    session = httpx.Client(
        timeout=120.0,
        follow_redirects=True,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            "Origin": "https://gemini.google.com",
            "Referer": "https://gemini.google.com/",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    )
    
    # 设置 cookies
    if creds.get("FULL_COOKIE"):
        for item in creds["FULL_COOKIE"].split(";"):
            item = item.strip()
            if "=" in item:
                key, value = item.split("=", 1)
                session.cookies.set(key.strip(), value.strip(), domain=".google.com")
    else:
        session.cookies.set("__Secure-1PSID", creds["SECURE_1PSID"], domain=".google.com")
        if creds.get("SECURE_1PSIDTS"):
            session.cookies.set("__Secure-1PSIDTS", creds["SECURE_1PSIDTS"], domain=".google.com")
    
    # 获取 BL
    print(f"\n获取 BL...")
    resp = session.get("https://gemini.google.com")
    match = re.search(r'"cfb2h":"([^"]+)"', resp.text)
    bl = match.group(1) if match else "boq_assistant-bard-web-server_20241209.00_p0"
    print(f"  BL: {bl}")
    
    # 创建测试图片 (简单的红色方块)
    print(f"\n创建测试图片...")
    try:
        from PIL import Image
        import io
        img = Image.new('RGB', (100, 100), color='red')
        img_buffer = io.BytesIO()
        img.save(img_buffer, format='JPEG')
        image_data = img_buffer.getvalue()
        mime_type = "image/jpeg"
        print(f"  图片大小: {len(image_data)} bytes")
    except ImportError:
        print("  PIL 未安装，使用预设的测试图片数据")
        # 最小的有效 JPEG
        image_data = base64.b64decode(
            "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRof"
            "Hh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwh"
            "MjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAAR"
            "CAABAAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAn/xAAUEAEAAAAAAAAAAAAAAAAA"
            "AAAA/8QAFQEBAQAAAAAAAAAAAAAAAAAAAAX/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMB"
            "AAIRAxEAPwCwAB//2Q=="
        )
        mime_type = "image/jpeg"
        print(f"  图片大小: {len(image_data)} bytes")
    
    # 上传图片
    push_id = creds.get("PUSH_ID", "")
    if not push_id:
        print("\n错误: 未配置 PUSH_ID")
        return
    
    image_path = upload_image(session, image_data, push_id, mime_type)
    if not image_path:
        print("\n错误: 图片上传失败")
        return
    
    # 发送聊天请求
    snlm0e = creds.get("SNLM0E", "")
    send_chat_request(session, "这是什么图片？请描述一下", image_path, mime_type, snlm0e, bl)
    
    session.close()

if __name__ == "__main__":
    main()
