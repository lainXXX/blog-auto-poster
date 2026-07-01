# 掘金注意事项

## 鉴权方式

掘金 API 鉴权有两种方式：
1. **仅 Cookie**（参考 `juejin-publisher` 脚本）：Cookie 中已包含 `passport_csrf_token` 字段，无需额外 CSRF Token 请求头
2. **Cookie + x-secsdk-csrf-token 头**（当前 `juejin_poster.py` 的写法）：兼容方式，多传一个头不影响

实际发帖只需 Cookie 即可正常工作。脚本 `juejin_poster.py` 内部同时发了 `x-secsdk-csrf-token` 头，保持兼容性。

## 常见错误

- **err_no: 1** — Cookie 失效。重新登录掘金获取新 Cookie。
- **err_no: 1002 "请求太频繁"** — 掘金频率限制严格，等待 30 秒以上再重试。
- **brief_content 长度不符** — 摘要需 50-100 字。脚本会自动生成，但如果手动传 `--brief` 注意长度。
- **"文章重复"** — 标题已存在时会返回错误，需修改标题或删除旧草稿。

## 关键约束

- **正文格式**：**原生 Markdown**（`mark_content` 字段），`html_content` 传 `"deprecated"`
- **两步流程**：先 createDraft 再 publish。脚本封装为一步。草稿创建成功但发布失败时，可拿 draft_id 去掘金后台手动发布
- **标签传数字 ID**（非标签名），参考下方表格
- **`aid=2608`** 是固定值，不需要修改
- **Cookie 有效期约 30 天**

## Markdown frontmatter

参考 `juejin-publisher` 脚本支持从 Markdown 文件的 frontmatter 读取元数据：

```markdown
---
title: 文章标题
description: 文章摘要（50-100 字）
cover: https://example.com/cover.jpg
category_id: "6809637767543259144"
tag_ids: "6809640407484334093,6809640445233070094"
---
```

当前 `juejin_poster.py` 暂不支持 frontmatter 解析，需通过命令行参数传入。

## 获取 Cookie

F12 → juejin.cn 任意请求 → Request Headers → Cookie → 复制完整字符串。
无需额外获取 CSRF Token，Cookie 中包含完整鉴权信息。

## 常用分类/标签 ID 参考

### 分类

| 名称 | ID |
|------|-----|
| 前端 | `6809637767543259144` |
| 后端 | `6809637769959178254` |
| AI | `6809637773935378440` |
| Android | `6809635626879549454` |
| iOS | `6809635627209637895` |
| 工具 | `6809637771511070734` |
| 阅读 | `6809637772874219534` |

### 常用标签

| 名称 | ID |
|------|-----|
| Python | `6809640408797167623` |
| JavaScript | `6809640407484334093` |
| Vue.js | `6809640445233070094` |
| React | `6809640407484334100` |
| Go | `6809640408797167624` |
| Java | `6809640445233070094` |
| Docker | `6809640445233070095` |
| AI | `6809640445233070096` |
| Spring Boot | `6809641037787561992` |
| DeepSeek | `7467857238493757466` |
| LLM | `7257794499869573175` |
| AIGC | `7197380506562871333` |
| Agent | `7516396389476401162` |
| 架构 | `6809640501776482317` |
