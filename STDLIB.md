# STDLIB.md

## Project

**Markdown to HTML Converter**

A lightweight Markdown parser and HTML renderer built exclusively with Python's standard library for **ZeroDepsHack 2026**.

---

## Language

- Python 3.x

---

## Runtime Dependencies

**None**

This project uses **zero third-party runtime dependencies**. No packages are installed via `pip`, and no external libraries are required to build or run the application.

---

## Python Standard Library Modules Used

| Module | Purpose |
|---------|---------|
| `argparse` | Parse command-line arguments |
| `pathlib` | File and path handling |
| `re` | Parse Markdown syntax using regular expressions |
| `html` | Escape HTML special characters |
| `sys` | Handle program exit codes and command-line interaction |
| `typing` | Type annotations |
| `dataclasses` | Represent parsed Markdown elements (if used) |
| `unittest` | Unit testing |
| `textwrap` | Format text in tests/examples (if used) |

> Some modules may be added or removed as development progresses. All modules are part of Python's standard library.

---

## Third-Party Runtime Packages

None.

---

## Build Instructions

Run the converter:

```bash
python main.py input.md output.html
```

Run tests:

```bash
python -m unittest
```

---

## AI Assistance Disclosure

AI tools were used as development assistants for:

- Brainstorming project ideas
- Understanding Markdown parsing concepts
- Reviewing code
- Debugging
- Improving documentation

All generated code was reviewed, modified, tested, and integrated by the project author.

---

## Compliance Statement

This project complies with the ZeroDepsHack requirement of using **only Python's standard library at runtime**. No external runtime dependencies, frameworks, or third-party packages are required.