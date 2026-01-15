"""配置管理器 - 管理应用配置的读写

Requirements:
- 8.1: 支持 providers 配置节
- 8.2: 验证必填字段，缺失时禁用 Provider
- 8.3: 支持 provider-specific 字段
- 8.4: 支持配置热重载
- 8.5: 支持环境变量替换 ${ENV_VAR} 语法
"""

import os
import re
import toml
import asyncio
import logging
from pathlib import Path
from typing import Dict, Any, Optional, Literal, List, Callable, Tuple
from dataclasses import dataclass, field
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileModifiedEvent


# 默认配置
DEFAULT_GROK = {
    "api_key": "",
    "proxy_url": "",
    "proxy_pool_url": "",
    "proxy_pool_interval": 300,
    "cache_proxy_url": "",
    "cf_clearance": "",
    "x_statsig_id": "",
    "dynamic_statsig": True,
    "filtered_tags": "xaiartifact,xai:tool_usage_card",
    "show_thinking": True,
    "temporary": False,
    "max_upload_concurrency": 20,
    "max_request_concurrency": 100,
    "stream_first_response_timeout": 30,
    "stream_chunk_timeout": 120,
    "stream_total_timeout": 600,
    "retry_status_codes": [401, 429],  # 可重试的HTTP状态码
}

DEFAULT_GLOBAL = {
    "base_url": "http://localhost:8000",
    "log_level": "INFO",
    "image_mode": "url",
    "admin_password": "admin",
    "admin_username": "admin",
    "image_cache_max_size_mb": 512,
    "video_cache_max_size_mb": 1024,
    "max_upload_concurrency": 20,  # 最大并发上传数
    "max_request_concurrency": 50,  # 最大并发请求数
    "batch_save_interval": 1.0,  # 批量保存间隔（秒）
    "batch_save_threshold": 10  # 触发批量保存的变更数阈值
}

# Provider 默认配置
# Requirements: 8.1, 8.3
DEFAULT_PROVIDERS = {
    "default_mappings": {
        "gpt-4": "openai",
        "gpt-4-turbo": "openai",
        "gpt-4o": "openai",
        "gpt-3.5-turbo": "openai",
        "claude-3-opus": "claude",
        "claude-3-sonnet": "claude",
        "claude-3.5-sonnet": "claude",
        "gemini-pro": "gemini",
        "gemini-1.5-pro": "gemini",
        "grok-3": "grok",
        "grok-4.1": "grok",
    },
    "grok": {
        "enabled": True,
        "cf_clearance": "",
        "x_statsig_id": "",
        "dynamic_statsig": True,
        "proxy_url": "",
        "proxy_pool_url": "",
        "proxy_pool_interval": 300,
        "cache_proxy_url": "",
        "filtered_tags": "xaiartifact,xai:tool_usage_card",
        "show_thinking": True,
        "temporary": False,
        "timeout": 120,
        "max_upload_concurrency": 20,
        "max_request_concurrency": 100,
        "stream_first_response_timeout": 30,
        "stream_chunk_timeout": 120,
        "stream_total_timeout": 600,
    },
    "openai": {
        "enabled": False,
        "api_key": "",
        "base_url": "https://api.openai.com/v1",
        "organization_id": "",
        "proxy_url": "",
        "timeout": 120,
        "max_retries": 3,
    },
    "claude": {
        "enabled": False,
        "api_key": "",
        "base_url": "https://api.anthropic.com",
        "max_tokens": 4096,
        "proxy_url": "",
        "timeout": 120,
        "max_retries": 3,
    },
    "gemini": {
        "enabled": True,  # Gemini 支持 OAuth 模式，默认启用
        "api_key": "",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "project_id": "",
        "location": "us-central1",
        "safety_settings_enabled": True,
        "block_threshold": "BLOCK_MEDIUM_AND_ABOVE",
        "proxy_url": "",
        "timeout": 120,
        "max_retries": 3,
    },
}

# 环境变量替换正则表达式
# Requirements: 8.5
ENV_VAR_PATTERN = re.compile(r'\$\{([^}]+)\}')

# Provider 必填字段定义
# Requirements: 8.2
PROVIDER_REQUIRED_FIELDS: Dict[str, List[str]] = {
    "grok": [],  # Grok 使用 token pool，不需要 api_key
    "openai": ["api_key"],
    "claude": ["api_key"],
    "gemini": ["api_key"],
}

# 获取 logger
logger = logging.getLogger(__name__)


def substitute_env_vars(value: Any) -> Any:
    """
    递归替换配置值中的环境变量
    
    支持 ${ENV_VAR} 语法，如果环境变量不存在则保留原值
    
    Requirements: 8.5
    
    Args:
        value: 配置值（可以是字符串、字典、列表等）
        
    Returns:
        替换后的值
    """
    if isinstance(value, str):
        def replace_env(match):
            env_name = match.group(1)
            env_value = os.environ.get(env_name)
            if env_value is not None:
                return env_value
            # 环境变量不存在，保留原值
            return match.group(0)
        
        return ENV_VAR_PATTERN.sub(replace_env, value)
    
    elif isinstance(value, dict):
        return {k: substitute_env_vars(v) for k, v in value.items()}
    
    elif isinstance(value, list):
        return [substitute_env_vars(item) for item in value]
    
    else:
        return value


def remove_env_var_substitution(value: Any, original: Any) -> Any:
    """
    保存时恢复环境变量占位符
    
    比较当前值和原始值，如果原始值包含 ${ENV_VAR} 语法，
    则在保存时保留占位符而不是替换后的值
    
    Args:
        value: 当前值（可能已被替换）
        original: 原始值（包含占位符）
        
    Returns:
        应该保存的值
    """
    if isinstance(original, str) and ENV_VAR_PATTERN.search(original):
        # 原始值包含环境变量占位符，保留原始值
        return original
    
    elif isinstance(value, dict) and isinstance(original, dict):
        result = {}
        for k, v in value.items():
            if k in original:
                result[k] = remove_env_var_substitution(v, original[k])
            else:
                result[k] = v
        return result
    
    elif isinstance(value, list) and isinstance(original, list):
        return [
            remove_env_var_substitution(v, o) if i < len(original) else v
            for i, (v, o) in enumerate(zip(value, original + [None] * len(value)))
        ]
    
    else:
        return value


@dataclass
class ProviderConfigData:
    """Provider 配置数据类"""
    name: str
    enabled: bool = False
    config: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        result = {"enabled": self.enabled}
        result.update(self.config)
        return result


@dataclass
class ValidationResult:
    """配置验证结果
    
    Requirements: 8.2
    """
    is_valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    
    def add_error(self, message: str) -> None:
        """添加错误"""
        self.errors.append(message)
        self.is_valid = False
    
    def add_warning(self, message: str) -> None:
        """添加警告"""
        self.warnings.append(message)


def validate_provider_config(provider_name: str, config: Dict[str, Any]) -> ValidationResult:
    """
    验证 Provider 配置
    
    Requirements: 8.2
    
    Args:
        provider_name: provider 名称
        config: provider 配置字典
        
    Returns:
        ValidationResult 包含验证结果
    """
    result = ValidationResult(is_valid=True)
    
    # 检查必填字段
    required_fields = PROVIDER_REQUIRED_FIELDS.get(provider_name, [])
    for field_name in required_fields:
        value = config.get(field_name)
        if not value or (isinstance(value, str) and not value.strip()):
            result.add_error(f"Missing required field '{field_name}' for provider '{provider_name}'")
    
    # 检查 timeout 值
    timeout = config.get("timeout")
    if timeout is not None:
        if not isinstance(timeout, int) or timeout <= 0:
            result.add_warning(f"Invalid timeout value for provider '{provider_name}': {timeout}")
    
    # 检查 max_retries 值
    max_retries = config.get("max_retries")
    if max_retries is not None:
        if not isinstance(max_retries, int) or max_retries < 0:
            result.add_warning(f"Invalid max_retries value for provider '{provider_name}': {max_retries}")
    
    # 检查 base_url 格式
    base_url = config.get("base_url")
    if base_url and isinstance(base_url, str):
        if not base_url.startswith(("http://", "https://")):
            result.add_warning(f"Invalid base_url format for provider '{provider_name}': {base_url}")
    
    return result


class ConfigFileWatcher(FileSystemEventHandler):
    """
    配置文件监视器
    
    Requirements: 8.4 - 配置热重载
    """
    
    def __init__(self, config_manager: 'ConfigManager'):
        self.config_manager = config_manager
        self._debounce_task: Optional[asyncio.Task] = None
        self._debounce_delay = 0.5  # 500ms 防抖
        self._loop: Optional[asyncio.AbstractEventLoop] = None
    
    def set_event_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """设置事件循环"""
        self._loop = loop
    
    def on_modified(self, event):
        """文件修改事件处理"""
        if isinstance(event, FileModifiedEvent):
            if event.src_path.endswith("setting.toml"):
                self._schedule_reload()
    
    def _schedule_reload(self) -> None:
        """调度配置重载（带防抖）"""
        if self._loop is None:
            return
        
        # 取消之前的任务
        if self._debounce_task and not self._debounce_task.done():
            self._debounce_task.cancel()
        
        # 创建新的防抖任务
        async def debounced_reload():
            await asyncio.sleep(self._debounce_delay)
            try:
                await self.config_manager.reload()
                logger.info("[ConfigManager] 配置文件已热重载")
            except Exception as e:
                logger.error(f"[ConfigManager] 配置热重载失败: {e}")
        
        self._debounce_task = self._loop.create_task(debounced_reload())


class ConfigManager:
    """配置管理器
    
    Requirements:
    - 8.1: 支持 providers 配置节
    - 8.2: 验证必填字段，缺失时禁用 Provider
    - 8.3: 支持 provider-specific 字段
    - 8.4: 支持配置热重载
    - 8.5: 支持环境变量替换
    """

    def __init__(self) -> None:
        """初始化配置"""
        self.config_path: Path = Path(__file__).parents[2] / "data" / "setting.toml"
        self._storage: Optional[Any] = None
        self._raw_config: Dict[str, Any] = {}  # 原始配置（未替换环境变量）
        self._config_change_callbacks: List[Callable] = []
        self._validation_results: Dict[str, ValidationResult] = {}  # 验证结果缓存
        self._file_watcher: Optional[Observer] = None
        self._file_handler: Optional[ConfigFileWatcher] = None
        self._ensure_exists()
        self.global_config: Dict[str, Any] = self.load("global")
        self.grok_config: Dict[str, Any] = self.load("grok")
        self.providers_config: Dict[str, Any] = self.load_providers()
    
    def _ensure_exists(self) -> None:
        """确保配置存在"""
        if not self.config_path.exists():
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self._create_default()
    
    def _create_default(self) -> None:
        """创建默认配置"""
        default = {
            "grok": DEFAULT_GROK.copy(),
            "global": DEFAULT_GLOBAL.copy(),
            "providers": DEFAULT_PROVIDERS.copy(),
        }
        with open(self.config_path, "w", encoding="utf-8") as f:
            toml.dump(default, f)
    
    def _normalize_proxy(self, proxy: str) -> str:
        """标准化代理URL（socks5:// → socks5h://）"""
        if proxy and proxy.startswith("socks5://"):
            return proxy.replace("socks5://", "socks5h://", 1)
        return proxy
    
    def _normalize_cf(self, cf: str) -> str:
        """标准化CF Clearance（自动添加前缀）"""
        if cf and not cf.startswith("cf_clearance="):
            return f"cf_clearance={cf}"
        return cf

    def set_storage(self, storage: Any) -> None:
        """设置存储实例"""
        self._storage = storage

    def _load_raw_config(self) -> Dict[str, Any]:
        """加载原始配置（不进行环境变量替换）"""
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                return toml.load(f)
        except Exception as e:
            raise Exception(f"[Setting] 配置加载失败: {e}") from e

    def load(self, section: Literal["global", "grok"]) -> Dict[str, Any]:
        """加载配置节
        
        Requirements: 8.5 - 支持环境变量替换
        """
        try:
            raw_config = self._load_raw_config()
            self._raw_config = raw_config
            
            config = raw_config.get(section, {})
            
            # 应用环境变量替换
            config = substitute_env_vars(config)

            # 标准化Grok配置
            if section == "grok":
                if "proxy_url" in config:
                    config["proxy_url"] = self._normalize_proxy(config["proxy_url"])
                if "cf_clearance" in config:
                    config["cf_clearance"] = self._normalize_cf(config["cf_clearance"])

            return config
        except Exception as e:
            raise Exception(f"[Setting] 配置加载失败: {e}") from e
    
    def load_providers(self) -> Dict[str, Any]:
        """加载 providers 配置节
        
        Requirements: 8.1, 8.3, 8.5
        
        Returns:
            providers 配置字典，包含 default_mappings 和各 provider 配置
        """
        try:
            raw_config = self._load_raw_config()
            self._raw_config = raw_config
            
            # 获取 providers 配置，如果不存在则使用默认值
            providers_config = raw_config.get("providers", DEFAULT_PROVIDERS.copy())
            
            # 应用环境变量替换
            providers_config = substitute_env_vars(providers_config)
            
            # 标准化各 provider 的代理配置
            for provider_name in ["grok", "openai", "claude", "gemini"]:
                if provider_name in providers_config:
                    provider_cfg = providers_config[provider_name]
                    if "proxy_url" in provider_cfg:
                        provider_cfg["proxy_url"] = self._normalize_proxy(provider_cfg["proxy_url"])
            
            return providers_config
        except Exception as e:
            raise Exception(f"[Setting] Providers 配置加载失败: {e}") from e
    
    def get_provider_config(self, provider_name: str) -> Dict[str, Any]:
        """获取指定 provider 的配置
        
        Requirements: 8.3
        
        Args:
            provider_name: provider 名称 (grok, openai, claude, gemini)
            
        Returns:
            provider 配置字典
        """
        # 优先从 providers 配置节获取
        if provider_name in self.providers_config:
            return self.providers_config[provider_name]
        
        # 兼容旧配置：grok 从顶层 grok 配置获取
        if provider_name == "grok":
            return self.grok_config
        
        # 返回默认配置
        return DEFAULT_PROVIDERS.get(provider_name, {})
    
    def get_default_mappings(self) -> Dict[str, str]:
        """获取默认模型映射
        
        Returns:
            模型名称到 provider 名称的映射字典
        """
        return self.providers_config.get("default_mappings", DEFAULT_PROVIDERS["default_mappings"])
    
    def is_provider_enabled(self, provider_name: str) -> bool:
        """检查 provider 是否启用
        
        Args:
            provider_name: provider 名称
            
        Returns:
            是否启用
        """
        config = self.get_provider_config(provider_name)
        return config.get("enabled", False)
    
    def get_enabled_providers(self) -> List[str]:
        """获取所有启用的 provider 名称列表
        
        Returns:
            启用的 provider 名称列表
        """
        enabled = []
        for provider_name in ["grok", "openai", "claude", "gemini"]:
            if self.is_provider_enabled(provider_name):
                enabled.append(provider_name)
        return enabled
    
    def validate_provider(self, provider_name: str) -> ValidationResult:
        """
        验证指定 provider 的配置
        
        Requirements: 8.2
        
        Args:
            provider_name: provider 名称
            
        Returns:
            ValidationResult 包含验证结果
        """
        config = self.get_provider_config(provider_name)
        result = validate_provider_config(provider_name, config)
        self._validation_results[provider_name] = result
        return result
    
    def validate_all_providers(self) -> Dict[str, ValidationResult]:
        """
        验证所有 provider 的配置
        
        Requirements: 8.2
        
        Returns:
            provider 名称到 ValidationResult 的映射
        """
        results = {}
        for provider_name in ["grok", "openai", "claude", "gemini"]:
            results[provider_name] = self.validate_provider(provider_name)
        return results
    
    def get_validation_result(self, provider_name: str) -> Optional[ValidationResult]:
        """
        获取 provider 的验证结果
        
        Args:
            provider_name: provider 名称
            
        Returns:
            ValidationResult 或 None
        """
        return self._validation_results.get(provider_name)
    
    def is_provider_config_valid(self, provider_name: str) -> bool:
        """
        检查 provider 配置是否有效
        
        Requirements: 8.2
        
        Args:
            provider_name: provider 名称
            
        Returns:
            配置是否有效
        """
        result = self.validate_provider(provider_name)
        return result.is_valid
    
    def get_effective_enabled_providers(self) -> List[str]:
        """
        获取实际启用的 provider 列表（考虑配置有效性）
        
        Requirements: 8.2 - 无效配置的 Provider 自动禁用
        
        Returns:
            实际启用的 provider 名称列表
        """
        enabled = []
        for provider_name in ["grok", "openai", "claude", "gemini"]:
            if self.is_provider_enabled(provider_name):
                if self.is_provider_config_valid(provider_name):
                    enabled.append(provider_name)
                else:
                    result = self._validation_results.get(provider_name)
                    if result:
                        logger.warning(
                            f"[ConfigManager] Provider '{provider_name}' 配置无效，已自动禁用: "
                            f"{', '.join(result.errors)}"
                        )
        return enabled
    
    def start_file_watcher(self, loop: asyncio.AbstractEventLoop = None) -> None:
        """
        启动配置文件监视器
        
        Requirements: 8.4 - 配置热重载
        
        Args:
            loop: 事件循环，如果为 None 则尝试获取当前循环
        """
        if self._file_watcher is not None:
            return  # 已经启动
        
        try:
            if loop is None:
                loop = asyncio.get_event_loop()
            
            self._file_handler = ConfigFileWatcher(self)
            self._file_handler.set_event_loop(loop)
            
            self._file_watcher = Observer()
            self._file_watcher.schedule(
                self._file_handler,
                str(self.config_path.parent),
                recursive=False
            )
            self._file_watcher.start()
            logger.info(f"[ConfigManager] 配置文件监视器已启动: {self.config_path}")
        except Exception as e:
            logger.error(f"[ConfigManager] 启动配置文件监视器失败: {e}")
    
    def stop_file_watcher(self) -> None:
        """
        停止配置文件监视器
        
        Requirements: 8.4
        """
        if self._file_watcher is not None:
            self._file_watcher.stop()
            self._file_watcher.join(timeout=5)
            self._file_watcher = None
            self._file_handler = None
            logger.info("[ConfigManager] 配置文件监视器已停止")
    
    async def reload(self) -> None:
        """重新加载配置"""
        self.global_config = self.load("global")
        self.grok_config = self.load("grok")
        self.providers_config = self.load_providers()
        
        # 触发配置变更回调
        for callback in self._config_change_callbacks:
            try:
                if callable(callback):
                    result = callback()
                    # 如果回调是协程，等待它
                    if hasattr(result, '__await__'):
                        await result
            except Exception as e:
                # 记录错误但不中断其他回调
                pass
    
    def register_change_callback(self, callback: Callable) -> None:
        """注册配置变更回调
        
        Args:
            callback: 配置变更时调用的回调函数
        """
        if callback not in self._config_change_callbacks:
            self._config_change_callbacks.append(callback)
    
    def unregister_change_callback(self, callback: Callable) -> None:
        """取消注册配置变更回调
        
        Args:
            callback: 要取消的回调函数
        """
        if callback in self._config_change_callbacks:
            self._config_change_callbacks.remove(callback)
    
    async def _save_file(self, updates: Dict[str, Dict[str, Any]]) -> None:
        """保存到文件"""
        import aiofiles
        
        async with aiofiles.open(self.config_path, "r", encoding="utf-8") as f:
            config = toml.loads(await f.read())
        
        for section, data in updates.items():
            if section in config:
                config[section].update(data)
            else:
                config[section] = data
        
        async with aiofiles.open(self.config_path, "w", encoding="utf-8") as f:
            await f.write(toml.dumps(config))
    
    async def _save_storage(self, updates: Dict[str, Dict[str, Any]]) -> None:
        """保存到存储"""
        config = await self._storage.load_config()
        
        for section, data in updates.items():
            if section in config:
                config[section].update(data)
            else:
                config[section] = data
        
        await self._storage.save_config(config)
    
    def _prepare_grok(self, grok: Dict[str, Any]) -> Dict[str, Any]:
        """准备Grok配置（移除前缀）"""
        processed = grok.copy()
        if "cf_clearance" in processed:
            cf = processed["cf_clearance"]
            if cf and cf.startswith("cf_clearance="):
                processed["cf_clearance"] = cf.replace("cf_clearance=", "", 1)
        return processed

    async def save(
        self, 
        global_config: Optional[Dict[str, Any]] = None, 
        grok_config: Optional[Dict[str, Any]] = None,
        providers_config: Optional[Dict[str, Any]] = None
    ) -> None:
        """保存配置
        
        Requirements: 8.1, 8.5 - 保存时保留环境变量占位符
        """
        updates = {}
        
        if global_config:
            # 保留环境变量占位符
            raw_global = self._raw_config.get("global", {})
            updates["global"] = remove_env_var_substitution(global_config, raw_global)
        
        if grok_config:
            raw_grok = self._raw_config.get("grok", {})
            prepared = self._prepare_grok(grok_config)
            updates["grok"] = remove_env_var_substitution(prepared, raw_grok)
        
        if providers_config:
            raw_providers = self._raw_config.get("providers", {})
            updates["providers"] = remove_env_var_substitution(providers_config, raw_providers)
        
        # 选择存储方式
        if self._storage:
            await self._save_storage(updates)
        else:
            await self._save_file(updates)
        
        await self.reload()
    
    async def save_provider_config(self, provider_name: str, config: Dict[str, Any]) -> None:
        """保存单个 provider 的配置
        
        Requirements: 8.1, 8.3
        
        Args:
            provider_name: provider 名称
            config: provider 配置
        """
        providers = self.providers_config.copy()
        providers[provider_name] = config
        await self.save(providers_config=providers)
    
    async def get_proxy_async(self, proxy_type: Literal["service", "cache"] = "service") -> str:
        """异步获取代理URL（支持代理池）
        
        Args:
            proxy_type: 代理类型
                - service: 服务代理（client/upload）
                - cache: 缓存代理（cache）
        """
        from app.core.proxy_pool import proxy_pool
        
        if proxy_type == "cache":
            cache_proxy = self.grok_config.get("cache_proxy_url", "")
            if cache_proxy:
                return cache_proxy
        
        # 从代理池获取
        return await proxy_pool.get_proxy() or ""
    
    def get_proxy(self, proxy_type: Literal["service", "cache"] = "service") -> str:
        """获取代理URL（同步方法，用于向后兼容）
        
        Args:
            proxy_type: 代理类型
                - service: 服务代理（client/upload）
                - cache: 缓存代理（cache）
        """
        from app.core.proxy_pool import proxy_pool
        
        if proxy_type == "cache":
            cache_proxy = self.grok_config.get("cache_proxy_url", "")
            if cache_proxy:
                return cache_proxy
        
        # 返回当前代理（如果是代理池，返回最后一次获取的）
        return proxy_pool.get_current_proxy() or self.grok_config.get("proxy_url", "")


# 全局实例
setting = ConfigManager()
