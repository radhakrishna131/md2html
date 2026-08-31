"""
test_markdown_to_html.py
==========================

Unit tests for markdown_to_html.py, using only ``unittest`` from the
standard library.

The suite is organized by feature area (one TestCase per Markdown
construct), plus dedicated classes for HTML-escaping safety, full
end-to-end document conversion, and the command-line interface. Each
feature area includes at least one deliberately malformed input to
confirm the converter degrades gracefully instead of raising.
"""

import contextlib
import io
import os
import tempfile
import unittest
from unittest.mock import patch

from markdown_to_html import (
    convert_markdown_to_html,
    main,
    parse_blocks,
    render_inline,
    wrap_html_document,
)


class TestHeadings(unittest.TestCase):
    """ATX headings, levels 1-6, including malformed variants."""

    def test_all_heading_levels(self) -> None:
        for level in range(1, 7):
            with self.subTest(level=level):
                md = f"{'#' * level} Heading {level}"
                out = convert_markdown_to_html(md)
                self.assertEqual(
                    out, f"<h{level}>Heading {level}</h{level}>"
                )

    def test_heading_with_inline_formatting(self) -> None:
        out = convert_markdown_to_html("## Hello **World**")
        self.assertEqual(out, "<h2>Hello <strong>World</strong></h2>")

    def test_heading_with_optional_closing_hashes(self) -> None:
        out = convert_markdown_to_html("## Heading ##")
        self.assertEqual(out, "<h2>Heading</h2>")

    def test_heading_requires_space_after_hash(self) -> None:
        # "#NoSpace" is not a valid ATX heading -- falls back to a
        # paragraph rather than crashing or guessing.
        out = convert_markdown_to_html("#NoSpace")
        self.assertNotIn("<h1>", out)
        self.assertIn("#NoSpace", out)

    def test_seven_hashes_falls_back_to_paragraph(self) -> None:
        out = convert_markdown_to_html("####### Not a heading")
        self.assertIn("<p>", out)
        self.assertNotIn("<h1>", out)


class TestParagraphs(unittest.TestCase):
    """Plain paragraphs, multi-line joining, and blank-input handling."""

    def test_simple_paragraph(self) -> None:
        self.assertEqual(
            convert_markdown_to_html("Hello world"), "<p>Hello world</p>"
        )

    def test_multiline_paragraph_joins_with_space(self) -> None:
        out = convert_markdown_to_html("Line one\nLine two")
        self.assertEqual(out, "<p>Line one Line two</p>")

    def test_multiple_paragraphs_separated_by_blank_line(self) -> None:
        out = convert_markdown_to_html("First\n\nSecond")
        self.assertIn("<p>First</p>", out)
        self.assertIn("<p>Second</p>", out)

    def test_paragraph_interrupted_by_heading(self) -> None:
        out = convert_markdown_to_html("Some text\n# A Heading")
        self.assertIn("<p>Some text</p>", out)
        self.assertIn("<h1>A Heading</h1>", out)

    def test_paragraph_interrupted_by_list(self) -> None:
        out = convert_markdown_to_html("Some text\n- a list item")
        self.assertIn("<p>Some text</p>", out)
        self.assertIn("<ul><li>a list item</li></ul>", out)

    def test_empty_input_returns_empty_string(self) -> None:
        self.assertEqual(convert_markdown_to_html(""), "")

    def test_whitespace_only_input_returns_empty_string(self) -> None:
        self.assertEqual(convert_markdown_to_html("   \n\n   \n"), "")


class TestInlineFormatting(unittest.TestCase):
    """Bold, italic, and inline code, including unclosed/malformed spans."""

    def test_bold(self) -> None:
        self.assertEqual(render_inline("**bold**"), "<strong>bold</strong>")

    def test_italic(self) -> None:
        self.assertEqual(render_inline("*italic*"), "<em>italic</em>")

    def test_bold_and_italic_together(self) -> None:
        out = render_inline("**bold** and *italic*")
        self.assertEqual(out, "<strong>bold</strong> and <em>italic</em>")

    def test_inline_code(self) -> None:
        self.assertEqual(render_inline("`code`"), "<code>code</code>")

    def test_inline_code_shields_markdown_inside_it(self) -> None:
        # Asterisks inside a code span must NOT become <strong>/<em>.
        out = render_inline("`**not bold**`")
        self.assertEqual(out, "<code>**not bold**</code>")

    def test_unclosed_bold_left_literal(self) -> None:
        self.assertEqual(render_inline("**bold"), "**bold")

    def test_unclosed_italic_left_literal(self) -> None:
        self.assertEqual(render_inline("*italic"), "*italic")

    def test_unclosed_code_left_literal(self) -> None:
        self.assertEqual(render_inline("`code"), "`code")

    def test_multiple_separate_italic_spans(self) -> None:
        out = render_inline("*one* and *two*")
        self.assertEqual(out, "<em>one</em> and <em>two</em>")


class TestEscaping(unittest.TestCase):
    """HTML-injection safety: nothing from the source becomes a real tag."""

    def test_ampersand_is_escaped(self) -> None:
        self.assertIn("&amp;", convert_markdown_to_html("Fish & Chips"))

    def test_angle_brackets_are_escaped(self) -> None:
        out = convert_markdown_to_html("<script>alert(1)</script>")
        self.assertNotIn("<script>", out)
        self.assertIn("&lt;script&gt;", out)

    def test_quotes_are_escaped(self) -> None:
        out = convert_markdown_to_html('He said "hi"')
        self.assertIn("&quot;", out)

    def test_raw_html_is_escaped_not_rendered(self) -> None:
        out = convert_markdown_to_html("<div>hello</div>")
        self.assertNotIn("<div>", out)
        self.assertIn("&lt;div&gt;hello&lt;/div&gt;", out)


class TestCodeBlocks(unittest.TestCase):
    """Fenced code blocks: language hints, whitespace, and malformed fences."""

    def test_fenced_code_block_basic(self) -> None:
        out = convert_markdown_to_html("```\nprint('hi')\n```")
        self.assertIn("<pre><code>", out)
        self.assertIn("print(&#x27;hi&#x27;)", out)

    def test_fenced_code_block_with_language(self) -> None:
        out = convert_markdown_to_html("```python\nx = 1\n```")
        self.assertIn('class="language-python"', out)

    def test_code_block_preserves_whitespace(self) -> None:
        out = convert_markdown_to_html("```\n    indented\n\tvalue\n```")
        self.assertIn("    indented", out)
        self.assertIn("\tvalue", out)

    def test_code_block_ignores_markdown_syntax_inside(self) -> None:
        out = convert_markdown_to_html("```\n**not bold**\n```")
        self.assertIn("**not bold**", out)
        self.assertNotIn("<strong>", out)

    def test_code_block_preserves_blank_lines(self) -> None:
        out = convert_markdown_to_html("```\nline1\n\nline2\n```")
        self.assertIn("line1\n\nline2", out)

    def test_unclosed_fence_does_not_crash(self) -> None:
        out = convert_markdown_to_html("```\nno closing fence")
        self.assertIn("no closing fence", out)
        self.assertIn("<pre><code>", out)


class TestLists(unittest.TestCase):
    """Ordered and unordered lists, including custom start numbers."""

    def test_unordered_list(self) -> None:
        out = convert_markdown_to_html("- one\n- two\n- three")
        self.assertEqual(
            out, "<ul><li>one</li><li>two</li><li>three</li></ul>"
        )

    def test_unordered_list_alternate_markers(self) -> None:
        for marker in ("-", "*", "+"):
            with self.subTest(marker=marker):
                out = convert_markdown_to_html(f"{marker} item")
                self.assertEqual(out, "<ul><li>item</li></ul>")

    def test_ordered_list(self) -> None:
        out = convert_markdown_to_html("1. one\n2. two\n3. three")
        self.assertEqual(
            out, "<ol><li>one</li><li>two</li><li>three</li></ol>"
        )

    def test_ordered_list_custom_start(self) -> None:
        out = convert_markdown_to_html("5. five\n6. six")
        self.assertIn('<ol start="5">', out)

    def test_ordered_list_default_start_omits_attribute(self) -> None:
        out = convert_markdown_to_html("1. one")
        self.assertNotIn("start=", out)

    def test_list_item_with_inline_formatting(self) -> None:
        out = convert_markdown_to_html("- **bold** item")
        self.assertEqual(out, "<ul><li><strong>bold</strong> item</li></ul>")


class TestLinksAndImages(unittest.TestCase):
    """Links, images, and their interaction with malformed syntax."""

    def test_link(self) -> None:
        out = render_inline("[Anthropic](https://anthropic.com)")
        self.assertEqual(out, '<a href="https://anthropic.com">Anthropic</a>')

    def test_image(self) -> None:
        out = render_inline("![alt text](image.png)")
        self.assertEqual(out, '<img src="image.png" alt="alt text">')

    def test_image_is_not_mistaken_for_link(self) -> None:
        out = render_inline("![alt](image.png)")
        self.assertNotIn("<a href", out)
        self.assertIn("<img", out)

    def test_image_with_empty_alt_text(self) -> None:
        out = render_inline("![](photo.png)")
        self.assertEqual(out, '<img src="photo.png" alt="">')

    def test_malformed_link_missing_paren_left_literal(self) -> None:
        out = render_inline("[broken](http://example.com")
        self.assertNotIn("<a href", out)

    def test_link_with_ampersand_in_url_is_escaped(self) -> None:
        out = render_inline("[search](https://example.com/?a=1&b=2)")
        self.assertIn("a=1&amp;b=2", out)

    def test_nested_bold_inside_link_text(self) -> None:
        out = render_inline("[**bold link**](http://example.com)")
        self.assertEqual(
            out,
            '<a href="http://example.com"><strong>bold link</strong></a>',
        )


class TestBlockquotes(unittest.TestCase):
    """Single- and multi-line/multi-paragraph blockquotes."""

    def test_simple_blockquote(self) -> None:
        out = convert_markdown_to_html("> quoted text")
        self.assertEqual(out, "<blockquote><p>quoted text</p></blockquote>")

    def test_multiline_blockquote_joins_into_one_paragraph(self) -> None:
        out = convert_markdown_to_html("> line one\n> line two")
        self.assertEqual(
            out, "<blockquote><p>line one line two</p></blockquote>"
        )

    def test_blockquote_multiple_paragraphs(self) -> None:
        md = "> First paragraph.\n>\n> Second paragraph."
        out = convert_markdown_to_html(md)
        self.assertEqual(
            out,
            "<blockquote><p>First paragraph.</p>"
            "<p>Second paragraph.</p></blockquote>",
        )


class TestHorizontalRules(unittest.TestCase):
    """---, ***, ___ and their spaced variants; near-miss non-matches."""

    def test_dashes(self) -> None:
        self.assertEqual(convert_markdown_to_html("---"), "<hr>")

    def test_asterisks(self) -> None:
        self.assertEqual(convert_markdown_to_html("***"), "<hr>")

    def test_underscores(self) -> None:
        self.assertEqual(convert_markdown_to_html("___"), "<hr>")

    def test_spaced_variant(self) -> None:
        self.assertEqual(convert_markdown_to_html("- - -"), "<hr>")

    def test_two_dashes_is_not_an_hr(self) -> None:
        out = convert_markdown_to_html("--")
        self.assertNotIn("<hr>", out)


class TestDocumentWrapper(unittest.TestCase):
    """wrap_html_document: full HTML5 document generation."""

    def test_wrap_includes_doctype_and_title(self) -> None:
        out = wrap_html_document("<p>hi</p>", title="My Doc")
        self.assertTrue(out.startswith("<!DOCTYPE html>"))
        self.assertIn("<title>My Doc</title>", out)
        self.assertIn("<p>hi</p>", out)

    def test_wrap_escapes_title(self) -> None:
        out = wrap_html_document("<p>hi</p>", title="<script>")
        self.assertIn("&lt;script&gt;", out)
        self.assertNotIn("<title><script>", out)


class TestParseBlocksStructure(unittest.TestCase):
    """Directly exercise parse_blocks() to check block classification."""

    def test_mixed_document_produces_expected_block_types(self) -> None:
        lines = "# H\n\nText\n\n- item".split("\n")
        blocks = parse_blocks(lines)
        self.assertEqual(
            [b.type for b in blocks], ["heading", "paragraph", "ulist"]
        )

    def test_empty_lines_produce_no_blocks(self) -> None:
        self.assertEqual(parse_blocks([]), [])
        self.assertEqual(parse_blocks(["", "   ", ""]), [])


class TestFullDocumentIntegration(unittest.TestCase):
    """Smoke test: a realistic document covering every feature at once."""

    def test_mixed_document_does_not_crash(self) -> None:
        md = (
            "# Title\n\n"
            "Some **bold** and *italic* and `code`.\n\n"
            "- item one\n- item two\n\n"
            "1. first\n2. second\n\n"
            "> a quote\n\n"
            "---\n\n"
            "```python\nprint('hi')\n```\n\n"
            "[link](http://example.com) and ![img](pic.png)\n"
        )
        out = convert_markdown_to_html(md)
        self.assertIsInstance(out, str)
        self.assertGreater(len(out), 0)

    def test_wildly_malformed_document_does_not_crash(self) -> None:
        md = (
            "**unclosed bold\n"
            "*unclosed italic\n"
            "`unclosed code\n"
            "[bad link(no closing\n"
            "```\n"
            "unterminated fence\n"
            "### \n"
            "#######################\n"
        )
        out = convert_markdown_to_html(md)  # must not raise
        self.assertIsInstance(out, str)


class TestCLI(unittest.TestCase):
    """The command-line entry point: file I/O, stdin, and error handling."""

    def test_file_to_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            input_path = os.path.join(tmp_dir, "input.md")
            output_path = os.path.join(tmp_dir, "output.html")
            with open(input_path, "w", encoding="utf-8") as f:
                f.write("# Hello\n\nWorld")

            exit_code = main([input_path, output_path])

            self.assertEqual(exit_code, 0)
            self.assertTrue(os.path.exists(output_path))
            with open(output_path, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn("<h1>Hello</h1>", content)
            self.assertIn("<p>World</p>", content)
            self.assertTrue(content.strip().startswith("<!DOCTYPE html>"))

    def test_file_to_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            input_path = os.path.join(tmp_dir, "input.md")
            with open(input_path, "w", encoding="utf-8") as f:
                f.write("Hello **World**")

            captured = io.StringIO()
            with contextlib.redirect_stdout(captured):
                exit_code = main([input_path])

            self.assertEqual(exit_code, 0)
            self.assertIn("<strong>World</strong>", captured.getvalue())

    def test_stdin_input(self) -> None:
        fake_stdin = io.StringIO("# From stdin")
        captured = io.StringIO()
        with patch("sys.stdin", fake_stdin), contextlib.redirect_stdout(
            captured
        ):
            exit_code = main([])

        self.assertEqual(exit_code, 0)
        self.assertIn("<h1>From stdin</h1>", captured.getvalue())

    def test_missing_input_file_reports_error_and_nonzero_exit(self) -> None:
        captured_err = io.StringIO()
        with contextlib.redirect_stderr(captured_err):
            exit_code = main(["/no/such/file.md"])
        self.assertNotEqual(exit_code, 0)
        self.assertIn("Error", captured_err.getvalue())

    def test_fragment_flag_omits_doctype(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            input_path = os.path.join(tmp_dir, "input.md")
            with open(input_path, "w", encoding="utf-8") as f:
                f.write("Hello")

            captured = io.StringIO()
            with contextlib.redirect_stdout(captured):
                main([input_path, "--fragment"])

            self.assertNotIn("<!DOCTYPE html>", captured.getvalue())
            self.assertIn("<p>Hello</p>", captured.getvalue())

    def test_custom_title_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            input_path = os.path.join(tmp_dir, "input.md")
            with open(input_path, "w", encoding="utf-8") as f:
                f.write("Hello")

            captured = io.StringIO()
            with contextlib.redirect_stdout(captured):
                main([input_path, "--title", "Custom Title"])

            self.assertIn("<title>Custom Title</title>", captured.getvalue())


if __name__ == "__main__":
    unittest.main()