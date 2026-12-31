#!/usr/bin/env python3
"""Check local file and heading links in Markdown documents."""

from __future__ import annotations

import argparse
import html
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator
from urllib.parse import unquote, urlsplit


MARKDOWN_SUFFIXES = {".md", ".markdown"}
SKIPPED_DIRECTORIES = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "node_modules",
    "dist",
    "build",
}
FENCE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
REFERENCE_RE = re.compile(
    r"^[ \t]{0,3}\[[^\]]+\]:[ \t]*(?:<([^>\n]+)>|([^\s]+))"
)
ATX_HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$")
SETEXT_UNDERLINE_RE = re.compile(r"^[ \t]{0,3}(?:=+|-+)[ \t]*$")
HTML_ANCHOR_RE = re.compile(
    r"""<a\b[^>]*\b(?:id|name)=["']([^"']+)["'][^>]*>""", re.IGNORECASE
)


@dataclass(frozen=True)
class Issue:
    source: Path
    line: int
    target: str
    message: str


def discover_markdown(paths: Iterable[str]) -> list[Path]:
    """Return Markdown files from explicit files and recursive directories."""
    discovered: set[Path] = set()
    for raw_path in paths:
        path = Path(raw_path)
        if path.is_file():
            if path.suffix.lower() in MARKDOWN_SUFFIXES:
                discovered.add(path.resolve())
            continue
        if not path.is_dir():
            raise FileNotFoundError(f"path does not exist: {raw_path}")
        for directory, dirnames, filenames in os.walk(path):
            dirnames[:] = sorted(
                name
                for name in dirnames
                if not name.startswith(".") and name not in SKIPPED_DIRECTORIES
            )
            for filename in sorted(filenames):
                candidate = Path(directory, filename)
                if candidate.suffix.lower() in MARKDOWN_SUFFIXES:
                    discovered.add(candidate.resolve())
    return sorted(discovered)


def strip_inline_code(line: str) -> str:
    """Replace inline code spans with spaces so their text is not parsed."""
    output: list[str] = []
    index = 0
    while index < len(line):
        if line[index] != "`":
            output.append(line[index])
            index += 1
            continue
        end_of_run = index
        while end_of_run < len(line) and line[end_of_run] == "`":
            end_of_run += 1
        ticks = line[index:end_of_run]
        closing = line.find(ticks, end_of_run)
        if closing == -1:
            output.append(line[index])
            index += 1
            continue
        span_end = closing + len(ticks)
        output.append(" " * (span_end - index))
        index = span_end
    return "".join(output)


def _unescaped(line: str, index: int) -> bool:
    backslashes = 0
    index -= 1
    while index >= 0 and line[index] == "\\":
        backslashes += 1
        index -= 1
    return backslashes % 2 == 0


def _read_destination(line: str, start: int) -> tuple[str, int] | None:
    index = start
    while index < len(line) and line[index].isspace():
        index += 1
    if index >= len(line):
        return None

    if line[index] == "<":
        closing = line.find(">", index + 1)
        if closing == -1:
            return None
        closing_parenthesis = line.find(")", closing + 1)
        if closing_parenthesis == -1:
            return None
        return line[index + 1 : closing], closing_parenthesis + 1

    destination: list[str] = []
    depth = 0
    while index < len(line):
        character = line[index]
        if character == "\\" and index + 1 < len(line):
            destination.append(line[index + 1])
            index += 2
            continue
        if character == "(":
            depth += 1
        elif character == ")":
            if depth == 0:
                return "".join(destination).strip(), index + 1
            depth -= 1
        elif character.isspace() and depth == 0:
            closing = line.find(")", index)
            if closing == -1:
                return None
            return "".join(destination).strip(), closing + 1
        destination.append(character)
        index += 1
    return None


def inline_destinations(line: str) -> Iterator[str]:
    """Yield destinations from inline Markdown links and images."""
    position = 0
    while True:
        marker = line.find("](", position)
        if marker == -1:
            return
        if not _unescaped(line, marker):
            position = marker + 2
            continue
        parsed = _read_destination(line, marker + 2)
        if parsed is None:
            position = marker + 2
            continue
        destination, position = parsed
        if destination:
            yield destination


def iter_destinations(source: Path) -> Iterator[tuple[int, str]]:
    lines = source.read_text(encoding="utf-8-sig").splitlines()
    fence_character = ""
    fence_length = 0

    for line_number, line in enumerate(lines, start=1):
        fence = FENCE_RE.match(line)
        if fence:
            marker = fence.group(1)
            if not fence_character:
                fence_character = marker[0]
                fence_length = len(marker)
            elif marker[0] == fence_character and len(marker) >= fence_length:
                fence_character = ""
                fence_length = 0
            continue
        if fence_character:
            continue

        reference = REFERENCE_RE.match(line)
        if reference:
            yield line_number, reference.group(1) or reference.group(2)
            continue

        cleaned = strip_inline_code(line)
        for destination in inline_destinations(cleaned):
            yield line_number, destination


def _heading_slug(text: str) -> str:
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("`", "")
    text = html.unescape(text).strip().lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    return re.sub(r"\s", "-", text).strip("-")


def markdown_anchors(source: Path) -> set[str]:
    """Build the GitHub-style heading anchors and explicit HTML anchors."""
    lines = source.read_text(encoding="utf-8-sig").splitlines()
    anchors: set[str] = set()
    occurrences: dict[str, int] = {}
    fence_character = ""
    fence_length = 0
    index = 0

    while index < len(lines):
        line = lines[index]
        fence = FENCE_RE.match(line)
        if fence:
            marker = fence.group(1)
            if not fence_character:
                fence_character = marker[0]
                fence_length = len(marker)
            elif marker[0] == fence_character and len(marker) >= fence_length:
                fence_character = ""
                fence_length = 0
            index += 1
            continue
        if fence_character:
            index += 1
            continue

        for explicit_anchor in HTML_ANCHOR_RE.findall(line):
            anchors.add(html.unescape(explicit_anchor))

        heading_text = ""
        atx = ATX_HEADING_RE.match(strip_inline_code(line))
        if atx:
            heading_text = atx.group(1)
        elif (
            line.strip()
            and index + 1 < len(lines)
            and SETEXT_UNDERLINE_RE.match(lines[index + 1])
        ):
            heading_text = strip_inline_code(line).strip()
            index += 1

        if heading_text:
            base_slug = _heading_slug(heading_text)
            count = occurrences.get(base_slug, 0)
            occurrences[base_slug] = count + 1
            anchors.add(base_slug if count == 0 else f"{base_slug}-{count}")
        index += 1
    return anchors


def _is_external(destination: str) -> bool:
    if destination.startswith("//"):
        return True
    try:
        parsed = urlsplit(destination)
    except ValueError:
        return False
    return bool(parsed.scheme or parsed.netloc)


def check_markdown(
    sources: Iterable[Path], root: Path, check_anchors: bool = True
) -> list[Issue]:
    root = root.resolve()
    anchor_cache: dict[Path, set[str]] = {}
    issues: list[Issue] = []

    for source in sources:
        source = source.resolve()
        for line_number, destination in iter_destinations(source):
            if not destination or _is_external(destination):
                continue
            try:
                parsed = urlsplit(destination)
            except ValueError:
                issues.append(
                    Issue(source, line_number, destination, "invalid link target")
                )
                continue

            path_part = unquote(parsed.path)
            fragment = unquote(parsed.fragment)
            if path_part:
                if path_part.startswith("/"):
                    candidate = root / path_part.lstrip("/")
                else:
                    candidate = source.parent / path_part
            else:
                candidate = source
            candidate = candidate.resolve(strict=False)

            if not candidate.exists():
                issues.append(
                    Issue(
                        source,
                        line_number,
                        destination,
                        f"target file does not exist: {candidate}",
                    )
                )
                continue
            if (
                check_anchors
                and fragment
                and candidate.is_file()
                and candidate.suffix.lower() in MARKDOWN_SUFFIXES
            ):
                if candidate not in anchor_cache:
                    anchor_cache[candidate] = markdown_anchors(candidate)
                if fragment not in anchor_cache[candidate]:
                    issues.append(
                        Issue(
                            source,
                            line_number,
                            destination,
                            f"heading anchor not found: #{fragment}",
                        )
                    )
    return issues


def _display_path(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Find broken local file and heading links in Markdown files."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        help="Markdown files or directories to scan (default: current directory)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="directory used to resolve links that start with '/'",
    )
    parser.add_argument(
        "--no-anchors",
        action="store_true",
        help="check linked Markdown files but skip heading anchor validation",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        sources = discover_markdown(args.paths)
        issues = check_markdown(
            sources, root=args.root, check_anchors=not args.no_anchors
        )
    except (OSError, UnicodeError) as error:
        print(f"localmd-links: {error}", file=sys.stderr)
        return 2

    root = args.root.resolve()
    for issue in issues:
        print(
            f"{_display_path(issue.source, root)}:{issue.line}: "
            f"{issue.message} ({issue.target})"
        )
    if issues:
        print(f"\nChecked {len(sources)} Markdown file(s): {len(issues)} issue(s).")
        return 1
    print(f"Checked {len(sources)} Markdown file(s): no broken local links found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
