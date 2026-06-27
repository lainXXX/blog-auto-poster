#!/usr/bin/env python3
"""
51CTO 文章发布工具 - 通过命令行快速发布文章到 51CTO 博客。

用法:
    # 从文件读取 Markdown 发布
    python 51cto_poster.py post --title "文章标题" --file article.md

    # 直接传入内容
    python 51cto_poster.py post --title "文章标题" --content "正文"

    # 完整参数
    python 51cto_poster.py post \
        --title "文章标题" --file article.md \
        --tags "AI,技术" --type original

    # 指定 .env 路径
    python 51cto_poster.py --env /path/to/.env post ...

要求: Python 3.8+（仅依赖标准库）
"""

import argparse
import logging
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger("51cto_poster")

# ═══════════════════════════════════════════════════════════════
#  Markdown → HTML 简易转换
# ═══════════════════════════════════════════════════════════════

def md_to_html(md: str) -> str:
    """将 Markdown 转为 51CTO 兼容的 HTML（使用 editor-container 结构）。"""
    lines = md.split("\n")
    html_parts = []

    # 复杂块级解析状态
    in_code_block = False
    code_buffer = []
    code_lang = ""

    for line in lines:
        # 代码块
        if line.startswith("```"):
            if in_code_block:
                code_body = "\n".join(code_buffer)
                html_parts.append(
                    f'<pre><code class="language-{code_lang}">{_escape_html(code_body)}</code></pre>'
                )
                code_buffer = []
                in_code_block = False
                code_lang = ""
            else:
                in_code_block = True
                code_lang = line[3:].strip()
            continue

        if in_code_block:
            code_buffer.append(line)
            continue

        # 空行
        if not line.strip():
            html_parts.append("")
            continue

        # 标题
        h_match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if h_match:
            level = len(h_match.group(1))
            text = _inline_to_html(h_match.group(2))
            html_parts.append(f"<h{level}>{text}</h{level}>")
            continue

        # 水平线
        if re.match(r"^[-*_]{3,}$", line.strip()):
            html_parts.append("<hr>")
            continue

        # 无序列表
        ul_match = re.match(r"^[-*+]\s+(.+)$", line)
        if ul_match:
            text = _inline_to_html(ul_match.group(1))
            html_parts.append(f"<li>{text}</li>")
            continue

        # 有序列表
        ol_match = re.match(r"^\d+\.\s+(.+)$", line)
        if ol_match:
            text = _inline_to_html(ol_match.group(1))
            html_parts.append(f"<li>{text}</li>")
            continue

        # 普通段落
        html_parts.append(f"<p>{_inline_to_html(line)}</p>")

    html = "\n".join(html_parts)

    # 包裹列表
    html = re.sub(r"(<li>.*?</li>\n?)+", _wrap_list, html, flags=re.DOTALL)

    return (
        '<div class="editor-container container am-engine" '
        'id="container" data-element="root">\n'
        f"{html}\n"
        "</div>"
    )


def _wrap_list(match):
    """用 <ul> 包裹连续的 <li>。"""
    items = match.group(0)
    if items.count("<li>") > 1:
        return f"<ul>{items}</ul>"
    return items


def _inline_to_html(text: str) -> str:
    """行内 Markdown 转 HTML。"""
    # 图片
    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img src="\2" alt="\1">', text)
    # 链接
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    # 加粗
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    # 斜体
    text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
    # 行内代码
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return text


def _escape_html(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ═══════════════════════════════════════════════════════════════
#  配置管理
# ═══════════════════════════════════════════════════════════════

class Config:
    """读取 .env 文件，管理 51CTO 配置项。"""

    def __init__(self, env_path: str = ".env"):
        self.env_path = Path(env_path)
        self._raw: Dict[str, str] = {}
        self._load()

    def _load(self):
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
    def cookie(self) -> str:
        return self._raw.get("51CTO_COOKIES", "")

    @property
    def default_pid(self) -> str:
        return self._raw.get("51CTO_DEFAULT_PID", "")

    @property
    def default_cate_id(self) -> str:
        return self._raw.get("51CTO_DEFAULT_CATE_ID", "")

    @property
    def default_custom_id(self) -> str:
        return self._raw.get("51CTO_DEFAULT_CUSTOM_ID", "")

    @property
    def default_did(self) -> str:
        return self._raw.get("51CTO_DEFAULT_DID", "")

    def get(self, key: str, default=None):
        return self._raw.get(key, default)


# ═══════════════════════════════════════════════════════════════
#  51CTO API 客户端
# ═══════════════════════════════════════════════════════════════

class BlogType:
    ORIGINAL = "1"
    REPRINT = "2"
    TRANSLATED = "3"

BLOG_TYPE_MAP = {
    "original": BlogType.ORIGINAL,
    "reprint": BlogType.REPRINT,
    "translated": BlogType.TRANSLATED,
}


class CTOClient:
    PUBLISH_URL = "https://blog.51cto.com/blogger/publish"
    PAGE_URL = "https://blog.51cto.com/blogger/publish?old=1&orig=first-publish"

    def __init__(self, config: Config):
        self.config = config
        self._base_headers = self._build_base_headers()

    def _build_base_headers(self) -> Dict[str, str]:
        return {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/149.0.0.0 Safari/537.36 Edg/149.0.0.0"
            ),
            "Cookie": self.config.cookie,
        }

    def fetch_config(self) -> dict:
        """从发布页获取 CSRF token、pid、cate_id 等配置。"""
        result = {"csrf_token": "", "pid": "", "cate_id": ""}

        req = urllib.request.Request(self.PAGE_URL, headers=self._base_headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                html = resp.read().decode("utf-8", errors="replace")
        except Exception as e:
            logger.error("获取发布页失败: %s", e)
            return result

        m = re.search(r'<meta\s+name="csrf-token"\s+content="([^"]+)"', html)
        if m:
            result["csrf_token"] = m.group(1)

        m = re.search(r"pid:\s*'(\d+)'", html)
        if m:
            result["pid"] = m.group(1)

        m = re.search(r"cate_id:\s*'(\d+)'", html)
        if m:
            result["cate_id"] = m.group(1)

        # 兜底值
        if not result["pid"]:
            result["pid"] = "176"
        if not result["cate_id"]:
            result["cate_id"] = "200"

        return result

    def post(self, title: str, content_html: str, tags: str = "",
             blog_type: str = "1", draft: bool = False) -> dict:
        """发布文章。"""
        # 获取动态配置
        config = self.fetch_config()
        csrf_token = config["csrf_token"]
        if not csrf_token:
            return {"status": 0, "msg": "无法获取 CSRF token，请检查 Cookie 是否有效"}

        pid = self.config.default_pid or config["pid"]
        cate_id = self.config.default_cate_id or config["cate_id"]
        custom_id = self.config.default_custom_id or ""
        did = self.config.default_did or ""

        body = {
            "title": title,
            "content": content_html,
            "pid": pid,
            "cate_id": cate_id,
            "custom_id": custom_id,
            "tag": tags,
            "blog_type": blog_type,
            "copy_code": "1",
            "is_old": "2",
            "check": "0" if draft else "0",
            "_csrf": csrf_token,
        }

        if did:
            body["did"] = did

        post_headers = {
            **self._base_headers,
            "accept": "application/json, text/javascript, */*; q=0.01",
            "accept-language": "zh-CN,zh;q=0.9",
            "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
            "origin": "https://blog.51cto.com",
            "referer": self.PAGE_URL,
            "x-requested-with": "XMLHttpRequest",
        }

        data = urllib.parse.urlencode(body).encode("utf-8")
        req = urllib.request.Request(
            self.PUBLISH_URL, data=data, headers=post_headers, method="POST"
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                if result.get("status") == 1:
                    blog_id = result.get("data", {}).get("blog_id")
                    result["url"] = f"https://blog.51cto.com/{blog_id}"
                return result
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", errors="replace")
            logger.error("HTTP %d: %s", e.code, body_text)
            return {"status": 0, "msg": f"HTTP {e.code}: {body_text}"}
        except (urllib.error.URLError, OSError) as e:
            logger.error("网络连接错误: %s", e)
            return {"status": 0, "msg": str(e)}


# ═══════════════════════════════════════════════════════════════
#  命令行接口
# ═══════════════════════════════════════════════════════════════

def parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="51cto_poster",
        description="51CTO 文章发布工具 - 通过命令行发布文章到 51CTO 博客",
    )
    p.add_argument("--env", default=".env", help=".env 配置文件路径")
    p.add_argument("--verbose", "-v", action="store_true", help="开启调试日志")

    sub = p.add_subparsers(dest="command", required=True)

    post = sub.add_parser("post", help="发布文章")
    post.add_argument("--title", required=True, help="文章标题")
    post.add_argument("--content", "-c", help="正文内容（Markdown）")
    post.add_argument("--file", "-f", help="从 Markdown 文件读取正文")
    post.add_argument("--tags", help="标签，逗号分隔（可选）")
    post.add_argument("--type", choices=["original", "reprint", "translated"],
                      default="original", help="文章类型（默认 original）")
    post.add_argument("--draft", action="store_true", help="存草稿，不直接发布")

    return p.parse_args(argv)


import json  # noqa: E402 (needed by client)


def cmd_post(args: argparse.Namespace, config: Config) -> dict:
    """处理 post 子命令。"""
    content = ""
    if args.file:
        content = Path(args.file).read_text(encoding="utf-8")
    elif args.content:
        content = args.content
    else:
        logger.info("请粘贴正文（Ctrl+Z 然后回车结束）:")
        content = sys.stdin.read()

    if not content.strip():
        print("[失败] 正文不能为空")
        return {"status": 0}

    # Markdown → HTML
    content_html = md_to_html(content)

    blog_type = BLOG_TYPE_MAP.get(args.type, BlogType.ORIGINAL)

    client = CTOClient(config)
    return client.post(args.title, content_html, args.tags or "", blog_type, args.draft)


def main(argv: Optional[list] = None):
    args = parse_args(argv)

    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=log_level, format="%(asctime)s [%(levelname)s] %(message)s")

    try:
        config = Config(args.env)
    except FileNotFoundError as e:
        print(f"[失败] {e}")
        sys.exit(1)

    if not config.cookie:
        print("[失败] 请在 .env 中配置 51CTO_COOKIES")
        sys.exit(1)

    handlers = {"post": cmd_post}
    handler = handlers.get(args.command)
    if not handler:
        print(f"[失败] 未知命令: {args.command}")
        sys.exit(1)

    result = handler(args, config)

    if result.get("status") == 1:
        print()
        print("发布成功！")
        if result.get("url"):
            print("  链接: %s" % result["url"])
        if result.get("data", {}).get("blog_id"):
            print("  ID: %s" % result["data"]["blog_id"])
    else:
        print()
        print("失败: %s" % result.get("msg", "未知错误"))


if __name__ == "__main__":
    main()
