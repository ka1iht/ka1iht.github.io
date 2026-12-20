---
title: "Why I built a static blog in Markdown and Git"
slug: "why-i-built-a-static-blog"
description: "Notes on keeping personal writing fast, portable, and version-controlled alongside a static GitHub Pages portfolio."
date: 2026-09-13
status: draft
tags: [cloud, python, web]
coverImage: ""
---

Most personal engineering blogs do not need a database, an ORM, or a runtime server. Keeping posts as plain Markdown files in Git means every edit is versioned, diffable, and easy to move anywhere later.

## Design goals

- **Static by default:** every published post compiles to plain HTML under `docs/blog/<slug>/index.html` so it loads instantly and works without client-side JavaScript.
- **Draft safety:** posts with `status: draft` stay in Git without leaking into the public index, RSS feed, or sitemap.
- **Theme consistency:** blog pages share the exact same stylesheet and System/Light/Dark preference as the portfolio.

## How publishing works

When a draft is ready, switch `status: draft` to `status: published` and push to `main`:

```yaml
status: published
```

GitHub Actions validates front matter, runs the test suite, rebuilds `docs/blog/`, updates the latest-posts section on the home page, and commits only the generated output.

> Keep the publishing pipeline boring so writing stays the main focus.
