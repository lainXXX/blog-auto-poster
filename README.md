# Blog Auto Poster — Claude Code Skill：多平台博客一键分发

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python Version](https://img.shields.io/badge/Python-3.8%2B-blue)

> 一个 **Claude Code Skill**，让 AI 帮你把文章一键分发到 CSDN、51CTO、博客园、简书、掘金五大平台。  
> 你说"发篇文章到所有平台"，Claude 自动完成配置检查、内容准备、逐平台发布、结果汇总。

---

## 什么是 Claude Code Skill？

Skill 是 Claude Code 的扩展机制。安装一个 Skill 后，你只需要用自然语言说出意图（如"把这篇文章发到掘金和博客园"），Claude 就会自动按照 Skill 中编排的流程执行——检查凭证、调用脚本、处理错误、汇总结果。

本项目就是一个开箱即用的 Skill，包含完整的编排流程（`SKILL.md`）、执行脚本和配置指南。

## 作为 Skill 使用（推荐）

### 安装

```bash
# 克隆到本地
git clone https://github.com/lainXXX/blog-auto-poster.git
cd blog-auto-poster

# 配置凭证（参考下方的配置说明）
cp .env.example .env
# 编辑 .env 填入各平台 Cookie...
```

然后在 Claude Code 中引用此 Skill：

```
/claude-code 中使用：
  你：把这篇文章发到所有平台
  Claude：自动读取 SKILL.md → 检查凭证 → 逐平台发布 → 汇总结果
```

Skill 内置的编排流程会按以下顺序处理：

1. **自动确认** — 标题、正文、目标平台
2. **前置检查** — 验证 `.env` 凭证是否完备
3. **逐平台发布** — CSDN → 51CTO → 博客园 → 简书 → 掘金（失败不中断）
4. **结果汇总** — 每个平台的成功/失败状态和链接

### 触发场景

对 Claude Code 说这些话即可自动触发：

- "把这篇文章发布到所有平台"
- "帮我多发几个平台：掘金、CSDN、博客园"
- "除了简书其他都发"
- "一键分发到全平台"
- "把上面这些内容整理成文章发到掘金和博客园"

## 作为纯 Python 脚本使用

不使用 Claude Code 也可以直接调用：

```bash
# 单平台
python scripts/csdn_poster.py post --title "标题" --file article.md --format markdown --publish

# 多平台（逐个执行，失败不中断）
python scripts/csdn_poster.py post --title "标题" --file article.md --format markdown --publish
python scripts/51cto_poster.py post --title "标题" --file article.md --tags "Python,后端"
python scripts/cnblogs_poster.py post --title "标题" --file article.md --tags "Python,后端"
python scripts/jianshu_poster.py post --title "标题" --file article.md
python scripts/juejin_poster.py post --title "标题" --file article.md --brief "摘要"
```

> 所有脚本仅依赖 Python 3.8+ 标准库，零第三方依赖。

## 支持的平台

| 平台 | 输入格式 | 鉴权方式 | 草稿支持 | 特殊限制 |
|------|----------|----------|----------|----------|
| [CSDN](https://blog.csdn.net) | Markdown → 自动转 HTML | Cookie + CA 签名头 | 不加 `--publish` 即为草稿 | 标签上限 5 个 |
| [51CTO](https://blog.51cto.com) | Markdown → 自动转 HTML | 仅 Cookie | 无真正草稿模式 | CSRF Token 自动获取 |
| [博客园](https://www.cnblogs.com) | 原生 Markdown | 仅 Cookie | `--draft` | XSRF Token 自动刷新 |
| [简书](https://www.jianshu.com) | Markdown → 自动转 HTML | 仅 Cookie | 超出日限自动存草稿 | 每日 2 篇公开上限 |
| [掘金](https://juejin.cn) | 原生 Markdown | 仅 Cookie | `--draft-only` | 频率限制严格，标签用数字 ID |

## 快速配置

### 前置要求

- Python 3.8+
- 各平台登录账号

### 配置凭证

```bash
cp .env.example .env
```

编辑 `.env`，填入各平台的 Cookie（从浏览器 F12 获取）：

| 平台 | 文档 | 关键字段 |
|------|------|----------|
| CSDN | [docs/csdn.md](docs/csdn.md) | Cookie + 4 个 CA 头 |
| 51CTO | [docs/51cto.md](docs/51cto.md) | Cookie（`PHPSESSID` 等） |
| 博客园 | [docs/cnblogs.md](docs/cnblogs.md) | Cookie（`.CNBlogsCookie` 等） |
| 简书 | [docs/jianshu.md](docs/jianshu.md) | Cookie（`_m7e_session_core`） |
| 掘金 | [docs/juejin.md](docs/juejin.md) | Cookie（`passport_csrf_token` 等） |

> **通用获取方法**：F12 → 网络(Network) → 任意请求 → 请求头(Request Headers) → 复制 Cookie 字段。

## 文章模板

内置 6 种场景模板，适合从零快速生成内容：

| 模板 | 适用场景 |
|------|----------|
| `templates/default.md` | 通用技术介绍 |
| `templates/troubleshooting.md` | 踩坑记录、Bug 修复 |
| `templates/comparison.md` | 技术选型对比 |
| `templates/deep-dive.md` | 底层原理深度解析 |
| `templates/tool-review.md` | 工具/框架推荐 |
| `templates/summary.md` | 知识梳理、学习笔记 |

在 Claude Code 中使用 Skill 时，AI 会自动根据内容类型选择最贴合的模板。

## 目录结构

```
blog-auto-poster/
├── SKILL.md             ← 编排流程（Skill 入口，Claude Code 读取）
├── .env                 ← 各平台凭证（不提交到 Git）
├── .env.example         ← 凭证模板
├── .gitignore
├── LICENSE
├── README.md
├── scripts/             ← 各平台发帖脚本
│   ├── csdn_poster.py
│   ├── 51cto_poster.py
│   ├── cnblogs_poster.py
│   ├── jianshu_poster.py
│   └── juejin_poster.py
├── docs/                ← 各平台注意事项与凭证获取指南
│   ├── csdn.md
│   ├── 51cto.md
│   ├── cnblogs.md
│   ├── jianshu.md
│   └── juejin.md
└── templates/           ← 文章模板
    ├── default.md
    ├── troubleshooting.md
    ├── comparison.md
    ├── deep-dive.md
    ├── tool-review.md
    └── summary.md
```

## 常见问题

| 问题 | 解决方法 |
|------|----------|
| CSDN 401/403 | Cookie 或 CA 头过期，重新从浏览器获取 |
| 51CTO "请选择授权分类" | 在 `.env` 设置 `51CTO_DEFAULT_CATE_ID` |
| 博客园 403 | Cookie 过期，重新获取 |
| 简书 "每天只能发布 2 篇" | 已达日限，笔记已存草稿，可去网页手动发布 |
| 掘金 "err_no: 1002" | 频率过快，等待 30 秒以上重试 |
| 掘金 "err_no: 1" | Cookie 失效，重新登录获取 |

完整排查指南见 [docs/](docs/) 目录下各平台的文档。

## 开发指南

欢迎贡献！

- **提交 Issue** — 报告 Bug 或提出功能建议
- **提交 Pull Request** — 修复问题或增加新平台支持
- **添加新平台**：在 `scripts/` 下新建发帖脚本，在 `docs/` 下添加对应文档，更新 `.env` 配置项

## 许可证

[MIT](LICENSE) © 2026 remCoding
