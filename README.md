# ka1iht.github.io

Personal portfolio and static Markdown blog for **Thilak Jayachandran** — hosted on GitHub Pages at **[ka1iht.github.io](https://ka1iht.github.io/)**.

## Highlights

- **Static, zero-framework frontend** (`HTML`, `CSS`, vanilla `JS`) using **Geist + Geist Mono** and persistent **System / Light / Dark** theming.
- **Interactive Hero System Canvas** — pointer-reactive Canvas 2D topology (`LLM`, `RAG`, `CLOUD`, `K8S·IAC`, `AI / ML`, `DATA`) with glowing signal trails and click-to-filter integration with Selected Work.
- **Horizontal GitHub Projects Showcase** — scroll-snap carousel featuring public repositories from [github.com/ka1iht](https://github.com/ka1iht) with arrow/keyboard controls, progress bar, and custom geometric artwork.
- **Interactive Dev Toolkit Board** — 18 locally hosted official technology SVGs laid out as a hover-reactive laptop-sticker board with category filters, pointer scatter physics, a `$ stack --inspect` terminal readout, and `Re-splatter` shuffle.
- **Off the Clock** — football, motorsport, and gaming cards with official crests, Steam cover banners, and cursor-tracking brand spotlights.
- **Static Markdown Blog & CI Publishing** — zero-dependency Python 3 generator (`scripts/build_blog.py`) with strict front-matter validation, draft isolation, stale-route cleanup, Open Graph + `BlogPosting` JSON-LD metadata, RSS feed (`docs/blog/rss.xml`), sitemap (`docs/sitemap.xml`), and automated GitHub Actions builds on `main`.

## Repository Layout

```text
content/blog/                 # Markdown blog posts (drafts & published) + authoring guide
templates/                    # HTML templates for blog index and individual post pages
scripts/build_blog.py         # Zero-dependency Python 3 validator and static generator
tests/test_build_blog.py      # Unit tests for front matter, Markdown safety, feeds, and builds
.github/workflows/            # Automated blog validation, test, and build workflow
docs/                         # GitHub Pages site root
  index.html                  # Portfolio landing page (latest posts injected on build)
  style.css                   # Shared light/dark/system stylesheet for portfolio + blog
  script.js                   # Theme switcher, topology canvas, carousel, and interactive UI
  favicon.svg / favicon.png   # Terminal prompt favicon
  og-image.png                # 1200×630 Open Graph social share card
  assets/                     # Locally hosted official tech SVGs, crests, and game banners
  blog/                       # Generated public blog index, post pages, and RSS feed
  sitemap.xml                 # Generated XML sitemap
```

## Local Development

No package install or build toolchain is required — only **Python 3**.

Validate blog front matter without modifying generated files:

```bash
python3 scripts/build_blog.py --validate-only
```

Rebuild static blog pages, RSS, sitemap, and the home page latest-posts section:

```bash
python3 scripts/build_blog.py
```

Run the test suite:

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

Preview the site locally:

```bash
python3 -m http.server 8000 --directory docs
```

Then visit `http://localhost:8000/`.

## Writing & Publishing Blog Posts

See [content/blog/README.md](content/blog/README.md) for the full front-matter schema and authoring rules. Posts with `status: draft` stay in Git without leaking into `docs/blog/`, RSS, or the sitemap; switching a post to `status: published` and pushing to `main` triggers the `Build Blog` workflow to test, generate, and commit updated static pages automatically.
