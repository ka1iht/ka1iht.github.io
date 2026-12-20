#!/usr/bin/env python3
"""Static blog validator and generator for ka1iht.github.io.

Reads Markdown posts with YAML front matter from content/blog/, validates all
posts (including drafts), renders static HTML into docs/blog/, updates the
latest-posts section in docs/index.html, and generates RSS + sitemap XML.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import email.utils
import html
import json
import math
import re
import shutil
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

SITE_URL = "https://ka1iht.github.io"
SITE_NAME = "Thilak Jayachandran"
AUTHOR = "Thilak Jayachandran"
BLOG_TITLE = "Blog — Thilak Jayachandran"
BLOG_DESCRIPTION = (
    "Short essays, engineering notes, and lessons learned across cloud systems, "
    "automation, and applied AI."
)
DEFAULT_YEAR = 2026
LATEST_POST_LIMIT = 3

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VALID_STATUSES = {"draft", "published"}
ALLOWED_FIELDS = {
    "title",
    "slug",
    "description",
    "date",
    "status",
    "tags",
    "coverImage",
}

LATEST_START = "<!-- BLOG:LATEST:START -->"
LATEST_END = "<!-- BLOG:LATEST:END -->"
POST_COUNT_RE = re.compile(
    r'(<span data-post-count>)(.*?)(</span>)', re.DOTALL
)


class BlogValidationError(Exception):
    """Raised when one or more blog source files fail validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("\n".join(errors))


@dataclasses.dataclass(frozen=True)
class Post:
    source_path: Path
    title: str
    slug: str
    description: str
    date: dt.date | None
    status: str
    tags: tuple[str, ...]
    cover_image: str
    body_markdown: str
    body_html: str
    reading_minutes: int

    @property
    def iso_date(self) -> str:
        return self.date.isoformat() if self.date else ""

    @property
    def display_date(self) -> str:
        if not self.date:
            return ""
        return self.date.strftime("%b %d, %Y").replace(" 0", " ")

    @property
    def reading_time_label(self) -> str:
        return f"{self.reading_minutes} min read"

    @property
    def url(self) -> str:
        return f"{SITE_URL}/blog/{self.slug}/"


# ---------------------------------------------------------------------------
# Front-matter parsing and validation
# ---------------------------------------------------------------------------


def _strip_inline_comment(raw: str) -> str:
    """Strip an unquoted `# comment` from a scalar YAML value."""
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(raw):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or raw[idx - 1].isspace():
                return raw[:idx].rstrip()
    return raw.rstrip()


def _parse_scalar(raw: str) -> str:
    value = _strip_inline_comment(raw.strip())
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        inner = value[1:-1]
        return (
            inner.replace('\\"', '"')
            .replace("\\\\", "\\")
            .replace("\\n", "\n")
            .replace("\\t", "\t")
        )
    if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def _parse_inline_list(raw: str, path: Path, line_no: int) -> list[str]:
    value = _strip_inline_comment(raw.strip())
    if not (value.startswith("[") and value.endswith("]")):
        raise ValueError(f"{path.name}:{line_no}: malformed inline list: {raw!r}")
    inner = value[1:-1].strip()
    if not inner:
        return []

    items: list[str] = []
    current: list[str] = []
    in_single = False
    in_double = False
    escaped = False

    for ch in inner:
        if escaped:
            current.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_double:
            current.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            current.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            current.append(ch)
        elif ch == "," and not in_single and not in_double:
            items.append(_parse_scalar("".join(current)))
            current = []
        else:
            current.append(ch)

    if in_single or in_double:
        raise ValueError(f"{path.name}:{line_no}: unterminated quote in list")
    items.append(_parse_scalar("".join(current)))
    return items


def parse_front_matter(text: str, path: Path) -> tuple[dict[str, Any], str]:
    """Split and parse YAML-like front matter and Markdown body."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError(
            f"{path.name}:1: missing opening '---' front matter delimiter"
        )

    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ValueError(
            f"{path.name}: missing closing '---' front matter delimiter"
        )

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :]).strip()

    data: dict[str, Any] = {}
    i = 0
    while i < len(fm_lines):
        raw_line = fm_lines[i]
        line_no = i + 2
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        if raw_line[0].isspace():
            raise ValueError(
                f"{path.name}:{line_no}: unexpected indentation in front matter"
            )

        if ":" not in raw_line:
            raise ValueError(
                f"{path.name}:{line_no}: expected 'key: value' pair in front matter"
            )

        key, rest = raw_line.split(":", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"{path.name}:{line_no}: empty front matter key")
        if key in data:
            raise ValueError(
                f"{path.name}:{line_no}: duplicate front matter key '{key}'"
            )

        rest_stripped = _strip_inline_comment(rest.strip())
        if rest_stripped.startswith("["):
            data[key] = _parse_inline_list(rest, path, line_no)
            i += 1
        elif rest_stripped == "":
            # Might be an empty string or a block sequence on following lines.
            block_items: list[str] = []
            j = i + 1
            while j < len(fm_lines):
                sub = fm_lines[j]
                sub_stripped = sub.strip()
                if not sub_stripped or sub_stripped.startswith("#"):
                    j += 1
                    continue
                if re.match(r"^\s+-\s*", sub):
                    item_raw = re.sub(r"^\s+-\s*", "", sub, count=1)
                    block_items.append(_parse_scalar(item_raw))
                    j += 1
                else:
                    break
            if block_items:
                data[key] = block_items
                i = j
            else:
                data[key] = ""
                i += 1
        else:
            data[key] = _parse_scalar(rest)
            i += 1

    return data, body


def _is_safe_url(url: str, *, allow_mailto: bool = False) -> bool:
    u = url.strip()
    if not u:
        return False
    lower = u.lower()
    if lower.startswith(("https://", "http://")):
        return True
    if allow_mailto and lower.startswith("mailto:"):
        return True
    if u.startswith("/") and not u.startswith("//") and ".." not in u.split("/"):
        return True
    if u.startswith("#"):
        return True
    return False


def _estimate_reading_minutes(markdown_text: str) -> int:
    # Strip fenced code markers and punctuation for a fair word count.
    cleaned = re.sub(r"```.*?```", lambda m: m.group(0), markdown_text, flags=re.S)
    words = re.findall(r"[A-Za-z0-9_'-]+", cleaned)
    return max(1, math.ceil(len(words) / 220))


# ---------------------------------------------------------------------------
# Zero-dependency Markdown -> HTML renderer
# ---------------------------------------------------------------------------


def _slugify_heading(text: str) -> str:
    plain = re.sub(r"`([^`]*)`", r"\1", text)
    plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain)
    plain = re.sub(r"[*_~]", "", plain)
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
    return slug or "section"


def _render_inline(text: str) -> str:
    """Render safe inline Markdown (code spans, images, links, emphasis)."""
    placeholders: dict[str, str] = {}

    def stash(rendered: str) -> str:
        token = f"\x00MD{len(placeholders)}\x00"
        placeholders[token] = rendered
        return token

    # 1. Inline code spans (`code` or ``code``)
    def replace_code(match: re.Match[str]) -> str:
        code = match.group(2)
        if code.startswith(" ") and code.endswith(" ") and code.strip():
            code = code[1:-1]
        return stash(f"<code>{html.escape(code, quote=False)}</code>")

    text = re.sub(r"(`+)(.+?)\1", replace_code, text)

    # 2. Images: ![alt](url)
    def replace_image(match: re.Match[str]) -> str:
        alt = match.group(1)
        url = match.group(2).strip()
        if not _is_safe_url(url):
            return stash(html.escape(match.group(0)))
        return stash(
            f'<img src="{html.escape(url, quote=True)}" '
            f'alt="{html.escape(alt, quote=True)}" loading="lazy">'
        )

    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", replace_image, text)

    # 3. Links: [label](url)
    def replace_link(match: re.Match[str]) -> str:
        label = match.group(1)
        url = match.group(2).strip()
        if not _is_safe_url(url, allow_mailto=True):
            return stash(html.escape(label))
        inner = _render_emphasis(html.escape(label, quote=False), placeholders)
        extra = ""
        if url.lower().startswith(("http://", "https://")):
            extra = ' target="_blank" rel="noreferrer"'
        return stash(
            f'<a href="{html.escape(url, quote=True)}"{extra}>{inner}</a>'
        )

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", replace_link, text)

    # 4. Escape remaining raw HTML, then apply emphasis.
    escaped = html.escape(text, quote=False)
    rendered = _render_emphasis(escaped, placeholders)

    # 5. Restore stashed HTML tokens (iteratively in case links contained code).
    for _ in range(3):
        if "\x00MD" not in rendered:
            break
        for token, replacement in placeholders.items():
            if token in rendered:
                rendered = rendered.replace(token, replacement)

    return rendered


def _render_emphasis(text: str, placeholders: dict[str, str]) -> str:
    # Bold + italic
    text = re.sub(r"\*\*\*(.+?)\*\*\*", r"<strong><em>\1</em></strong>", text)
    # Bold
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    # Strikethrough
    text = re.sub(r"~~(.+?)~~", r"<del>\1</del>", text)
    # Italic (*text* or _text_ at word boundaries)
    text = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"<em>\1</em>", text)
    return text


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _is_table_separator(line: str) -> bool:
    cells = _split_table_row(line)
    if not cells:
        return False
    return all(bool(re.match(r"^:?-{3,}:?$", c)) for c in cells)


def render_markdown(markdown_text: str) -> str:
    """Convert Markdown text into clean, semantic HTML."""
    lines = markdown_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    used_ids: dict[str, int] = {}
    i = 0
    n = len(lines)

    def unique_id(base: str) -> str:
        count = used_ids.get(base, 0)
        used_ids[base] = count + 1
        return base if count == 0 else f"{base}-{count + 1}"

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Blank line
        if not stripped:
            i += 1
            continue

        # Fenced code block (``` or ~~~)
        fence_match = re.match(r"^(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)\s*$", stripped)
        if fence_match:
            fence = fence_match.group(1)
            lang = fence_match.group(2)
            fence_char = fence[0]
            fence_len = len(fence)
            code_lines: list[str] = []
            i += 1
            while i < n:
                if re.match(
                    rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$",
                    lines[i].strip(),
                ):
                    i += 1
                    break
                code_lines.append(lines[i])
                i += 1
            code_html = html.escape("\n".join(code_lines), quote=False)
            if lang:
                lang_attr = html.escape(lang, quote=True)
                out.append(
                    f'<pre data-lang="{lang_attr}"><code class="language-{lang_attr}">'
                    f"{code_html}</code></pre>"
                )
            else:
                out.append(f"<pre><code>{code_html}</code></pre>")
            continue

        # ATX Heading
        heading_match = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", stripped)
        if heading_match:
            level = len(heading_match.group(1))
            content = heading_match.group(2)
            hid = unique_id(_slugify_heading(content))
            out.append(
                f'<h{level} id="{html.escape(hid, quote=True)}">'
                f"{_render_inline(content)}</h{level}>"
            )
            i += 1
            continue

        # Horizontal rule
        if re.match(r"^([-*_])(\s*\1){2,}$", stripped):
            out.append("<hr>")
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            inner_html = render_markdown("\n".join(quote_lines))
            out.append(f"<blockquote>\n{inner_html}\n</blockquote>")
            continue

        # Pipe table
        if (
            "|" in line
            and i + 1 < n
            and "|" in lines[i + 1]
            and _is_table_separator(lines[i + 1])
        ):
            headers = _split_table_row(line)
            i += 2
            rows: list[list[str]] = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append(_split_table_row(lines[i]))
                i += 1
            th_html = "".join(f"<th>{_render_inline(h)}</th>" for h in headers)
            body_rows = []
            for row in rows:
                padded = row + [""] * max(0, len(headers) - len(row))
                tds = "".join(
                    f"<td>{_render_inline(cell)}</td>"
                    for cell in padded[: len(headers)]
                )
                body_rows.append(f"<tr>{tds}</tr>")
            tbody = "\n".join(body_rows)
            out.append(
                '<div class="table-wrap"><table>\n'
                f"<thead><tr>{th_html}</tr></thead>\n"
                f"<tbody>\n{tbody}\n</tbody>\n"
                "</table></div>"
            )
            continue

        # Unordered list
        if re.match(r"^[-*+]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^\s*[-*+]\s+", lines[i]):
                item_text = re.sub(r"^\s*[-*+]\s+", "", lines[i])
                i += 1
                while (
                    i < n
                    and lines[i].strip()
                    and not re.match(r"^\s*[-*+]\s+", lines[i])
                    and not re.match(r"^\s*\d+\.\s+", lines[i])
                    and lines[i].startswith(("  ", "\t"))
                ):
                    item_text += " " + lines[i].strip()
                    i += 1
                items.append(f"<li>{_render_inline(item_text)}</li>")
            out.append("<ul>\n" + "\n".join(items) + "\n</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                item_text = re.sub(r"^\s*\d+\.\s+", "", lines[i])
                i += 1
                while (
                    i < n
                    and lines[i].strip()
                    and not re.match(r"^\s*\d+\.\s+", lines[i])
                    and not re.match(r"^\s*[-*+]\s+", lines[i])
                    and lines[i].startswith(("  ", "\t"))
                ):
                    item_text += " " + lines[i].strip()
                    i += 1
                items.append(f"<li>{_render_inline(item_text)}</li>")
            out.append("<ol>\n" + "\n".join(items) + "\n</ol>")
            continue

        # Standalone image paragraph -> figure
        standalone_img = re.match(r"^!\[([^\]]*)\]\(([^)\s]+)\)$", stripped)
        if standalone_img and _is_safe_url(standalone_img.group(2)):
            alt = standalone_img.group(1)
            src = standalone_img.group(2).strip()
            caption = (
                f"<figcaption>{html.escape(alt)}</figcaption>" if alt else ""
            )
            out.append(
                f'<figure><img src="{html.escape(src, quote=True)}" '
                f'alt="{html.escape(alt, quote=True)}" loading="lazy">'
                f"{caption}</figure>"
            )
            i += 1
            continue

        # Paragraph (collect consecutive plain lines)
        para_lines: list[str] = [stripped]
        i += 1
        while i < n:
            nxt = lines[i]
            nxt_s = nxt.strip()
            if (
                not nxt_s
                or re.match(r"^(`{3,}|~{3,})", nxt_s)
                or re.match(r"^#{1,6}\s+", nxt_s)
                or re.match(r"^([-*_])(\s*\1){2,}$", nxt_s)
                or nxt_s.startswith(">")
                or re.match(r"^[-*+]\s+", nxt_s)
                or re.match(r"^\d+\.\s+", nxt_s)
            ):
                break
            para_lines.append(nxt_s)
            i += 1
        out.append(f"<p>{_render_inline(' '.join(para_lines))}</p>")

    return "\n".join(out)


# ---------------------------------------------------------------------------
# Loading and validating all posts
# ---------------------------------------------------------------------------


def load_and_validate_posts(content_dir: Path) -> list[Post]:
    """Load and validate all Markdown posts under content_dir."""
    if not content_dir.exists():
        return []

    errors: list[str] = []
    posts: list[Post] = []
    seen_slugs: dict[str, Path] = {}

    md_files = sorted(
        p
        for p in content_dir.glob("*.md")
        if p.name.lower() != "readme.md"
    )

    for path in md_files:
        try:
            raw_text = path.read_text(encoding="utf-8")
            fm, body = parse_front_matter(raw_text, path)
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
            continue

        unknown_keys = sorted(set(fm.keys()) - ALLOWED_FIELDS)
        if unknown_keys:
            errors.append(
                f"{path.name}: unknown front matter field(s): "
                f"{', '.join(unknown_keys)}"
            )

        status_raw = fm.get("status", "")
        if not isinstance(status_raw, str) or status_raw not in VALID_STATUSES:
            errors.append(
                f"{path.name}: 'status' must be 'draft' or 'published' "
                f"(got {status_raw!r})"
            )
            status = "draft"
        else:
            status = status_raw

        slug_raw = fm.get("slug", "")
        if not isinstance(slug_raw, str) or not SLUG_RE.match(slug_raw):
            errors.append(
                f"{path.name}: 'slug' must be lowercase, URL-safe, and "
                f"hyphen-separated (got {slug_raw!r})"
            )
            slug = ""
        else:
            slug = slug_raw
            if slug in seen_slugs:
                errors.append(
                    f"{path.name}: duplicate slug '{slug}' "
                    f"(already used by {seen_slugs[slug].name})"
                )
            else:
                seen_slugs[slug] = path

        title = fm.get("title", "")
        if not isinstance(title, str):
            errors.append(f"{path.name}: 'title' must be a string")
            title = ""

        description = fm.get("description", "")
        if not isinstance(description, str):
            errors.append(f"{path.name}: 'description' must be a string")
            description = ""

        date_raw = fm.get("date", "")
        parsed_date: dt.date | None = None
        if isinstance(date_raw, str) and date_raw:
            if not DATE_RE.match(date_raw):
                errors.append(
                    f"{path.name}: 'date' must use YYYY-MM-DD format "
                    f"(got {date_raw!r})"
                )
            else:
                try:
                    parsed_date = dt.date.fromisoformat(date_raw)
                except ValueError:
                    errors.append(
                        f"{path.name}: 'date' is not a valid calendar date "
                        f"({date_raw!r})"
                    )
        elif date_raw not in ("", None):
            errors.append(f"{path.name}: 'date' must be a YYYY-MM-DD string")

        tags_raw = fm.get("tags", [])
        tags: list[str] = []
        if tags_raw == "":
            tags = []
        elif isinstance(tags_raw, list):
            for tag in tags_raw:
                cleaned_tag = str(tag).strip()
                if not cleaned_tag:
                    errors.append(f"{path.name}: 'tags' contains an empty tag")
                elif cleaned_tag not in tags:
                    tags.append(cleaned_tag)
        else:
            errors.append(f"{path.name}: 'tags' must be a list of strings")

        cover_image = fm.get("coverImage", "")
        if not isinstance(cover_image, str):
            errors.append(f"{path.name}: 'coverImage' must be a string")
            cover_image = ""
        elif cover_image and not _is_safe_url(cover_image):
            errors.append(
                f"{path.name}: 'coverImage' must be an http(s) URL or "
                f"site-relative path starting with '/' (got {cover_image!r})"
            )

        if status == "published":
            if not title.strip():
                errors.append(
                    f"{path.name}: published post requires a non-empty 'title'"
                )
            if not description.strip():
                errors.append(
                    f"{path.name}: published post requires a non-empty 'description'"
                )
            if parsed_date is None:
                errors.append(
                    f"{path.name}: published post requires a valid 'date' (YYYY-MM-DD)"
                )
            if not tags:
                errors.append(
                    f"{path.name}: published post requires at least one tag in 'tags'"
                )
            if not body.strip():
                errors.append(
                    f"{path.name}: published post requires a non-empty Markdown body"
                )

        if not errors:
            body_html = render_markdown(body) if body else ""
            posts.append(
                Post(
                    source_path=path,
                    title=title.strip(),
                    slug=slug,
                    description=description.strip(),
                    date=parsed_date,
                    status=status,
                    tags=tuple(tags),
                    cover_image=cover_image.strip(),
                    body_markdown=body,
                    body_html=body_html,
                    reading_minutes=_estimate_reading_minutes(body),
                )
            )

    if errors:
        raise BlogValidationError(errors)

    # Sort newest-first, tie-breaking deterministically by slug.
    posts.sort(
        key=lambda p: (
            p.date or dt.date.min,
            p.slug,
        ),
        reverse=True,
    )
    return posts


# ---------------------------------------------------------------------------
# HTML / RSS / Sitemap rendering
# ---------------------------------------------------------------------------


def _render_template(template: str, replacements: dict[str, str]) -> str:
    output = template
    for key, value in replacements.items():
        output = output.replace(f"{{{{{key}}}}}", value)
    return output


def _render_tags_html(tags: tuple[str, ...], extra_class: str = "") -> str:
    if not tags:
        return ""
    cls = f"tag-list {extra_class}".strip()
    items = "".join(f"<li>{html.escape(tag)}</li>" for tag in tags)
    return f'<ul class="{cls}" aria-label="Post tags">{items}</ul>'


def _render_post_rows(posts: list[Post], *, href_prefix: str) -> str:
    rows: list[str] = []
    for post in posts:
        href = f"{href_prefix}{post.slug}/"
        tags_html = _render_tags_html(post.tags, "post-row__tags")
        rows.append(
            "          <li class=\"post-row\">\n"
            f"            <a class=\"post-row__link\" href=\"{html.escape(href, quote=True)}\">\n"
            "              <div class=\"post-row__meta\">\n"
            f"                <time datetime=\"{post.iso_date}\">{html.escape(post.display_date)}</time>\n"
            f"                <span>{html.escape(post.reading_time_label)}</span>\n"
            "              </div>\n"
            "              <div class=\"post-row__body\">\n"
            f"                <h3 class=\"post-row__title\">{html.escape(post.title)}</h3>\n"
            f"                <p class=\"post-row__desc\">{html.escape(post.description)}</p>\n"
            f"                {tags_html}\n"
            "              </div>\n"
            "              <span class=\"post-row__arrow\" aria-hidden=\"true\">Read →</span>\n"
            "            </a>\n"
            "          </li>"
        )
    return "<ol class=\"post-list\">\n" + "\n".join(rows) + "\n        </ol>"


def _render_blog_index(
    template: str, published: list[Post], build_year: int
) -> str:
    if published:
        post_list_html = _render_post_rows(published, href_prefix="")
    else:
        post_list_html = (
            '<div class="blog-empty">\n'
            '          <p class="eyebrow">Coming soon</p>\n'
            "          <h3>First posts are in progress.</h3>\n"
            '          <p>No posts have been published yet. Follow the <a class="inline-link" href="rss.xml">RSS feed</a> or check back soon.</p>\n'
            "        </div>"
        )

    return _render_template(
        template,
        {
            "PAGE_TITLE": html.escape(BLOG_TITLE),
            "DESCRIPTION": html.escape(BLOG_DESCRIPTION, quote=True),
            "AUTHOR": html.escape(AUTHOR),
            "SITE_NAME": html.escape(SITE_NAME),
            "CANONICAL_URL": f"{SITE_URL}/blog/",
            "POST_COUNT_PADDED": f"{len(published):02d}",
            "POST_LIST_HTML": post_list_html,
            "BUILD_YEAR": str(build_year),
        },
    )


def _absolute_media_url(path_or_url: str) -> str:
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    return f"{SITE_URL}{path_or_url}"


def _render_blog_post(
    template: str,
    post: Post,
    newer_post: Post | None,
    older_post: Post | None,
    build_year: int,
) -> str:
    og_extra: list[str] = [
        f'    <meta property="article:tag" content="{html.escape(tag, quote=True)}">'
        for tag in post.tags
    ]
    twitter_card = "summary"
    twitter_image_tag = ""
    cover_image_html = ""
    absolute_cover = ""

    if post.cover_image:
        absolute_cover = _absolute_media_url(post.cover_image)
        og_extra.append(
            f'    <meta property="og:image" content="{html.escape(absolute_cover, quote=True)}">'
        )
        twitter_card = "summary_large_image"
        twitter_image_tag = (
            f'<meta name="twitter:image" content="{html.escape(absolute_cover, quote=True)}">'
        )
        img_src = (
            post.cover_image
            if post.cover_image.startswith(("http://", "https://"))
            else f"../..{post.cover_image}"
        )
        cover_image_html = (
            '<figure class="post__cover">'
            f'<img src="{html.escape(img_src, quote=True)}" '
            f'alt="{html.escape(post.title, quote=True)}">'
            "</figure>"
        )

    json_ld_obj: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": post.title,
        "description": post.description,
        "datePublished": post.iso_date,
        "dateModified": post.iso_date,
        "author": {
            "@type": "Person",
            "name": AUTHOR,
            "url": f"{SITE_URL}/",
        },
        "publisher": {
            "@type": "Person",
            "name": AUTHOR,
            "url": f"{SITE_URL}/",
        },
        "mainEntityOfPage": {
            "@type": "WebPage",
            "@id": post.url,
        },
        "keywords": list(post.tags),
        "url": post.url,
    }
    if absolute_cover:
        json_ld_obj["image"] = absolute_cover

    json_ld = json.dumps(json_ld_obj, indent=2, ensure_ascii=False).replace(
        "</", "<\\/"
    )

    nav_parts: list[str] = []
    if newer_post is not None:
        nav_parts.append(
            f'<a class="post-nav__item post-nav__item--prev" '
            f'href="../{html.escape(newer_post.slug, quote=True)}/">'
            '<span class="post-nav__label">← Newer post</span>'
            f'<span class="post-nav__title">{html.escape(newer_post.title)}</span>'
            "</a>"
        )
    if older_post is not None:
        nav_parts.append(
            f'<a class="post-nav__item post-nav__item--next" '
            f'href="../{html.escape(older_post.slug, quote=True)}/">'
            '<span class="post-nav__label">Older post →</span>'
            f'<span class="post-nav__title">{html.escape(older_post.title)}</span>'
            "</a>"
        )
    post_nav_html = (
        '<nav class="post-nav" aria-label="Adjacent posts">'
        + "".join(nav_parts)
        + "</nav>"
        if nav_parts
        else ""
    )

    return _render_template(
        template,
        {
            "PAGE_TITLE": html.escape(f"{post.title} — {SITE_NAME}"),
            "TITLE": html.escape(post.title),
            "DESCRIPTION": html.escape(post.description, quote=True),
            "AUTHOR": html.escape(AUTHOR),
            "SITE_NAME": html.escape(SITE_NAME),
            "CANONICAL_URL": post.url,
            "ISO_DATE": post.iso_date,
            "DISPLAY_DATE": html.escape(post.display_date),
            "READING_TIME": html.escape(post.reading_time_label),
            "OG_EXTRA_TAGS": "\n".join(og_extra).lstrip(),
            "TWITTER_CARD": twitter_card,
            "TWITTER_IMAGE_TAG": twitter_image_tag,
            "JSON_LD": json_ld,
            "TAGS_HTML": _render_tags_html(post.tags),
            "COVER_IMAGE_HTML": cover_image_html,
            "CONTENT_HTML": post.body_html,
            "POST_NAV_HTML": post_nav_html,
            "BUILD_YEAR": str(build_year),
        },
    )


def _render_latest_posts_fragment(published: list[Post]) -> str:
    if not published:
        return (
            '        <div class="blog-empty">\n'
            '          <p class="eyebrow">Coming soon</p>\n'
            "          <h3>First posts are in progress.</h3>\n"
            '          <p>Published essays and engineering notes will appear here automatically. You can also bookmark the <a class="inline-link" href="blog/">blog archive</a> or follow the <a class="inline-link" href="blog/rss.xml">RSS feed</a>.</p>\n'
            "        </div>"
        )

    latest = published[:LATEST_POST_LIMIT]
    rows_html = _render_post_rows(latest, href_prefix="blog/")
    footer_html = (
        '        <div class="blog-more">\n'
        '          <a class="button button--filled" href="blog/">Browse all posts <span aria-hidden="true">→</span></a>\n'
        '          <a class="text-link" href="blog/rss.xml">RSS feed <span aria-hidden="true">↗</span></a>\n'
        "        </div>"
    )
    return f"        {rows_html}\n{footer_html}"


def _update_home_page(index_path: Path, published: list[Post]) -> None:
    if not index_path.exists():
        raise FileNotFoundError(f"Missing home page: {index_path}")

    content = index_path.read_text(encoding="utf-8")
    if LATEST_START not in content or LATEST_END not in content:
        raise ValueError(
            f"{index_path} is missing {LATEST_START} / {LATEST_END} markers"
        )

    before, rest = content.split(LATEST_START, 1)
    _, after = rest.split(LATEST_END, 1)
    fragment = _render_latest_posts_fragment(published)
    updated = f"{before}{LATEST_START}\n{fragment}\n        {LATEST_END}{after}"

    count_str = f"{len(published):02d}"
    updated = POST_COUNT_RE.sub(rf"\g<1>{count_str}\g<3>", updated, count=1)

    if updated != content:
        index_path.write_text(updated, encoding="utf-8")


def _rfc822_date(date_val: dt.date) -> str:
    as_dt = dt.datetime(
        date_val.year, date_val.month, date_val.day, 0, 0, 0, tzinfo=dt.timezone.utc
    )
    return email.utils.format_datetime(as_dt, usegmt=True)


def _render_rss(published: list[Post]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        f"    <title>{xml_escape(BLOG_TITLE)}</title>",
        f"    <link>{SITE_URL}/blog/</link>",
        f"    <description>{xml_escape(BLOG_DESCRIPTION)}</description>",
        "    <language>en-us</language>",
        f'    <atom:link href="{SITE_URL}/blog/rss.xml" rel="self" type="application/rss+xml"/>',
    ]
    if published and published[0].date is not None:
        lines.append(
            f"    <lastBuildDate>{_rfc822_date(published[0].date)}</lastBuildDate>"
        )

    for post in published:
        assert post.date is not None
        lines.extend(
            [
                "    <item>",
                f"      <title>{xml_escape(post.title)}</title>",
                f"      <link>{xml_escape(post.url)}</link>",
                f'      <guid isPermaLink="true">{xml_escape(post.url)}</guid>',
                f"      <pubDate>{_rfc822_date(post.date)}</pubDate>",
                f"      <description>{xml_escape(post.description)}</description>",
            ]
        )
        for tag in post.tags:
            lines.append(f"      <category>{xml_escape(tag)}</category>")
        lines.append("    </item>")

    lines.extend(["  </channel>", "</rss>", ""])
    return "\n".join(lines)


def _render_sitemap(published: list[Post]) -> str:
    latest_date = published[0].iso_date if published else ""
    urls: list[tuple[str, str]] = [
        (f"{SITE_URL}/", latest_date),
        (f"{SITE_URL}/blog/", latest_date),
    ]
    for post in published:
        urls.append((post.url, post.iso_date))

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, lastmod in urls:
        lines.append("  <url>")
        lines.append(f"    <loc>{xml_escape(loc)}</loc>")
        if lastmod:
            lines.append(f"    <lastmod>{lastmod}</lastmod>")
        lines.append("  </url>")
    lines.extend(["</urlset>", ""])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


def build_blog(root: Path, *, validate_only: bool = False) -> dict[str, int]:
    """Validate all posts and (unless validate_only) generate static files."""
    content_dir = root / "content" / "blog"
    templates_dir = root / "templates"
    docs_dir = root / "docs"
    blog_out_dir = docs_dir / "blog"

    all_posts = load_and_validate_posts(content_dir)
    published = [p for p in all_posts if p.status == "published"]
    drafts = [p for p in all_posts if p.status == "draft"]

    if validate_only:
        return {
            "total": len(all_posts),
            "published": len(published),
            "drafts": len(drafts),
        }

    index_tpl = (templates_dir / "blog-index.html").read_text(encoding="utf-8")
    post_tpl = (templates_dir / "blog-post.html").read_text(encoding="utf-8")

    build_year = max(
        [DEFAULT_YEAR] + [p.date.year for p in published if p.date is not None]
    )

    # Rebuild docs/blog cleanly so unpublished/deleted posts never linger.
    blog_out_dir.mkdir(parents=True, exist_ok=True)
    published_slugs = {p.slug for p in published}
    for existing in list(blog_out_dir.iterdir()):
        if existing.is_dir() and existing.name not in published_slugs:
            shutil.rmtree(existing)

    # Write blog index
    (blog_out_dir / "index.html").write_text(
        _render_blog_index(index_tpl, published, build_year), encoding="utf-8"
    )

    # Write individual published post routes
    for idx, post in enumerate(published):
        newer_post = published[idx - 1] if idx > 0 else None
        older_post = published[idx + 1] if idx + 1 < len(published) else None
        post_dir = blog_out_dir / post.slug
        post_dir.mkdir(parents=True, exist_ok=True)
        (post_dir / "index.html").write_text(
            _render_blog_post(
                post_tpl, post, newer_post, older_post, build_year
            ),
            encoding="utf-8",
        )

    # Write RSS feed and sitemap
    (blog_out_dir / "rss.xml").write_text(
        _render_rss(published), encoding="utf-8"
    )
    (docs_dir / "sitemap.xml").write_text(
        _render_sitemap(published), encoding="utf-8"
    )

    # Update home page latest posts section
    _update_home_page(docs_dir / "index.html", published)

    return {
        "total": len(all_posts),
        "published": len(published),
        "drafts": len(drafts),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate Markdown posts and generate the static blog."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory (defaults to repo root).",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate posts without writing generated files.",
    )
    args = parser.parse_args(argv)

    try:
        stats = build_blog(args.root, validate_only=args.validate_only)
    except BlogValidationError as exc:
        print("Blog validation failed:", file=sys.stderr)
        for err in exc.errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    action = "Validated" if args.validate_only else "Built"
    print(
        f"{action} blog: {stats['published']} published, "
        f"{stats['drafts']} draft(s) ({stats['total']} total)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
