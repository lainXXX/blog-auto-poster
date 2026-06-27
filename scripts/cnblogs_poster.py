#!/usr/bin/env python3
"""
博客园文章发布工具 - 通过命令行快速发布文章到博客园（cnblogs.com）。

用法:
    # 从文件读取 Markdown 发布
    python cnblogs_poster.py post --title "文章标题" --file article.md

    # 直接传入内容
    python cnblogs_poster.py post --title "文章标题" --content "正文"

    # 完整参数
    python cnblogs_poster.py post \
        --title "文章标题" --file article.md \
        --tags "AI,技术" --category "2513465"

    # 指定 .env 路径
    python cnblogs_poster.py --env /path/to/.env post ...

要求: Python 3.8+（仅依赖标准库）
"""

import argparse
import json
import logging
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("cnblogs_poster")


# ═══════════════════════════════════════════════════════════════
#  配置管理
# ═══════════════════════════════════════════════════════════════

class Config:
    """读取 .env 文件，管理博客园配置项。"""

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
        return self._raw.get("CNBLOGS_COOKIES", "")

    @property
    def default_category(self) -> str:
        return self._raw.get("CNBLOGS_DEFAULT_CATEGORY", "")

    def get(self, key: str, default=None):
        return self._raw.get(key, default)


# ═══════════════════════════════════════════════════════════════
#  博客园 API 客户端
# ═══════════════════════════════════════════════════════════════

class CnblogsClient:
    """博客园 API 客户端。

    鉴权方式：ASP.NET Core Antiforgery Token
    - Cookie 中包含 .CNBlogsCookie（登录凭证）和 XSRF-TOKEN
    - XSRF-TOKEN 会过期，需要从编辑页 Set-Cookie 刷新
    - 请求时通过 x-xsrf-token 头发送刷新后的 token
    """

    API_BASE = "https://i.cnblogs.com/api"
    EDIT_URL = "https://i.cnblogs.com/articles/edit"

    def __init__(self, config: Config):
        self.config = config
        self._xsrf_token = ""
        self._cookie = config.cookie

    def _refresh_xsrf(self):
        """访问编辑页，从 Set-Cookie 刷新 XSRF 令牌。"""
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/149.0.0.0 Safari/537.36 Edg/149.0.0.0"
            ),
            "Cookie": self._cookie,
        }
        req = urllib.request.Request(self.EDIT_URL, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                set_cookie = resp.headers.get("Set-Cookie", "")
                m = re.search(r"XSRF-TOKEN=([^;]+)", set_cookie)
                if m:
                    self._xsrf_token = m.group(1)
                    # 同步更新 Cookie 中的 XSRF-TOKEN
                    self._cookie = re.sub(
                        r"XSRF-TOKEN=[^;]+",
                        f"XSRF-TOKEN={self._xsrf_token}",
                        self._cookie,
                    )
                    return
            # 如果 Set-Cookie 没有，尝试从现有 Cookie 取
            m = re.search(r"XSRF-TOKEN=([^;]+)", self._cookie)
            if m:
                self._xsrf_token = m.group(1)
        except Exception as e:
            logger.warning("刷新 XSRF token 失败: %s", e)
            m = re.search(r"XSRF-TOKEN=([^;]+)", self._cookie)
            if m:
                self._xsrf_token = m.group(1)

    def post(self, title: str, content: str, tags: List[str] = None,
             category_ids: List[int] = None, draft: bool = False) -> dict:
        """发布文章。

        Args:
            title: 文章标题
            content: Markdown 正文
            tags: 标签列表
            category_ids: 分类 ID 列表
            draft: True=存草稿, False=直接发布

        Returns:
            API 响应
        """
        self._refresh_xsrf()
        if not self._xsrf_token:
            return {"status": 0, "msg": "无法获取 XSRF token，请检查 Cookie 是否有效"}

        body = {
            "title": title,
            "postBody": content,
            "postType": 2,
            "isMarkdown": True,
            "isDraft": draft,
            "isPublished": not draft,
            "isAllowComments": True,
            "accessPermission": 0,
            "categoryIds": category_ids or [],
            "tags": tags or [],
            "displayOnHomePage": not draft,
            "includeInMainSyndication": not draft,
            "isOnlyForRegisterUser": False,
            "isUpdateDateAdded": True,
            "usingEditorId": 5,
        }

        headers = {
            "accept": "application/json, text/plain, */*",
            "content-type": "application/json",
            "origin": "https://i.cnblogs.com",
            "referer": self.EDIT_URL,
            "user-agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/149.0.0.0 Safari/537.36 Edg/149.0.0.0"
            ),
            "x-xsrf-token": self._xsrf_token,
            "Cookie": self._cookie,
        }

        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{self.API_BASE}/posts", data=data, headers=headers, method="POST"
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                result["status"] = 1
                return result
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", errors="replace")
            logger.error("HTTP %d: %s", e.code, body_text)
            return {"status": 0, "msg": f"HTTP {e.code}: {body_text[:500]}"}
        except (urllib.error.URLError, OSError) as e:
            logger.error("网络连接错误: %s", e)
            return {"status": 0, "msg": str(e)}


# ═══════════════════════════════════════════════════════════════
#  命令行接口
# ═══════════════════════════════════════════════════════════════

def parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="cnblogs_poster",
        description="博客园文章发布工具 - 通过命令行发布文章到 cnblogs.com",
    )
    p.add_argument("--env", default=".env", help=".env 配置文件路径")
    p.add_argument("--verbose", "-v", action="store_true", help="开启调试日志")

    sub = p.add_subparsers(dest="command", required=True)

    post = sub.add_parser("post", help="发布文章")
    post.add_argument("--title", required=True, help="文章标题")
    post.add_argument("--content", "-c", help="正文内容（Markdown）")
    post.add_argument("--file", "-f", help="从 Markdown 文件读取正文")
    post.add_argument("--tags", help="标签，逗号分隔")
    post.add_argument("--category", help="分类 ID（数字），多个用逗号分隔")
    post.add_argument("--draft", action="store_true", help="存草稿，不直接发布")

    return p.parse_args(argv)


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

    tags = [t.strip() for t in (args.tags or "").split(",") if t.strip()]

    category_ids = []
    if args.category:
        for c in args.category.split(","):
            c = c.strip()
            if c.isdigit():
                category_ids.append(int(c))
    if not category_ids and config.default_category:
        for c in config.default_category.split(","):
            c = c.strip()
            if c.isdigit():
                category_ids.append(int(c))

    client = CnblogsClient(config)
    return client.post(args.title, content, tags, category_ids, args.draft)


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
        print("[失败] 请在 .env 中配置 CNBLOGS_COOKIES")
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
        if result.get("id"):
            print("  ID: %s" % result["id"])
    else:
        print()
        print("失败: %s" % result.get("msg", "未知错误"))


if __name__ == "__main__":
    main()
