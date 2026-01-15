"""
模型功能配置数据类

定义所有可配置的模型功能选项
"""

from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
from enum import Enum


class ThinkingLevel(str, Enum):
    """思维深度等级 (与 Gemini 3 官方一致)"""
    OFF = "off"              # 关闭思维链（不传参数）
    MINIMAL = "minimal"      # 基础推理，低延迟低成本
    LOW = "low"              # 平衡质量和速度
    MEDIUM = "medium"        # 中等复杂度任务
    HIGH = "high"            # 深度推理（Gemini 3 Flash 默认值）


class MediaResolution(str, Enum):
    """媒体分辨率"""
    AUTO = "auto"         # 自动
    LOW = "low"           # 低分辨率
    HIGH = "high"         # 高分辨率


class HarmBlockThreshold(str, Enum):
    """有害内容屏蔽阈值 (官方文档)"""
    OFF = "OFF"                           # 完全关闭安全设置
    BLOCK_NONE = "BLOCK_NONE"             # 全部不屏蔽
    BLOCK_ONLY_HIGH = "BLOCK_ONLY_HIGH"   # 仅屏蔽高阈值内容
    BLOCK_MEDIUM_AND_ABOVE = "BLOCK_MEDIUM_AND_ABOVE"  # 屏蔽中等及以上
    BLOCK_LOW_AND_ABOVE = "BLOCK_LOW_AND_ABOVE"        # 屏蔽低阈值及以上


class HarmBlockMethod(str, Enum):
    """有害内容屏蔽方法"""
    UNSPECIFIED = "HARM_BLOCK_METHOD_UNSPECIFIED"  # 未指定（使用默认行为）
    PROBABILITY = "PROBABILITY"   # 使用概率得分
    SEVERITY = "SEVERITY"         # 同时使用概率和严重程度得分


class HarmCategory(str, Enum):
    """有害类别"""
    HATE_SPEECH = "HARM_CATEGORY_HATE_SPEECH"                   # 仇恨言论
    DANGEROUS_CONTENT = "HARM_CATEGORY_DANGEROUS_CONTENT"       # 危险内容
    HARASSMENT = "HARM_CATEGORY_HARASSMENT"                     # 骚扰
    SEXUALLY_EXPLICIT = "HARM_CATEGORY_SEXUALLY_EXPLICIT"       # 露骨色情


@dataclass
class SafetySetting:
    """单个安全类别的设置"""
    category: HarmCategory
    threshold: HarmBlockThreshold = HarmBlockThreshold.OFF
    method: HarmBlockMethod = HarmBlockMethod.PROBABILITY


@dataclass
class ModelFeatureConfig:
    """
    模型功能配置

    包含所有可配置的模型功能选项。
    不同模型可能支持不同的功能子集。
    """

    # === 工具模式 (互斥选择) ===
    tool_mode: str = "google_search"
    """工具模式: none, google_search, code_execution (互斥，只能选一个)"""

    # === 思维链 ===
    thinking_level: ThinkingLevel = ThinkingLevel.HIGH
    """思维推理深度等级 (Gemini 3 默认 HIGH)"""

    # === 媒体处理 ===
    media_resolution: MediaResolution = MediaResolution.AUTO
    """图片/视频处理分辨率"""

    # === 安全设置 (分类别) ===
    safety_hate_speech: str = "OFF"
    """仇恨言论屏蔽阈值"""
    
    safety_dangerous_content: str = "OFF"
    """危险内容屏蔽阈值"""
    
    safety_harassment: str = "OFF"
    """骚扰内容屏蔽阈值"""
    
    safety_sexually_explicit: str = "OFF"
    """露骨色情内容屏蔽阈值"""
    
    safety_block_method: str = "HARM_BLOCK_METHOD_UNSPECIFIED"
    """安全屏蔽方法: HARM_BLOCK_METHOD_UNSPECIFIED, PROBABILITY 或 SEVERITY"""

    # === 上下文缓存 ===
    context_caching_enabled: bool = False
    """是否启用上下文缓存（降低成本）"""

    # === 扩展配置 ===
    extra: Dict[str, Any] = field(default_factory=dict)
    """其他扩展配置"""

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "tool_mode": self.tool_mode,
            "thinking_level": self.thinking_level.value if isinstance(self.thinking_level, ThinkingLevel) else self.thinking_level,
            "media_resolution": self.media_resolution.value if isinstance(self.media_resolution, MediaResolution) else self.media_resolution,
            "safety_hate_speech": self.safety_hate_speech,
            "safety_dangerous_content": self.safety_dangerous_content,
            "safety_harassment": self.safety_harassment,
            "safety_sexually_explicit": self.safety_sexually_explicit,
            "safety_block_method": self.safety_block_method,
            "context_caching_enabled": self.context_caching_enabled,
            "extra": self.extra,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ModelFeatureConfig":
        """从字典创建"""
        thinking = data.get("thinking_level", "high")
        # 兼容旧配置
        try:
            thinking_level = ThinkingLevel(thinking)
        except ValueError:
            thinking_level = ThinkingLevel.HIGH
        
        # 兼容旧的 safety_filter_level 字段
        old_safety = data.get("safety_filter_level", "OFF")
        default_safety = old_safety if old_safety != "OFF" else "OFF"
        
        # 兼容旧的 google_search_enabled / code_execution_enabled 字段
        tool_mode = data.get("tool_mode")
        if tool_mode is None:
            # 从旧字段推断
            if data.get("code_execution_enabled"):
                tool_mode = "code_execution"
            elif data.get("google_search_enabled"):
                tool_mode = "google_search"
            else:
                tool_mode = "google_search"  # 默认值
            
        return cls(
            tool_mode=tool_mode,
            thinking_level=thinking_level,
            media_resolution=MediaResolution(data.get("media_resolution", "auto")),
            safety_hate_speech=data.get("safety_hate_speech", default_safety),
            safety_dangerous_content=data.get("safety_dangerous_content", default_safety),
            safety_harassment=data.get("safety_harassment", default_safety),
            safety_sexually_explicit=data.get("safety_sexually_explicit", default_safety),
            safety_block_method=data.get("safety_block_method", "HARM_BLOCK_METHOD_UNSPECIFIED"),
            context_caching_enabled=data.get("context_caching_enabled", False),
            extra=data.get("extra", {}),
        )
    
    def get_safety_settings(self) -> List[Dict[str, str]]:
        """生成 Gemini SDK 所需的 safety_settings 列表"""
        settings = []
        
        category_map = {
            "safety_hate_speech": "HARM_CATEGORY_HATE_SPEECH",
            "safety_dangerous_content": "HARM_CATEGORY_DANGEROUS_CONTENT",
            "safety_harassment": "HARM_CATEGORY_HARASSMENT",
            "safety_sexually_explicit": "HARM_CATEGORY_SEXUALLY_EXPLICIT",
        }
        
        for field_name, category in category_map.items():
            threshold = getattr(self, field_name, "OFF")
            if threshold and threshold != "OFF":
                settings.append({
                    "category": category,
                    "threshold": threshold,
                    "method": self.safety_block_method,
                })
            else:
                # OFF 表示禁用该类别的安全检查
                settings.append({
                    "category": category,
                    "threshold": "OFF",
                })
        
        return settings


# 安全阈值选项（用于前端）
SAFETY_THRESHOLD_OPTIONS = [
    {"value": "OFF", "label": "关闭"},
    {"value": "BLOCK_NONE", "label": "不屏蔽"},
    {"value": "BLOCK_ONLY_HIGH", "label": "仅屏蔽高风险"},
    {"value": "BLOCK_MEDIUM_AND_ABOVE", "label": "屏蔽中等及以上"},
    {"value": "BLOCK_LOW_AND_ABOVE", "label": "屏蔽低风险及以上"},
]

# 功能配置的 JSON Schema（用于前端动态渲染表单）
FEATURE_SCHEMA = {
    "tool_mode": {
        "type": "select",
        "title": "工具模式",
        "description": "选择 AI 可使用的工具（联网搜索和代码执行互斥，只能选一个）",
        "default": "google_search",
        "options": [
            {"value": "none", "label": "无工具"},
            {"value": "google_search", "label": "联网搜索（默认）"},
            {"value": "code_execution", "label": "代码执行"},
        ],
        "icon": "tool",
    },
    "thinking_level": {
        "type": "select",
        "title": "思维深度",
        "description": "控制模型内部推理深度 (Gemini 3 Flash 默认 High)",
        "default": "high",
        "options": [
            {"value": "off", "label": "关闭"},
            {"value": "minimal", "label": "最小 (低延迟)"},
            {"value": "low", "label": "低"},
            {"value": "medium", "label": "中等"},
            {"value": "high", "label": "高 (默认)"},
        ],
        "icon": "brain",
    },
    "media_resolution": {
        "type": "select",
        "title": "媒体分辨率",
        "description": "图片/视频处理的清晰度，高分辨率消耗更多 Token",
        "default": "auto",
        "options": [
            {"value": "auto", "label": "自动"},
            {"value": "low", "label": "低"},
            {"value": "high", "label": "高"},
        ],
        "icon": "image",
    },
    # === 分类别安全设置 ===
    "safety_hate_speech": {
        "type": "select",
        "title": "仇恨言论过滤",
        "description": "针对仇恨言论的屏蔽阈值",
        "default": "OFF",
        "options": SAFETY_THRESHOLD_OPTIONS,
        "icon": "shield",
        "group": "safety",
    },
    "safety_dangerous_content": {
        "type": "select",
        "title": "危险内容过滤",
        "description": "针对危险内容的屏蔽阈值",
        "default": "OFF",
        "options": SAFETY_THRESHOLD_OPTIONS,
        "icon": "shield",
        "group": "safety",
    },
    "safety_harassment": {
        "type": "select",
        "title": "骚扰内容过滤",
        "description": "针对骚扰内容的屏蔽阈值",
        "default": "OFF",
        "options": SAFETY_THRESHOLD_OPTIONS,
        "icon": "shield",
        "group": "safety",
    },
    "safety_sexually_explicit": {
        "type": "select",
        "title": "露骨色情过滤",
        "description": "针对露骨色情内容的屏蔽阈值",
        "default": "OFF",
        "options": SAFETY_THRESHOLD_OPTIONS,
        "icon": "shield",
        "group": "safety",
    },
    "safety_block_method": {
        "type": "select",
        "title": "安全屏蔽方法",
        "description": "判定有害内容的方法",
        "default": "HARM_BLOCK_METHOD_UNSPECIFIED",
        "options": [
            {"value": "HARM_BLOCK_METHOD_UNSPECIFIED", "label": "未指定（默认）"},
            {"value": "PROBABILITY", "label": "概率得分"},
            {"value": "SEVERITY", "label": "概率+严重程度"},
        ],
        "icon": "shield",
        "group": "safety",
    },
    "context_caching_enabled": {
        "type": "boolean",
        "title": "上下文缓存",
        "description": "缓存重复的上下文内容以降低成本（需要 Vertex AI 支持）",
        "default": False,
        "icon": "database",
    },
}
