"""Cut a document's pages into chunks for embedding, search and citation.

Two strategies:
- fixed: token windows with overlap
- structure: section-aware chunks that preserve blocks where possible
"""

import bisect
import hashlib
import re
from dataclasses import dataclass, field
from itertools import groupby

from dpdpcompass.ingest.parse import FENCE, HEADING, heading_title

CHARS = 4
PARENT_TOKENS = 1200
MIN_TOKENS = 40
BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")

Pages = list[tuple[int, str, list[str]]]


def tokens(text: str) -> int:
    return max(1, len(text) // CHARS)


@dataclass
class Block:
    """One unit of a page that belongs together."""

    kind: str
    text: str
    page_no: int
    headings: list[str]


@dataclass
class Piece:
    """A chunk before it is stored."""

    ordinal: int
    kind: str
    text: str
    page_no: int
    page_end: int
    headings: list[str] = field(default_factory=list)
    parent: int | None = None

    @property
    def tokens(self) -> int:
        return tokens(self.text)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


def heading_marks(
    pages: Pages,
) -> tuple[str, list[int], list[int], list[list[str]]]:
    """Join pages and remember page and heading positions."""

    parts: list[str] = []
    page_starts: list[int] = []
    marks = [0]
    paths = [list(pages[0][2]) if pages else []]

    offset = 0
    in_code = False

    for _, text, start_path in pages:
        page_starts.append(offset)
        path = list(start_path)

        for line in text.splitlines(keepends=True):
            if FENCE.match(line):
                in_code = not in_code
            elif not in_code and (match := HEADING.match(line.rstrip("\n"))):
                path = path[: len(match[1]) - 1] + [heading_title(match[2])]
                marks.append(offset)
                paths.append(list(path))

            offset += len(line)

        parts.append(text)
        offset += 2

    return "\n\n".join(parts), page_starts, marks, paths


def chunk_fixed(
    pages: Pages,
    max_tokens: int = 400,
    overlap: int = 60,
) -> list[Piece]:
    """Create fixed-size token windows with overlap."""

    if overlap >= max_tokens:
        raise ValueError("overlap must be smaller than the chunk size")

    if not pages:
        return []

    text, page_starts, marks, paths = heading_marks(pages)
    numbers = [page_no for page_no, _, _ in pages]

    size = max_tokens * CHARS
    step = (max_tokens - overlap) * CHARS

    pieces: list[Piece] = []
    start = 0

    while start < len(text):
        end = min(len(text), start + size)

        if end < len(text):
            space = text.rfind(
                " ",
                start + size * 3 // 4,
                end,
            )
            end = space if space > start else end

        body = text[start:end].strip()

        if body:
            first = numbers[bisect.bisect_right(page_starts, start) - 1]
            last = numbers[
                bisect.bisect_right(
                    page_starts,
                    max(start, end - 1),
                )
                - 1
            ]
            path = paths[bisect.bisect_right(marks, start) - 1]

            pieces.append(
                Piece(
                    len(pieces),
                    "text",
                    body,
                    first,
                    last,
                    list(path),
                )
            )

        if end >= len(text):
            break

        start = max(start + 1, end - (size - step))

        space = text.find(" ", start, min(start + 40, len(text)))
        if start < space < end:
            start = space + 1

    return pieces


def split_blocks(
    text: str,
    in_code: bool = False,
) -> tuple[list[tuple[str, str]], bool]:
    """Split one page into heading, code, table, list and text blocks."""

    out: list[tuple[str, str]] = []
    kind = "code" if in_code else ""
    lines: list[str] = []

    def flush() -> None:
        nonlocal kind, lines

        if lines and "\n".join(lines).strip():
            out.append(
                (
                    kind,
                    "\n".join(lines).strip("\n"),
                )
            )

        kind = ""
        lines = []

    for line in text.splitlines():
        if kind == "code":
            lines.append(line)

            if FENCE.match(line) and len(lines) > 1:
                flush()

        elif FENCE.match(line):
            flush()
            kind = "code"
            lines = [line]

        elif HEADING.match(line):
            flush()
            out.append(("heading", line.strip()))

        elif not line.strip():
            flush()

        else:
            is_table = line.lstrip().startswith("|")

            if is_table:
                new = "table"
            elif BULLET.match(line):
                new = "list"
            else:
                new = "text"

            if kind == "list" and new == "text":
                new = "list"

            if kind and new != kind:
                flush()

            kind = new
            lines.append(line)

    still_in_code = kind == "code"
    flush()

    return out, still_in_code


def to_blocks(pages: Pages) -> list[Block]:
    """Convert pages into blocks with page and heading information."""

    blocks: list[Block] = []
    in_code = False

    for page_no, text, start_path in pages:
        path = list(start_path)
        waiting: list[str] = []

        pieces, in_code = split_blocks(text, in_code)

        for kind, piece in pieces:
            if kind == "heading":
                match = HEADING.match(piece)

                if match:
                    path = path[: len(match[1]) - 1] + [heading_title(match[2])]

                waiting.append(piece)
                continue

            body = "\n\n".join([*waiting, piece])

            blocks.append(
                Block(
                    kind,
                    body,
                    page_no,
                    list(path),
                )
            )

            waiting = []

    return blocks


def split_long(text: str, max_tokens: int) -> list[str]:
    """Split a long paragraph between sentences where possible."""

    limit = max_tokens * CHARS
    parts: list[str] = []
    current = ""

    for sentence in SENTENCE_END.split(text):
        while len(sentence) > limit:
            cut = sentence.rfind(" ", limit // 2, limit)
            cut = cut if cut > 0 else limit

            if current:
                parts.append(current)
                current = ""

            parts.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()

        if current and len(current) + 1 + len(sentence) > limit:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()

    if current:
        parts.append(current)

    return parts


def split_rows(block: Block, max_tokens: int) -> list[str]:
    """Split long lists/tables/code between lines."""

    lines = block.text.split("\n")

    is_table = block.kind == "table" and len(lines) > 2

    head = lines[:2] if is_table else []
    rows = lines[2:] if head else lines

    parts: list[str] = []
    current = list(head)

    for row in rows:
        candidate = "\n".join([*current, row])

        if len(current) > len(head) and tokens(candidate) > max_tokens:
            parts.append("\n".join(current))
            current = list(head)

        current.append(row)

    if len(current) > len(head):
        parts.append("\n".join(current))

    return parts


def section_units(
    blocks: list[Block],
    max_tokens: int,
) -> list[tuple[str, str, int, int]]:
    """Pack blocks into units while respecting the token limit."""

    units: list[tuple[str, str, int, int]] = []
    run: list[Block] = []

    def flush() -> None:
        if not run:
            return

        kinds = {block.kind for block in run}
        kind = kinds.pop() if len(kinds) == 1 else "text"

        units.append(
            (
                kind,
                "\n\n".join(block.text for block in run),
                run[0].page_no,
                run[-1].page_no,
            )
        )

        run.clear()

    for block in blocks:
        size = tokens(block.text)

        if size > max_tokens:
            flush()

            if block.kind == "text":
                parts = split_long(block.text, max_tokens)
            elif block.kind == "list" or size > max_tokens * 3:
                parts = split_rows(block, max_tokens)
            else:
                parts = [block.text]

            units.extend(
                (
                    block.kind,
                    part,
                    block.page_no,
                    block.page_no,
                )
                for part in parts
            )

            continue

        if run and sum(tokens(b.text) for b in run) + size > max_tokens:
            flush()

        run.append(block)

    flush()

    return merge_tiny(units, max_tokens)


def merge_tiny(
    units: list[tuple[str, str, int, int]],
    max_tokens: int,
) -> list[tuple[str, str, int, int]]:
    """Merge tiny units with their neighbour when possible."""

    merged: list[tuple[str, str, int, int]] = []

    for unit in units:
        small = (
            bool(merged)
            and min(
                tokens(unit[1]),
                tokens(merged[-1][1]),
            )
            < MIN_TOKENS
        )

        if small and tokens(merged[-1][1]) + tokens(unit[1]) <= max_tokens:
            last = merged.pop()

            kind = last[0] if last[0] == unit[0] else "text"

            unit = (
                kind,
                f"{last[1]}\n\n{unit[1]}",
                last[2],
                unit[3],
            )

        merged.append(unit)

    return merged


def chunk_structure(
    pages: Pages,
    max_tokens: int = 400,
    overlap: int = 0,
) -> list[Piece]:
    """Chunk by document structure and create section parents."""

    del overlap

    pieces: list[Piece] = []

    blocks = to_blocks(pages)

    for _, group in groupby(
        blocks,
        key=lambda block: tuple(block.headings),
    ):
        units = section_units(list(group), max_tokens)

        families: list[list[tuple[str, str, int, int]]] = []

        family: list[tuple[str, str, int, int]] = []
        size = 0

        for unit in units:
            unit_size = tokens(unit[1])

            if family and size + unit_size > PARENT_TOKENS:
                families.append(family)
                family = []
                size = 0

            family.append(unit)
            size += unit_size

        if family:
            families.append(family)

        for family in families:
            parent: int | None = None

            if len(family) > 1:
                parent = len(pieces)

                parent_text = "\n\n".join(unit[1] for unit in family)

                pieces.append(
                    Piece(
                        parent,
                        "parent",
                        parent_text,
                        family[0][2],
                        family[-1][3],
                        parent=None,
                    )
                )

            for kind, text, first, last in family:
                pieces.append(
                    Piece(
                        len(pieces),
                        kind,
                        text,
                        first,
                        last,
                        list(blocks[0].headings if blocks else []),
                        parent=parent,
                    )
                )

    return pieces


STRATEGIES = {
    "fixed": chunk_fixed,
    "structure": chunk_structure,
}


def chunk_pages(
    pages: Pages,
    strategy: str = "structure",
    max_tokens: int = 400,
    overlap: int = 60,
) -> list[Piece]:
    """Chunk pages using the selected strategy."""

    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}: use one of {sorted(STRATEGIES)}")

    return STRATEGIES[strategy](
        pages,
        max_tokens,
        overlap,
    )
