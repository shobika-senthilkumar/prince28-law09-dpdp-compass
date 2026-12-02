from dpdpcompass.ingest.chunk import (
    chunk_fixed,
    chunk_pages,
    chunk_structure,
    split_blocks,
    split_long,
    split_rows,
    tokens,
)


def pages(*texts: str):
    return [(index + 1, text, []) for index, text in enumerate(texts)]


def test_tokens():
    assert tokens("12345678") == 2


def test_fixed_respects_overlap():
    result = chunk_fixed(
        pages("word " * 250),
        max_tokens=20,
        overlap=5,
    )

    assert len(result) > 1
    assert all(piece.tokens <= 20 for piece in result[:-1])


def test_fixed_rejects_bad_overlap():
    try:
        chunk_fixed(
            pages("some text"),
            max_tokens=20,
            overlap=20,
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError")


def test_split_blocks():
    blocks, in_code = split_blocks(
        "# Heading\n\n"
        "A paragraph.\n\n"
        "- item one\n"
        "- item two\n\n"
        "| A | B |\n"
        "|---|---|\n"
        "| 1 | 2 |\n\n"
        "```python\n"
        "print('hello')\n"
        "```\n"
    )

    kinds = [kind for kind, _ in blocks]

    assert "heading" in kinds
    assert "text" in kinds
    assert "list" in kinds
    assert "table" in kinds
    assert "code" in kinds
    assert in_code is False


def test_split_long():
    result = split_long(
        "First sentence. Second sentence. Third sentence.",
        max_tokens=5,
    )

    assert len(result) >= 2
    assert all(part.strip() for part in result)


def test_split_rows():
    result = split_rows(
        type(
            "Block",
            (),
            {
                "kind": "list",
                "text": "- one\n- two\n- three\n- four",
            },
        )(),
        max_tokens=2,
    )

    assert len(result) >= 2


def test_structure_creates_chunks():
    result = chunk_structure(
        pages(
            "# Introduction\n\n"
            "This is the first paragraph with enough content "
            "to form a meaningful chunk.\n\n"
            "## Details\n\n"
            "This is another section with additional information "
            "for testing the structure strategy."
        ),
        max_tokens=40,
    )

    assert result
    assert all(piece.text.strip() for piece in result)


def test_chunk_pages_selects_strategy():
    fixed = chunk_pages(
        pages("Some document text " * 20),
        strategy="fixed",
        max_tokens=20,
        overlap=5,
    )

    structure = chunk_pages(
        pages("Some document text " * 20),
        strategy="structure",
        max_tokens=20,
    )

    assert fixed
    assert structure


def test_chunk_pages_rejects_unknown_strategy():
    try:
        chunk_pages(
            pages("text"),
            strategy="unknown",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError")


def test_heading_marks_tracks_pages_and_headings():
    from dpdpcompass.ingest.chunk import heading_marks

    text, page_starts, marks, paths = heading_marks(
        pages(
            "# Introduction\n\nFirst page.",
            "## Details\n\nSecond page.",
        )
    )

    assert len(text) > 0
    assert page_starts == [0, len(pages("# Introduction\n\nFirst page.")[0][1]) + 2]
    assert paths[0] == []
    assert ["Introduction"] in paths
    assert ["Details"] in paths


def test_split_blocks_keeps_code_comment_as_code():
    blocks, in_code = split_blocks("```python\n# this is code\nprint('hello')\n```\n")

    assert blocks == [
        (
            "code",
            "```python\n# this is code\nprint('hello')\n```",
        )
    ]
    assert in_code is False


def test_to_blocks_preserves_section_path():
    from dpdpcompass.ingest.chunk import to_blocks

    blocks = to_blocks(pages("# Introduction\n\nThis paragraph belongs to introduction."))

    assert blocks
    assert blocks[0].headings == ["Introduction"]
    assert blocks[0].page_no == 1


def test_split_long_handles_giant_sentence():
    result = split_long(
        "word " * 100,
        max_tokens=10,
    )

    assert len(result) > 1
    assert all(tokens(part) <= 10 for part in result)


def test_split_rows_preserves_table_header():
    from dpdpcompass.ingest.chunk import Block

    block = Block(
        kind="table",
        text="| A | B |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n| 5 | 6 |",
        page_no=1,
        headings=["Table"],
    )

    result = split_rows(block, max_tokens=4)

    assert len(result) > 1
    assert all("| A | B |" in part for part in result)


def test_structure_creates_parent_chunks():
    result = chunk_structure(
        pages("# Section\n\n" + ("This is meaningful text. " * 100)),
        max_tokens=40,
    )

    assert result
    assert any(piece.kind == "parent" for piece in result)
    assert any(piece.parent is None for piece in result)


def test_chunk_pages_defaults_to_structure():
    default = chunk_pages(
        pages("# Section\n\nThis is enough text to create a structure-based chunk."),
        max_tokens=40,
    )

    structure = chunk_pages(
        pages("# Section\n\nThis is enough text to create a structure-based chunk."),
        strategy="structure",
        max_tokens=40,
    )

    assert [(p.kind, p.text) for p in default] == [(p.kind, p.text) for p in structure]
