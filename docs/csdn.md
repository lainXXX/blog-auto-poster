# CSDN 注意事项

## 鉴权方式

CSDN 是五个平台中鉴权最麻烦的：**Cookie + CA 签名头必须同时配置**，缺一个就 401/403。CA 头包括 `CSDN_CA_KEY`、`CSDN_CA_NONCE`、`CSDN_CA_SIGNATURE`、`CSDN_CA_SIGNATURE_HEADERS`。

## 常见错误

- **401/403** — Cookie 或 CA 头过期。需重新从浏览器 Network 请求中获取所有凭证。
- **CA 签名错误** — `CSDN_CA_SIGNATURE` 可能已过期，需重新从 `saveArticle` 请求头复制。
- **内容审核** — CSDN 部分内容可能触发人工审核，发布后不一定即时可见。

## 关键约束

- **正文格式**：Markdown 输入需加 `--format markdown`，否则脚本按 HTML 处理
- **标签上限 5 个**：超出会被静默丢弃，不报错
- **分类不存在**：不会报错，自动归为"未分类"
- **Cookie 过期快**：比其他平台更容易过期

## 获取 Cookie 和 CA 头

F12 → Network → 任意 `saveArticle` 请求 → Request Headers：
1. 复制 Cookie → 更新 `CSDN_COOKIES`
2. 复制 `x-ca-key` → 更新 `CSDN_CA_KEY`
3. 复制 `x-ca-nonce` → 更新 `CSDN_CA_NONCE`
4. 复制 `x-ca-signature` → 更新 `CSDN_CA_SIGNATURE`
5. 复制 `x-ca-signature-headers` → 更新 `CSDN_CA_SIGNATURE_HEADERS`
