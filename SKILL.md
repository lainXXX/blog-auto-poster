---
name: multi-poster
license: MIT
allowed-tools: Bash
description: >-
  多平台文章统一发布工具。当用户提到要把文章/内容「发布到多个平台」「一键分发」「全平台同步」「同时发到 CSDN 和掘金」
  「除了简书其他都发」「发到 xxx、yyy 和 zzz」「帮我多发几个平台」「广播」时，一定要使用本 skill。
  支持 CSDN、51CTO、博客园、简书、掘金五个平台。用户指定任意子集（如「只发掘金和博客园」）也能处理。
  本 skill 完全自包含：所有执行脚本在 scripts/ 目录，各平台注意事项在 docs/ 目录。
---

# 多平台统一发布 Skill

## 目录结构

```
multi-poster/
├── SKILL.md          ← 编排流程（入口）
├── .env              ← 五个平台的凭证统一存放
├── scripts/          ← 各平台发帖脚本
│   ├── csdn_poster.py
│   ├── 51cto_poster.py
│   ├── cnblogs_poster.py
│   ├── jianshu_poster.py
│   └── juejin_poster.py
└── docs/             ← 各平台注意事项（报错时查阅）
    ├── csdn.md
    ├── 51cto.md
    ├── cnblogs.md
    ├── jianshu.md
    └── juejin.md
```

所有命令在 `multi-poster/` 目录下执行，使用相对路径引用脚本和临时文件。

## 文章模板

`templates/` 目录提供多场景文章模板，适合没有现成内容、需要从零生成文章的场景。模板使用 `{{ variable }}` 占位符，Agent 根据用户需求选取模板、填入变量、生成完整 Markdown。

| 模板 | 适用场景 | 关键变量 |
|------|----------|----------|
| `templates/default.md` | 通用技术介绍 | `title`, `topic`, `lang`, `code_example` |
| `templates/troubleshooting.md` | 踩坑记录、Bug 修复 | `environment`, `error_message`, `root_cause`, `code_before`, `code_after` |
| `templates/comparison.md` | 技术选型对比 | `tech_A`, `tech_B`, `domain`, `dimensions` |
| `templates/deep-dive.md` | 底层原理深度解析 | `topic`, `core_concept`, `workflow`, `best_practice` |
| `templates/tool-review.md` | 工具/框架推荐 | `tool_name`, `pain_point`, `highlights`, `quick_start` |
| `templates/summary.md` | 知识梳理、学习笔记 | `title`, `topic`, `key_points` |

使用方法：
1. 根据内容类型选择最贴合的模板
2. 与用户确认变量值
3. 替换 `{{ variable }}` 占位符，将完整 Markdown 写入临时文件
4. 按正常流程发布

这些模板与平台无关，任何平台都适用。

## 统一临时文件

```
../temp/publish.md
```

Agent 先将文章 Markdown 正文写入此文件，然后逐平台调用脚本读取。各脚本内部自动处理 Markdown→HTML 转换。

## 发布流程

### 1. 明确需求

向用户确认：
- **标题**
- **正文**（对话上下文或用户提供）
- **目标平台**（全部五个，或指定子集）
- **各平台特定参数**（详见下方各平台步骤）

### 2. 生成内容预览

```
标题: <标题>
目标平台: CSDN, 51CTO, 博客园, 简书, 掘金

正文预览:
<前 300 字>
```

### 3. 前置检查

检查 `multi-poster/.env` 是否存在且包含目标平台的配置项：

```bash
# 检查 .env 是否存在
ls -la .env

# 检查各平台关键配置
grep "CSDN_COOKIES=" .env
grep "51CTO_COOKIES=" .env
grep "CNBLOGS_COOKIES=" .env
grep "JIANSHU_COOKIE=" .env
grep "JUEJIN_COOKIES=" .env
```

如果 `.env` 不存在或缺少某项，需要先参考 `docs/<平台>.md` 获取凭证。

### 4. 准备临时文件

将正文以 **Markdown 格式** 写入临时文件：

```bash
mkdir -p ../temp
cat > ../temp/publish.md << 'EOF'
<Markdown 正文>
EOF
```

### 5. 按序发布

按以下顺序逐个发布，**失败不中断**。每个平台执行后记录状态。

所有命令从 `multi-poster/` 目录执行。

---

#### CSDN

内容格式：Markdown（加 `--format markdown` 让脚本自动转 HTML）

```bash
python scripts/csdn_poster.py post \
  --title "<标题>" \
  --file ../temp/publish.md \
  --format markdown \
  --tags "标签1,标签2" \
  --categories "分类名" \
  --publish
```

可选参数：
- `--desc "摘要"` — 自定义摘要
- `--type original|reprint|translated` — 文章类型
- `--read-type public|private|fans` — 阅读权限
- 不加 `--publish` 则存为草稿

- 成功标志：返回 `发布成功！` + `链接: https://blog.csdn.net/...`
- 失败：查看 `docs/csdn.md`

---

#### 51CTO

内容格式：Markdown（脚本自动转 HTML）

```bash
python scripts/51cto_poster.py post \
  --title "<标题>" \
  --file ../temp/publish.md \
  --tags "标签1,标签2"
```

可选参数：
- `--type original|reprint|translated` — 默认 original
- `--draft` — 存草稿

- 成功标志：返回 `发布成功！` + `链接: https://blog.51cto.com/...`
- 失败：查看 `docs/51cto.md`

---

#### 博客园

内容格式：**原生 Markdown**（博客园 isMarkdown=true，不需要转 HTML）

```bash
python scripts/cnblogs_poster.py post \
  --title "<标题>" \
  --file ../temp/publish.md \
  --tags "标签1,标签2"
```

可选参数：
- `--category "分类ID"` — 多个用逗号分隔
- `--draft` — 存草稿

- 成功标志：返回 `发布成功！` + `链接: https://www.cnblogs.com/...`
- 失败：查看 `docs/cnblogs.md`

---

#### 简书

内容格式：Markdown（脚本自动转 HTML）

```bash
python scripts/jianshu_poster.py post \
  --title "<标题>" \
  --file ../temp/publish.md \
  --notebook "日记本"
```

可选参数：
- `--html` — 如果内容已是 HTML，跳过 Markdown 转换
- `--notebook` 不指定则使用 `.env` 中的 `JIANSHU_DEFAULT_NOTEBOOK`（默认"日记本"）

- 成功标志：返回 `发布成功！` + `链接: https://www.jianshu.com/p/...`
- 日限处理：返回 `笔记已保存但未公开发布` + 草稿链接 — 已达每日 2 篇上限
- 失败：查看 `docs/jianshu.md`

---

#### 掘金

内容格式：**原生 Markdown**（掘金的 `mark_content` 字段原生支持 Markdown）
鉴权方式：仅需 Cookie（无需 CSRF 请求头，只需在 `.env` 中配置 `JUEJIN_COOKIES` 即可）

```bash
python scripts/juejin_poster.py post \
  --title "<标题>" \
  --file ../temp/publish.md \
  --brief "摘要（50-100 字）"
```

可选参数：
- `--tags 标签ID1 标签ID2` — 传数字 ID（非标签名），见 `docs/juejin.md` 参考表
- `--draft-only` — 仅存草稿，不发布

- 成功标志：返回 `发布成功！` + `链接: https://juejin.cn/post/...`
- 失败：查看 `docs/juejin.md`

---

### 6. 汇总结果

所有平台执行完毕后，按此格式汇总给用户：

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  多平台发布结果汇总
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ✅ CSDN     发布成功  https://blog.csdn.net/...
  ✅ 51CTO    发布成功  https://blog.51cto.com/...
  ❌ 博客园   失败     错误信息摘要
  ✅ 简书     草稿已保存  https://www.jianshu.com/p/...
  ✅ 掘金     发布成功  https://juejin.cn/post/...
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

失败的平台引导用户查看 `docs/<平台>.md` 了解原因和解决方法。

## 各平台内容格式速查

| 平台 | 输入格式 | 脚本处理方式 |
|------|----------|-------------|
| CSDN | Markdown | 自动转 HTML（需加 `--format markdown`） |
| 51CTO | Markdown | 自动转 HTML |
| 博客园 | Markdown | **原生支持**，直传 Markdown |
| 简书 | Markdown | 自动转 HTML |
| 掘金 | Markdown | **原生支持**，直传 Markdown |

## 注意事项

1. **失败不中断**：一个平台失败不影响其他平台继续发布
2. **临时文件**：发布完成后不自动删除 `../temp/publish.md`，保留供用户复查
3. **Cookie 过期**：各平台 Cookie 过期时间不同，发布失败时优先检查 `.env` 中的凭证
4. **简书日限**：每天最多 2 篇公开发布，超出会自动保存为草稿
5. **简书 Cookie 极短（~1天）**：该平台使用 Rails Session Cookie，通常 24h 内失效。每次发帖前基本都需要重新获取 Cookie，不适合完整自动化
6. **CSDN 审核**：部分内容可能触发人工审核，发布后不保证即时可见
7. **掘金频率限制**：发布过于频繁会返回 `err_no: 1002`，需等待 30 秒以上重试
8. **凭证配对**：掘金的 Cookie 和 CSRF Token 必须来自同一次浏览器会话，不可混用
