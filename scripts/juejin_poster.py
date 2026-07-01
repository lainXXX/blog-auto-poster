#!/usr/bin/env python3
"""
掘金文章发布工具 - 通过命令行快速发布文章到稀土掘金博客。

用法:
    # 从文件读取 Markdown 发布
    python juejin_poster.py post --title "文章标题" --file article.md

    # 直接传入内容
    python juejin_poster.py post --title "文章标题" --content "正文 Markdown"

    # 完整参数
    python juejin_poster.py post \\
        --title "文章标题" --file article.md \\
        --brief "摘要" --tags "AI,编程"

    # 指定 .env 路径
    python juejin_poster.py --env /path/to/.env post ...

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
from typing import Dict, Optional

logger = logging.getLogger("juejin_poster")

AID = "2608"

# 常用标签名称 → ID 映射（数据来源于 references/juejin.md）
TAG_NAME_TO_ID: Dict[str, str] = {
    # 编程语言
    "Python": "6809640408797167623",
    "JavaScript": "6809640407484334093",
    "TypeScript": "6809640543006490638",
    "Go": "6809640408797167624",
    "Java": "6809640445233070094",
    "Rust": "6809640495594078216",
    "C++": "6809640447497994253",
    "Swift": "6809640463633481741",
    "Kotlin": "6809640615584727053",
    # 前端
    "Vue.js": "6809640445233070094",
    "React": "6809640407484334100",
    "Node.js": "6809640361531539470",
    "CSS": "6809640394175971342",
    "前端": "6809640407484334093",
    # 后端
    "Spring Boot": "6809641037787561992",
    "Docker": "6809640445233070095",
    "后端": "6809640408797167623",
    # AI
    "AI": "6809640445233070096",
    "LLM": "7257794499869573175",
    "DeepSeek": "7467857238493757466",
    "AIGC": "7197380506562871333",
    "Agent": "7516396389476401162",
    # 领域
    "架构": "6809640501776482317",
    "Android": "6809640400832167949",
    "iOS": "6809640399544516616",
    "数据库": "6809640600502009863",
    "云计算": "6809640508441231367",
    "开源": "6809640419505209358",
}


def resolve_tag_ids(tags: list) -> list:
    """将标签名称列表解析为数字 ID 列表。

    传入的标签如果已经是纯数字则直接使用，否则尝试从映射表查找。
    未匹配的标签名会打印警告并跳过。
    """
    resolved = []
    for tag in tags:
        if tag.isdigit():
            resolved.append(tag)
        elif tag in TAG_NAME_TO_ID:
            resolved.append(TAG_NAME_TO_ID[tag])
        else:
            logger.warning("未知标签名「%s」，跳过。可用的标签名见 references/juejin.md", tag)
    return resolved

# ═══════════════════════════════════════════════════════════════
#  realCount 算法（从掘金前端 Web Worker 还原）
# ═══════════════════════════════════════════════════════════════

def _trim_html(src: str) -> str:
    """匹配掘金前端 trimHtml 函数的行为。"""
    s = src
    s = re.sub(r"```mermaid[\s\S]*?```?", "", s)
    s = re.sub(r"\$[\s\S]+?\$\$|\$[\s\S]+?\$", "", s)
    s = re.sub(r".*---\ntheme:.*?\n---", "", s)
    s = re.sub(r".*---\nhighlight:.*?\n---", "", s)
    s = re.sub(r"<\S+?>", lambda m: m.group(0).lower(), s)
    s = re.sub(r"<link\S+?</link>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"<style\S+?</style>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"<script\S+?</script>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"<\S\s+?>", "\n", s)
    s = re.sub(r"\s{2,}", "\n", s)
    s = re.sub(r"!\[.*\]\(http.*?\)", "", s)
    s = re.sub(
        r"((http|https)://)?[\w\-_]+(\.[\w\-_]+)+([\w.,@?^=%&:/~+#-]*[\w@?^=%&/~+#-])?",
        "", s,
    )
    s = re.sub(r"<[^>\n\u4e00-\u9fff]*>", "", s)
    return s.strip()


def real_count(content: str) -> int:
    """计算掘金文章字数（与前端 Web Worker 结果一致）。

    统计规则:
    - 中文字符逐个计数
    - 英文字母按单词计数（连续字母算一个）
    - 数字逐个计数
    - 经过 trimHtml 过滤后统计
    """
    if not content:
        return 0
    text = _trim_html(content)
    pattern = re.compile(
        r"[\u4e00-\u9fbf\u3400-\u4dbf\u3040-\u309f\u30a0-\u30ff]|[a-zA-Z]+|\d"
    )
    matches = pattern.findall(text)
    return len(matches) if matches else 0


def encrypt_count(real_cnt: int) -> int:
    """计算 encrypted_word_count（与前端算法一致）。"""
    MAGIC = 538942
    return (real_cnt ^ MAGIC) + MAGIC


# ═══════════════════════════════════════════════════════════════
#  配置管理
# ═══════════════════════════════════════════════════════════════

class Config:
    """读取 .env 文件，管理掘金配置项。"""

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
        return self._raw.get("JUEJIN_COOKIES", "")

    @property
    def csrf_token(self) -> str:
        return self._raw.get("JUEJIN_CSRF_TOKEN", "")

    @property
    def uuid(self) -> str:
        """从 Cookie 中提取 uuid，或从配置读取。"""
        val = self._raw.get("JUEJIN_UUID", "")
        if val:
            return val
        # 尝试从 Cookie 中解析
        m = re.search(r'user_unique_id[^:]*:\s*"(\d+)"', self.cookie)
        if m:
            return m.group(1)
        # 再尝试从 __tea_cookie_tokens 中解析 URL 编码的形式
        m = re.search(r"user_unique_id%22%3A%22(\d+)", self.cookie)
        if m:
            return m.group(1)
        return ""

    def get(self, key: str, default=None):
        return self._raw.get(key, default)


# ═══════════════════════════════════════════════════════════════
#  掘金 API 客户端
# ═══════════════════════════════════════════════════════════════

class JuejinClient:
    BASE = "https://api.juejin.cn/content_api/v1"

    def __init__(self, config: Config):
        self.config = config
        self._headers = self._build_headers()

    def _build_headers(self) -> Dict[str, str]:
        headers = {
            "accept": "*/*",
            "content-type": "application/json",
            "origin": "https://juejin.cn",
            "referer": "https://juejin.cn/",
            "user-agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/149.0.0.0 Safari/537.36 Edg/149.0.0.0"
            ),
            "cookie": self.config.cookie,
        }
        if self.config.csrf_token:
            headers["x-secsdk-csrf-token"] = self.config.csrf_token
        return headers

    def _uuid_param(self) -> str:
        uid = self.config.uuid
        return f"aid={AID}&uuid={uid}" if uid else f"aid={AID}"

    def _request(self, path: str, body: dict) -> dict:
        url = f"{self.BASE}{path}?{self._uuid_param()}"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=self._headers, method="POST")
        try:
            with urllib.request.urlopen(req) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", errors="replace")
            logger.error("HTTP %d: %s", e.code, body_text)
            return {"err_no": e.code, "err_msg": body_text}
        except (urllib.error.URLError, OSError) as e:
            logger.error("网络连接错误: %s", e)
            return {"err_no": -1, "err_msg": str(e)}

    def create_draft(self, title: str, content: str, brief: str = "",
                     tag_ids: list = None, category_id: str = "0") -> dict:
        """创建文章草稿，返回响应。"""
        body = {
            "category_id": category_id,
            "tag_ids": tag_ids or [],
            "link_url": "",
            "cover_image": "",
            "title": title,
            "brief_content": brief,
            "edit_type": 10,
            "html_content": "deprecated",
            "mark_content": content,
            "theme_ids": [],
            "pics": [],
        }
        return self._request("/article_draft/create", body)

    def publish(self, draft_id: str,
                sync_to_org: bool = False,
                column_ids: list = None,
                theme_ids: list = None) -> dict:
        """发布草稿。"""
        body = {
            "draft_id": draft_id,
            "sync_to_org": sync_to_org,
            "column_ids": column_ids or [],
            "theme_ids": theme_ids or [],
        }
        return self._request("/article/publish", body)

    def create_and_publish(self, title: str, content: str, brief: str = "",
                           tag_ids: list = None, category_id: str = "0") -> dict:
        """创建草稿并发布，一步完成。"""
        rc = real_count(content)
        ec = encrypt_count(rc)
        logger.info("字数: real=%d, encrypted=%d", rc, ec)

        result = self.create_draft(title, content, brief, tag_ids, category_id)
        if result.get("err_no") != 0:
            return result

        draft_id = result.get("data", {}).get("id")
        if not draft_id:
            return {"err_no": -1, "err_msg": "创建草稿成功但未获取到 draft_id"}

        logger.info("草稿已创建: %s", draft_id)
        pub_result = self.publish(draft_id)

        article_id = None
        if pub_result.get("err_no") == 0:
            article_id = pub_result.get("data", {}).get("article_id")
            if article_id:
                pub_result["url"] = f"https://juejin.cn/post/{article_id}"

        pub_result["draft_id"] = draft_id
        return pub_result


# ═══════════════════════════════════════════════════════════════
#  命令行接口
# ═══════════════════════════════════════════════════════════════

def parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="juejin_poster",
        description="掘金文章发布工具 - 通过命令行发布文章到稀土掘金",
    )
    p.add_argument("--env", default=".env", help=".env 配置文件路径")
    p.add_argument("--verbose", "-v", action="store_true", help="开启调试日志")

    sub = p.add_subparsers(dest="command", required=True)

    # post 命令
    post = sub.add_parser("post", help="发布文章")
    post.add_argument("--title", required=True, help="文章标题")
    post.add_argument("--content", "-c", help="正文内容（Markdown）")
    post.add_argument("--file", "-f", help="从 Markdown 文件读取正文")
    post.add_argument("--brief", help="文章摘要")
    post.add_argument("--tags", nargs="*", default=[], help="标签名称（如 Python Vue.js），自动映射为数字 ID")
    post.add_argument("--category", default="0", help="分类 ID（默认 0=未分类）")
    post.add_argument("--draft-only", action="store_true", help="仅存草稿，不发布")

    return p.parse_args(argv)


def cmd_post(args: argparse.Namespace, config: Config) -> dict:
    """处理 post 子命令。"""
    # 加载内容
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
        return {"err_no": -1, "err_msg": "正文为空"}

    # 自动提取摘要
    brief = args.brief or ""
    if not brief:
        text = re.sub(r"[#>*`\[\]]", "", content)[:200]
        brief = text.strip()[:200]

    # 解析标签名称 → 数字 ID
    tag_ids = resolve_tag_ids(args.tags)
    args.tags = tag_ids

    client = JuejinClient(config)

    if args.draft_only:
        result = client.create_draft(args.title, content, brief, args.tags, args.category)
    else:
        result = client.create_and_publish(args.title, content, brief, args.tags, args.category)

    return result


def main(argv: Optional[list] = None):
    args = parse_args(argv)

    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=log_level, format="%(asctime)s [%(levelname)s] %(message)s")

    try:
        config = Config(args.env)
    except FileNotFoundError as e:
        print(f"[失败] {e}")
        sys.exit(1)

    handlers = {"post": cmd_post}
    handler = handlers.get(args.command)
    if not handler:
        print(f"[失败] 未知命令: {args.command}")
        sys.exit(1)

    result = handler(args, config)

    if result.get("err_no") == 0:
        print()
        print("发布成功！")
        if result.get("draft_id"):
            print("  草稿 ID: %s" % result["draft_id"])
        if result.get("url"):
            print("  链接: %s" % result["url"])
        elif result.get("data", {}).get("article_id"):
            print("  链接: https://juejin.cn/post/%s" % result["data"]["article_id"])
    else:
        print()
        print("失败: %s" % result.get("err_msg", "未知错误"))


if __name__ == "__main__":
    main()
