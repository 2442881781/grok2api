# app/services/oauth/gemini_har_parser.py
"""
Gemini HAR 解析器

从 HAR 文件、cURL 命令、请求头等多种格式中自动提取 Gemini Cookie。
参考: gemini.google-2api-python 项目的 har_parser.py

支持格式:
- HAR 文件 (浏览器导出)
- cURL 命令
- 请求头文本
- 纯 Cookie 字符串
"""

import json
import re
from urllib.parse import urlparse, parse_qs, unquote
from typing import Dict, Any, Optional, Tuple, List

from app.core.logger import logger


def extract_best_json(text: str) -> Optional[Dict]:
    """
    从混乱的文本中提取最大/最可能的有效 JSON 对象
    """
    text = text.strip().replace('\ufeff', '')
    
    # 1. 尝试直接解析
    try:
        return json.loads(text)
    except:
        pass

    # 2. 尝试寻找最外层的 {}
    starts = [m.start() for m in re.finditer(r'\{', text)]
    
    if not starts:
        return None

    for start in starts:
        end_search = text.rfind('}')
        if end_search == -1 or end_search < start:
            continue
            
        candidate_str = text[start : end_search + 1]
        
        # 去除 JSON 之前的特殊字符
        if candidate_str.startswith(')]}\''):
            candidate_str = candidate_str[4:]
        
        try:
            data = json.loads(candidate_str)
            if isinstance(data, dict):
                return data 
        except:
            continue
            
    return None


def parse_cookies_from_header_list(headers: List[Dict]) -> Dict[str, str]:
    """从 HAR 格式的 headers 列表中提取 Cookie"""
    cookie_str = ""
    for header in headers:
        if header.get('name', '').lower() == 'cookie':
            cookie_str = header.get('value', '')
            break
    return parse_cookies_from_string(cookie_str)


def parse_cookies_from_string(cookie_string: str) -> Dict[str, str]:
    """从 Cookie 字符串中提取关键 Cookie"""
    if not cookie_string:
        return {}
        
    # Gemini 相关的 Cookie 关键词
    target_keywords = [
        'PSID', 'PSIDTS', 'PSIDCC', 'SID', 'APISID', 'HSID', 'SSID', 
        'SAPISID', 'ENID', 'AEC', 'NID', 'SIDCC', 'C_SES', 'C_OSES'
    ]
    
    cookies = {}
    cookie_string = cookie_string.split('"}')[0].split('"]')[0]
    
    parts = cookie_string.split(';')
    for pair in parts:
        if '=' in pair:
            name, value = pair.split('=', 1)
            name = name.strip()
            value = value.strip()
            
            # 清理 value
            value = value.strip('"\'')
            for sep in ['"}', '"]', '}', '\n', '\r', '\t']:
                if sep in value:
                    value = value.split(sep)[0]
            
            # 检查是否包含目标关键词
            if any(keyword in name for keyword in target_keywords):
                cookies[name] = value
                 
    return cookies


def parse_har_content(har_content: str) -> Tuple[bool, Optional[Dict], List[str]]:
    """解析 HAR 文件内容"""
    logs = ["-> 尝试使用标准 HAR/JSON 解析..."]
    
    data = extract_best_json(har_content)
    if not data:
        logs.append("    [失败] 未找到有效的 JSON 结构")
        return (False, None, logs)
        
    target_entry = None
    
    def find_entry(obj):
        """递归查找包含 Gemini 请求的 entry"""
        if isinstance(obj, dict):
            url = obj.get('url', '')
            # 匹配 Gemini 相关的 URL
            if any(pattern in url for pattern in [
                '/StreamGenerate', 'f.sid', 'gemini.google.com', 
                'business.gemini.google', 'batchexecute'
            ]):
                return obj
            if 'request' in obj:
                res = find_entry(obj['request'])
                if res:
                    return res
            
            for key, value in obj.items():
                if isinstance(value, (dict, list)):
                    res = find_entry(value)
                    if res:
                        return res
        elif isinstance(obj, list):
            for item in obj:
                res = find_entry(item)
                if res:
                    return res
        return None

    # 优先检查标准的 log -> entries 结构
    if isinstance(data, dict) and 'log' in data and 'entries' in data['log']:
        for entry in reversed(data['log']['entries']):
            if 'request' in entry and 'url' in entry['request']:
                url = entry['request']['url']
                if any(p in url for p in ['/StreamGenerate', 'batchexecute', 'gemini.google']):
                    target_entry = entry['request']
                    break
    
    if not target_entry:
        target_entry = find_entry(data)

    if not target_entry:
        logs.append("    [失败] 未找到 Gemini API 请求记录")
        return (False, None, logs)
    
    logs.append("    [成功] 找到目标 API 请求记录")

    # 提取 Cookies
    extracted_cookies = {}
    
    # 方法1: 从 headers 中查找 Cookie
    if 'headers' in target_entry:
        extracted_cookies = parse_cookies_from_header_list(target_entry['headers'])
        logs.append(f"    [调试] 从 headers 提取到 {len(extracted_cookies)} 个 Cookie")
    
    # 方法2: 从 cookies 字段获取
    if not extracted_cookies and 'cookies' in target_entry and isinstance(target_entry['cookies'], list):
        temp_cookie_str = ""
        for c in target_entry['cookies']:
            temp_cookie_str += f"{c['name']}={c['value']}; "
        extracted_cookies = parse_cookies_from_string(temp_cookie_str)
        logs.append(f"    [调试] 从 cookies 字段提取到 {len(extracted_cookies)} 个 Cookie")
    
    # 方法3: 在整个 HAR 文件中搜索 Cookie
    if not extracted_cookies:
        def find_all_cookies(obj):
            cookies = {}
            if isinstance(obj, dict):
                for key in ['cookie', 'Cookie', 'cookies']:
                    if key in obj:
                        if isinstance(obj[key], str):
                            cookies.update(parse_cookies_from_string(obj[key]))
                        elif isinstance(obj[key], list):
                            for item in obj[key]:
                                if isinstance(item, dict) and 'name' in item and 'value' in item:
                                    cookies[item['name']] = item['value']
                
                for value in obj.values():
                    if isinstance(value, (dict, list)):
                        cookies.update(find_all_cookies(value))
            elif isinstance(obj, list):
                for item in obj:
                    if isinstance(item, (dict, list)):
                        cookies.update(find_all_cookies(item))
            return cookies
        
        all_cookies = find_all_cookies(data)
        for name in all_cookies:
            if any(keyword in name for keyword in ['PSID', 'PSIDTS', 'SID', 'APISID', 'C_SES']):
                extracted_cookies[name] = all_cookies[name]
        
        logs.append(f"    [调试] 从整个 HAR 文件搜索到 {len(extracted_cookies)} 个关键 Cookie")

    logs.append(f"    [状态] 提取到 {len(extracted_cookies)} 个关键 Cookie")

    if len(extracted_cookies) == 0:
        logs.append("    [⚠️ 警告] 请求头中未发现关键 Cookie！")
        return (False, None, logs)
        
    return (True, {"cookies": extracted_cookies}, logs)


def parse_text_segments(text_content: str) -> Tuple[bool, Optional[Dict], List[str]]:
    """解析非标准分段文本（cURL、请求头等）"""
    logs = ["-> 尝试使用非标准分段文本/正则解析..."]
    
    # 提取 Cookie
    cookie_header_value = ""
    
    # 匹配 Cookie: xxx 或 -H 'Cookie: xxx' 格式
    cookie_patterns = [
        r'(?:Cookie|cookie):\s*([^\r\n]+)',
        r"-H\s+['\"]Cookie:\s*([^'\"]+)['\"]",
        r'--cookie\s+["\']?([^"\']+)["\']?',
    ]
    
    for pattern in cookie_patterns:
        match = re.search(pattern, text_content, re.IGNORECASE)
        if match:
            cookie_header_value = match.group(1).strip()
            logs.append(f"    [成功] 从文本中提取到 Cookie 头")
            break
    
    # 如果没找到 Cookie 头，检查是否整个文本就是 Cookie 字符串
    if not cookie_header_value:
        if '__Secure-1PSID=' in text_content or '__Secure-3PSID=' in text_content:
            cookie_header_value = text_content
            logs.append("    [成功] 检测到纯 Cookie 字符串格式")

    extracted_cookies = parse_cookies_from_string(cookie_header_value)
    
    logs.append(f"    [状态] 提取到 {len(extracted_cookies)} 个关键 Cookie")
    
    if len(extracted_cookies) == 0:
        logs.append("    [⚠️ 警告] 未能提取到关键 Cookie")
        return (False, None, logs)
    
    return (True, {"cookies": extracted_cookies}, logs)


def parse_and_extract_cookies(raw_text: str) -> Tuple[bool, Optional[Dict], str]:
    """
    尝试所有解析方法，返回结果和详细日志
    
    Args:
        raw_text: 原始文本（HAR/cURL/请求头/Cookie字符串）
        
    Returns:
        (success, data, logs_str) 元组
        - success: 是否成功提取
        - data: {"cookies": {...}, "full_cookie_string": "..."} 或 None
        - logs_str: 解析日志字符串
    """
    if not raw_text or not raw_text.strip():
        return (False, None, "❌ 输入内容为空")
    
    raw_text = raw_text.strip()
    
    # 1. 尝试 HAR 文件/JSON 请求解析
    success, data, logs = parse_har_content(raw_text)
    if success and data:
        # 构建完整的 Cookie 字符串
        cookies = data.get("cookies", {})
        full_cookie = "; ".join([f"{k}={v}" for k, v in cookies.items()])
        data["full_cookie_string"] = full_cookie
        
        logs_str = "\n".join(logs) + "\n✅ 提取成功! (格式: HAR/JSON)"
        logger.info(f"[GeminiHARParser] HAR 解析成功，提取到 {len(cookies)} 个 Cookie")
        return (True, data, logs_str)

    # 2. 尝试手动粘贴的分段文本解析
    success, data, logs2 = parse_text_segments(raw_text)
    if success and data:
        cookies = data.get("cookies", {})
        full_cookie = "; ".join([f"{k}={v}" for k, v in cookies.items()])
        data["full_cookie_string"] = full_cookie
        
        logs_str = "\n".join(logs2) + "\n✅ 提取成功! (格式: 正则文本)"
        logger.info(f"[GeminiHARParser] 文本解析成功，提取到 {len(cookies)} 个 Cookie")
        return (True, data, logs_str)
    
    # 全部失败
    final_log = "\n--- ❌ 提取失败：详细解析日志 ---\n"
    final_log += "--- 1. HAR/JSON 解析尝试 ---\n" + "\n".join(logs) + "\n"
    final_log += "--- 2. 分段文本解析尝试 ---\n" + "\n".join(logs2) + "\n"
    final_log += "\n❌ 粘贴的内容解析失败。请确保您粘贴了包含 Gemini 请求的完整内容。"
    
    logger.warning("[GeminiHARParser] Cookie 提取失败")
    return (False, None, final_log)


def validate_gemini_cookies(cookies: Dict[str, str]) -> Tuple[bool, str, str]:
    """
    验证提取的 Cookie 是否包含 Gemini 必需字段
    
    Args:
        cookies: Cookie 字典
        
    Returns:
        (is_valid, version, message) 元组
        - is_valid: 是否有效
        - version: "consumer" 或 "business" 或 ""
        - message: 验证消息
    """
    # 检查消费者版必需字段
    has_consumer = any(k in cookies for k in ['__Secure-1PSID', '__Secure-3PSID'])
    
    # 检查商业版必需字段
    has_business = '__Secure-C_SES' in cookies
    
    if has_business:
        return (True, "business", "检测到商业版 Gemini Cookie")
    elif has_consumer:
        return (True, "consumer", "检测到消费者版 Gemini Cookie")
    else:
        return (False, "", "未找到有效的 Gemini Cookie（需要 __Secure-1PSID 或 __Secure-C_SES）")
