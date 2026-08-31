# Markdown to HTML Converter Demo

Welcome to the Markdown to HTML Converter demo! This sample document showcases every Markdown feature currently supported by the converter. It was created for ZeroDepsHack 2026 and is converted into HTML using only Python's standard library.

## Text Formatting

This converter supports **bold text**, *italic text*, and `inline code`. You can also combine ***bold and italic*** formatting naturally within the same paragraph.

## Unordered List

- Lightweight and dependency-free
- Built using Python Standard Library
- Converts Markdown into semantic HTML
- Easy to extend with additional Markdown features

## Ordered List

1. Create a Markdown file
2. Run the converter
3. Generate an HTML document
4. Open the HTML file in your browser

## Links and Images

Learn more about Python's built-in modules in the [Python Standard Library Documentation](https://docs.python.org/3/library/).

![Python Logo](https://www.python.org/static/img/python-logo.png)

## Blockquote

> "Simple is better than complex."
> — The Zen of Python

## Code Block

```python
def convert_markdown(input_file: str, output_file: str):
    """Convert a Markdown file into HTML."""
    parser = MarkdownParser()
    html = parser.convert(input_file)

    with open(output_file, "w", encoding="utf-8") as file:
        file.write(html)
