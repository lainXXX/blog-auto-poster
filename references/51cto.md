# 51CTO 注意事项

## 鉴权方式

仅需 Cookie，是五个平台中最简单的鉴权方式。CSRF Token、pid（一级栏目）、cate_id（二级栏目）都是脚本自动从发布页获取的，无需手动配置。

## 常见错误

- **401/302 跳转** — Cookie 过期。需重新获取。
- **"请选择授权分类"** — 自动获取的 `cate_id` 不对，需要在 `.env` 中手动设置 `51CTO_DEFAULT_CATE_ID`。
- **CSRF 失败** — 脚本会自动抓取最新 Token，如果还失败可能是 Cookie 过期。

## 关键约束

- **正文自动包裹**：脚本会自动把正文放入 `editor-container` div 结构中
- **`check` 参数无效**：设为 0 或 1 都直接发布，没有真正的草稿模式
- **框架**：PHP Yii2，`_csrf` 走表单提交不走请求头

## 获取 Cookie

F12 → blog.51cto.com 任意请求 → Request Headers → Cookie → 复制完整字符串。
关键字段：`PHPSESSID`、`www51cto`、`_identity`。
