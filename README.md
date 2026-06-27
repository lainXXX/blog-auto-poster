# Blog Auto Poster — 多平台博客一键分发工具

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python Version](https://img.shields.io/badge/Python-3.8%2B-blue)

> 同一篇文章，一键分发到 **CSDN、51CTO、博客园、简书、掘金** 五大平台。  
> 支持单平台发布、多平台广播、草稿模式、文章模板生成。

---

## 特性

- **多平台覆盖** — 同时支持国内五大主流技术博客平台
- **一键分发** — 一次撰写，多处发布，大幅提升内容传播效率
- **失败不中断** — 单个平台发布失败不影响其他平台
- **草稿模式** — 支持存为草稿，发布前可人工审核
- **文章模板** — 内置 6 种场景模板（技术介绍、踩坑记录、技术选型、深度解析、工具评测、知识梳理）
- **纯 Python 实现** — 仅依赖标准库，零第三方依赖
- **Markdown 原生支持** — 博客园、掘金原生支持 Markdown，CSDN/51CTO/简书自动转 HTML

## 支持的平台

| 平台 | 输入格式 | 鉴权方式 | 草稿支持 | 特殊限制 |
|------|----------|----------|----------|----------|
| [CSDN](https://blog.csdn.net) | Markdown → 自动转 HTML | Cookie + CA 签名头 | 不加 `--publish` 即为草稿 | 标签上限 5 个 |
| [51CTO](https://blog.51cto.com) | Markdown → 自动转 HTML | 仅 Cookie | 无真正草稿模式 | CSRF Token 自动获取 |
| [博客园](https://www.cnblogs.com) | 原生 Markdown | 仅 Cookie | `--draft` | XSRF Token 自动刷新 |
| [简书](https://www.jianshu.com) | Markdown → 自动转 HTML | 仅 Cookie (`_m7e_session_core`) | 超出日限自动存草稿 | 每日 2 篇公开上限 |
| [掘金](https://juejin.cn) | 原生 Markdown | 仅 Cookie | `--draft-only` | 频率限制严格，标签用数字 ID |

## 前置要求

- **Python 3.8+** — 全部脚本仅依赖标准库，无需 `pip install`
- **各平台登录账号** — 需要从浏览器复制登录凭证（Cookie）

## 快速上手

### 1. 下载

```bash
git clone https://github.com/lainXXX/blog-auto-poster.git
cd blog-auto-poster
```

### 2. 配置凭证

复制 `.env.example` 为 `.env`，填入各平台的 Cookie（从浏览器 F12 获取）：

```bash
cp .env.example .env
```

每个平台的详细凭证获取方法见 [docs/](docs/) 目录：

| 平台 | 文档 | 关键字段 |
|------|------|----------|
| CSDN | [docs/csdn.md](docs/csdn.md) | Cookie + 4 个 CA 头 |
| 51CTO | [docs/51cto.md](docs/51cto.md) | Cookie（`PHPSESSID` 等） |
| 博客园 | [docs/cnblogs.md](docs/cnblogs.md) | Cookie（`.CNBlogsCookie` 等） |
| 简书 | [docs/jianshu.md](docs/jianshu.md) | Cookie（`_m7e_session_core`） |
| 掘金 | [docs/juejin.md](docs/juejin.md) | Cookie（`passport_csrf_token` 等） |

> **基本操作**：F12 → 网络(Network) → 任意请求 → 请求头(Request Headers) → 复制 Cookie 字段。

### 3. 准备文章

将 Markdown 正文写入临时文件：

```bash
mkdir -p temp
cat > temp/my-article.md << 'EOF'
# 文章标题

正文内容...
EOF
```

或者使用内置模板快速生成：

```bash
python scripts/csdn_poster.py template --name default --title "文章" -D topic=Python
```

### 4. 发布文章

**单平台发布：**

```bash
# CSDN
python scripts/csdn_poster.py post --title "标题" --file temp/my-article.md --format markdown --publish

# 51CTO
python scripts/51cto_poster.py post --title "标题" --file temp/my-article.md --tags "Python,后端"

# 博客园
python scripts/cnblogs_poster.py post --title "标题" --file temp/my-article.md --tags "Python,后端"

# 简书
python scripts/jianshu_poster.py post --title "标题" --file temp/my-article.md

# 掘金
python scripts/juejin_poster.py post --title "标题" --file temp/my-article.md --brief "摘要"
```

**多平台一键分发：** 逐个执行上述命令，一个平台失败不影响其他平台继续发布。

## 文章模板

项目内置 6 种场景的文章模板，适合从零快速生成内容：

| 模板 | 适用场景 | 使用方式 |
|------|----------|----------|
| `templates/default.md` | 通用技术介绍 | `python scripts/csdn_poster.py template --name default -D topic=Python` |
| `templates/troubleshooting.md` | 踩坑记录、Bug 修复 | `python scripts/csdn_poster.py template --name troubleshooting -D error_message=...` |
| `templates/comparison.md` | 技术选型对比 | `python scripts/csdn_poster.py template --name comparison -D tech_A=...` |
| `templates/deep-dive.md` | 底层原理深度解析 | `python scripts/csdn_poster.py template --name deep-dive -D topic=...` |
| `scripts/tool-review.md` | 工具/框架推荐 | `python scripts/csdn_poster.py template --name tool-review -D tool_name=...` |
| `scripts/summary.md` | 知识梳理、学习笔记 | `python scripts/csdn_poster.py template --name summary -D title=...` |

> 模板使用 `{{ variable }}` 占位符，通过 `-D key=value` 参数填充变量。
> 模板仅 `csdn_poster.py` 内置了 `template` 子命令，其他平台的脚本可直接使用生成的 Markdown 文件发布。

## 目录结构

```
blog-auto-poster/
├── .env                 # 各平台凭证（不提交到 Git）
├── .gitignore
├── LICENSE              # MIT 开源协议
├── README.md            ← 你现在在这里
├── SKILL.md             # AI 编排流程（Claude Code 使用）
├── scripts/             # 各平台发帖脚本
│   ├── csdn_poster.py
│   ├── 51cto_poster.py
│   ├── cnblogs_poster.py
│   ├── jianshu_poster.py
│   └── juejin_poster.py
├── docs/                # 各平台注意事项与凭证获取指南
│   ├── csdn.md
│   ├── 51cto.md
│   ├── cnblogs.md
│   ├── jianshu.md
│   └── juejin.md
├── templates/           # 文章模板
│   ├── default.md
│   ├── troubleshooting.md
│   ├── comparison.md
│   ├── deep-dive.md
│   ├── tool-review.md
│   └── summary.md
└── temp/                # 临时文件（不提交到 Git）
```

## 各平台常见问题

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

本项目欢迎贡献！你可以：

- **提交 Issue** — 报告 Bug 或提出功能建议
- **提交 Pull Request** — 修复问题或增加新平台支持
- **完善文档** — 改进使用教程和注意事项

### 添加新平台

1. 在 `scripts/` 下新建 `xxx_poster.py`，实现 `post` 命令
2. 在 `docs/` 下新建 `xxx.md`，说明凭证获取方式和注意事项
3. 在 `.env` 中添加对应配置项
4. 更新此 README 的平台支持表格

## 许可证

[MIT](LICENSE) © 2026 remCoding
