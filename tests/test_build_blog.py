import json
import re
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts import build_blog as bb

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_workspace(tmp: Path) -> Path:
    """Copy real templates and docs/index.html into an isolated temp workspace."""
    shutil.copytree(REPO_ROOT / "templates", tmp / "templates")
    (tmp / "docs").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "docs" / "index.html", tmp / "docs" / "index.html")
    (tmp / "content" / "blog").mkdir(parents=True)
    return tmp


class TestBlogGenerator(unittest.TestCase):
    def test_markdown_rendering_and_safety(self) -> None:
        md = (
            "## Intro & Overview\n\n"
            "Hello **world** with *italic* and `inline_code` and `**not bold**`.\n\n"
            "Unsafe <script>alert(1)</script> and [bad](javascript:alert(1)) "
            "and [good](https://example.com).\n\n"
            "```python\nprint('hi <tag>')\n```\n\n"
            "> A quoted note.\n\n"
            "| Name | Role |\n"
            "| --- | --- |\n"
            "| A | B |\n"
        )
        rendered = bb.render_markdown(md)
        self.assertIn('<h2 id="intro-overview">Intro &amp; Overview</h2>', rendered)
        self.assertIn("<strong>world</strong>", rendered)
        self.assertIn("<em>italic</em>", rendered)
        self.assertIn("<code>inline_code</code>", rendered)
        self.assertIn("<code>**not bold**</code>", rendered)
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)
        self.assertNotIn("javascript:", rendered)
        self.assertIn('href="https://example.com" target="_blank" rel="noreferrer"', rendered)
        self.assertIn('<pre data-lang="python"><code class="language-python">', rendered)
        self.assertIn("<blockquote>", rendered)
        self.assertIn("<table>", rendered)

    def test_draft_never_leaks_and_unpublishing_cleans_stale_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = _make_workspace(Path(td))
            post_path = root / "content" / "blog" / "secret-draft.md"
            post_path.write_text(
                "---\n"
                'title: "Secret Draft"\n'
                'slug: "secret-draft"\n'
                'description: "Should never appear publicly."\n'
                "date: 2026-09-13\n"
                "status: published\n"
                "tags: [cloud]\n"
                'coverImage: ""\n'
                "---\n\n"
                "Public for a moment.\n",
                encoding="utf-8",
            )

            stats = bb.build_blog(root)
            self.assertEqual(stats, {"total": 1, "published": 1, "drafts": 0})
            self.assertTrue((root / "docs" / "blog" / "secret-draft" / "index.html").exists())

            # Now revert back to draft and rebuild.
            post_path.write_text(
                post_path.read_text(encoding="utf-8").replace(
                    "status: published", "status: draft"
                ),
                encoding="utf-8",
            )
            stats = bb.build_blog(root)
            self.assertEqual(stats, {"total": 1, "published": 0, "drafts": 1})
            self.assertFalse((root / "docs" / "blog" / "secret-draft").exists())

            blog_index = (root / "docs" / "blog" / "index.html").read_text(encoding="utf-8")
            home_index = (root / "docs" / "index.html").read_text(encoding="utf-8")
            rss_xml = (root / "docs" / "blog" / "rss.xml").read_text(encoding="utf-8")
            sitemap_xml = (root / "docs" / "sitemap.xml").read_text(encoding="utf-8")

            for output in (blog_index, home_index, rss_xml, sitemap_xml):
                self.assertNotIn("Secret Draft", output)
                self.assertNotIn("secret-draft", output)

            self.assertIn("<span data-post-count>00</span>", home_index)

    def test_published_posts_metadata_feeds_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = _make_workspace(Path(td))
            (root / "content" / "blog" / "older.md").write_text(
                "---\n"
                'title: "Older Post"\n'
                'slug: "older-post"\n'
                'description: "First published article."\n'
                "date: 2026-09-01\n"
                "status: published\n"
                "tags:\n"
                "  - python\n"
                "  - automation\n"
                'coverImage: "/favicon.png"\n'
                "---\n\n"
                "## Section one\n\nBody of older post.\n",
                encoding="utf-8",
            )
            (root / "content" / "blog" / "newer.md").write_text(
                "---\n"
                'title: "Newer Post"\n'
                'slug: "newer-post"\n'
                'description: "Second published article."\n'
                "date: 2026-09-14\n"
                "status: published # inline comment\n"
                "tags: [cloud, ai]\n"
                'coverImage: ""\n'
                "---\n\n"
                "Body of newer post.\n",
                encoding="utf-8",
            )

            stats = bb.build_blog(root)
            self.assertEqual(stats, {"total": 2, "published": 2, "drafts": 0})

            # Verify newest-first order on index
            blog_index = (root / "docs" / "blog" / "index.html").read_text(encoding="utf-8")
            self.assertLess(blog_index.index("Newer Post"), blog_index.index("Older Post"))

            # Verify JSON-LD and OG metadata on post with cover image
            older_html = (root / "docs" / "blog" / "older-post" / "index.html").read_text(
                encoding="utf-8"
            )
            self.assertNotIn("{{", blog_index)
            self.assertNotIn("{{", older_html)
            self.assertIn('<h2 id="section-one">Section one</h2>', older_html)
            self.assertIn("<p>Body of older post.</p>", older_html)
            self.assertIn('data-theme-value="system"', older_html)
            self.assertIn('data-theme-value="light"', older_html)
            self.assertIn('data-theme-value="dark"', older_html)
            self.assertIn('<meta property="og:type" content="article">', older_html)
            self.assertIn(
                '<meta property="og:image" content="https://ka1iht.github.io/favicon.png">',
                older_html,
            )
            self.assertIn('<meta name="twitter:card" content="summary_large_image">', older_html)
            self.assertIn('href="../newer-post/"', older_html)

            ld_match = re.search(
                r'<script type="application/ld\+json">\s*(.*?)\s*</script>',
                older_html,
                re.S,
            )
            self.assertIsNotNone(ld_match)
            ld_data = json.loads(ld_match.group(1))
            self.assertEqual(ld_data["@type"], "BlogPosting")
            self.assertEqual(ld_data["headline"], "Older Post")
            self.assertEqual(ld_data["image"], "https://ka1iht.github.io/favicon.png")

            # Verify home page updated with count & posts
            home_html = (root / "docs" / "index.html").read_text(encoding="utf-8")
            self.assertIn("<span data-post-count>02</span>", home_html)
            self.assertIn('href="blog/newer-post/"', home_html)

            # Verify valid RSS and Sitemap XML
            rss_root = ET.fromstring(
                (root / "docs" / "blog" / "rss.xml").read_text(encoding="utf-8")
            )
            items = rss_root.findall("./channel/item")
            self.assertEqual(len(items), 2)
            self.assertEqual(items[0].findtext("title"), "Newer Post")

            sitemap_root = ET.fromstring(
                (root / "docs" / "sitemap.xml").read_text(encoding="utf-8")
            )
            locs = [
                el.text
                for el in sitemap_root.findall(
                    "{http://www.sitemaps.org/schemas/sitemap/0.9}url/"
                    "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
                )
            ]
            self.assertEqual(
                locs,
                [
                    "https://ka1iht.github.io/",
                    "https://ka1iht.github.io/blog/",
                    "https://ka1iht.github.io/blog/newer-post/",
                    "https://ka1iht.github.io/blog/older-post/",
                ],
            )

            # Verify deterministic / idempotent rebuild
            snapshot_1 = {
                str(p.relative_to(root / "docs")): p.read_bytes()
                for p in sorted((root / "docs").rglob("*"))
                if p.is_file()
            }
            bb.build_blog(root)
            snapshot_2 = {
                str(p.relative_to(root / "docs")): p.read_bytes()
                for p in sorted((root / "docs").rglob("*"))
                if p.is_file()
            }
            self.assertEqual(snapshot_1, snapshot_2)

    def test_validation_rejects_malformed_and_duplicate_posts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = _make_workspace(Path(td))
            (root / "content" / "blog" / "a.md").write_text(
                "---\n"
                'title: "One"\n'
                'slug: "dup-slug"\n'
                'description: "First"\n'
                "date: 2026-09-10\n"
                "status: draft\n"
                "tags: [cloud]\n"
                "---\n\nBody.\n",
                encoding="utf-8",
            )
            (root / "content" / "blog" / "b.md").write_text(
                "---\n"
                'title: ""\n'
                'slug: "dup-slug"\n'
                'description: ""\n'
                "date: 2026-02-30\n"
                "status: published\n"
                "tags: []\n"
                'coverImage: "javascript:alert(1)"\n'
                "---\n",
                encoding="utf-8",
            )

            with self.assertRaises(bb.BlogValidationError) as ctx:
                bb.build_blog(root)

            joined = "\n".join(ctx.exception.errors)
            self.assertIn("duplicate slug", joined)
            self.assertIn("not a valid calendar date", joined)
            self.assertIn("requires a non-empty 'title'", joined)
            self.assertIn("requires a non-empty 'description'", joined)
            self.assertIn("requires at least one tag", joined)
            self.assertIn("requires a non-empty Markdown body", joined)
            self.assertIn("coverImage", joined)
            # Validation failure must not create docs/blog
            self.assertFalse((root / "docs" / "blog").exists())

    def test_repo_content_validates_cleanly(self) -> None:
        stats = bb.build_blog(REPO_ROOT, validate_only=True)
        self.assertGreaterEqual(stats["total"], 1)


if __name__ == "__main__":
    unittest.main()
