# Blog Authoring Guide

Every blog post lives as a Markdown file in `content/blog/*.md` (excluding this `README.md`).

## Front matter format

```md
---
title: "Post title"
slug: "post-title"
description: "A short summary used on the blog index, RSS feed, and social cards."
date: 2026-09-13
status: draft
tags: [cloud, python]
coverImage: ""
---

Write your post in Markdown here. Start body sections with `##` headings.
```

### Validation rules

- `slug` — required for all posts (including drafts); must be lowercase, URL-safe (`a-z`, `0-9`, `-`), and unique across `content/blog/`.
- `status` — required; must be `draft` or `published`.
- `date` — `YYYY-MM-DD` format (required for `published` posts).
- `title`, `description`, `tags`, and Markdown body — all required and non-empty when `status: published`.
- `coverImage` — optional; must be an `http(s)://` URL or a site-relative path starting with `/` (for example, `/images/post-cover.png` stored in `docs/images/`).

Drafts are validated on every build so formatting mistakes are caught early, but they are never written to `docs/blog/`, `docs/index.html`, `docs/blog/rss.xml`, or `docs/sitemap.xml`.

## Local workflow

Validate posts without writing generated files:

```bash
python3 scripts/build_blog.py --validate-only
```

Generate the static blog locally:

```bash
python3 scripts/build_blog.py
```

Preview the site locally:

```bash
python3 -m http.server 8000 --directory docs
```

Run the generator test suite:

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

## Publishing via GitHub Actions

1. Create or edit a Markdown file in `content/blog/`.
2. Set `status: published` when ready to go live (or `status: draft` to unpublish — the generator removes stale post directories automatically).
3. Commit and push to `main`.
4. The `Build Blog` workflow in `.github/workflows/build-blog.yml` runs tests, validates all posts, generates `docs/blog/`, `docs/sitemap.xml`, and the latest-posts section in `docs/index.html`, and commits any changed generated output back to `main` for GitHub Pages to serve.
