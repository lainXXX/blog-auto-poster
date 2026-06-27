#!/usr/bin/env python3
"""
简书文章发布工具 - 通过命令行发布文章到 jianshu.com。

用法:
    # 从文件读取 Markdown 发布
    python jianshu_poster.py post --title "文章标题" --file article.md

    # 直接传入内容
    python jianshu_poster.py post --title "文章标题" --content "正文"

    # 完整参数
    python jianshu_poster.py post \
        --title "文章标题" --file article.md \
        --notebook "日记本"

    # 指定 .env 路径
    python jianshu_poster.py --env /path/to/.env post ...

    # 列出笔记本和发布历史
    python jianshu_poster.py notebooks

要求: Python 3.8+（仅依赖标准库）
"""

import argparse
import html
import json
import logging
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("jianshu_poster")

API_BASE = "https://www.jianshu.com/author"


class Config:
    """读取 .env 文件，管理简书配置项。"""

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
        return self._raw.get("JIANSHU_COOKIE", "")

    @property
    def default_notebook(self) -> str:
        return self._raw.get("JIANSHU_DEFAULT_NOTEBOOK", "日记本")

    def get(self, key: str, default=None):
        return self._raw.get(key, default)


class JianshuClient:
    """简书 API 客户端。

    三步发帖流程:
    1. POST /author/notes — 创建笔记，获取 note_id
    2. PUT /author/notes/{id} — 更新正文（HTML 格式）
    3. POST /author/notes/{id}/publicize — 公开发布
    """

    def __init__(self, config: Config):
        self.config = config
        self._cookie = config.cookie

    def _headers(self) -> Dict[str, str]:
        return {
            "accept": "application/json",
            "content-type": "application/json; charset=UTF-8",
            "cookie": self._cookie,
            "origin": "https://www.jianshu.com",
            "referer": "https://www.jianshu.com/writer",
            "user-agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/149.0.0.0 Safari/537.36"
            ),
        }

    def _request(self, method: str, path: str, body: dict) -> dict:
        url = f"{API_BASE}{path}"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=self._headers(), method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                result["_status"] = 1
                return result
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", errors="replace")
            try:
                result = json.loads(body_text)
                result["_status"] = 0
                result["_http_code"] = e.code
                return result
            except json.JSONDecodeError:
                return {"_status": 0, "_http_code": e.code, "msg": body_text[:500]}

    def list_notebooks(self) -> list:
        """获取笔记本列表。"""
        url = f"{API_BASE}/notebooks"
        req = urllib.request.Request(url, headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            logger.error("获取笔记本列表失败: %s", e)
            return []

    def _find_notebook_id(self, name: str) -> str:
        """根据笔记本名查找 ID。"""
        notebooks = self.list_notebooks()
        for nb in notebooks:
            if nb["name"] == name:
                return str(nb["id"])
        if notebooks:
            logger.info("未找到笔记本 '%s'，使用第一个 '%s' (%s)", name, notebooks[0]["name"], notebooks[0]["id"])
            return str(notebooks[0]["id"])
        logger.warning("没有可用的笔记本")
        return ""

    def create_note(self, notebook_id: str, title: str) -> dict:
        """步骤 1: 创建笔记。"""
        return self._request("POST", "/notes", {
            "notebook_id": notebook_id,
            "title": title,
            "at_bottom": True,
        })

    def update_note(self, note_id: str, title: str, content: str,
                    autosave_control: int = 0) -> dict:
        """步骤 2: 更新笔记正文。"""
        return self._request("PUT", f"/notes/{note_id}", {
            "id": str(note_id),
            "autosave_control": autosave_control,
            "title": title,
            "content": content,
        })

    def publicize(self, note_id: str) -> dict:
        """步骤 3: 公开发布。"""
        return self._request("POST", f"/notes/{note_id}/publicize", {})

    def post(self, title: str, content: str,
             notebook_name: str = None) -> dict:
        """完整的三步发布流程。

        Args:
            title: 文章标题
            content: HTML 正文
            notebook_name: 笔记本名称

        Returns:
            发布结果
        """
        # 查找笔记本 ID
        nb_name = notebook_name or self.config.default_notebook
        nb_id = self._find_notebook_id(nb_name)
        if not nb_id:
            return {"_status": 0, "msg": "无法找到可用的笔记本"}

        # 步骤 1: 创建笔记
        logger.info("步骤 1/3: 创建笔记...")
        note = self.create_note(nb_id, title)
        if note.get("_status") != 1:
            return note
        note_id = str(note["id"])
        logger.info("  笔记 ID: %s", note_id)

        # 步骤 2: 更新正文
        logger.info("步骤 2/3: 更新正文...")
        ac = note.get("autosave_control", 0)
        update = self.update_note(note_id, title, content, ac)
        if update.get("_status") != 1:
            return update
        logger.info("  正文已更新: %s", update.get("content_updated_at", ""))

        # 步骤 3: 发布
        logger.info("步骤 3/3: 公开发布...")
        pub = self.publicize(note_id)
        if pub.get("_status") == 1:
            slug = note.get("slug", "")
            pub["url"] = f"https://www.jianshu.com/p/{slug}" if slug else ""
            pub["id"] = note_id
            pub["title"] = title
            return pub
        else:
            # 发布失败（可能是每日限制），但笔记已保存
            slug = note.get("slug", "")
            pub["note_created"] = True
            pub["note_id"] = note_id
            pub["note_url"] = f"https://www.jianshu.com/p/{slug}" if slug else ""
            pub["title"] = title
            return pub

    def list_notes(self, notebook_id: str = None, page: int = 1) -> list:
        """列出笔记本中的笔记。"""
        params = f"?page={page}"
        if notebook_id:
            params += f"&notebook_id={notebook_id}"
        url = f"{API_BASE}/notes{params}"
        req = urllib.request.Request(url, headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            logger.error("获取笔记列表失败: %s", e)
            return []


# ═══════════════════════════════════════════════════════════════
#  Markdown → HTML 转换
# ═══════════════════════════════════════════════════════════════

def _escape_html(text: str) -> str:
    """转义 HTML 特殊字符，但保留已有标签。"""
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    return text

def md_to_html(md: str) -> str:
    """将 Markdown 转换为简书兼容的 HTML。

    简书使用富文本编辑器，只支持基本的 HTML 标签。
    不支持代码块语法高亮，不支持表格等复杂元素。
    """
    lines = md.split("\n")
    html_parts = []
    i = 0
    in_code_block = False
    code_buffer = []
    in_list = False
    list_type = None

    while i < len(lines):
        line = lines[i]

        # 代码块
        if line.startswith("```"):
            if in_code_block:
                html_parts.append(_code_block_to_html(code_buffer))
                code_buffer = []
                in_code_block = False
            else:
                in_code_block = True
                code_buffer = []
            i += 1
            continue

        if in_code_block:
            code_buffer.append(line)
            i += 1
            continue

        # 空行
        if not line.strip():
            if in_list:
                html_parts.append(f"</{list_type}>")
                in_list = False
                list_type = None
            i += 1
            continue

        # 标题
        h_match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if h_match:
            level = len(h_match.group(1))
            text = _inline_to_html(h_match.group(2))
            html_parts.append(f"<h{level}>{text}</h{level}>")
            i += 1
            continue

        # 引用
        if line.startswith("> "):
            text = _inline_to_html(line[2:])
            html_parts.append(f"<blockquote>{text}</blockquote>")
            i += 1
            continue

        # 无序列表
        if re.match(r"^[\s]*[-*+]\s+", line):
            if not in_list or list_type != "ul":
                if in_list:
                    html_parts.append(f"</{list_type}>")
                html_parts.append("<ul>")
                in_list = True
                list_type = "ul"
            text = _inline_to_html(re.sub(r"^[\s]*[-*+]\s+", "", line))
            html_parts.append(f"<li>{text}</li>")
            i += 1
            continue

        # 有序列表
        if re.match(r"^\s*\d+\.\s+", line):
            if not in_list or list_type != "ol":
                if in_list:
                    html_parts.append(f"</{list_type}>")
                html_parts.append("<ol>")
                in_list = True
                list_type = "ol"
            text = _inline_to_html(re.sub(r"^\s*\d+\.\s+", "", line))
            html_parts.append(f"<li>{text}</li>")
            i += 1
            continue

        # 分割线
        if re.match(r"^[-*_]{3,}$", line.strip()):
            if in_list:
                html_parts.append(f"</{list_type}>")
                in_list = False
                list_type = None
            html_parts.append("<hr>")
            i += 1
            continue

        # 段落
        if in_list:
            html_parts.append(f"</{list_type}>")
            in_list = False
            list_type = None
        text = _inline_to_html(line)
        if text.strip():
            html_parts.append(f"<p>{text}</p>")
        i += 1

    if in_code_block and code_buffer:
        html_parts.append(_code_block_to_html(code_buffer))
    if in_list:
        html_parts.append(f"</{list_type}>")

    return "\n".join(html_parts)


def _inline_to_html(text: str) -> str:
    """处理行内 Markdown 格式。"""
    # 转义 HTML
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")

    # 图片 ![alt](url)
    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img src="\2" alt="\1">', text)

    # 链接 [text](url)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)

    # 粗体 **text** 或 __text__
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"__(.+?)__", r"<strong>\1</strong>", text)

    # 斜体 *text* 或 _text_
    text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
    text = re.sub(r"_(.+?)_", r"<em>\1</em>", text)

    # 行内代码 `code`
    text = re.sub(r"`([^`]+)`", lambda m: f"<code>{html.escape(m.group(1))}</code>", text)

    return text


def _code_block_to_html(lines: list) -> str:
    """将代码块转为 pre 标签。"""
    code = "\n".join(lines)
    escaped = html.escape(code)
    return f"<pre>{escaped}</pre>"


# ═══════════════════════════════════════════════════════════════
#  命令行接口
# ═══════════════════════════════════════════════════════════════

def cmd_notebooks(args: argparse.Namespace, client: JianshuClient):
    """列出笔记本。"""
    notebooks = client.list_notebooks()
    if not notebooks:
        print("未获取到笔记本列表，请检查 Cookie 是否有效。")
        return
    print(f"\n共 {len(notebooks)} 个笔记本：")
    print(f"{'ID':>12}  {'名称'}")
    print("-" * 30)
    for nb in notebooks:
        print(f"{nb['id']:>12}  {nb['name']}")


def cmd_post(args: argparse.Namespace, client: JianshuClient) -> dict:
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
        return {"_status": 0}

    # Markdown → HTML
    html_content = md_to_html(content)

    return client.post(args.title, html_content, args.notebook)


def parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="jianshu_poster",
        description="简书文章发布工具 - 通过命令行发布文章到 jianshu.com",
    )
    p.add_argument("--env", default=".env", help=".env 配置文件路径")
    p.add_argument("--verbose", "-v", action="store_true", help="开启调试日志")

    sub = p.add_subparsers(dest="command", required=True)

    post = sub.add_parser("post", help="发布文章")
    post.add_argument("--title", required=True, help="文章标题")
    post.add_argument("--content", "-c", help="正文内容（Markdown）")
    post.add_argument("--file", "-f", help="从 Markdown 文件读取正文")
    post.add_argument("--notebook", help="笔记本名称，默认从 .env 读取")
    post.add_argument("--html", action="store_true", help="内容已是 HTML，跳过 Markdown 转换")

    nb = sub.add_parser("notebooks", help="列出笔记本")

    return p.parse_args(argv)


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
        print("[失败] 请在 .env 中配置 JIANSHU_COOKIE")
        sys.exit(1)

    client = JianshuClient(config)

    if args.command == "notebooks":
        cmd_notebooks(args, client)
        return

    if args.command == "post":
        result = cmd_post(args, client)
        if result.get("_status") == 1:
            print()
            print("发布成功！")
            if result.get("url"):
                print("  链接: %s" % result["url"])
            if result.get("id"):
                print("  ID: %s" % result["id"])
        else:
            print()
            msg = result.get("msg") or result.get("message") or "未知错误"
            err_list = result.get("error")
            if err_list and isinstance(err_list, list):
                msg = "; ".join(e.get("message", "") for e in err_list)
            print("失败: %s" % msg)
            # 如果笔记已创建但发布失败，提醒用户
            if result.get("note_created"):
                note_url = result.get("note_url", "")
                print()
                print("提示: 笔记已保存但未公开发布。")
                if note_url:
                    print("  草稿链接: %s" % note_url)
                print("  原因: %s" % msg)


if __name__ == "__main__":
    main()
