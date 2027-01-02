#!/usr/bin/env python3
"""Convertit un fichier HTML en Markdown en isolant <pre class="code-block"> en ```."""

from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup, Comment, NavigableString, Tag


CODE_BLOCK_PATTERN = re.compile(
    r'<pre\b[^>]*\bclass=["\'][^"\']*\bcode-block\b[^"\']*["\'][^>]*>(.*?)</pre>',
    re.IGNORECASE | re.DOTALL,
)

HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
BLOCK_CONTAINERS = {
    "div",
    "section",
    "article",
    "main",
    "body",
    "html",
    "header",
    "footer",
    "nav",
    "aside",
}


def repair_broken_html(raw_html: str) -> str:
    """Corrige les fermetures croisées fréquentes avant extraction/parsing."""
    # 1. Fermeture croisée de titres (ex: <h4>Sans oublier :</h5>)
    cleaned = re.sub(
        r"<(h[1-6])(\b[^>]*)>(.*?)</h[1-6]>",
        r"<\1\2>\3</\1>",
        raw_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    # 2. Supprime les </pre> orphelines consécutives (ex: doublon après smbd)
    cleaned = re.sub(r"(</pre>\s*){2,}", "</pre>\n", cleaned, flags=re.IGNORECASE)
    return cleaned


def extract_code_blocks(raw_html: str) -> tuple[str, list[str]]:
    """Extrait les blocs <pre class="code-block"> et les remplace par des marqueurs."""
    blocks: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        inner = match.group(1)
        inner = re.sub(r"<br\s*/?>", "\n", inner, flags=re.IGNORECASE)
        inner = re.sub(r"</?code[^>]*>", "", inner, flags=re.IGNORECASE)
        text = html.unescape(inner).strip("\r\n")
        token = f"@@SOUND_CORK_CODE_{len(blocks)}@@"
        blocks.append(f"```\n{text}\n```")
        return f"\n{token}\n"

    cleaned = CODE_BLOCK_PATTERN.sub(_replace, raw_html)
    cleaned = re.sub(r"</pre>\s*", "", cleaned, flags=re.IGNORECASE)
    return cleaned, blocks


def normalize_list_nesting(root: Tag) -> None:
    """Répare les <ul>/<ol> placés directement dans un <ul>/<ol> (hors <li>)."""
    for lst in root.find_all(["ul", "ol"]):
        if not isinstance(lst, Tag):
            continue
        last_li: Tag | None = None
        for child in list(lst.children):
            if isinstance(child, Tag) and child.name and child.name.lower() == "li":
                last_li = child
            elif isinstance(child, Tag) and child.name and child.name.lower() in ("ul", "ol"):
                if last_li is not None:
                    last_li.append(child.extract())


def list_to_md(tag: Tag, indent: int = 0) -> str:
    """Convertit <ul> / <ol> en Markdown multi-lignes avec indentation."""
    lines: list[str] = []
    ordered = tag.name.lower() == "ol"
    idx = 1

    for child in tag.children:
        if not isinstance(child, Tag) or child.name.lower() != "li":
            continue

        prefix = f"{idx}. " if ordered else "- "
        idx += 1
        pad = "  " * indent

        inline_parts: list[str] = []
        sub_blocks: list[str] = []

        for sub in child.children:
            if isinstance(sub, Comment):
                continue
            if isinstance(sub, Tag) and sub.name.lower() in ("ul", "ol"):
                sub_blocks.append(list_to_md(sub, indent + 1))
            elif isinstance(sub, Tag) and sub.name.lower() in HEADING_TAGS:
                sub_blocks.append(node_to_md(sub).strip())
            else:
                rendered = node_to_md(sub)
                if "@@SOUND_CORK_CODE_" in rendered:
                    sub_blocks.append(rendered.strip())
                else:
                    inline_parts.append(rendered)

        text = re.sub(r"[ \t\r\n]+", " ", "".join(inline_parts)).strip()
        lines.append(f"{pad}{prefix}{text}".rstrip())

        for blk in sub_blocks:
            if blk:
                lines.append(blk)

    return "\n".join(lines)


def node_to_md(node: object) -> str:
    """Convertit récursivement un nœud BeautifulSoup en Markdown."""
    # Ignore explicitement les commentaires HTML (<!-- ... -->)
    if isinstance(node, Comment):
        return ""

    if isinstance(node, NavigableString):
        text = str(node)
        if "@@SOUND_CORK_CODE_" in text:
            return text
        if not text.strip():
            return " " if ("\n" in text or "\t" in text) else ""
        return re.sub(r"\s+", " ", text)

    if not isinstance(node, Tag):
        return ""

    name = node.name.lower()

    if name in ("script", "style", "head", "meta", "link", "noscript"):
        return ""

    if name in HEADING_TAGS:
        level = int(name[1])
        # Extrait uniquement le texte du titre (évite qu'une liste aspirée s'y colle)
        title_parts: list[str] = []
        nested_lists: list[str] = []
        for child in node.children:
            if isinstance(child, Comment):
                continue
            if isinstance(child, Tag) and child.name.lower() in ("ul", "ol"):
                nested_lists.append(list_to_md(child, indent=0))
            else:
                title_parts.append(node_to_md(child))
        title = re.sub(r"\s+", " ", "".join(title_parts)).strip()
        out = f"\n\n{'#' * level} {title}\n\n"
        for nl in nested_lists:
            if nl:
                out += nl + "\n\n"
        return out

    if name == "hr":
        return "\n\n---\n\n"

    if name == "br":
        return "  \n"

    if name in ("ul", "ol"):
        return "\n\n" + list_to_md(node, indent=0) + "\n\n"

    if name == "p":
        content = re.sub(r"\s+", " ", "".join(node_to_md(c) for c in node.children)).strip()
        return f"\n\n{content}\n\n" if content else ""

    if name in ("strong", "b"):
        content = re.sub(r"\s+", " ", "".join(node_to_md(c) for c in node.children)).strip()
        return f"**{content}**" if content else ""

    if name in ("em", "i"):
        content = re.sub(r"\s+", " ", "".join(node_to_md(c) for c in node.children)).strip()
        return f"*{content}*" if content else ""

    if name == "u":
        content = re.sub(r"\s+", " ", "".join(node_to_md(c) for c in node.children)).strip()
        return f"<u>{content}</u>" if content else ""

    if name == "code":
        content = html.unescape(node.get_text())
        tick = "``" if "`" in content else "`"
        return f"{tick}{content}{tick}"

    if name == "a":
        href = (node.get("href") or "").strip()
        label = re.sub(r"\s+", " ", "".join(node_to_md(c) for c in node.children)).strip() or href
        return f"[{label}]({href})" if href else label

    if name in BLOCK_CONTAINERS:
        return "\n\n" + "".join(node_to_md(c) for c in node.children) + "\n\n"

    return "".join(node_to_md(c) for c in node.children)


def convert_html_to_markdown(raw_html: str) -> str:
    """Pipeline complet avec réparation HTML, extraction code-block et imbrication."""
    repaired = repair_broken_html(raw_html)
    html_without_code, code_blocks = extract_code_blocks(repaired)

    # html.parser gère souvent mieux les fermetures tordues de titres que lxml
    soup = BeautifulSoup(html_without_code, "html.parser")
    root = soup.body if soup.body else soup
    normalize_list_nesting(root)

    md = "".join(node_to_md(child) for child in root.children)

    md = md.replace("\r\n", "\n")
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)

    for idx, block in enumerate(code_blocks):
        token = f"@@SOUND_CORK_CODE_{idx}@@"
        md = re.sub(rf"[ \t]*{re.escape(token)}[ \t]*", f"\n\n{block}\n\n", md)

    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convertit un fichier HTML en Markdown (blocs <pre class='code-block'> -> ```)."
    )
    parser.add_argument("input_html", type=Path, help="Fichier HTML source")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Fichier Markdown de sortie (défaut: <input>.md)",
    )
    args = parser.parse_args()

    if not args.input_html.is_file():
        print(f"Erreur : fichier introuvable : {args.input_html}", file=sys.stderr)
        return 1

    output_path = args.output or args.input_html.with_suffix(".md")
    raw_html = args.input_html.read_text(encoding="utf-8", errors="replace")
    markdown = convert_html_to_markdown(raw_html)
    output_path.write_text(markdown, encoding="utf-8")
    print(f"OK : {output_path} ({markdown.count('```') // 2} blocs de code convertis).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())