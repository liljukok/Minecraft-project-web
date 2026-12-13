#!/usr/bin/env python3
"""Static site generator for the SMP plugin catalog.

Reads ../plugins/wiki/*.md, ../plugins/PLACEHOLDERS.md, ../plugins/CHANGELOG.md
and the jars in ../plugins/, then emits a dependency-free static site:
index (catalog), per-plugin pages, placeholder reference, changelog, and
copies of the jars in downloads/. No third-party libraries required.

Usage: python3 build.py
"""
from __future__ import annotations

import html
import re
import shutil
from pathlib import Path

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
PLUGINS = ROOT / "plugins"
if not PLUGINS.exists():
    # Workspace layout: <root>/Minecraft-project/plugins next to this repo.
    candidate = ROOT / "Minecraft-project" / "plugins"
    if candidate.exists():
        PLUGINS = candidate
WIKI = PLUGINS / "wiki"
DOWNLOADS = WEB / "downloads"
PAGES = WEB / "plugins"

SITE_NAME = "SMP Plugins"
SITE_TAGLINE = "Katalog plugin Purpur 26.3 buatan sendiri"
SITE_REPO = "https://github.com/liljukok/Minecraft-project-web"
SERVER = "Purpur 1.26.3"
JAVA = "Java 25"

# Display order + visual identity per plugin.
CATALOG = [
    ("PlaceholderCore", "core", "#a78bfa"),
    ("EconomyCore", "economy", "#f2c14e"),
    ("EcoShop", "economy", "#4ec9b0"),
    ("ScoreboardCore", "ui", "#ff8a65"),
    ("SpawnerCore", "gameplay", "#8bc34a"),
    ("MultiWorldCore", "world", "#4fa3ff"),
    ("RtpCore", "world", "#b07cff"),
    ("LobbyManagerCore", "protection", "#ff6b9d"),
    ("BannedCore", "protection", "#f2545b"),
    ("VerificationCore", "protection", "#7c9cff"),
    ("NpcCore", "gameplay", "#64d2ff"),
    ("SistemCore", "gameplay", "#00d68f"),
    ("TpaCore", "gameplay", "#38bdf8"),
    ("ToolCore", "gameplay", "#FFFF55"),
]

CATEGORY_LABEL = {
    "core": "Core",
    "economy": "Ekonomi",
    "ui": "Tampilan",
    "gameplay": "Gameplay",
    "world": "World",
    "protection": "Proteksi",
}

# ---------------------------------------------------------------------------
# Tiny Markdown renderer (only the subset used by the wiki files).
# ---------------------------------------------------------------------------

BLOCK_START = re.compile(r"^(#{1,6}\s|>|\||```|\s*[-*]\s+|\s*\d+\.\s+)")


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def inline(text: str) -> str:
    text = esc(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    return text


def _table(rows: list[str]) -> str:
    cells = [[c.strip() for c in row.strip().strip("|").split("|")] for row in rows]
    if len(cells) >= 2 and all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells[1]):
        head, body = cells[0], cells[2:]
    else:
        head, body = cells[0], cells[1:]
    out = ["<div class=\"table-wrap\"><table><thead><tr>"]
    out += [f"<th>{inline(c)}</th>" for c in head]
    out.append("</tr></thead><tbody>")
    for row in body:
        out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def md_blocks(lines: list[str]) -> str:
    out: list[str] = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        if line.lstrip().startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].lstrip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>" + esc("\n".join(buf)) + "</code></pre>")
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            i += 1
            continue
        if line.lstrip().startswith(">"):
            buf = []
            while i < n and lines[i].lstrip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append("<blockquote><p>" + inline(" ".join(buf).strip()) + "</p></blockquote>")
            continue
        if line.lstrip().startswith("|"):
            rows = []
            while i < n and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(_table(rows))
            continue
        list_match = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
        if list_match:
            ordered = list_match.group(2).endswith(".")
            indent = len(list_match.group(1))
            items = [list_match.group(3).strip()]
            i += 1
            while i < n:
                current = lines[i]
                matched = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", current)
                if (
                    matched
                    and len(matched.group(1)) == indent
                    and matched.group(2).endswith(".") == ordered
                ):
                    items.append(matched.group(3).strip())
                    i += 1
                    continue
                if (
                    current.strip()
                    and len(current) - len(current.lstrip(" ")) >= indent + 2
                    and not current.lstrip().startswith("```")
                ):
                    items[-1] += " " + current.strip()
                    i += 1
                    continue
                break
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>")
            continue
        buf = [line.strip()]
        i += 1
        while i < n and lines[i].strip() and not BLOCK_START.match(lines[i]):
            buf.append(lines[i].strip())
            i += 1
        out.append("<p>" + inline(" ".join(buf)) + "</p>")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Wiki parsing
# ---------------------------------------------------------------------------


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def parse_plugin(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()
    title = lines[0].lstrip("# ").strip()
    meta_line = next((l for l in lines if l.startswith("**Short**")), "")
    meta = re.search(
        r"\*\*Short\*\*:\s*([^·]+?)\s*·\s*\*\*Versi\*\*:\s*([^·]+?)\s*·\s*\*\*File\*\*:\s*`([^`]+)`",
        meta_line,
    )
    short = meta.group(1).strip() if meta else title[:3].upper()
    version_label = meta.group(2).strip() if meta else ""
    jar = meta.group(3).strip() if meta else ""

    # Everything after the metadata line, split into "## " sections.
    start = next(i for i, l in enumerate(lines) if l.startswith("**Short**"))
    tagline_lines = []
    body_start = start + 1
    for i in range(start + 1, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith("## "):
            body_start = i
            break
        if stripped.startswith(">"):
            tagline_lines.append(stripped.lstrip("> ").strip())
        elif tagline_lines and stripped:
            body_start = i
            break
    tagline = " ".join(tagline_lines).strip()

    sections: dict[str, list[str]] = {}
    current = None
    for line in lines[body_start:]:
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = []
        elif current is not None:
            sections[current].append(line)

    return {
        "name": title,
        "slug": slugify(title),
        "short": short,
        "version_label": version_label,
        "jar": jar,
        "tagline": tagline,
        "sections": sections,
    }


def jar_version(jar: str) -> str:
    m = re.search(r"-(\d+(?:\.\d+)+)\.jar$", jar)
    return m.group(1) if m else ""


def parse_deps(section_lines: list[str]) -> tuple[list[tuple[str, bool]], list[str]]:
    """Return (plugin deps [(name, optional)], other requirements)."""
    deps, others = [], []
    known = {name for name, _, _ in CATALOG}
    for line in section_lines:
        line = line.strip()
        if not line.startswith("-"):
            continue
        text = line.lstrip("- ").strip()
        optional = "opsional" in text.lower()
        found = re.findall(r"\*\*([^*]+)\*\*", text)
        plugin_names = [f for f in found if f in known]
        if plugin_names:
            for name in plugin_names:
                deps.append((name, optional))
        else:
            others.append(text)
    return deps, others


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
CSS_VERSION = "3"
JS_VERSION = "1"


def head(title: str, description: str, root: str) -> str:
    return f"""<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="website">
<meta name="theme-color" content="#0b0d10">
<link rel="icon" href="{root}assets/favicon.svg?v={CSS_VERSION}" type="image/svg+xml">
<link rel="stylesheet" href="{root}assets/style.css?v={CSS_VERSION}">
</head>"""


def header(root: str) -> str:
    return f"""<header class="topbar">
  <div class="wrap topbar-inner">
    <a class="brand" href="{root}index.html">
      <span class="brand-mark">SMP</span>
      <span class="brand-text">Plugins<span class="brand-dot">.</span></span>
    </a>
    <nav class="nav">
      <a href="{root}index.html">Katalog</a>
      <a href="{root}placeholders.html">Placeholder</a>
      <a href="{root}changelog.html">Changelog</a>
      <a class="nav-ext" href="{SITE_REPO}" target="_blank" rel="noopener">GitHub</a>
    </nav>
  </div>
</header>"""


def footer(root: str) -> str:
    return f"""<footer class="footer">
  <div class="wrap footer-inner">
    <div>
      <strong>{SITE_NAME}</strong> — {SITE_TAGLINE}.
      <br><span class="muted">{SERVER} · {JAVA}</span>
    </div>
    <div class="footer-links">
      <a href="{root}index.html">Katalog</a>
      <a href="{root}placeholders.html">Placeholder</a>
      <a href="{root}changelog.html">Changelog</a>
      <a href="{SITE_REPO}" target="_blank" rel="noopener">Repo situs</a>
    </div>
  </div>
</footer>
<script src="{root}assets/app.js?v={JS_VERSION}"></script>
</body>
</html>"""


def dep_chips(deps: list[tuple[str, bool]]) -> str:
    if not deps:
        return '<span class="chip chip-none">Standalone</span>'
    parts = []
    for name, optional in deps:
        cls = "chip chip-opt" if optional else "chip chip-req"
        label = f"{name}{' (opsional)' if optional else ''}"
        parts.append(f'<a class="{cls}" href="{slugify(name)}.html">{esc(label)}</a>')
    return "".join(parts)


# ---------------------------------------------------------------------------
# Index
# ---------------------------------------------------------------------------


def build_index(items: list[dict], reverse_deps: dict[str, list[str]]) -> str:
    total_bytes = sum(p["size"] for p in items)
    cards = []
    for p in items:
        deps = p["deps"]
        dep_names = [f"{d[0]} (opsional)" if d[1] else d[0] for d in deps]
        tags = "".join(
            f'<span class="tag">{esc(CATEGORY_LABEL[p["category"]])}</span>'
        )
        meta = f'<span class="pill">v{esc(p["version"])}</span>'
        req = (
            f'<p class="card-dep">Butuh: {", ".join(esc(d) for d in dep_names)}</p>'
            if dep_names
            else '<p class="card-dep">Tanpa dependensi plugin</p>'
        )
        cards.append(
            f"""<article class="card" style="--accent:{p['color']}" data-name="{esc(p['name'].lower())}" data-text="{esc((p['name'] + ' ' + p['tagline'] + ' ' + ' '.join(dep_names)).lower())}">
  <div class="card-top">
    <span class="code">{esc(p['short'])}</span>
    {meta}
  </div>
  <h3><a href="plugins/{p['slug']}.html">{esc(p['name'])}</a></h3>
  <p class="card-desc">{esc(p['tagline'])}</p>
  <div class="tags">{tags}</div>
  {req}
  <div class="card-actions">
    <a class="btn btn-primary" href="downloads/{esc(p['jar'])}" download>⤓ Install</a>
    <a class="btn btn-ghost" href="plugins/{p['slug']}.html">Lihat wiki →</a>
  </div>
</article>"""
        )

    return f"""{head(SITE_NAME + " — Katalog Plugin", SITE_TAGLINE + ". Unduh dan pasang plugin SMP: ekonomi, shop, scoreboard, spawner, multiworld, RTP, lobby, NPC, homes, ender chest, dan combat.", "")}
<body>
{header("")}
<main>
  <section class="hero">
    <div class="wrap">
      <p class="eyebrow">Purpur 26.3 · Java 25</p>
      <h1>Semua plugin SMP, satu halaman.</h1>
      <p class="hero-sub">Katalog resmi plugin server: ekonomi, shop, scoreboard, spawner, multiworld, RTP, proteksi lobby, NPC, homes, ender chest, dan combat. Klik <strong>Install</strong> untuk unduh jar — panduan lengkapnya ada di tiap halaman.</p>
      <div class="stats">
        <div class="stat"><span class="stat-num">{len(items)}</span><span class="stat-label">Plugin</span></div>
        <div class="stat"><span class="stat-num">{total_bytes / 1024:.0f} KB</span><span class="stat-label">Total jar</span></div>
        <div class="stat"><span class="stat-num">{SERVER}</span><span class="stat-label">Server</span></div>
        <div class="stat"><span class="stat-num">{JAVA}</span><span class="stat-label">Runtime</span></div>
      </div>
      <div class="search">
        <input id="catalog-search" type="search" placeholder="Cari plugin… (tekan /)" autocomplete="off" aria-label="Cari plugin">
        <span class="search-count" id="search-count">{len(items)} plugin</span>
      </div>
    </div>
  </section>

  <section class="wrap section" id="katalog">
    <div class="section-head">
      <h2>Katalog plugin</h2>
      <p>Klik <strong>Install</strong> untuk mengunduh jar, atau buka halaman plugin untuk daftar perintah dan config.</p>
    </div>
    <div class="grid" id="catalog-grid">
      {''.join(cards)}
    </div>
    <p class="empty" id="catalog-empty" hidden>Tidak ada plugin yang cocok dengan pencarian.</p>
  </section>

  <section class="wrap section" id="pasang">
    <div class="section-head">
      <h2>Cara memasang</h2>
      <p>Tiga langkah, tanpa build.</p>
    </div>
    <ol class="steps">
      <li><span class="step-num">1</span><div><strong>Unduh jar</strong><p>Klik tombol Install di kartu plugin, atau buka halaman pluginnya.</p></div></li>
      <li><span class="step-num">2</span><div><strong>Taruh di <code>plugins/</code></strong><p>Salin file jar ke folder <code>plugins/</code> milik server Purpur.</p></div></li>
      <li><span class="step-num">3</span><div><strong>Restart server</strong><p>Hentikan server dengan aman, nyalakan lagi, lalu cek console untuk pesan enable.</p></div></li>
    </ol>
    <div class="notice">
      <strong>Urutan pemasangan:</strong> pasang <a href="plugins/placeholdercore.html">PlaceholderCore</a> lebih dulu, lalu
      <a href="plugins/economycore.html">EconomyCore</a>, baru plugin lain yang membutuhkannya. Jangan pernah menaruh dua versi jar plugin yang sama sekaligus.
    </div>
  </section>

  <section class="wrap section" id="dependensi">
    <div class="section-head">
      <h2>Peta dependensi</h2>
      <p>Baris = plugin, panah = plugin lain yang membutuhkannya.</p>
    </div>
    <div class="deps">
      {''.join(f'''<div class="dep-row">
        <a class="dep-name" href="plugins/{slugify(name)}.html">{esc(name)}</a>
        <span class="dep-arrow">→</span>
        <span class="dep-targets">{', '.join(f'<a href="plugins/{slugify(d)}.html">{esc(d)}</a>' for d in reverse_deps[name]) if reverse_deps[name] else '<span class="muted">tidak dibutuhkan plugin lain</span>'}</span>
      </div>''' for name, _, _ in CATALOG)}
    </div>
  </section>
</main>
{footer("")}"""


# ---------------------------------------------------------------------------
# Plugin page
# ---------------------------------------------------------------------------


def build_plugin(p: dict, all_plugins: dict[str, dict]) -> str:
    deps_html = dep_chips(p["deps"])
    configs = []
    for line in p["sections"].get("File Config", []):
        m = re.search(r"`([^`]+)`", line)
        if m:
            configs.append(f'<code>{esc(m.group(1))}</code>')
    config_html = " ".join(configs) if configs else '<span class="muted">—</span>'

    req_items = "".join(f"<li>{inline(r)}</li>" for r in p["requirements"])

    note = ""
    if p["version_label"] and p["version"] and p["version_label"] != p["version"]:
        note = f'<p class="note">Halaman wiki menyebut <strong>{esc(p["version_label"])}</strong>. Jar yang dipakai di server: <strong>v{esc(p["version"])}</strong>.</p>'

    body_sections = []
    # Render every wiki section in file order. "Dependensi" and "Lapor Bug" are
    # handled separately (sidebar chips + help box), so skip only those two.
    for name, lines in p["sections"].items():
        if name in ("Dependensi", "Lapor Bug"):
            continue
        body_sections.append(
            f'<section class="doc-section"><h2>{esc(name)}</h2>{md_blocks(lines)}</section>'
        )

    others = [x for x in p["requirements"] if "Purpur" not in x and "Java" not in x]
    if others:
        body_sections.append(
            '<section class="doc-section"><h2>Catatan</h2><ul>'
            + "".join(f"<li>{inline(x)}</li>" for x in others)
            + "</ul></section>"
        )

    return f"""{head(p['name'] + " — " + SITE_NAME, p['tagline'], "../")}
<body>
{header("../")}
<main class="wrap plugin-page">
  <nav class="crumbs"><a href="../index.html">Katalog</a><span>/</span><span>{esc(p['name'])}</span></nav>

  <div class="plugin-hero" style="--accent:{p['color']}">
    <div class="plugin-title">
      <span class="code code-lg">{esc(p['short'])}</span>
      <div>
        <h1>{esc(p['name'])} <span class="pill">v{esc(p['version'])}</span></h1>
        <p>{esc(p['tagline'])}</p>
      </div>
    </div>
  </div>

  <div class="plugin-layout">
    <aside class="side">
      <div class="side-card">
        <a class="btn btn-primary btn-block" href="../downloads/{esc(p['jar'])}" download>⤓ Install / Unduh jar</a>
        <dl class="facts">
          <div><dt>File</dt><dd><code>{esc(p['jar'])}</code></dd></div>
          <div><dt>Ukuran</dt><dd>{p['size'] / 1024:.0f} KB</dd></div>
          <div><dt>Versi</dt><dd>v{esc(p['version'])}</dd></div>
          <div><dt>Kategori</dt><dd>{esc(CATEGORY_LABEL[p['category']])}</dd></div>
          <div><dt>Config</dt><dd>{config_html}</dd></div>
        </dl>
        {note}
        <h3>Dependensi</h3>
        <div class="chips">{deps_html}</div>
        {f'<h3>Kebutuhan</h3><ul class="plain small">{req_items}</ul>' if req_items else ''}
      </div>
      <div class="side-card side-install">
        <h3>Cara install</h3>
        <ol class="mini-steps">
          <li>Unduh jar di atas.</li>
          <li>Taruh di folder <code>plugins/</code>.</li>
          <li>Restart server Purpur.</li>
        </ol>
        <p class="muted small">Hapus versi lama jar plugin yang sama sebelum restart.</p>
      </div>
    </aside>

    <article class="doc">
      {''.join(body_sections)}
      <section class="doc-section">
        <h2>Butuh bantuan?</h2>
        <p>Catat versi plugin, langkah reproduksi, dan log error, lalu laporkan lewat channel project SMP.</p>
      </section>
    </article>
  </div>
</main>
{footer("../")}"""


# ---------------------------------------------------------------------------
# Doc pages (placeholders + changelog)
# ---------------------------------------------------------------------------


def doc_page(title: str, subtitle: str, body: str, searchable: bool = False) -> str:
    search = ""
    if searchable:
        search = """<div class="search"><input id="doc-search" type="search" placeholder="Cari placeholder, plugin, atau fungsi…" autocomplete="off" aria-label="Cari"><span class="search-count" id="doc-count"></span></div>"""
    return f"""{head(title + " — " + SITE_NAME, subtitle, "")}
<body>
{header("")}
<main class="wrap doc-page">
  <header class="doc-head">
    <p class="eyebrow">Referensi</p>
    <h1>{esc(title)}</h1>
    <p class="hero-sub">{esc(subtitle)}</p>
    {search}
  </header>
  <article class="doc doc-standalone">
    {body}
  </article>
</main>
{footer("")}"""


def build_placeholders() -> str:
    source = (PLUGINS / "PLACEHOLDERS.md").read_text(encoding="utf-8").splitlines()
    body = md_blocks(source[1:])
    return doc_page(
        "Placeholder",
        "Semua placeholder global yang bisa dipakai di scoreboard dan plugin lain. Format %identifier_param%.",
        body,
        searchable=True,
    )


def build_changelog() -> str:
    source = (PLUGINS / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()
    body = md_blocks(source[1:])
    return doc_page(
        "Changelog",
        "Riwayat versi, perbaikan bug, dan fitur baru tiap plugin.",
        body,
    )


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------


def main() -> None:
    PAGES.mkdir(parents=True, exist_ok=True)
    (WEB / "assets").mkdir(exist_ok=True)
    DOWNLOADS.mkdir(exist_ok=True)
    for stale in DOWNLOADS.glob("*.jar"):
        stale.unlink()

    parsed = {}
    for name, category, color in CATALOG:
        path = WIKI / f"{name}.md"
        data = parse_plugin(path)
        jar_path = PLUGINS / data["jar"]
        data["category"] = category
        data["color"] = color
        data["version"] = jar_version(data["jar"]) or data["version_label"]
        data["size"] = jar_path.stat().st_size if jar_path.exists() else 0
        data["deps"], data["requirements"] = parse_deps(data["sections"].get("Dependensi", []))
        parsed[name] = data

    reverse: dict[str, list[str]] = {name: [] for name, _, _ in CATALOG}
    for name, data in parsed.items():
        for dep, _optional in data["deps"]:
            reverse.setdefault(dep, []).append(name)

    ordered = [parsed[name] for name, _, _ in CATALOG]

    for p in ordered:
        (PAGES / f"{p['slug']}.html").write_text(build_plugin(p, parsed), encoding="utf-8")
        src = PLUGINS / p["jar"]
        if src.exists():
            shutil.copy2(src, DOWNLOADS / p["jar"])

    (WEB / "index.html").write_text(build_index(ordered, reverse), encoding="utf-8")
    (WEB / "placeholders.html").write_text(build_placeholders(), encoding="utf-8")
    (WEB / "changelog.html").write_text(build_changelog(), encoding="utf-8")
    (WEB / ".nojekyll").write_text("", encoding="utf-8")

    print(f"Built {len(ordered)} plugin pages + index + placeholders + changelog")
    print(f"Downloads: {len(list(DOWNLOADS.glob('*.jar')))} jar")


if __name__ == "__main__":
    main()
