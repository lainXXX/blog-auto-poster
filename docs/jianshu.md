# 简书注意事项

> ⚠️ **Cookie 有效期极短（约 1 天）**
>
> 简书使用 Rails Cookie Session（`_m7e_session_core`），会话绑定浏览器，通常 24h 内失效。
> 这意味着每次发帖前基本都需要重新获取 Cookie，不适合加入自动化流水线。
>
> **建议**：如果该平台对你不是必须的，可以考虑剔除或用 Playwright 自动登录兜底。
> 如果保留，请做好每次执行都需手动更新 Cookie 的心理准备。

## 鉴权方式

仅需 Cookie Session（`_m7e_session_core`）。Ruby on Rails 架构，使用 Cookie Session 鉴权，不需要额外的 Token 或签名头。

## 常见错误

- **401/302 跳转** — `_m7e_session_core` Cookie 过期。需重新获取。
- **每天只能发布 2 篇公开文章** — 超过时笔记会保存为草稿（未公开），可在网页端手动发布。

## 关键约束

- **正文格式**：HTML（脚本自动将 Markdown 转 HTML）
- **三步流程**：创建笔记 → 更新正文 → 公开发布。脚本自动完成。
- **不支持**：代码语法高亮、表格渲染
- **笔记本**：使用"笔记本"组织文章，默认"日记本"，可通过 `--notebook` 指定

## 获取 Cookie

F12 → jianshu.com/writer 任意请求 → Request Headers → Cookie → 复制完整字符串。
关键字段：`_m7e_session_core`（会话凭证）。
