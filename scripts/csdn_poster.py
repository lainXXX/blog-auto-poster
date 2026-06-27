#!/usr/bin/env python3
"""
CSDN 文章发布工具 - 通过命令行快速发布文章到 CSDN 博客。

用法:
    # 从文件读取内容发布
    python csdn_poster.py post --title "文章标题" --file article.html

    # 直接传入内容
    python csdn_poster.py post --title "文章标题" --content "<h1>正文</h1><p>内容</p>"

    # 支持 Markdown 转 HTML（基础转换）
    python csdn_poster.py post --title "文章标题" --file article.md --format markdown

    # 直接发布（跳过草稿状态）
    python csdn_poster.py post --title "文章标题" --file content.html --publish

    # 完整参数
    python csdn_poster.py post \\
        --title "文章标题" --file content.html \\
        --desc "摘要描述" --tags "Python,异步" \\
        --categories "后端开发" --cover "https://example.com/img.png" \\
        --publish

    # 指定 .env 路径
    python csdn_poster.py --env /path/to/.env post ...

    # 使用模板发布
    python csdn_poster.py template --name default --title "文章" -D topic=Python

要求: Python 3.8+（仅依赖标准库，无需安装第三方包）
"""

import argparse
import http.cookiejar
import json
import logging
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("csdn_poster")


# ═══════════════════════════════════════════════════════════════
#  文章数据模型
# ═══════════════════════════════════════════════════════════════

@dataclass
class Article:
    """CSDN 博客文章模型。

    所有可选字段都可省略，CSDN API 会使用默认值。
    如需支持新的 API 字段，直接在此 dataclass 中添加属性即可。
    """
    # ── 必填字段 ──
    title: str               # 文章标题
    content: str             # HTML 格式正文

    # ── 元信息 ──
    description: str = ""    # 摘要/描述
    tags: str = ""           # 标签（逗号分隔，如 "Python,异步编程"）
    categories: str = ""     # 分类

    # ── 发布设置 ──
    type: str = "original"      # original: 原创 | reprint: 转载 | translated: 翻译
    status: int = 0             # 0: 草稿 | 1: 已发布
    read_type: str = "public"   # public: 公开 | private: 仅自己 | fans: 粉丝可见

    # ── 版权声明 ──
    creation_statement: int = 3  # 1: 原创 | 2: 转载 | 3: 原创且首发
    reason: str = ""             # 转载原因
    original_link: str = ""      # 原文链接（转载时填写）
    authorized_status: bool = False  # 是否获得授权
    check_original: bool = False     # 是否查重

    # ── 封面图 ──
    cover_images: List[str] = field(default_factory=list)  # 封面图 URL 列表
    cover_type: int = 1   # 0: 无封面 | 1: 使用第一张图

    # ── 内部字段 ──
    source: str = "pc_postedit"     # 文章来源标识
    not_auto_saved: int = 1         # 非自动保存
    creator_activity_id: str = ""   # 创建者活动 ID
    vote_id: int = 0               # 投票 ID
    resource_id: str = ""          # 资源 ID
    scheduled_time: int = 0        # 定时发布时间戳（0 为立即发布）
    is_new: int = 1                # 是否为新文章
    sync_git_code: int = 0         # 是否同步 GitCode

    def to_dict(self) -> dict:
        """转字典，过滤掉空值，让请求体更干净。"""
        result = {}
        for k, v in asdict(self).items():
            if v is None:
                continue
            if isinstance(v, (list, dict)) and not v:
                continue
            result[k] = v
        return result


# ═══════════════════════════════════════════════════════════════
#  内容加载器（支持多种内容来源）
# ═══════════════════════════════════════════════════════════════

class ContentLoader:
    """内容加载器基类。

    扩展方式：继承此类，实现 load() 方法，然后注册到 ContentLoaderRegistry。
    """

    def load(self, source: str) -> str:
        raise NotImplementedError


class FileLoader(ContentLoader):
    """从文件读取内容。"""

    def load(self, source: str) -> str:
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {path.resolve()}")
        return path.read_text(encoding="utf-8")


class RawLoader(ContentLoader):
    """直接返回原始内容，不做处理。"""

    def load(self, source: str) -> str:
        return source


class StdinLoader(ContentLoader):
    """从标准输入读取内容（粘贴模式）。"""

    def load(self, source: str = "") -> str:
        return sys.stdin.read()


class ContentLoaderRegistry:
    """内容加载器注册中心，方便扩展新的加载方式。"""

    _loaders: Dict[str, ContentLoader] = {}

    @classmethod
    def register(cls, name: str, loader: ContentLoader):
        """注册一个新的加载器。"""
        cls._loaders[name] = loader

    @classmethod
    def get(cls, name: str) -> ContentLoader:
        """获取已注册的加载器。"""
        if name not in cls._loaders:
            raise KeyError(f"未知的内容加载器: {name}。可用的: {list(cls._loaders.keys())}")
        return cls._loaders[name]


# 注册默认加载器
ContentLoaderRegistry.register("file", FileLoader())
ContentLoaderRegistry.register("raw", RawLoader())
ContentLoaderRegistry.register("stdin", StdinLoader())


# ═══════════════════════════════════════════════════════════════
#  内容格式化器（支持不同格式转换）
# ═══════════════════════════════════════════════════════════════

class ContentFormatter:
    """内容格式化器基类，例如将 Markdown 转为 HTML。"""

    def format(self, content: str) -> str:
        raise NotImplementedError


class HTMLFormatter(ContentFormatter):
    """透传，内容本身已经是 HTML。"""

    def format(self, content: str) -> str:
        return content


class MarkdownFormatter(ContentFormatter):
    """基础的 Markdown 转 HTML 转换器。

    支持: 标题、代码块、列表、行内代码。
    进阶需求: 安装 'markdown' 或 'mistune' 包，继承此类覆盖 format() 方法。
    """

    def format(self, content: str) -> str:
        import html as html_mod

        lines = content.split("\n")
        html_parts = []
        i = 0
        in_code_block = False
        code_buffer = []

        while i < len(lines):
            line = lines[i]

            # 代码块 ``` 围栏
            if line.startswith("```"):
                if in_code_block:
                    lang = code_buffer[0] if code_buffer else ""
                    code_content = "\n".join(code_buffer[1:] if lang else code_buffer)
                    escaped = html_mod.escape(code_content)
                    html_parts.append(f"<pre><code class=\"language-{lang}\">{escaped}</code></pre>")
                    code_buffer = []
                    in_code_block = False
                else:
                    in_code_block = True
                    code_buffer = [line[3:].strip()]  # 第一个元素是语言标记
                i += 1
                continue

            if in_code_block:
                code_buffer.append(line)
                i += 1
                continue

            # 标题
            if line.startswith("### "):
                html_parts.append(f"<h4>{html_mod.escape(line[4:])}</h4>")
            elif line.startswith("## "):
                html_parts.append(f"<h3>{html_mod.escape(line[3:])}</h3>")
            elif line.startswith("# "):
                html_parts.append(f"<h2>{html_mod.escape(line[2:])}</h2>")
            elif line.strip() == "":
                pass  # 空行 = 段落分隔
            elif line.startswith("- ") or line.startswith("* "):
                html_parts.append(f"<li>{html_mod.escape(line[2:])}</li>")
            else:
                # 普通段落（处理行内代码）
                text = html_mod.escape(line)
                text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
                html_parts.append(f"<p>{text}</p>")

            i += 1

        # 处理未关闭的代码块
        if in_code_block and code_buffer:
            escaped = html_mod.escape("\n".join(code_buffer))
            html_parts.append(f"<pre><code>{escaped}</code></pre>")

        return "\n".join(html_parts)


class FormatterRegistry:
    """格式化器注册中心。"""

    _formatters: Dict[str, ContentFormatter] = {}

    @classmethod
    def register(cls, name: str, formatter: ContentFormatter):
        cls._formatters[name] = formatter

    @classmethod
    def get(cls, name: str) -> ContentFormatter:
        if name not in cls._formatters:
            raise KeyError(f"未知的格式化器: {name}")
        return cls._formatters[name]


FormatterRegistry.register("html", HTMLFormatter())
FormatterRegistry.register("markdown", MarkdownFormatter())


# ═══════════════════════════════════════════════════════════════
#  配置管理（从 .env 文件读取）
# ═══════════════════════════════════════════════════════════════

class Config:
    """读取 .env 配置文件，管理所有配置项。"""

    def __init__(self, env_path: str = ".env"):
        self.env_path = Path(env_path)
        self._raw: Dict[str, str] = {}
        self._load()

    def _load(self):
        """加载并解析 .env 文件。"""
        if not self.env_path.exists():
            raise FileNotFoundError(
                f".env 文件不存在: {self.env_path}\n"
                f"请复制 .env.example 为 .env 并填入你的登录凭证。"
            )
        for line in self.env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            self._raw[key.strip()] = value.strip().strip("\"'")

    @property
    def cookie_string(self) -> str:
        """获取完整的 Cookie 字符串。"""
        if "CSDN_COOKIES" in self._raw:
            return self._raw["CSDN_COOKIES"]
        # 兼容模式：从独立的 Cookie 字段拼接
        parts = []
        for key in ["uuid_tt_dd", "fid", "UserName", "UserInfo", "UserToken",
                     "UserNick", "AU", "UN", "BT", "SESSION", "p_uid", "c_segment"]:
            env_key = f"CSDN_{key}" if not key.startswith("CSDN_") else key
            if env_key in self._raw:
                parts.append(f"{key}={self._raw[env_key]}")
        return "; ".join(parts)

    @property
    def headers(self) -> Dict[str, str]:
        """获取额外的 HTTP 请求头（CA 网关认证等）。"""
        headers = {}
        ca_configs = {
            "x-ca-key": "CSDN_CA_KEY",
            "x-ca-nonce": "CSDN_CA_NONCE",
            "x-ca-signature": "CSDN_CA_SIGNATURE",
            "x-ca-signature-headers": "CSDN_CA_SIGNATURE_HEADERS",
        }
        for header, env_key in ca_configs.items():
            if env_key in self._raw and self._raw[env_key]:
                headers[header] = self._raw[env_key]
        return headers

    def default_tags(self) -> str:
        """获取默认标签。"""
        return self._raw.get("CSDN_DEFAULT_TAGS", "")

    def default_categories(self) -> str:
        """获取默认分类。"""
        return self._raw.get("CSDN_DEFAULT_CATEGORIES", "")

    def default_type(self) -> str:
        """获取默认文章类型。"""
        return self._raw.get("CSDN_DEFAULT_TYPE", "original")

    def default_read_type(self) -> str:
        """获取默认阅读权限。"""
        return self._raw.get("CSDN_DEFAULT_READ_TYPE", "public")

    def get(self, key: str, default=None):
        """获取任意配置项。"""
        return self._raw.get(key, default)

    def all(self) -> Dict[str, str]:
        """获取所有配置项。"""
        return dict(self._raw)


# ═══════════════════════════════════════════════════════════════
#  CSDN API 客户端
# ═══════════════════════════════════════════════════════════════

class CSDNClient:
    """CSDN 博客后台 API 的 HTTP 客户端。

    扩展点:
    - 重写 _build_headers() 来修改请求头
    - 重写 _handle_response() 自定义响应处理
    - 添加新的方法支持其他 CSDN API 接口
    """

    BASE_URL = "https://bizapi.csdn.net/blog-console-api/v1/postedit"

    def __init__(self, config: Config):
        self.config = config
        self._session_headers = self._build_headers()

    def _build_headers(self) -> Dict[str, str]:
        """构造基础请求头。"""
        headers = {
            "accept": "application/json, text/plain, */*",
            "content-type": "application/json;",
            "origin": "https://mp.csdn.net",
            "referer": "https://mp.csdn.net/mp_blog/creation/editor?not_checkout=1",
            "user-agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/149.0.0.0 Safari/537.36 Edg/149.0.0.0"
            ),
            "cookie": self.config.cookie_string,
        }
        # 合并 CA 网关认证头
        headers.update(self.config.headers)
        return headers

    def save_article(self, article: Article) -> dict:
        """发布或保存文章，返回 API 响应。"""
        url = f"{self.BASE_URL}/saveArticle"
        body = json.dumps(article.to_dict(), ensure_ascii=False).encode("utf-8")

        req = urllib.request.Request(
            url, data=body, headers=self._session_headers, method="POST"
        )

        try:
            with urllib.request.urlopen(req) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                logger.debug("API 响应: %s", json.dumps(result, ensure_ascii=False))
                self._handle_response(result)
                return result
        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8", errors="replace")
            logger.error("HTTP %d: %s", e.code, error_body)
            return {"code": e.code, "msg": error_body, "error": True}
        except (urllib.error.URLError, OSError) as e:
            logger.error("网络连接错误: %s", e)
            return {"code": -1, "msg": str(e), "error": True}

    def _handle_response(self, response: dict):
        """处理 API 返回结果，可重写此方法自定义处理逻辑。"""
        code = response.get("code")
        if code == 200:
            data = response.get("data", {})
            url = data.get("url", "未知") if isinstance(data, dict) else str(data)
            logger.info("发布成功: %s", url)
        else:
            logger.warning("API 返回异常: %s", response.get("msg", "未知错误"))

    def validate_auth(self) -> bool:
        """快速验证登录凭证是否有效。"""
        test_article = Article(title="_auth_test_", content="<p>test</p>")
        url = f"{self.BASE_URL}/saveArticle"
        body = json.dumps(test_article.to_dict(), ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url, data=body, headers=self._session_headers, method="POST"
        )
        try:
            with urllib.request.urlopen(req) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return result.get("code") == 200
        except Exception:
            return False


# ═══════════════════════════════════════════════════════════════
#  命令行接口
# ═══════════════════════════════════════════════════════════════

def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """构建命令行参数解析器。要增加参数在这里添加即可。"""
    parser = argparse.ArgumentParser(
        prog="csdn_poster",
        description="CSDN 文章发布工具 - 通过命令行快速发布文章到博客",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  %(prog)s post --title "文章标题" --file article.html --publish
  %(prog)s post --title "文章标题" --content "<p>正文</p>" --tags "Python"
  %(prog)s post --title "文章标题" --file article.md --format markdown
  %(prog)s template --name default --title "文章" -D topic=Python
        """,
    )
    parser.add_argument(
        "--env", default=".env",
        help=".env 配置文件路径（默认: .env）"
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="开启调试日志"
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # ── post 命令 ──
    post = subparsers.add_parser("post", help="发布新文章")
    post.add_argument("--title", required=True, help="文章标题")
    post.add_argument(
        "--content", "-c",
        help='正文内容。用 @ 前缀读取文件（如 --content @article.html）'
    )
    post.add_argument(
        "--file", "-f",
        help="从文件读取正文"
    )
    post.add_argument("--desc", "-d", help="文章摘要（不填则自动从正文提取）")
    post.add_argument("--tags", "-t", help="标签（逗号分隔）")
    post.add_argument("--categories", help="文章分类")
    post.add_argument(
        "--cover", action="append", dest="cover_images",
        help="封面图 URL（可多次指定）"
    )
    post.add_argument(
        "--publish", "-p", action="store_true",
        help="直接发布（不存草稿）"
    )
    post.add_argument(
        "--format", choices=["html", "markdown"], default="html",
        help="正文格式（默认: html）"
    )
    post.add_argument(
        "--type", choices=["original", "reprint", "translated"],
        default=None, help="文章类型（默认从 .env 读取）"
    )
    post.add_argument(
        "--read-type", choices=["public", "private", "fans"],
        default=None, help="阅读权限（默认从 .env 读取）"
    )

    # ── template 命令 ──
    tmpl = subparsers.add_parser("template", help="使用 HTML 模板发布文章")
    tmpl.add_argument("--name", required=True, help="模板名（templates/ 目录下的文件名）")
    tmpl.add_argument("--title", required=True, help="文章标题")
    tmpl.add_argument("--tags", "-t", help="标签（逗号分隔）")
    tmpl.add_argument("--categories", help="文章分类")
    tmpl.add_argument(
        "-D", action="append", dest="variables",
        help='模板变量，格式 key=value（可多次指定）'
    )
    tmpl.add_argument("--publish", "-p", action="store_true", help="直接发布")
    tmpl.add_argument("--desc", help="文章摘要")

    return parser.parse_args(argv)


def extract_description(html_content: str, max_len: int = 200) -> str:
    """从 HTML 正文中提取纯文本摘要。"""
    text = re.sub(r"<[^>]+>", "", html_content)
    text = re.sub(r"\s+", " ", text).strip()
    # 清理 HTML 实体
    text = text.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">")
    text = text.replace("&amp;", "&").replace("&quot;", '"')
    if len(text) > max_len:
        text = text[:max_len].rsplit(" ", 1)[0] + "..."
    return text


def load_article_content(args: argparse.Namespace) -> str:
    """根据命令行参数加载并格式化正文内容。"""
    raw_content = ""

    if args.file:
        raw_content = FileLoader().load(args.file)
    elif args.content:
        if args.content.startswith("@"):
            raw_content = FileLoader().load(args.content[1:])
        else:
            raw_content = args.content
    else:
        # 从标准输入读取
        logger.info("请粘贴文章内容（Ctrl+Z 然后回车结束）:")
        raw_content = StdinLoader().load()

    # 应用格式转换
    formatter = FormatterRegistry.get(args.format)
    return formatter.format(raw_content)


def cmd_post(args: argparse.Namespace, config: Config) -> dict:
    """处理 post 子命令。"""
    content = load_article_content(args)

    # 自动提取摘要
    desc = args.desc or ""
    if not desc and content:
        desc = extract_description(content)

    # 应用 .env 中的默认值
    tags = args.tags or config.default_tags()
    categories = args.categories or config.default_categories()

    # 标签数量校验（CSDN 限制最多 5 个）
    if tags:
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]
        if len(tag_list) > 5:
            logger.warning("标签超过 5 个（当前 %d 个），CSDN 可能只保留前 5 个", len(tag_list))

    # 分类不存在时不会报错，CSDN 会自动归为"未分类"
    if not categories:
        logger.info("未指定分类，将使用默认分类")
    article_type = args.type or config.default_type()
    read_type = args.read_type or config.default_read_type()

    article = Article(
        title=args.title,
        content=content,
        description=desc,
        tags=tags,
        categories=categories,
        type=article_type,
        status=0,  # CSDN API 已变更: 1 会导致异常响应; 0 即可正常发布
        read_type=read_type,
        cover_images=args.cover_images or [],
    )

    client = CSDNClient(config)
    return client.save_article(article)


def cmd_template(args: argparse.Namespace, config: Config) -> dict:
    """处理 template 子命令。"""
    # 解析模板变量
    variables = {}
    if args.variables:
        for kv in args.variables:
            if "=" in kv:
                k, v = kv.split("=", 1)
                variables[k.strip()] = v.strip()

    # 加载模板文件
    template_dir = Path("templates")
    template_path = template_dir / f"{args.name}.html"

    if not template_path.exists():
        print(f"[失败] 模板不存在: {template_path}")
        print(f"   请将 .html 模板文件放在: {template_dir.resolve()}")
        return {"code": -1, "msg": "模板不存在"}

    content = template_path.read_text(encoding="utf-8")

    # 替换模板变量
    for k, v in variables.items():
        placeholder = "{{ " + k + " }}"
        content = content.replace(placeholder, v)

    # 自动提取摘要
    desc = args.desc or extract_description(content)

    article = Article(
        title=args.title,
        content=content,
        description=desc,
        tags=args.tags or config.default_tags(),
        categories=args.categories or config.default_categories(),
        status=0,  # CSDN API 已变更: 1 会导致异常响应; 0 即可正常发布
    )

    client = CSDNClient(config)
    return client.save_article(article)


def main(argv: Optional[List[str]] = None):
    """主入口函数。"""
    args = parse_args(argv)

    # 配置日志
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    # 加载配置
    try:
        config = Config(args.env)
    except FileNotFoundError as e:
        print(f"[失败] {e}")
        sys.exit(1)

    # 分发命令
    handlers = {
        "post": cmd_post,
        "template": cmd_template,
    }

    handler = handlers.get(args.command)
    if not handler:
        print(f"[失败] 未知命令: {args.command}")
        sys.exit(1)

    result = handler(args, config)

    # 友好输出结果
    if isinstance(result, dict) and result.get("code") == 200:
        data = result.get("data", {})
        if not isinstance(data, dict):
            data = {}
        print()
        print("发布成功！")
        print("  标题: %s" % data.get("title", args.title))
        print("  链接: %s" % data.get("url", "?"))
    elif isinstance(result, dict):
        print()
        print("发布失败: %s" % result.get("msg", "未知错误"))
    else:
        print()
        print("发布成功（未知响应格式）: %s" % result)


# ═══════════════════════════════════════════════════════════════
#  入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    main()
