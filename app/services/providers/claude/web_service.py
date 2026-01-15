
import json
import uuid
import time
import httpx
from typing import Dict, List, Optional, Any, AsyncGenerator
from app.core.logger import logger

class ClaudeWebClient:
    """
    Claude Web Client
    
    Implements the Claude Web API (reverse engineered) functionality.
    Ported from claude2api (Go).
    """
    
    BASE_URL = "https://claude.ai"
    
    def __init__(self, session_key: str, proxy: Optional[str] = None):
        """
        Initialize the Claude Web Client.
        
        Args:
            session_key: The 'sessionKey' cookie value.
            proxy: Optional proxy URL.
        """
        self.session_key = session_key
        self.org_id: Optional[str] = None
        
        # Default attributes for chat completion
        self.default_attrs = {
            "personalized_styles": [{
                "type": "default",
                "key": "Default",
                "name": "Normal",
                "nameKey": "normal_style_name",
                "prompt": "Normal",
                "summary": "Default responses from Claude",
                "summaryKey": "normal_style_summary",
                "isDefault": True,
            }],
            "tools": [{
                "type": "web_search_v0",
                "name": "web_search",
            }],
            "attachments": [],
            "files": [],
            "sync_sources": [],
            "rendering_mode": "messages",
            "timezone": "America/New_York",
        }
        
        # Configure client headers
        self.headers = {
            "accept": "text/event-stream, text/event-stream",
            "accept-language": "zh-CN,zh;q=0.9",
            "anthropic-client-platform": "web_claude_ai",
            "content-type": "application/json",
            "origin": "https://claude.ai",
            "priority": "u=1, i",
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        }
        
        # Configure cookies
        self.cookies = {
            "sessionKey": session_key
        }
        
        self.proxy = proxy

    def _get_client(self, timeout: float = 300.0) -> httpx.AsyncClient:
        """Get a configured httpx client."""
        return httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers=self.headers,
            cookies=self.cookies,
            proxy=self.proxy,
            timeout=timeout,
            follow_redirects=True
        )

    async def get_organization_id(self) -> str:
        """
        Fetch the Organization ID (UUID).
        Important: This is required for most other API calls.
        """
        if self.org_id:
            return self.org_id
            
        async with self._get_client() as client:
            try:
                # Need to set referer for this call
                headers = self.headers.copy()
                headers["referer"] = "https://claude.ai/new"
                
                resp = await client.get("/api/organizations", headers=headers)
                resp.raise_for_status()
                
                orgs = resp.json()
                if not orgs:
                    raise Exception("No organizations found")
                
                # Use the first organization
                self.org_id = orgs[0]["uuid"]
                return self.org_id
            except Exception as e:
                logger.error(f"[ClaudeWeb] Failed to get organization ID: {e}")
                raise

    async def create_conversation(self, model: str) -> str:
        """
        Create a new conversation.
        
        Args:
            model: Model name (e.g., claude-3-sonnet-20240229)
            
        Returns:
            Conversation UUID
        """
        org_id = await self.get_organization_id()
        
        # Handle "thinking" models suffix (claude2api approach)
        request_body = {
            "model": model,
            "uuid": str(uuid.uuid4()),
            "name": "",
            "include_conversation_preferences": True,
        }
        
        if model.endswith("-think"):
            request_body["paprika_mode"] = "extended"
            request_body["model"] = model[:-6]
            
        url = f"/api/organizations/{org_id}/chat_conversations"
        
        async with self._get_client() as client:
            try:
                headers = self.headers.copy()
                headers["referer"] = "https://claude.ai/new"
                
                resp = await client.post(url, json=request_body, headers=headers)
                resp.raise_for_status()
                
                result = resp.json()
                return result["uuid"]
            except Exception as e:
                logger.error(f"[ClaudeWeb] Failed to create conversation: {e}")
                raise

    async def delete_conversation(self, conversation_id: str) -> bool:
        """Delete a conversation."""
        if not self.org_id:
            return False
            
        url = f"/api/organizations/{self.org_id}/chat_conversations/{conversation_id}"
        
        async with self._get_client() as client:
            try:
                headers = self.headers.copy()
                headers["referer"] = f"https://claude.ai/chat/{conversation_id}"
                
                resp = await client.delete(url, json={"uuid": conversation_id}, headers=headers)
                return resp.status_code in [200, 204]
            except Exception as e:
                logger.warning(f"[ClaudeWeb] Failed to delete conversation {conversation_id}: {e}")
                return False

    async def upload_file(self, file_data_list: List[str]) -> None:
        """
        Upload files to Claude.
        
        Args:
            file_data_list: List of base64 data URIs (e.g., "data:image/jpeg;base64,...")
        """
        if not file_data_list:
            return

        org_id = await self.get_organization_id()
        url = f"/api/{org_id}/upload"
        
        # Initialize files array if needed
        if "files" not in self.default_attrs:
            self.default_attrs["files"] = []
            
        async with self._get_client() as client:
            for fd in file_data_list:
                if not fd:
                    continue
                    
                try:
                    # Parse data URI
                    # Format: data:[<media type>][;base64],<data>
                    if "," not in fd:
                        continue
                        
                    header, data = fd.split(",", 1)
                    if ";" not in header:
                        continue
                        
                    mime_type = header.split(":", 1)[1].split(";")[0]
                    
                    # Determine filename extension
                    ext = ".bin"
                    if "image/jpeg" in mime_type:
                        ext = ".jpg"
                    elif "image/png" in mime_type:
                        ext = ".png"
                    elif "application/pdf" in mime_type:
                        ext = ".pdf"
                    
                    filename = f"file{ext}"
                    
                    # Prepare multipart upload
                    files = {
                        "file": (filename, httpx.decode_base64(data), mime_type)
                    }
                    
                    headers = self.headers.copy()
                    # Keep referer consistent
                    headers["referer"] = "https://claude.ai/new"
                    # Remove content-type so httpx sets boundary
                    if "content-type" in headers:
                        del headers["content-type"]
                        
                    resp = await client.post(url, files=files, headers=headers)
                    resp.raise_for_status()
                    
                    result = resp.json()
                    file_uuid = result.get("file_uuid")
                    
                    if file_uuid:
                        self.default_attrs["files"].append(file_uuid)
                        
                except Exception as e:
                    logger.error(f"[ClaudeWeb] Failed to upload file: {e}")
                    raise

    async def send_message(self, conversation_id: str, prompt: str) -> AsyncGenerator[Dict, None]:
        """
        Send a message and stream the response.
        
        Args:
            conversation_id: The conversation UUID.
            prompt: The full prompt text (including history stitched together).
            
        Yields:
             Chunks of response events (as dicts).
        """
        org_id = await self.get_organization_id()
        url = f"/api/organizations/{org_id}/chat_conversations/{conversation_id}/completion"
        
        # Prepare body
        request_body = self.default_attrs.copy()
        request_body["prompt"] = prompt
        request_body["parent_message_uuid"] = "00000000-0000-4000-8000-000000000000"
        
        async with self._get_client() as client:
            headers = self.headers.copy()
            headers["referer"] = f"https://claude.ai/chat/{conversation_id}"
            headers["cache-control"] = "no-cache"
            
            async with client.stream("POST", url, json=request_body, headers=headers) as response:
                if response.status_code == 429:
                    raise Exception("Rate limit exceeded")
                if response.status_code != 200:
                    text = await response.aread()
                    raise Exception(f"Unexpected status code {response.status_code}: {text}")
                
                async for line in response.aiter_lines():
                    if not line:
                        continue
                        
                    # Handle SSE format
                    if line.startswith("data: "):
                        data_str = line[6:]
                        try:
                            event = json.loads(data_str)
                            
                            # Handle different event types
                            event_type = event.get("type", "")
                            
                            if event_type == "error":
                                error_msg = event.get("error", {}).get("message", "Unknown error")
                                raise Exception(f"Claude Error: {error_msg}")
                                
                            # Yield the raw event, the caller (provider) will transform it
                            yield event
                            
                        except json.JSONDecodeError:
                            continue
