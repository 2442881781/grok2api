# app/services/providers/gemini/web_client.py
"""
Gemini Web 客户端 - 基于 Cookie 的 Gemini 网页版逆向调用

参考: gemininixiang 项目实现

支持功能:
- 文本对话
- 图片识别
- 流式响应
- 多模型切换 (flash/pro/thinking)

支持两种版本:
- 消费者版 (gemini.google.com): 使用 x-goog-ext-525001261-jspb 请求头选择模型
- 商业版 (business.gemini.google): 使用 XSRF token 和不同的 API 端点
"""

import re
import json
import random
import base64
import uuid
import time
import httpx
from typing import Optional, List, Dict, Any, Union, AsyncGenerator
from dataclasses import dataclass, field

from app.core.logger import logger


class GeminiWebError(Exception):
    """Gemini Web 调用错误"""
    pass


class CookieExpiredError(GeminiWebError):
    """Cookie 过期或无效"""
    pass


class ImageUploadError(GeminiWebError):
    """图片上传失败"""
    pass


# 默认模型 ID 映射
DEFAULT_MODEL_IDS = {
    "flash": "56fdd199312815e2",
    "pro": "e6fa609c3fa255c0",
    "thinking": "e051ce1aa80aa576",
}


@dataclass
class GeminiWebClientConfig:
    """Gemini Web 客户端配置"""
    secure_1psid: str
    snlm0e: str
    cookies_str: str = ""
    secure_1psidts: str = ""
    sapisid: str = ""
    push_id: str = ""
    model_ids: Dict[str, str] = field(default_factory=lambda: DEFAULT_MODEL_IDS.copy())
    timeout: float = 120.0
    debug: bool = False


class GeminiWebClient:
    """
    Gemini Web 客户端
    
    使用 Cookie 方式调用 Gemini 网页版 API
    """
    
    BASE_URL = "https://gemini.google.com"
    
    def __init__(self, config: GeminiWebClientConfig):
        """
        初始化客户端
        
        Args:
            config: 客户端配置
        """
        self.config = config
        self.bl: Optional[str] = None
        
        # 会话上下文
        self.conversation_id: str = ""
        self.response_id: str = ""
        self.choice_id: str = ""
        self.context_token: str = ""  # 浏览器请求中 inner[2][9] 的 token
        self.request_count: int = 0
        
        # 验证必填参数
        if not config.secure_1psid:
            raise ValueError("secure_1psid 是必填参数")
        if not config.snlm0e:
            raise ValueError("snlm0e 是必填参数")
    
    def _get_headers(self) -> Dict[str, str]:
        """获取请求头"""
        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            "Origin": self.BASE_URL,
            "Referer": f"{self.BASE_URL}/",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
    
    def _get_cookies(self) -> Dict[str, str]:
        """获取 Cookie 字典"""
        cookies = {}
        
        # 从完整 cookie 字符串解析
        if self.config.cookies_str:
            for item in self.config.cookies_str.split(";"):
                item = item.strip()
                if "=" in item:
                    key, value = item.split("=", 1)
                    cookies[key.strip()] = value.strip()
        else:
            # 使用单独的 cookie 值
            cookies["__Secure-1PSID"] = self.config.secure_1psid
            if self.config.secure_1psidts:
                cookies["__Secure-1PSIDTS"] = self.config.secure_1psidts
        
        return cookies
    
    async def _fetch_bl(self, client: httpx.AsyncClient) -> str:
        """获取 BL 版本号"""
        if self.bl:
            return self.bl
        
        try:
            resp = await client.get(self.BASE_URL)
            match = re.search(r'"cfb2h":"([^"]+)"', resp.text)
            if match:
                self.bl = match.group(1)
            else:
                self.bl = "boq_assistant-bard-web-server_20241209.00_p0"
            
            if self.config.debug:
                logger.debug(f"[GeminiWebClient] BL: {self.bl}")
            
            return self.bl
        except Exception as e:
            self.bl = "boq_assistant-bard-web-server_20241209.00_p0"
            if self.config.debug:
                logger.debug(f"[GeminiWebClient] 获取 BL 失败，使用默认值: {e}")
            return self.bl
    
    def _get_model_id(self, model: Optional[str]) -> str:
        """根据模型名称获取模型 ID"""
        model_ids = self.config.model_ids or DEFAULT_MODEL_IDS
        
        if not model:
            return model_ids.get("flash", DEFAULT_MODEL_IDS["flash"])
        
        model_lower = model.lower()
        if "pro" in model_lower:
            return model_ids.get("pro", DEFAULT_MODEL_IDS["pro"])
        elif "thinking" in model_lower or "think" in model_lower:
            return model_ids.get("thinking", DEFAULT_MODEL_IDS["thinking"])
        else:
            return model_ids.get("flash", DEFAULT_MODEL_IDS["flash"])
    
    def _get_model_code(self, model: Optional[str]) -> List[List[int]]:
        """
        根据模型名称获取模型代码
        
        模型映射:
        - [[0]] = gemini-3.0-pro (Pro 版)
        - [[1]] = gemini-3.0-flash (快速版，默认)
        - [[3]] = gemini-3.0-flash-thinking (思考版)
        """
        if not model:
            return [[1]]  # 默认快速版
        
        model_lower = model.lower()
        if "pro" in model_lower:
            return [[0]]  # Pro 版
        elif "thinking" in model_lower or "think" in model_lower:
            return [[3]]  # 思考版
        else:
            return [[1]]  # Flash 版
    
    def _build_request_data(
        self,
        text: str,
        images: Optional[List[Dict]] = None,
        image_paths: Optional[List[str]] = None,
        model: Optional[str] = None
    ) -> str:
        """构建请求数据 - 基于浏览器真实请求格式"""
        # 会话上下文
        conv_id = self.conversation_id or ""
        resp_id = self.response_id or ""
        choice_id = self.choice_id or ""
        
        # 日志记录会话上下文
        if conv_id:
            logger.info(f"[GeminiWebClient] 使用会话上下文: conv={conv_id[:20]}..., resp={resp_id[:20] if resp_id else 'N/A'}...")
        else:
            logger.info(f"[GeminiWebClient] 新会话，无上下文")
        
        # 处理图片数据 - 修正格式，匹配浏览器真实请求
        # 浏览器格式: [[[path, 1, null, mime_type], filename, null, null, null, null, null, null, [0]]]
        image_data = None
        if image_paths and len(image_paths) > 0:
            path = image_paths[0]
            mime_type = images[0]["mime_type"] if images else "image/jpeg"
            filename = f"generated_image_{uuid.uuid4()}.jpg"
            # 完整的图片数据结构
            image_data = [[[path, 1, None, mime_type], filename, None, None, None, None, None, None, [0]]]
        
        # 生成唯一会话 ID
        session_id = str(uuid.uuid4()).upper()
        timestamp = int(time.time() * 1000)
        
        # 获取模型代码 - 浏览器使用 [[7]] 表示默认模型
        model_code = self._get_model_code(model)
        
        # 构建内部 JSON 数组 - 基于浏览器真实请求
        inner_data = [
            [text, 0, None, image_data, None, None, 0],  # inner[0]: 消息+图片
            ["zh-CN"],  # inner[1]: 语言
            [conv_id, resp_id, choice_id, None, None, None, None, None, None, self.context_token or ""],  # inner[2]: 会话上下文
            self.config.snlm0e,  # inner[3]: SNlM0E token
            None,  # inner[4]: 浏览器有一个 hash 值，但 null 也可以
            None,  # inner[5]
            [0],   # inner[6]: 浏览器是 [0] 不是 [1]
            1,     # inner[7]
            None,  # inner[8]
            None,  # inner[9]
            1,     # inner[10]
            0,     # inner[11]
            None,  # inner[12]
            None,  # inner[13]
            None,  # inner[14]
            None,  # inner[15]
            None,  # inner[16]
            model_code,  # inner[17]: 模型选择字段
            0,     # inner[18]
            None,  # inner[19]
            None,  # inner[20]
            None,  # inner[21]
            None,  # inner[22]
            None,  # inner[23]
            None,  # inner[24]
            None,  # inner[25]
            None,  # inner[26]
            1,     # inner[27]
            None,  # inner[28]
            None,  # inner[29]
            [4],   # inner[30]
            None,  # inner[31]
            None,  # inner[32]
            None,  # inner[33]
            None,  # inner[34]
            None,  # inner[35]
            None,  # inner[36]
            None,  # inner[37]
            None,  # inner[38]
            None,  # inner[39]
            None,  # inner[40]
            [1],   # inner[41]
            None,  # inner[42]
            None,  # inner[43]
            None,  # inner[44]
            None,  # inner[45]
            None,  # inner[46]
            None,  # inner[47]
            None,  # inner[48]
            None,  # inner[49]
            None,  # inner[50]
            None,  # inner[51]
            None,  # inner[52]
            0,     # inner[53]
            None,  # inner[54]
            None,  # inner[55]
            None,  # inner[56]
            None,  # inner[57]
            None,  # inner[58]
            session_id,  # inner[59]: 会话 UUID
            None,  # inner[60]
            [],    # inner[61]
            None,  # inner[62]
            None,  # inner[63]
            None,  # inner[64]
            None,  # inner[65]
            [timestamp // 1000, (timestamp % 1000) * 1000000]  # inner[66]: 时间戳
        ]
        
        # 序列化
        inner_json = json.dumps(inner_data, ensure_ascii=False, separators=(',', ':'))
        outer_data = [None, inner_json]
        return json.dumps(outer_data, ensure_ascii=False, separators=(',', ':'))
    
    def _parse_response(self, response_text: str) -> tuple:
        """
        解析响应文本
        
        Returns:
            tuple: (text, error_type)
            - text: 解析出的文本内容，如果解析失败则为空字符串
            - error_type: 错误类型，None 表示成功，"token_expired" 表示 SNlM0E 过期
        """
        try:
            lines = response_text.split("\n")
            final_text = ""
            has_session_id = False
            has_empty_candidates = False
            
            for line in lines:
                line = line.strip()
                if not line or line.startswith(")]}'"):
                    continue
                
                if line.isdigit():
                    continue
                
                try:
                    data = json.loads(line)
                    if isinstance(data, list) and len(data) > 0 and isinstance(data[0], list):
                        actual_data = data[0]
                        if len(actual_data) >= 3 and actual_data[0] == "wrb.fr" and actual_data[2]:
                            inner_json = json.loads(actual_data[2])
                            
                            # 检查是否有会话 ID (表示请求被接受)
                            if inner_json and len(inner_json) > 1 and inner_json[1]:
                                if isinstance(inner_json[1], list) and len(inner_json[1]) > 0:
                                    session_id = inner_json[1][0]
                                    if session_id and isinstance(session_id, str) and session_id.startswith("r_"):
                                        has_session_id = True
                            
                            # 检查候选回复
                            if inner_json and len(inner_json) > 4:
                                if inner_json[4] is None:
                                    # 有响应结构但候选为空 - SNlM0E 过期的典型特征
                                    has_empty_candidates = True
                                elif inner_json[4]:
                                    candidates = inner_json[4]
                                    if candidates and len(candidates) > 0:
                                        candidate = candidates[0]
                                        if candidate and len(candidate) > 1 and candidate[1]:
                                            text = candidate[1][0] if isinstance(candidate[1], list) else candidate[1]
                                            if isinstance(text, str) and len(text) > len(final_text):
                                                final_text = text
                                                # 更新会话上下文
                                                if len(inner_json) > 1 and inner_json[1]:
                                                    if isinstance(inner_json[1], list):
                                                        if len(inner_json[1]) > 0:
                                                            self.conversation_id = inner_json[1][0] or self.conversation_id
                                                        if len(inner_json[1]) > 1:
                                                            self.response_id = inner_json[1][1] or self.response_id
                                                if len(candidate) > 0:
                                                    self.choice_id = candidate[0] or self.choice_id
                except Exception:
                    continue
            
            if final_text:
                return self._optimize_image_urls(final_text), None
            
            # 判断错误类型
            if has_session_id and has_empty_candidates:
                # 有会话 ID 但没有候选回复 - SNlM0E 过期
                return "", "token_expired"
            
            return "", None
            
        except Exception as e:
            if self.config.debug:
                logger.debug(f"[GeminiWebClient] 解析错误: {e}")
        
        return "", None
    
    def _optimize_image_urls(self, text: str) -> str:
        """优化文本中的 Google 图片 URL 为原始高清尺寸"""
        def optimize_url(url: str) -> str:
            if "googleusercontent" not in url and "ggpht" not in url:
                return url
            url = re.sub(r'=w\d+(-h\d+)?(-[a-zA-Z]+)*$', '=s0', url)
            url = re.sub(r'=s\d+(-[a-zA-Z]+)*$', '=s0', url)
            url = re.sub(r'=h\d+(-[a-zA-Z]+)*$', '=s0', url)
            if not url.endswith('=s0') and '=' not in url.split('/')[-1]:
                url += '=s0'
            return url
        
        def replace_md_img(match):
            alt = match.group(1)
            url = match.group(2)
            return f"![{alt}]({optimize_url(url)})"
        
        text = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', replace_md_img, text)
        text = re.sub(r'https?://[^\s\)]+(?:googleusercontent|ggpht)[^\s\)]*', lambda m: optimize_url(m.group(0)), text)
        
        return text
    
    def _parse_content(self, content: Union[str, List[Dict]]) -> tuple:
        """解析 OpenAI 格式 content，返回 (text, images)"""
        if isinstance(content, str):
            return content, []
        
        text_parts = []
        images = []
        
        for item in content:
            if item.get("type") == "text":
                text_parts.append(item.get("text", ""))
            elif item.get("type") == "image_url":
                image_url_data = item.get("image_url", {})
                if isinstance(image_url_data, str):
                    url = image_url_data
                else:
                    url = image_url_data.get("url", "")
                
                if not url:
                    continue
                
                if url.startswith("data:"):
                    match = re.match(r'data:([^;]+);base64,(.+)', url)
                    if match:
                        images.append({"mime_type": match.group(1), "data": match.group(2)})
                elif url.startswith("http://") or url.startswith("https://"):
                    # URL 格式需要下载，这里先跳过，在实际调用时处理
                    images.append({"mime_type": "image/jpeg", "url": url})
                else:
                    try:
                        base64.b64decode(url[:100])
                        images.append({"mime_type": "image/png", "data": url})
                    except:
                        pass
        
        return " ".join(text_parts) if text_parts else "", images


    async def _upload_image(
        self,
        client: httpx.AsyncClient,
        image_data: bytes,
        mime_type: str = "image/jpeg"
    ) -> str:
        """
        上传图片到 Gemini 服务器
        
        Args:
            client: HTTP 客户端
            image_data: 图片二进制数据
            mime_type: 图片 MIME 类型
            
        Returns:
            上传后的图片路径
        """
        if not self.config.push_id:
            raise ImageUploadError("图片上传需要 push_id")
        
        upload_url = "https://push.clients6.google.com/upload/"
        filename = f"image_{random.randint(100000, 999999)}.png"
        
        # 浏览器必需的头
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
            "push-id": self.config.push_id,
            "x-goog-upload-command": "start",
            "x-goog-upload-header-content-length": str(len(image_data)),
            "x-goog-upload-protocol": "resumable",
            "x-tenant-id": "bard-storage",
        }
        
        init_resp = await client.post(
            upload_url,
            data={"File name": filename},
            headers=init_headers
        )
        
        if init_resp.status_code in [401, 403]:
            raise CookieExpiredError(f"Cookie 已过期或无效 (HTTP {init_resp.status_code})")
        
        upload_id = init_resp.headers.get("x-guploader-uploadid")
        if not upload_id:
            raise CookieExpiredError(f"未获取到 upload_id (状态码: {init_resp.status_code})")
        
        # 第二步：上传图片数据
        final_upload_url = f"{upload_url}?upload_id={upload_id}&upload_protocol=resumable"
        
        upload_headers = {
            **browser_headers,
            "content-type": "application/x-www-form-urlencoded;charset=utf-8",
            "push-id": self.config.push_id,
            "x-goog-upload-command": "upload, finalize",
            "x-goog-upload-offset": "0",
            "x-tenant-id": "bard-storage",
            "x-client-pctx": "CgcSBWjK7pYx",
        }
        
        upload_resp = await client.post(
            final_upload_url,
            headers=upload_headers,
            content=image_data
        )
        
        if upload_resp.status_code in [401, 403]:
            raise CookieExpiredError(f"上传图片认证失败 (HTTP {upload_resp.status_code})")
        
        if upload_resp.status_code != 200:
            raise ImageUploadError(f"上传图片失败: {upload_resp.status_code}")
        
        # 提取图片路径
        response_text = upload_resp.text
        image_path = None
        
        # 打印完整响应用于调试
        logger.info(f"[GeminiWebClient] 图片上传完整响应: {response_text}")
        
        try:
            response_json = json.loads(response_text)
            image_path = self._extract_image_path(response_json)
        except json.JSONDecodeError:
            match = re.search(r'/contrib_service/[^\s"\']+', response_text)
            if match:
                image_path = match.group(0)
        
        logger.info(f"[GeminiWebClient] 提取到的图片路径: {image_path}")
        
        if not image_path:
            raise CookieExpiredError("无法从响应中提取图片路径")
        
        if "/contrib_service/" in image_path and len(image_path) < 40:
            raise CookieExpiredError("图片路径不完整，Cookie 可能已过期")
        
        return image_path
    
    def _extract_image_path(self, data: Any) -> Optional[str]:
        """从响应数据中递归提取图片路径"""
        if isinstance(data, str):
            if data.startswith("/contrib_service/"):
                return data
        elif isinstance(data, dict):
            for value in data.values():
                result = self._extract_image_path(value)
                if result:
                    return result
        elif isinstance(data, list):
            for item in data:
                result = self._extract_image_path(item)
                if result:
                    return result
        return None
    
    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        stream: bool = False,
    ) -> Union[Dict[str, Any], AsyncGenerator[str, None]]:
        """
        执行聊天补全请求
        
        Args:
            messages: OpenAI 格式消息列表
            model: 模型名称
            stream: 是否流式响应
            
        Returns:
            非流式: OpenAI 格式响应字典
            流式: SSE 格式字符串生成器
        """
        logger.info(f"[GeminiWebClient] chat_completion 被调用, stream={stream}, has_cookies_str={bool(self.config.cookies_str)}")
        
        # 限制历史消息轮数（默认保留最近10轮对话）
        MAX_HISTORY_ROUNDS = 10
        
        # 提取用户消息和历史
        text_parts = []
        images = []
        
        # 分离 system 消息和对话消息
        system_msg = None
        conversation_msgs = []
        
        for msg in messages:
            role = msg.get("role", "")
            if role == "system":
                system_msg = msg.get("content", "")
            else:
                conversation_msgs.append(msg)
        
        # 只保留最近 N 轮对话（一轮 = user + assistant）
        if len(conversation_msgs) > MAX_HISTORY_ROUNDS * 2:
            conversation_msgs = conversation_msgs[-(MAX_HISTORY_ROUNDS * 2):]
            logger.info(f"[GeminiWebClient] 历史消息过多，截取最近 {MAX_HISTORY_ROUNDS} 轮")
        
        # 添加 system 消息
        if system_msg:
            text_parts.append(f"[系统指令]: {system_msg}")
        
        # 处理对话消息
        for msg in conversation_msgs:
            role = msg.get("role", "")
            content = msg.get("content", "")
            
            if role == "user":
                t, imgs = self._parse_content(content)
                if t:
                    text_parts.append(f"用户: {t}")
                if imgs:
                    images = imgs  # 只使用最后一条消息的图片
            elif role == "assistant":
                if isinstance(content, str) and content:
                    text_parts.append(f"助手: {content}")
        
        # 如果只有一条用户消息，不加前缀
        if len(text_parts) == 1 and text_parts[0].startswith("用户: "):
            text = text_parts[0][4:]  # 去掉 "用户: " 前缀
        elif len(text_parts) == 1 and not text_parts[0].startswith("[系统指令]"):
            text = text_parts[0]
        else:
            text = "\n\n".join(text_parts)
        
        logger.info(f"[GeminiWebClient] 提取消息: text={text[:50]}..., images={len(images)}, history_rounds={len(conversation_msgs)//2}")
        
        if not text:
            raise GeminiWebError("消息内容不能为空")
        
        if stream:
            return self._stream_chat(text, images, model)
        else:
            return await self._send_chat(text, images, model)
    
    async def _send_chat(
        self,
        text: str,
        images: Optional[List[Dict]] = None,
        model: Optional[str] = None
    ) -> Dict[str, Any]:
        """发送非流式聊天请求"""
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self.config.timeout, connect=30.0),
            headers=self._get_headers(),
            follow_redirects=True,
        ) as client:
            # 设置 cookies (参考 gemininixiang 项目，需要指定 domain)
            if self.config.cookies_str:
                cookie_count = 0
                for item in self.config.cookies_str.split(";"):
                    item = item.strip()
                    if "=" in item:
                        key, value = item.split("=", 1)
                        client.cookies.set(key.strip(), value.strip(), domain=".google.com")
                        cookie_count += 1
                logger.info(f"[GeminiWebClient] 从 FULL_COOKIE 设置了 {cookie_count} 个 cookie")
            else:
                logger.info(f"[GeminiWebClient] 使用单独的 cookie 字段")
                client.cookies.set("__Secure-1PSID", self.config.secure_1psid, domain=".google.com")
                if self.config.secure_1psidts:
                    client.cookies.set("__Secure-1PSIDTS", self.config.secure_1psidts, domain=".google.com")
            
            # 获取 BL
            bl = await self._fetch_bl(client)
            
            # 获取模型 ID
            model_id = self._get_model_id(model)
            
            # 处理图片上传
            image_paths = []
            if images:
                logger.info(f"[GeminiWebClient] 开始处理 {len(images)} 张图片")
                for i, img in enumerate(images):
                    if "data" in img:
                        try:
                            img_data = base64.b64decode(img["data"])
                            logger.info(f"[GeminiWebClient] 上传图片 {i+1}, 大小: {len(img_data)} bytes, mime: {img.get('mime_type', 'image/jpeg')}")
                            path = await self._upload_image(client, img_data, img.get("mime_type", "image/jpeg"))
                            image_paths.append(path)
                            logger.info(f"[GeminiWebClient] 图片 {i+1} 上传成功: {path[:50]}...")
                        except Exception as e:
                            logger.warning(f"[GeminiWebClient] 图片上传失败: {e}")
                    elif "url" in img:
                        # 下载图片
                        try:
                            logger.info(f"[GeminiWebClient] 下载图片 {i+1} from URL: {img['url'][:50]}...")
                            resp = await client.get(img["url"], timeout=30)
                            if resp.status_code == 200:
                                path = await self._upload_image(client, resp.content, img.get("mime_type", "image/jpeg"))
                                image_paths.append(path)
                                logger.info(f"[GeminiWebClient] 图片 {i+1} 上传成功: {path[:50]}...")
                        except Exception as e:
                            logger.warning(f"[GeminiWebClient] 下载图片失败: {e}")
                
                logger.info(f"[GeminiWebClient] 图片处理完成, 成功上传 {len(image_paths)} 张")
            
            # 构建请求
            url = f"{self.BASE_URL}/_/BardChatUi/data/assistant.lamda.BardFrontendService/StreamGenerate"
            
            params = {
                "bl": bl,
                "f.sid": "",
                "hl": "zh-CN",
                "_reqid": str(self.request_count * 100000 + random.randint(10000, 99999)),
                "rt": "c",
            }
            
            req_data = self._build_request_data(text, images, image_paths, model)
            
            # 调试：打印请求数据中的图片信息
            if image_paths:
                logger.info(f"[GeminiWebClient] 请求包含 {len(image_paths)} 张图片")
                # 解析并打印图片相关部分
                try:
                    outer = json.loads(req_data)
                    inner = json.loads(outer[1])
                    logger.info(f"[GeminiWebClient] inner[0] (消息+图片): {inner[0]}")
                except Exception as e:
                    logger.warning(f"[GeminiWebClient] 解析请求数据失败: {e}")
            
            form_data = {
                "f.req": req_data,
                "at": self.config.snlm0e,
            }
            
            # 模型选择请求头
            model_headers = {
                "x-goog-ext-525001261-jspb": json.dumps(
                    [1, None, None, None, model_id, None, None, 0, [4], None, None, 2],
                    separators=(',', ':')
                ),
            }
            
            if self.config.debug:
                logger.debug(f"[GeminiWebClient] 请求模型: {model}, ID: {model_id}")
            
            # 发送请求
            resp = await client.post(
                url,
                params=params,
                data=form_data,
                headers=model_headers,
                timeout=self.config.timeout
            )
            
            if resp.status_code != 200:
                raise GeminiWebError(f"请求失败: HTTP {resp.status_code}")
            
            self.request_count += 1
            
            # 解析响应
            reply_text, error_type = self._parse_response(resp.text)
            
            if not reply_text:
                # 调试：打印原始响应
                logger.warning(f"[GeminiWebClient] 响应解析失败，原始响应长度: {len(resp.text)}")
                if len(resp.text) < 1000:
                    logger.warning(f"[GeminiWebClient] 原始响应: {resp.text}")
                else:
                    logger.warning(f"[GeminiWebClient] 原始响应前1000字符: {resp.text[:1000]}")
                
                # 根据错误类型和请求内容返回更有帮助的错误信息
                if error_type == "token_expired":
                    raise CookieExpiredError(
                        "SNlM0E token 已过期，请刷新凭证。\n"
                        "解决方法：\n"
                        "1. 在凭证管理页面点击「测试」按钮自动刷新\n"
                        "2. 或手动从 gemini.google.com 页面源码获取新的 SNlM0E"
                    )
                
                # 如果是带图片的请求，可能是 push_id 过期
                if image_paths:
                    raise GeminiWebError(
                        "图片识别请求失败，可能原因：\n"
                        "1. push_id 已过期，请重新获取\n"
                        "2. 图片格式不支持\n"
                        "3. Gemini 服务暂时不可用"
                    )
                
                raise GeminiWebError("无法解析响应")
            
            # 构建 OpenAI 格式响应
            return {
                "id": f"chatcmpl-gemini-web-{int(time.time())}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": model or "gemini-3.0-flash",
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": reply_text
                    },
                    "finish_reason": "stop"
                }],
                "usage": {
                    "prompt_tokens": len(text),
                    "completion_tokens": len(reply_text),
                    "total_tokens": len(text) + len(reply_text),
                    "input_tokens": len(text),
                    "output_tokens": len(reply_text),
                }
            }
    
    async def _stream_chat(
        self,
        text: str,
        images: Optional[List[Dict]] = None,
        model: Optional[str] = None
    ) -> AsyncGenerator[str, None]:
        """发送流式聊天请求 - 真正的流式实现"""
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self.config.timeout, connect=30.0),
            headers=self._get_headers(),
            follow_redirects=True,
        ) as client:
            # 设置 cookies
            if self.config.cookies_str:
                for item in self.config.cookies_str.split(";"):
                    item = item.strip()
                    if "=" in item:
                        key, value = item.split("=", 1)
                        client.cookies.set(key.strip(), value.strip(), domain=".google.com")
            else:
                client.cookies.set("__Secure-1PSID", self.config.secure_1psid, domain=".google.com")
                if self.config.secure_1psidts:
                    client.cookies.set("__Secure-1PSIDTS", self.config.secure_1psidts, domain=".google.com")
            
            # 获取 BL
            bl = await self._fetch_bl(client)
            model_id = self._get_model_id(model)
            
            # 处理图片上传
            image_paths = []
            if images:
                for img in images:
                    if "data" in img:
                        try:
                            img_data = base64.b64decode(img["data"])
                            path = await self._upload_image(client, img_data, img.get("mime_type", "image/jpeg"))
                            image_paths.append(path)
                        except Exception as e:
                            logger.warning(f"[GeminiWebClient] 图片上传失败: {e}")
            
            # 构建请求
            url = f"{self.BASE_URL}/_/BardChatUi/data/assistant.lamda.BardFrontendService/StreamGenerate"
            params = {
                "bl": bl,
                "f.sid": "",
                "hl": "zh-CN",
                "_reqid": str(self.request_count * 100000 + random.randint(10000, 99999)),
                "rt": "c",
            }
            
            req_data = self._build_request_data(text, images, image_paths, model)
            form_data = {"f.req": req_data, "at": self.config.snlm0e}
            model_headers = {
                "x-goog-ext-525001261-jspb": json.dumps(
                    [1, None, None, None, model_id, None, None, 0, [4], None, None, 2],
                    separators=(',', ':')
                ),
            }
            
            request_id = f"chatcmpl-gemini-web-{int(time.time())}"
            created = int(time.time())
            
            # 使用流式请求
            async with client.stream(
                "POST",
                url,
                params=params,
                data=form_data,
                headers=model_headers,
            ) as response:
                if response.status_code != 200:
                    error_chunk = {"error": {"message": f"HTTP {response.status_code}", "type": "gemini_web_error"}}
                    yield f"data: {json.dumps(error_chunk)}\n\n"
                    return
                
                self.request_count += 1
                buffer = ""
                last_text = ""
                
                async for chunk in response.aiter_text():
                    buffer += chunk
                    lines = buffer.split("\n")
                    buffer = lines[-1]  # 保留不完整的行
                    
                    for line in lines[:-1]:
                        line = line.strip()
                        if not line or line.startswith(")]}'") or line.isdigit():
                            continue
                        
                        try:
                            data = json.loads(line)
                            if isinstance(data, list) and len(data) > 0 and isinstance(data[0], list):
                                actual_data = data[0]
                                if len(actual_data) >= 3 and actual_data[0] == "wrb.fr" and actual_data[2]:
                                    inner_json = json.loads(actual_data[2])
                                    if inner_json and len(inner_json) > 4 and inner_json[4]:
                                        candidates = inner_json[4]
                                        if candidates and len(candidates) > 0:
                                            candidate = candidates[0]
                                            if candidate and len(candidate) > 1 and candidate[1]:
                                                current_text = candidate[1][0] if isinstance(candidate[1], list) else candidate[1]
                                                if isinstance(current_text, str) and len(current_text) > len(last_text):
                                                    # 只输出新增的部分
                                                    new_content = current_text[len(last_text):]
                                                    last_text = current_text
                                                    
                                                    # 更新会话上下文（保持对话连续性）
                                                    if len(inner_json) > 1 and inner_json[1]:
                                                        if isinstance(inner_json[1], list):
                                                            if len(inner_json[1]) > 0:
                                                                self.conversation_id = inner_json[1][0] or self.conversation_id
                                                            if len(inner_json[1]) > 1:
                                                                self.response_id = inner_json[1][1] or self.response_id
                                                            # 提取第10个位置的 context token（如果有）
                                                            if len(inner_json[1]) > 9 and inner_json[1][9]:
                                                                self.context_token = inner_json[1][9]
                                                    if len(candidate) > 0:
                                                        self.choice_id = candidate[0] or self.choice_id
                                                    
                                                    chunk_data = {
                                                        "id": request_id,
                                                        "object": "chat.completion.chunk",
                                                        "created": created,
                                                        "model": model or "gemini-web",
                                                        "choices": [{
                                                            "index": 0,
                                                            "delta": {"content": new_content},
                                                            "finish_reason": None
                                                        }]
                                                    }
                                                    yield f"data: {json.dumps(chunk_data)}\n\n"
                        except (json.JSONDecodeError, KeyError, IndexError):
                            continue
                
                # 发送结束标记 - 严格遵循 OpenAI stream_options include_usage 规范
                # 估算 token 使用量（Web 版无法获取精确值，用字符数估算）
                prompt_tokens = len(text)
                completion_tokens = len(last_text)
                
                # 第一个结束 chunk：包含 finish_reason，usage 为 null
                finish_chunk = {
                    "id": request_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": model or "gemini-web",
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                    "usage": None
                }
                yield f"data: {json.dumps(finish_chunk)}\n\n"
                
                # 第二个结束 chunk：choices 为空数组，包含完整 usage
                usage_chunk = {
                    "id": request_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": model or "gemini-web",
                    "choices": [],
                    "usage": {
                        # OpenAI Chat Completions API format
                        "prompt_tokens": int(prompt_tokens),
                        "completion_tokens": int(completion_tokens),
                        "total_tokens": int(prompt_tokens + completion_tokens),
                        # Vercel AI SDK / opencode 期望的格式
                        "input_tokens": int(prompt_tokens),
                        "output_tokens": int(completion_tokens),
                    }
                }
                yield f"data: {json.dumps(usage_chunk)}\n\n"
                yield "data: [DONE]\n\n"
                
                # 日志记录会话上下文
                if self.conversation_id:
                    logger.debug(f"[GeminiWebClient] 会话上下文已更新: conv={self.conversation_id[:20]}..., resp={self.response_id[:20] if self.response_id else 'N/A'}...")
    
    def reset(self):
        """重置会话上下文"""
        self.conversation_id = ""
        self.response_id = ""
        self.choice_id = ""
        self.context_token = ""
        self.request_count = 0



# ============================================================================
# 商业版 Gemini Web 客户端 (business.gemini.google)
# 参考: gemini-business2api 项目实现
# ============================================================================

import hmac
import hashlib


def _urlsafe_b64encode(data: bytes) -> str:
    """URL 安全的 Base64 编码 (无填充)"""
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _kq_encode(s: str) -> str:
    """
    特殊编码函数 (用于 JWT)
    将字符串转换为字节数组，处理 Unicode 字符
    """
    b = bytearray()
    for ch in s:
        v = ord(ch)
        if v > 255:
            b.append(v & 255)
            b.append(v >> 8)
        else:
            b.append(v)
    return _urlsafe_b64encode(bytes(b))


def _create_jwt(key_bytes: bytes, key_id: str, csesidx: str) -> str:
    """
    创建 JWT token (用于商业版 Gemini API 认证)
    
    Args:
        key_bytes: XSRF token 解码后的密钥字节
        key_id: 密钥 ID
        csesidx: 会话索引
        
    Returns:
        JWT token 字符串
    """
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT", "kid": key_id}
    payload = {
        "iss": "https://business.gemini.google",
        "aud": "https://biz-discoveryengine.googleapis.com",
        "sub": f"csesidx/{csesidx}",
        "iat": now,
        "exp": now + 300,
        "nbf": now,
    }
    header_b64 = _kq_encode(json.dumps(header, separators=(",", ":")))
    payload_b64 = _kq_encode(json.dumps(payload, separators=(",", ":")))
    message = f"{header_b64}.{payload_b64}"
    sig = hmac.new(key_bytes, message.encode(), hashlib.sha256).digest()
    return f"{message}.{_urlsafe_b64encode(sig)}"


@dataclass
class GeminiBusinessWebClientConfig:
    """商业版 Gemini Web 客户端配置"""
    secure_c_ses: str  # __Secure-C_SES cookie
    csesidx: str  # 会话索引
    config_id: str  # 配置 ID
    host_c_oses: str = ""  # __Host-C_OSES cookie (可选)
    timeout: float = 120.0
    debug: bool = False


class GeminiBusinessWebClient:
    """
    商业版 Gemini Web 客户端
    
    使用 Cookie 方式调用 business.gemini.google API
    
    与消费者版的区别:
    1. 使用不同的域名: business.gemini.google
    2. 使用 __Secure-C_SES 和 __Host-C_OSES cookies
    3. 需要先获取 XSRF token 并创建 JWT: /auth/getoxsrf
    4. 使用 biz-discoveryengine.googleapis.com API 端点
    5. 需要创建 session 后才能对话
    """
    
    BASE_URL = "https://business.gemini.google"
    API_BASE = "https://biz-discoveryengine.googleapis.com/v1alpha/locations/global"
    
    # 商业版模型映射 (模型 ID)
    MODEL_MAP = {
        "gemini-auto": None,
        "gemini-2.5-flash": "gemini-2.5-flash",
        "gemini-2.5-pro": "gemini-2.5-pro",
        "gemini-3-flash-preview": "gemini-3-flash-preview",
        "gemini-3-pro-preview": "gemini-3-pro-preview",
    }
    
    USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    
    def __init__(self, config: GeminiBusinessWebClientConfig):
        """
        初始化客户端
        
        Args:
            config: 客户端配置
        """
        self.config = config
        self.jwt: str = ""
        self.jwt_expires: float = 0
        self.session_name: Optional[str] = None  # 当前会话名称
        
        # 会话上下文
        self.request_count: int = 0
        
        if not config.secure_c_ses:
            raise ValueError("secure_c_ses 是必填参数")
        if not config.csesidx:
            raise ValueError("csesidx 是必填参数")
        if not config.config_id:
            raise ValueError("config_id 是必填参数")
    
    def _get_cookie_header(self) -> str:
        """获取 Cookie 请求头字符串"""
        cookie = f"__Secure-C_SES={self.config.secure_c_ses}"
        if self.config.host_c_oses:
            cookie += f"; __Host-C_OSES={self.config.host_c_oses}"
        return cookie
    
    def _get_common_headers(self, jwt: str) -> Dict[str, str]:
        """获取通用请求头 (用于 API 调用)"""
        return {
            "accept": "*/*",
            "accept-encoding": "gzip, deflate, br, zstd",
            "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
            "authorization": f"Bearer {jwt}",
            "content-type": "application/json",
            "origin": self.BASE_URL,
            "referer": f"{self.BASE_URL}/",
            "user-agent": self.USER_AGENT,
            "x-server-timeout": "1800",
            "sec-ch-ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "cross-site",
        }
    
    def _get_model_id(self, model: Optional[str]) -> Optional[str]:
        """获取模型 ID"""
        if not model:
            return None  # auto
        
        model_lower = model.lower()
        
        # 直接匹配
        for key, value in self.MODEL_MAP.items():
            if key in model_lower:
                return value
        
        # 关键词匹配
        if "3" in model_lower and "pro" in model_lower:
            return "gemini-3-pro-preview"
        elif "3" in model_lower and "flash" in model_lower:
            return "gemini-3-flash-preview"
        elif "2.5" in model_lower and "pro" in model_lower:
            return "gemini-2.5-pro"
        elif "2.5" in model_lower and "flash" in model_lower:
            return "gemini-2.5-flash"
        elif "pro" in model_lower:
            return "gemini-2.5-pro"
        elif "flash" in model_lower:
            return "gemini-2.5-flash"
        
        return None  # auto
    
    async def _refresh_jwt(self, client: httpx.AsyncClient) -> str:
        """
        刷新 JWT token
        
        调用 /auth/getoxsrf 获取 xsrfToken，然后创建 JWT
        """
        if time.time() < self.jwt_expires and self.jwt:
            return self.jwt
        
        try:
            resp = await client.get(
                f"{self.BASE_URL}/auth/getoxsrf",
                params={"csesidx": self.config.csesidx},
                headers={
                    "cookie": self._get_cookie_header(),
                    "user-agent": self.USER_AGENT,
                    "referer": f"{self.BASE_URL}/"
                },
            )
            
            if resp.status_code != 200:
                raise CookieExpiredError(f"获取 XSRF token 失败: HTTP {resp.status_code}")
            
            # 解析响应 (可能有 )]}' 前缀)
            text = resp.text
            if text.startswith(")]}'"):
                text = text[4:]
            
            data = json.loads(text)
            
            # 从 xsrfToken 创建 JWT
            xsrf_token = data.get("xsrfToken")
            key_id = data.get("keyId")
            
            if not xsrf_token or not key_id:
                raise CookieExpiredError("响应中缺少 xsrfToken 或 keyId")
            
            # 解码 xsrfToken 作为密钥
            key_bytes = base64.urlsafe_b64decode(xsrf_token + "==")
            
            # 创建 JWT
            self.jwt = _create_jwt(key_bytes, key_id, self.config.csesidx)
            self.jwt_expires = time.time() + 270  # 4.5 分钟后过期
            
            if self.config.debug:
                logger.debug(f"[GeminiBusinessWebClient] JWT 刷新成功")
            
            return self.jwt
            
        except CookieExpiredError:
            raise
        except Exception as e:
            raise GeminiWebError(f"刷新 JWT 失败: {e}")
    
    async def _create_session(self, client: httpx.AsyncClient, jwt: str) -> str:
        """
        创建新会话
        
        调用 widgetCreateSession API 创建会话
        """
        headers = self._get_common_headers(jwt)
        body = {
            "configId": self.config.config_id,
            "additionalParams": {"token": "-"},
            "createSessionRequest": {
                "session": {"name": "", "displayName": ""}
            }
        }
        
        resp = await client.post(
            f"{self.API_BASE}/widgetCreateSession",
            headers=headers,
            json=body,
        )
        
        if resp.status_code != 200:
            raise GeminiWebError(f"创建会话失败: HTTP {resp.status_code}, {resp.text[:200]}")
        
        data = resp.json()
        session_name = data.get("session", {}).get("name")
        
        if not session_name:
            raise GeminiWebError("响应中缺少 session name")
        
        if self.config.debug:
            logger.debug(f"[GeminiBusinessWebClient] 创建会话成功: {session_name[-12:]}")
        
        return session_name

    def _parse_content(self, content: Union[str, List[Dict]]) -> tuple:
        """解析 OpenAI 格式 content，返回 (text, images)"""
        if isinstance(content, str):
            return content, []
        
        text_parts = []
        images = []
        
        for item in content:
            if item.get("type") == "text":
                text_parts.append(item.get("text", ""))
            elif item.get("type") == "image_url":
                image_url_data = item.get("image_url", {})
                if isinstance(image_url_data, str):
                    url = image_url_data
                else:
                    url = image_url_data.get("url", "")
                
                if not url:
                    continue
                
                if url.startswith("data:"):
                    match = re.match(r'data:([^;]+);base64,(.+)', url)
                    if match:
                        images.append({"mime_type": match.group(1), "data": match.group(2)})
                elif url.startswith("http://") or url.startswith("https://"):
                    images.append({"mime_type": "image/jpeg", "url": url})
                else:
                    try:
                        base64.b64decode(url[:100])
                        images.append({"mime_type": "image/png", "data": url})
                    except:
                        pass
        
        return " ".join(text_parts) if text_parts else "", images
    
    async def _upload_file(
        self,
        client: httpx.AsyncClient,
        jwt: str,
        session_name: str,
        image_data: str,
        mime_type: str = "image/jpeg"
    ) -> str:
        """
        上传文件到会话
        
        Args:
            client: HTTP 客户端
            jwt: JWT token
            session_name: 会话名称
            image_data: Base64 编码的图片数据
            mime_type: MIME 类型
            
        Returns:
            文件 ID
        """
        headers = self._get_common_headers(jwt)
        
        ext = mime_type.split('/')[-1] if '/' in mime_type else "bin"
        file_name = f"upload_{int(time.time())}_{uuid.uuid4().hex[:6]}.{ext}"
        
        body = {
            "configId": self.config.config_id,
            "additionalParams": {"token": "-"},
            "addContextFileRequest": {
                "name": session_name,
                "fileName": file_name,
                "mimeType": mime_type,
                "fileContents": image_data
            }
        }
        
        resp = await client.post(
            f"{self.API_BASE}/widgetAddContextFile",
            headers=headers,
            json=body,
        )
        
        if resp.status_code != 200:
            raise ImageUploadError(f"文件上传失败: HTTP {resp.status_code}")
        
        data = resp.json()
        file_id = data.get("addContextFileResponse", {}).get("fileId")
        
        if not file_id:
            raise ImageUploadError("响应中缺少 fileId")
        
        if self.config.debug:
            logger.debug(f"[GeminiBusinessWebClient] 文件上传成功: {mime_type}")
        
        return file_id
    
    def _build_full_context(self, messages: List[Dict[str, Any]]) -> str:
        """构建完整的上下文文本 (多轮对话)"""
        prompt = ""
        for msg in messages:
            role = "User" if msg.get("role") in ["user", "system"] else "Assistant"
            content = msg.get("content", "")
            
            if isinstance(content, str):
                content_str = content
            elif isinstance(content, list):
                content_str = ""
                for part in content:
                    if part.get("type") == "text":
                        content_str += part.get("text", "")
                    elif part.get("type") == "image_url":
                        content_str += "[图片]"
            else:
                content_str = str(content)
            
            prompt += f"{role}: {content_str}\n\n"
        
        return prompt
    
    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        stream: bool = False,
    ) -> Union[Dict[str, Any], AsyncGenerator[str, None]]:
        """
        执行聊天补全请求
        
        Args:
            messages: OpenAI 格式消息列表
            model: 模型名称
            stream: 是否流式响应
            
        Returns:
            非流式: OpenAI 格式响应字典
            流式: SSE 格式字符串生成器
        """
        if stream:
            return self._stream_chat(messages, model)
        else:
            return await self._send_chat(messages, model)
    
    async def _send_chat(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None
    ) -> Dict[str, Any]:
        """发送非流式聊天请求 (使用流式 API 收集完整响应)"""
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self.config.timeout, connect=60.0),
            follow_redirects=True,
            verify=False,
        ) as client:
            # 刷新 JWT
            jwt = await self._refresh_jwt(client)
            
            # 创建会话 (每次请求创建新会话)
            session_name = await self._create_session(client, jwt)
            
            # 提取最后一条用户消息的图片
            file_ids = []
            last_images = []
            for msg in reversed(messages):
                if msg.get("role") == "user":
                    _, last_images = self._parse_content(msg.get("content", ""))
                    break
            
            # 上传图片
            for img in last_images:
                if "data" in img:
                    try:
                        file_id = await self._upload_file(
                            client, jwt, session_name,
                            img["data"], img.get("mime_type", "image/jpeg")
                        )
                        file_ids.append(file_id)
                    except Exception as e:
                        logger.warning(f"[GeminiBusinessWebClient] 图片上传失败: {e}")
                elif "url" in img:
                    # 下载图片后上传
                    try:
                        resp = await client.get(img["url"], timeout=30)
                        if resp.status_code == 200:
                            img_b64 = base64.b64encode(resp.content).decode()
                            file_id = await self._upload_file(
                                client, jwt, session_name,
                                img_b64, img.get("mime_type", "image/jpeg")
                            )
                            file_ids.append(file_id)
                    except Exception as e:
                        logger.warning(f"[GeminiBusinessWebClient] 下载图片失败: {e}")
            
            # 构建完整上下文
            text_content = self._build_full_context(messages)
            
            # 构建请求体
            headers = self._get_common_headers(jwt)
            model_id = self._get_model_id(model)
            
            body = {
                "configId": self.config.config_id,
                "additionalParams": {"token": "-"},
                "streamAssistRequest": {
                    "session": session_name,
                    "query": {"parts": [{"text": text_content}]},
                    "filter": "",
                    "fileIds": file_ids,
                    "answerGenerationMode": "NORMAL",
                    "toolsSpec": {
                        "webGroundingSpec": {},
                        "toolRegistry": "default_tool_registry",
                        "imageGenerationSpec": {},
                        "videoGenerationSpec": {}
                    },
                    "languageCode": "zh-CN",
                    "userMetadata": {"timeZone": "Asia/Shanghai"},
                    "assistSkippingMode": "REQUEST_ASSIST"
                }
            }
            
            # 添加模型配置
            if model_id:
                body["streamAssistRequest"]["assistGenerationConfig"] = {
                    "modelId": model_id
                }
            
            if self.config.debug:
                logger.debug(f"[GeminiBusinessWebClient] 请求模型: {model_id or 'auto'}")
            
            # 使用流式请求收集完整响应
            full_text = ""
            reasoning_text = ""
            
            async with client.stream(
                "POST",
                f"{self.API_BASE}/widgetStreamAssist",
                headers=headers,
                json=body,
            ) as resp:
                if resp.status_code == 401 or resp.status_code == 403:
                    raise CookieExpiredError(f"Cookie 已过期或无效 (HTTP {resp.status_code})")
                
                if resp.status_code != 200:
                    error_text = await resp.aread()
                    raise GeminiWebError(f"请求失败: HTTP {resp.status_code}, {error_text.decode()[:200]}")
                
                # 使用字符级解析器处理流式 JSON 数组
                buffer = []
                brace_level = 0
                in_array = False
                in_string = False
                escape_next = False
                
                async for line in resp.aiter_lines():
                    for char in line:
                        # 处理转义字符
                        if escape_next:
                            if brace_level > 0:
                                buffer.append(char)
                            escape_next = False
                            continue
                        
                        # 检查是否是转义符
                        if char == '\\':
                            if brace_level > 0:
                                buffer.append(char)
                            escape_next = True
                            continue
                        
                        # 寻找数组起始符
                        if not in_array:
                            if char == '[':
                                in_array = True
                            continue
                        
                        # 检查字符串边界
                        if char == '"' and brace_level > 0:
                            in_string = not in_string
                            buffer.append(char)
                            continue
                        
                        # 只有在非字符串内部时，才处理括号
                        if not in_string:
                            if char == '{':
                                if brace_level == 0:
                                    buffer = []
                                brace_level += 1
                            
                            if brace_level > 0:
                                buffer.append(char)
                            
                            if char == '}':
                                brace_level -= 1
                                if brace_level == 0 and buffer:
                                    obj_str = "".join(buffer)
                                    try:
                                        item = json.loads(obj_str, strict=False)
                                        text_part, reasoning_part = self._extract_text_from_response(item)
                                        full_text += text_part
                                        reasoning_text += reasoning_part
                                    except json.JSONDecodeError as e:
                                        logger.warning(f"[GeminiBusinessWebClient] JSON 解析失败: {e}")
                                    finally:
                                        buffer = []
                                        in_string = False
                        else:
                            if brace_level > 0:
                                buffer.append(char)
            
            self.request_count += 1
            
            # 组合最终响应
            if reasoning_text:
                reply_text = f"<thinking>\n{reasoning_text}\n</thinking>\n\n{full_text}"
            else:
                reply_text = full_text
            
            if not reply_text:
                raise GeminiWebError("无法解析响应，响应内容为空")
            
            # 构建 OpenAI 格式响应
            return {
                "id": f"chatcmpl-gemini-business-{int(time.time())}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": model or "gemini-2.5-flash",
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": reply_text
                    },
                    "finish_reason": "stop"
                }],
                "usage": {
                    "prompt_tokens": len(text_content),
                    "completion_tokens": len(reply_text),
                    "total_tokens": len(text_content) + len(reply_text),
                    "input_tokens": len(text_content),
                    "output_tokens": len(reply_text),
                }
            }
    
    def _parse_stream_response(self, response_text: str) -> str:
        """
        解析流式响应文本
        
        响应格式是一个 JSON 数组，包含多个响应对象
        """
        try:
            full_text = ""
            reasoning_text = ""
            
            # 使用字符级解析器处理 JSON 数组流
            for item in self._parse_json_array_stream(response_text):
                text_part, reasoning_part = self._extract_text_from_response(item)
                full_text += text_part
                reasoning_text += reasoning_part
            
            # 如果有思考过程，添加到开头
            if reasoning_text:
                return f"<thinking>\n{reasoning_text}\n</thinking>\n\n{full_text}"
            return full_text
            
        except Exception as e:
            logger.warning(f"[GeminiBusinessWebClient] 解析响应失败: {e}")
            return ""
    
    def _parse_json_array_stream(self, text: str):
        """
        解析 JSON 数组流 (字符级解析器)
        
        参考 gemini-business2api 的 streaming_parser.py 实现
        """
        buffer = []
        brace_level = 0
        in_array = False
        in_string = False
        escape_next = False
        
        for char in text:
            # 处理转义字符
            if escape_next:
                if brace_level > 0:
                    buffer.append(char)
                escape_next = False
                continue
            
            # 检查是否是转义符
            if char == '\\':
                if brace_level > 0:
                    buffer.append(char)
                escape_next = True
                continue
            
            # 寻找数组起始符
            if not in_array:
                if char == '[':
                    in_array = True
                continue
            
            # 检查字符串边界
            if char == '"' and brace_level > 0:
                in_string = not in_string
                buffer.append(char)
                continue
            
            # 只有在非字符串内部时，才处理括号
            if not in_string:
                if char == '{':
                    if brace_level == 0:
                        buffer = []
                    brace_level += 1
                
                if brace_level > 0:
                    buffer.append(char)
                
                if char == '}':
                    brace_level -= 1
                    if brace_level == 0 and buffer:
                        obj_str = "".join(buffer)
                        try:
                            yield json.loads(obj_str, strict=False)
                        except json.JSONDecodeError as e:
                            logger.warning(f"[GeminiBusinessWebClient] JSON 解析失败: {e}")
                        finally:
                            buffer = []
                            in_string = False
            else:
                if brace_level > 0:
                    buffer.append(char)
    
    def _extract_text_from_response(self, item: Dict) -> tuple:
        """从响应项中提取文本，返回 (normal_text, reasoning_text)"""
        normal_text = ""
        reasoning_text = ""
        
        try:
            replies = item.get("streamAssistResponse", {}).get("answer", {}).get("replies", [])
            for reply in replies:
                content_obj = reply.get("groundedContent", {}).get("content", {})
                text = content_obj.get("text", "")
                
                if not text:
                    continue
                
                # 区分思考过程和正常内容
                if content_obj.get("thought"):
                    reasoning_text += text
                else:
                    normal_text += text
        except Exception:
            pass
        
        return normal_text, reasoning_text
    
    async def _stream_chat(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None
    ) -> AsyncGenerator[str, None]:
        """发送流式聊天请求"""
        chat_id = f"chatcmpl-gemini-business-{int(time.time())}"
        created_time = int(time.time())
        model_name = model or "gemini-2.5-flash"
        
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self.config.timeout, connect=60.0),
                follow_redirects=True,
                verify=False,
            ) as client:
                # 刷新 JWT
                jwt = await self._refresh_jwt(client)
                
                # 创建会话
                session_name = await self._create_session(client, jwt)
                
                # 提取最后一条用户消息的图片
                file_ids = []
                last_images = []
                for msg in reversed(messages):
                    if msg.get("role") == "user":
                        _, last_images = self._parse_content(msg.get("content", ""))
                        break
                
                # 上传图片
                for img in last_images:
                    if "data" in img:
                        try:
                            file_id = await self._upload_file(
                                client, jwt, session_name,
                                img["data"], img.get("mime_type", "image/jpeg")
                            )
                            file_ids.append(file_id)
                        except Exception as e:
                            logger.warning(f"[GeminiBusinessWebClient] 图片上传失败: {e}")
                
                # 构建完整上下文
                text_content = self._build_full_context(messages)
                
                # 构建请求体
                headers = self._get_common_headers(jwt)
                model_id = self._get_model_id(model)
                
                body = {
                    "configId": self.config.config_id,
                    "additionalParams": {"token": "-"},
                    "streamAssistRequest": {
                        "session": session_name,
                        "query": {"parts": [{"text": text_content}]},
                        "filter": "",
                        "fileIds": file_ids,
                        "answerGenerationMode": "NORMAL",
                        "toolsSpec": {
                            "webGroundingSpec": {},
                            "toolRegistry": "default_tool_registry",
                            "imageGenerationSpec": {},
                            "videoGenerationSpec": {}
                        },
                        "languageCode": "zh-CN",
                        "userMetadata": {"timeZone": "Asia/Shanghai"},
                        "assistSkippingMode": "REQUEST_ASSIST"
                    }
                }
                
                if model_id:
                    body["streamAssistRequest"]["assistGenerationConfig"] = {
                        "modelId": model_id
                    }
                
                # 发送角色 chunk
                role_chunk = {
                    "id": chat_id,
                    "object": "chat.completion.chunk",
                    "created": created_time,
                    "model": model_name,
                    "choices": [{
                        "index": 0,
                        "delta": {"role": "assistant"},
                        "finish_reason": None
                    }]
                }
                yield f"data: {json.dumps(role_chunk)}\n\n"
                
                # 使用流式请求
                async with client.stream(
                    "POST",
                    f"{self.API_BASE}/widgetStreamAssist",
                    headers=headers,
                    json=body,
                ) as resp:
                    if resp.status_code != 200:
                        error_text = await resp.aread()
                        raise GeminiWebError(f"请求失败: HTTP {resp.status_code}, {error_text.decode()[:200]}")
                    
                    # 使用字符级解析器处理流式 JSON 数组
                    buffer = []
                    brace_level = 0
                    in_array = False
                    in_string = False
                    escape_next = False
                    total_completion_length = 0  # 跟踪生成内容的总长度
                    
                    async for line in resp.aiter_lines():
                        for char in line:
                            # 处理转义字符
                            if escape_next:
                                if brace_level > 0:
                                    buffer.append(char)
                                escape_next = False
                                continue
                            
                            # 检查是否是转义符
                            if char == '\\':
                                if brace_level > 0:
                                    buffer.append(char)
                                escape_next = True
                                continue
                            
                            # 寻找数组起始符
                            if not in_array:
                                if char == '[':
                                    in_array = True
                                continue
                            
                            # 检查字符串边界
                            if char == '"' and brace_level > 0:
                                in_string = not in_string
                                buffer.append(char)
                                continue
                            
                            # 只有在非字符串内部时，才处理括号
                            if not in_string:
                                if char == '{':
                                    if brace_level == 0:
                                        buffer = []
                                    brace_level += 1
                                
                                if brace_level > 0:
                                    buffer.append(char)
                                
                                if char == '}':
                                    brace_level -= 1
                                    if brace_level == 0 and buffer:
                                        obj_str = "".join(buffer)
                                        try:
                                            item = json.loads(obj_str, strict=False)
                                            text_part, reasoning_part = self._extract_text_from_response(item)
                                            
                                            if reasoning_part:
                                                total_completion_length += len(reasoning_part)
                                                chunk = {
                                                    "id": chat_id,
                                                    "object": "chat.completion.chunk",
                                                    "created": created_time,
                                                    "model": model_name,
                                                    "choices": [{
                                                        "index": 0,
                                                        "delta": {"reasoning_content": reasoning_part},
                                                        "finish_reason": None
                                                    }]
                                                }
                                                yield f"data: {json.dumps(chunk)}\n\n"
                                            
                                            if text_part:
                                                total_completion_length += len(text_part)
                                                chunk = {
                                                    "id": chat_id,
                                                    "object": "chat.completion.chunk",
                                                    "created": created_time,
                                                    "model": model_name,
                                                    "choices": [{
                                                        "index": 0,
                                                        "delta": {"content": text_part},
                                                        "finish_reason": None
                                                    }]
                                                }
                                                yield f"data: {json.dumps(chunk)}\n\n"
                                        except json.JSONDecodeError as e:
                                            logger.warning(f"[GeminiBusinessWebClient] 流式 JSON 解析失败: {e}")
                                        finally:
                                            buffer = []
                                            in_string = False
                            else:
                                if brace_level > 0:
                                    buffer.append(char)
                
                self.request_count += 1
            
            # 发送结束标记 - 包含 usage 信息 (OpenAI API 规范)
            # 估算 token 使用量（Web 版无法获取精确值，用字符数估算）
            prompt_tokens = len(text_content)
            completion_tokens = total_completion_length
            
            final_chunk = {
                "id": chat_id,
                "object": "chat.completion.chunk",
                "created": created_time,
                "model": model_name,
                "choices": [{
                    "index": 0,
                    "delta": {},
                    "finish_reason": "stop"
                }],
                "usage": {
                    "prompt_tokens": int(prompt_tokens),
                    "completion_tokens": int(completion_tokens),
                    "total_tokens": int(prompt_tokens + completion_tokens)
                }
            }
            yield f"data: {json.dumps(final_chunk)}\n\n"
            yield "data: [DONE]\n\n"
            
        except Exception as e:
            error_chunk = {
                "error": {
                    "message": str(e),
                    "type": "gemini_business_web_error"
                }
            }
            yield f"data: {json.dumps(error_chunk)}\n\n"
    
    def reset(self):
        """重置会话上下文"""
        self.request_count = 0
        self.jwt = ""
        self.jwt_expires = 0
        self.session_name = None


def create_gemini_web_client(
    credential_type: str,
    credential_data: Dict[str, Any],
    timeout: float = 120.0,
    debug: bool = False,
) -> Union[GeminiWebClient, GeminiBusinessWebClient]:
    """
    根据凭证类型创建对应的 Gemini Web 客户端
    
    Args:
        credential_type: 凭证类型 (oauth-web-b 或 oauth-web-c)
        credential_data: 凭证数据
        timeout: 超时时间
        debug: 是否开启调试
        
    Returns:
        GeminiWebClient (消费者版) 或 GeminiBusinessWebClient (商业版)
    """
    if credential_type == "oauth-web-b":
        # 商业版 - 需要 secure_c_ses, csesidx, config_id
        config = GeminiBusinessWebClientConfig(
            secure_c_ses=credential_data.get("SECURE_C_SES", ""),
            csesidx=credential_data.get("CSESIDX", ""),
            config_id=credential_data.get("CONFIG_ID", ""),
            host_c_oses=credential_data.get("HOST_C_OSES", ""),
            timeout=timeout,
            debug=debug,
        )
        return GeminiBusinessWebClient(config)
    else:
        # 消费者版 (oauth-web-c 或其他)
        config = GeminiWebClientConfig(
            secure_1psid=credential_data.get("SECURE_1PSID", ""),
            snlm0e=credential_data.get("SNLM0E", ""),
            cookies_str=credential_data.get("FULL_COOKIE", ""),
            secure_1psidts=credential_data.get("SECURE_1PSIDTS", ""),
            sapisid=credential_data.get("SAPISID", ""),
            push_id=credential_data.get("PUSH_ID", ""),
            model_ids=credential_data.get("MODEL_IDS", {}),
            timeout=timeout,
            debug=debug,
        )
        return GeminiWebClient(config)
