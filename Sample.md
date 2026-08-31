# Must Material Style Guide

Welcome to **Must Material** — a lightweight sample document used to
demonstrate a *pure standard-library* Markdown-to-HTML converter. This
file exercises every feature the converter supports.

## Text Formatting

You can write **bold text**, *italic text*, and `inline code` in the
same sentence, and freely mix **bold** with *italic*.

## Unordered List

- Plain-text list item
- An item with **bold** text
- An item with a [link](https://www.python.org)

## Ordered List

1. Read the Markdown source
2. Run it through `markdown_to_html.py`
3. Open the generated HTML in a browser

## Links and Images

Check out the [Python documentation](https://docs.python.org/3/) for
more on the standard library used to build this project.

![Sample diagram](assets/diagram.png)

## Blockquote

> Simplicity is a great virtue but it requires hard work to achieve it.
>
> Everything should be made as simple as possible, but not simpler.

## Code Block

```python
def greet(name: str) -> str:
    """Return a friendly greeting for name."""
    return f"Hello, {name}!"


print(greet("World"))
```

---

### A Medium Heading

#### A Smaller Heading

##### Even Smaller

###### Smallest Heading

That's every supported feature in one file — enjoy!