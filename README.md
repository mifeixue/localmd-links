# localmd-links

[![Tests](https://github.com/mifeixue/localmd-links/actions/workflows/tests.yml/badge.svg)](https://github.com/mifeixue/localmd-links/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A zero-dependency command-line tool that finds broken **local** links in Markdown
documentation.

## What it checks

- Relative links to files and directories
- Links to headings in Markdown files, including duplicate heading suffixes
- Reference-style link definitions such as `[guide]: ./guide.md`
- Root-relative links such as `/docs/guide.md`, resolved from `--root`
- Common Markdown formatting that should not be treated as links, including
  fenced code blocks and inline code spans

External URLs are intentionally ignored. The tool does not make network
requests.

## Requirements

- Python 3.9 or newer
- No third-party packages

## Installation

Install the command from a local checkout:

```bash
python3 -m pip install .
localmd-links .
```

Or run it directly without installing:

```bash
python3 localmd_links.py .
```

## Usage

Run it from the root of a documentation repository:

```bash
python3 localmd_links.py .
```

Check only selected files or directories:

```bash
python3 localmd_links.py README.md docs/
```

Resolve links that begin with `/` relative to a specific repository root:

```bash
python3 localmd_links.py . --root .
```

Skip heading-anchor validation:

```bash
python3 localmd_links.py . --no-anchors
```

The command exits with:

- `0` when every checked local link is valid
- `1` when at least one link is broken
- `2` for input, decoding, or filesystem errors

Example output:

```text
docs/start.md:12: target file does not exist: /repo/docs/setup.md
README.md:8: heading anchor not found: #quick-start

Checked 14 Markdown file(s): 2 issue(s).
```

## Heading anchor behavior

Headings follow GitHub's common lowercase-and-hyphens convention. Punctuation
is removed, spaces become hyphens, and repeated headings receive `-1`, `-2`,
and subsequent suffixes. Explicit HTML anchors such as
`<a id="custom-anchor"></a>` are also recognized.

## Development

Run the test suite:

```bash
python3 -m unittest -v
```

## Limitations

- Links are parsed one line at a time; links that wrap across multiple lines
  are not detected.
- Heading anchors are checked only in `.md` and `.markdown` files.
- GitHub-specific dynamic content and rendered notebooks are not analyzed.
- Case sensitivity follows the local filesystem.

## License

MIT
