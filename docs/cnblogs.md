# 博客园注意事项

## 鉴权方式

仅需 Cookie，XSRF Token 脚本会自动从 `i.cnblogs.com` 刷新。ASP.NET Core 架构，使用 Antiforgery Token 机制。

## 常见错误

- **401/403** — Cookie 过期。需重新获取。
- **XSRF Token 失效** — 脚本每次发帖前会尝试刷新，但如果 Cookie 整体过期了，刷新也会失败。

## 关键约束

- **正文格式**：博客园**原生支持 Markdown**（`isMarkdown: true`），不需要转 HTML
- **标签**：传字符串数组（如 `"AI,后端"`），不是数字 ID
- **分类 ID**：从博客园后台 → 文章分类获取，不是分类名。不填则归为"未分类"
- **API**：JSON 格式，不是 form-urlencoded

## 获取 Cookie

F12 → i.cnblogs.com 任意请求 → Request Headers → Cookie → 复制完整字符串。
关键字段：`.CNBlogsCookie`、`.AspNetCore.Antiforgery`、`XSRF-TOKEN`。
