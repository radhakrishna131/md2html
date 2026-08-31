#!/usr/bin/env python3
"""
markdown_to_html.py
====================

A lightweight, dependency-free Markdown-to-HTML converter.

This module implements a practical subset of Markdown using only the
Python standard library (``re``, ``html``, ``argparse``, ``sys``, and
``dataclasses``). No third-party packages are imported or required.

Supported syntax
-----------------
* Headings            -- ``# H1`` through ``###### H6``
* Paragraphs          -- plain text separated by blank lines
* Bold                -- ``**bold**``
* Italic              -- ``*italic*``
* Inline code         -- `` `code` ``
* Fenced code blocks  -- ```` ``` ```` with an optional language hint
* Unordered lists     -- ``-``, ``*`` or ``+`` markers
* Ordered lists       -- ``1.``, ``2.`` ... markers (custom start honored)
* Links               -- ``[text](url)``
* Images              -- ``![alt text](url)``
* Blockquotes         -- ``> quoted text`` (including multi-paragraph quotes)
* Horizontal rules    -- ``---``, ``***``, ``___`` (spaced variants too)

Design overview
----------------
Conversion happens in two passes, the same way most Markdown processors
are structured:

1. **Block-level parsing** (:func:`parse_blocks`) walks the document line
   by line and groups lines into structural :class:`Block` objects --
   headings, paragraphs, lists, code blocks, blockquotes, and horizontal
   rules.
2. **Rendering** (:func:`render_block` / :func:`render_inline`) turns
   each :class:`Block` into an HTML string. Inline formatting (bold,
   italic, inline code, links, images) is handled by
   :func:`render_inline`, which every text-bearing block renderer calls.

All user-supplied text is escaped with :func:`html.escape` before any
HTML tags are generated, so the converter never emits unescaped angle
brackets, quotes, or ampersands taken directly from the source document.

The parser is intentionally forgiving: Markdown that does not match a
recognized pattern (an unclosed code fence, an unmatched ``**``, a
malformed link, and so on) falls back to plain, escaped text instead of
raising an exception. See ``README.md`` for the full feature list and
known limitations.

Command-line usage
-------------------
    python markdown_to_html.py input.md output.html
    python markdown_to_html.py input.md            # prints HTML to stdout
    cat input.md | python markdown_to_html.py       # reads from stdin
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from dataclasses import dataclass, field

__all__ = [
    "Block",
    "convert_markdown_to_html",
    "parse_blocks",
    "render_block",
    "render_inline",
    "wrap_html_document",
    "main",
]


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Block:
    """
    A single block-level Markdown element.

    Only the fields relevant to ``type`` are populated by the parser; the
    rest keep their defaults. Splitting "single text" content (``text``)
    from "multiple lines" content (``lines``) keeps every renderer free of
    ``isinstance``/``Union`` juggling.

    Attributes:
        type: One of "heading", "paragraph", "code", "hr", "blockquote",
            "ulist", or "olist".
        text: Raw (unescaped) text for headings and paragraphs.
        lines: Raw (unescaped) lines for code blocks, blockquotes, and
            list items (one entry per line/item).
        level: Heading level, 1-6. Unused by other block types.
        lang: Fenced code block language hint (e.g. "python"). Empty if
            none was given.
        start: Starting number for an ordered list. Defaults to 1.
    """

    type: str
    text: str = ""
    lines: list[str] = field(default_factory=list)
    level: int = 0
    lang: str = ""
    start: int = 1


# ---------------------------------------------------------------------------
# Regular expressions
#
# Patterns are compiled once at import time so repeated parser/renderer
# calls never pay recompilation cost. Every pattern below is designed to
# be matched against an already-*stripped* line (leading/trailing
# whitespace removed) unless noted otherwise.
# ---------------------------------------------------------------------------

#: A fenced code block delimiter: ``` ``` ``` or ``` ```python ```.
FENCE_RE = re.compile(r"^```(\S*)\s*$")

#: A horizontal rule: 3+ repeats of the same -, * or _ character,
#: optionally separated by spaces (e.g. "---", "* * *", "___").
HR_RE = re.compile(r"^([-*_])(?:\s*\1){2,}$")

#: An ATX heading: "#" through "######", followed by a space and text.
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")

#: Optional closing hashes on a heading, e.g. "Title ##" -> "Title".
TRAILING_HASHES_RE = re.compile(r"\s+#+\s*$")

#: A leading blockquote marker ("> ", ">   ", or bare ">").
BLOCKQUOTE_MARKER_RE = re.compile(r"^>\s*")

#: A single unordered list item: "-", "*" or "+" followed by a space.
UL_ITEM_RE = re.compile(r"^[-*+]\s+(.*)$")

#: A single ordered list item: one or more digits, a dot, then a space.
OL_ITEM_RE = re.compile(r"^(\d+)\.\s+(.*)$")

#: An inline code span: `code`.
INLINE_CODE_RE = re.compile(r"`([^`]+?)`")

#: A Markdown image: ![alt text](url).
IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^()]*)\)")

#: A Markdown link: [link text](url).
LINK_RE = re.compile(r"\[([^\]]*)\]\(([^()]*)\)")

#: Bold text: **bold**. Must be substituted before ITALIC_RE.
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")

#: Italic text: *italic*. Must be substituted after BOLD_RE.
ITALIC_RE = re.compile(r"\*(.+?)\*")

#: Placeholder used to shield inline code spans from later substitutions.
#: \x00 (NUL) is used because it can never legitimately appear in
#: Markdown source text, so it cannot collide with real content.
_CODE_PLACEHOLDER = "\x00CODE{}\x00"
_CODE_PLACEHOLDER_RE = re.compile(r"\x00CODE(\d+)\x00")


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def convert_markdown_to_html(markdown_text: str) -> str:
    """
    Convert a full Markdown document into an HTML fragment.

    Args:
        markdown_text: The raw Markdown source, as a single string. Any
            mix of "\\n", "\\r\\n", or "\\r" line endings is accepted.

    Returns:
        A string of HTML, one top-level element per line, with no
        surrounding ``<html>``/``<body>`` wrapper (see
        :func:`wrap_html_document` for that). Returns an empty string for
        empty or whitespace-only input.
    """
    lines = markdown_text.splitlines()
    blocks = parse_blocks(lines)
    rendered_blocks = (render_block(block) for block in blocks)
    return "\n".join(part for part in rendered_blocks if part)


# ---------------------------------------------------------------------------
# Block-level parsing
# ---------------------------------------------------------------------------

def parse_blocks(lines: list[str]) -> list[Block]:
    """
    Group raw source lines into a list of block-level Blocks.

    This is a single left-to-right scan (no recursion, no backtracking
    across lines) that classifies each line by the first pattern it
    matches, in this priority order: fenced code block, horizontal rule,
    heading, blockquote, unordered list, ordered list, and finally
    paragraph. Consecutive lines of the same kind (list items,
    blockquote lines, code lines) are merged into a single Block.

    Args:
        lines: The document split into individual lines (no line-ending
            characters), as produced by ``str.splitlines()``.

    Returns:
        The document's block structure, in source order.
    """
    blocks: list[Block] = []
    i = 0
    total = len(lines)

    while i < total:
        raw_line = lines[i]
        stripped = raw_line.strip()

        if stripped == "":
            i += 1
            continue

        fence_match = FENCE_RE.match(stripped)
        if fence_match:
            lang = fence_match.group(1)
            i += 1
            code_lines: list[str] = []
            while i < total and not FENCE_RE.match(lines[i].strip()):
                code_lines.append(lines[i])
                i += 1
            if i < total:
                i += 1  # consume the closing fence
            blocks.append(Block(type="code", lines=code_lines, lang=lang))
            continue

        if HR_RE.match(stripped):
            blocks.append(Block(type="hr"))
            i += 1
            continue

        heading_match = HEADING_RE.match(stripped)
        if heading_match:
            level = len(heading_match.group(1))
            text = TRAILING_HASHES_RE.sub("", heading_match.group(2)).strip()
            blocks.append(Block(type="heading", text=text, level=level))
            i += 1
            continue

        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < total and lines[i].strip().startswith(">"):
                quote_lines.append(
                    BLOCKQUOTE_MARKER_RE.sub("", lines[i].strip())
                )
                i += 1
            blocks.append(Block(type="blockquote", lines=quote_lines))
            continue

        if UL_ITEM_RE.match(stripped):
            ul_items: list[str] = []
            while i < total:
                match = UL_ITEM_RE.match(lines[i].strip())
                if not match:
                    break
                ul_items.append(match.group(1))
                i += 1
            blocks.append(Block(type="ulist", lines=ul_items))
            continue

        ol_match = OL_ITEM_RE.match(stripped)
        if ol_match:
            ol_items: list[str] = []
            start_number = int(ol_match.group(1))
            while i < total:
                match = OL_ITEM_RE.match(lines[i].strip())
                if not match:
                    break
                ol_items.append(match.group(2))
                i += 1
            blocks.append(
                Block(type="olist", lines=ol_items, start=start_number)
            )
            continue

        # Fallback: paragraph. Collect lines until a blank line, or a
        # line that looks like the start of a different block type
        # (most block types may "interrupt" a paragraph with no blank
        # line in between -- this mirrors common Markdown behavior).
        paragraph_lines = [stripped]
        i += 1
        while (
            i < total
            and lines[i].strip() != ""
            and not _looks_like_new_block(lines[i])
        ):
            paragraph_lines.append(lines[i].strip())
            i += 1
        blocks.append(
            Block(type="paragraph", text=" ".join(paragraph_lines))
        )

    return blocks


def _looks_like_new_block(line: str) -> bool:
    """Return True if `line` would start a new block (ends a paragraph)."""
    stripped = line.strip()
    if stripped == "":
        return True
    return bool(
        FENCE_RE.match(stripped)
        or HR_RE.match(stripped)
        or HEADING_RE.match(stripped)
        or stripped.startswith(">")
        or UL_ITEM_RE.match(stripped)
        or OL_ITEM_RE.match(stripped)
    )


# ---------------------------------------------------------------------------
# Block-level rendering
# ---------------------------------------------------------------------------

def render_block(block: Block) -> str:
    """Render a single Block to its HTML representation."""
    if block.type == "heading":
        return _render_heading(block)
    if block.type == "paragraph":
        return _render_paragraph(block)
    if block.type == "code":
        return _render_code_block(block)
    if block.type == "hr":
        return _render_horizontal_rule(block)
    if block.type == "blockquote":
        return _render_blockquote(block)
    if block.type == "ulist":
        return _render_unordered_list(block)
    if block.type == "olist":
        return _render_ordered_list(block)
    return ""  # Unknown block type: skip gracefully rather than raising.


def _render_heading(block: Block) -> str:
    """Render a heading block as <h1> through <h6>."""
    level = min(max(block.level, 1), 6)
    return f"<h{level}>{render_inline(block.text)}</h{level}>"


def _render_paragraph(block: Block) -> str:
    """Render a paragraph block as <p>...</p>; blank paragraphs vanish."""
    text = block.text.strip()
    if not text:
        return ""
    return f"<p>{render_inline(text)}</p>"


def _render_code_block(block: Block) -> str:
    """Render a fenced code block, preserving whitespace exactly."""
    code_text = "\n".join(block.lines)
    escaped = html.escape(code_text)
    if block.lang:
        safe_lang = html.escape(block.lang, quote=True)
        return (
            f'<pre><code class="language-{safe_lang}">'
            f"{escaped}</code></pre>"
        )
    return f"<pre><code>{escaped}</code></pre>"


def _render_horizontal_rule(block: Block) -> str:
    """Render a horizontal rule block as <hr>."""
    return "<hr>"


def _render_blockquote(block: Block) -> str:
    """
    Render a blockquote block.

    Blank lines *inside* the quote start a new <p>, so a single Block
    can render as a multi-paragraph blockquote.
    """
    paragraphs: list[str] = []
    current: list[str] = []
    for line in block.lines:
        if line.strip() == "":
            if current:
                paragraphs.append(" ".join(current))
                current = []
        else:
            current.append(line.strip())
    if current:
        paragraphs.append(" ".join(current))

    if not paragraphs:
        return "<blockquote></blockquote>"
    inner = "".join(f"<p>{render_inline(p)}</p>" for p in paragraphs)
    return f"<blockquote>{inner}</blockquote>"


def _render_unordered_list(block: Block) -> str:
    """Render an unordered list block as <ul><li>...</li></ul>."""
    items = "".join(
        f"<li>{render_inline(item)}</li>" for item in block.lines
    )
    return f"<ul>{items}</ul>"


def _render_ordered_list(block: Block) -> str:
    """Render an ordered list, honoring a non-default start number."""
    items = "".join(
        f"<li>{render_inline(item)}</li>" for item in block.lines
    )
    if block.start != 1:
        return f'<ol start="{block.start}">{items}</ol>'
    return f"<ol>{items}</ol>"


# ---------------------------------------------------------------------------
# Inline-level rendering
# ---------------------------------------------------------------------------

def render_inline(text: str) -> str:
    """
    Render inline Markdown spans within a single piece of text.

    Processing order matters and is deliberate:

    1. Escape HTML special characters first, so nothing the *source
       document* contains is later mistaken for a real tag.
    2. Pull out inline code spans and replace them with placeholders, so
       their contents are immune to every later step (bold/italic marks
       inside `` `code` `` must stay literal).
    3. Replace images, then links (images use the same ``[]()`` shape
       prefixed with ``!``, so they must run first or a link pattern
       would swallow the image syntax).
    4. Replace bold (``**``), then italic (``*``) -- bold first so a
       ``**word**`` pair is not misread as two italic spans.
    5. Restore the code spans stashed in step 2.

    Because steps 3-4 operate on the *whole* string, formatting nested
    inside link/image text (e.g. ``[**bold**](url)``) is resolved
    correctly as a side effect of this ordering.

    Args:
        text: Raw (unescaped) inline text, e.g. a paragraph's content.

    Returns:
        HTML-safe text with inline Markdown converted to tags.
    """
    text = html.escape(text)

    code_spans: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        code_spans.append(match.group(1))
        return _CODE_PLACEHOLDER.format(len(code_spans) - 1)

    text = INLINE_CODE_RE.sub(_stash_code, text)
    text = IMAGE_RE.sub(_render_image, text)
    text = LINK_RE.sub(_render_link, text)
    text = BOLD_RE.sub(r"<strong>\1</strong>", text)
    text = ITALIC_RE.sub(r"<em>\1</em>", text)

    def _restore_code(match: re.Match[str]) -> str:
        index = int(match.group(1))
        return f"<code>{code_spans[index]}</code>"

    return _CODE_PLACEHOLDER_RE.sub(_restore_code, text)


def _render_image(match: re.Match[str]) -> str:
    """Render one ``![alt](url)`` regex match as an <img> tag."""
    alt_text, url = match.group(1), match.group(2).strip()
    return f'<img src="{url}" alt="{alt_text}">'


def _render_link(match: re.Match[str]) -> str:
    """Render one ``[text](url)`` regex match as an <a> tag."""
    link_text, url = match.group(1), match.group(2).strip()
    if not link_text:
        link_text = url
    return f'<a href="{url}">{link_text}</a>'


# ---------------------------------------------------------------------------
# Full-document wrapping
# ---------------------------------------------------------------------------

def wrap_html_document(body: str, title: str = "Document") -> str:
    """
    Wrap an HTML fragment in a complete, valid, minimal HTML5 document.

    Args:
        body: The HTML fragment to place inside <body> (as returned by
            convert_markdown_to_html).
        title: Text for the <title> element. HTML-escaped automatically.

    Returns:
        A full HTML5 document as a string, ready to write to a file.
    """
    safe_title = html.escape(title)
    style = (
        "body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',"
        "Helvetica,Arial,sans-serif;line-height:1.6;max-width:800px;"
        "margin:2rem auto;padding:0 1rem;color:#24292f}"
        "pre{background:#f6f8fa;padding:1rem;overflow-x:auto;"
        "border-radius:6px}"
        "code{background:#f6f8fa;padding:.2em .4em;border-radius:4px;"
        "font-family:SFMono-Regular,Consolas,'Liberation Mono',Menlo,"
        "monospace}"
        "pre code{background:none;padding:0}"
        "blockquote{border-left:4px solid #d0d7de;margin:0;"
        "padding-left:1rem;color:#57606a}"
        "img{max-width:100%}"
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '    <meta charset="UTF-8">\n'
        '    <meta name="viewport" '
        'content="width=device-width, initial-scale=1.0">\n'
        f"    <title>{safe_title}</title>\n"
        f"    <style>{style}</style>\n"
        "</head>\n"
        "<body>\n"
        f"{body}\n"
        "</body>\n"
        "</html>"
    )


# ---------------------------------------------------------------------------
# Command-line interface
# ---------------------------------------------------------------------------

def read_source(path: str | None) -> str:
    """
    Read Markdown source text from a file, or from stdin if path is None.

    Args:
        path: Path to a Markdown file, or None to read from stdin.

    Returns:
        The full text that was read.

    Raises:
        OSError: If the file cannot be opened or read.
    """
    if path is None:
        return sys.stdin.read()
    with open(path, "r", encoding="utf-8") as file:
        return file.read()


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser for this tool."""
    parser = argparse.ArgumentParser(
        prog="markdown_to_html.py",
        description=(
            "Convert a Markdown file to HTML using only the Python "
            "standard library."
        ),
    )
    parser.add_argument(
        "input",
        nargs="?",
        default=None,
        help="Path to the input Markdown file. Reads stdin if omitted.",
    )
    parser.add_argument(
        "output",
        nargs="?",
        default=None,
        help="Path to write the output HTML file. Prints to stdout if "
        "omitted.",
    )
    parser.add_argument(
        "--title",
        default="Document",
        help="Title for the generated HTML document (default: %(default)s).",
    )
    parser.add_argument(
        "--fragment",
        action="store_true",
        help="Emit only the HTML body fragment, without the surrounding "
        "<html>/<head>/<body> document wrapper.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """
    Command-line entry point.

    Args:
        argv: Argument list to parse (excluding the program name). If
            None, argparse falls back to sys.argv[1:].

    Returns:
        Process exit code: 0 on success, 1 on I/O error.
    """
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        source_text = read_source(args.input)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Error reading input: {exc}", file=sys.stderr)
        return 1

    body_html = convert_markdown_to_html(source_text)
    output_html = (
        body_html
        if args.fragment
        else wrap_html_document(body_html, title=args.title)
    )

    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as file:
                file.write(output_html)
                file.write("\n")
        except OSError as exc:
            print(f"Error writing output: {exc}", file=sys.stderr)
            return 1
        print(f"HTML written to {args.output}")
    else:
        print(output_html)

    return 0


if __name__ == "__main__":
    sys.exit(main())