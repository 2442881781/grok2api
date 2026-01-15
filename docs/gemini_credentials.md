# Gemini 凭证与调用方式文档

本项目支持多种 Gemini 凭证类型，每种类型对应不同的调用逻辑和功能集。

## 1. 凭证类型概览

| 类型 | 描述 | 适用接口 | 核心特点 |
| :--- | :--- | :--- | :--- |
| **API Key** | Google AI Studio 申请的密钥 (AIza...) | OpenAI 兼容 & Native 原生 | 支持最全面，响应快，支持 Google GenAI SDK。 |
| **OAuth CLI** | 通过 `gcloud auth` 获取的本地凭证 | OpenAI 兼容 (翻译层) | 模拟命令行调用，通常用于绕过某些 API 限制。 |
| **OAuth Web** | Gemini 网页版的 Cookie/Session | OpenAI 兼容 (翻译层) | 调用网页版接口，支持某些网页独占模型或功能。 |

---

## 2. 凭证配置说明

### API Key (推荐)
- **添加方式**：在管理后台“凭证管理”中，选择 `Gemini` 供应商，类型选择 `Keys`。
- **格式**：直接填入 `AIzaSy...` 格式的密钥。
- **调用逻辑**：
  - **OpenAI 兼容层**：后端会将 OpenAI 格式请求转换为原生态的 `generateContent` REST 调用。
  - **Native 原生层**：直接传递给 `google-genai` SDK 使用。

### OAuth CLI
- **添加方式**：在“凭证管理”中选择 `OAuth CLI`。
- **说明**：通常用于需要使用 Google Cloud 侧权限的场景。

### OAuth Web (Cookie)
- **添加方式**：在“凭证管理”中选择 `OAuth Web`。
- **格式**：填入从浏览器 F12 获取的 `__Secure-1PSID` 或完整的 Cookie 字符串。
- **调用逻辑**：通过 `GeminiWebClient` 模拟网页浏览器行为，调用网页版特定的 `chat` 接口。

---

## 3. 调用方式与端点

### 3.1 OpenAI 兼容调用 (所有凭证通用)
使用通用的 `/v1/chat/completions` 端点，系统会自动根据凭证池负载均衡选择可用的凭证（不论是 Key 还是 OAuth）。

```bash
curl http://localhost:8001/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "model": "gemini-2.0-flash",
    "messages": [{"role": "user", "content": "你好"}]
  }'
```

### 3.2 Native 原生调用 (仅支持 API Key)
使用 `/gemini/v1beta` 前缀的端点。此路径直接调用 Google 官方 SDK，不经过翻译层。

- **文本生成**：`/gemini/v1beta/models/{model}:generateContent`
- **图片生成**：`/gemini/v1beta/images:generate`
- **互动会话**：`/gemini/v1beta/interactions`

---

## 4. 强制指定凭证
如果您希望在请求中强制使用某个特定的凭证，可以在请求头中加入 `X-Credential`：

- **Header**: `X-Credential: YOUR_MASKED_KEY_OR_TOKEN`

后端会优先匹配该凭证，若存在且状态正常则使用。

---

## 5. 功能对比

| 功能 | API Key (Native) | API Key (OpenAI 兼容) | OAuth Web |
| :--- | :--- | :--- | :--- |
| **图片生成 (Imagen)** | ✅ 支持 (Imagen 3) | ✅ 支持 | ❌ 不详 |
| **多模态 (图片分析)** | ✅ 极速 | ✅ 支持 | ✅ 支持 |
| **思考过程显示** | ✅ 原生支持 | ✅ 支持 | ✅ 支持 |
| **长上下文 (1M/2M)** | ✅ 极速 | ✅ 支持 | ⚠️ 受限 |
| **Interactions API** | ✅ 支持 | ❌ 不支持 | ❌ 不支持 |
| **Google Search** | ✅ 支持 | ✅ 支持 | ✅ 支持 |
