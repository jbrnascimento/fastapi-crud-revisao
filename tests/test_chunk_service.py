
import pytest

from app.services.chunk_service import split_into_chunks


def test_split_into_chunks_respects_paragraph_boundaries():
    pages = [
        {
            "page_number": 1,
            "content": (
                "Primeiro parágrafo.\n\n"
                "Segundo parágrafo.\n\n"
                "Terceiro parágrafo."
            ),
        }
    ]

    result = split_into_chunks(
        pages,
        chunk_size=40,
        overlap=0,
    )

    assert len(result) == 2

    assert result[0]["content"] == (
        "Primeiro parágrafo.\n\n"
        "Segundo parágrafo."
    )

    assert result[1]["content"] == "Terceiro parágrafo."

    assert all(
        len(chunk["content"]) <= 40
        for chunk in result
    )


def test_split_into_chunks_preserves_page_numbers():
    pages = [
        {
            "page_number": 1,
            "content": "A" * 1200,
        },
        {
            "page_number": 2,
            "content": "B" * 1200,
        },
    ]

    result = split_into_chunks(
        pages,
        chunk_size=1000,
        overlap=200,
    )

    assert len(result) == 4

    assert result[0]["page_number"] == 1
    assert result[1]["page_number"] == 1
    assert result[2]["page_number"] == 2
    assert result[3]["page_number"] == 2

    assert [chunk["chunk_index"] for chunk in result] == [0, 1, 2, 3]


@pytest.mark.parametrize(
    "chunk_size, overlap",
    [
        (0, 0),
        (-1, 0),
        (100, -1),
        (100, 100),
        (100, 150),
    ],
)
def test_split_into_chunks_invalid_parameters(chunk_size, overlap):
    with pytest.raises(ValueError):
        split_into_chunks(
            [],
            chunk_size=chunk_size,
            overlap=overlap,
        )

def test_split_into_chunks_repeats_section_title():
    pages = [
        {
            "page_number": 1,
            "content": (
                "3.1 Férias Anuais\n\n"
                + "A" * 70
                + "\n\n"
                + "B" * 70
            ),
        }
    ]

    result = split_into_chunks(
        pages,
        chunk_size=100,
        overlap=0,
    )

    assert len(result) == 2

    for chunk in result:
        assert chunk["content"].startswith(
            "3.1 Férias Anuais\n\n"
        )
        assert len(chunk["content"]) <= 100


def test_split_into_chunks_separates_sections():
    pages = [
        {
            "page_number": 1,
            "content": (
                "3.1 Férias Anuais\n\n"
                "O colaborador tem direito a 30 dias de férias.\n\n"
                "3.2 Férias Coletivas\n\n"
                "A empresa pode conceder férias coletivas."
            ),
        }
    ]

    result = split_into_chunks(
        pages,
        chunk_size=100,
        overlap=0,
    )

    assert len(result) == 2

    assert result[0]["content"].startswith("3.1 Férias Anuais")
    assert "3.2 Férias Coletivas" not in result[0]["content"]

    assert result[1]["content"].startswith("3.2 Férias Coletivas")
    assert "3.1 Férias Anuais" not in result[1]["content"]


def test_split_into_chunks_splits_oversized_paragraph():
    long_paragraph = "A" * 250

    pages = [
        {
            "page_number": 1,
            "content": (
                "3.1 Férias Anuais\n\n"
                f"{long_paragraph}"
            ),
        }
    ]

    result = split_into_chunks(
        pages,
        chunk_size=100,
        overlap=0,
    )

    assert len(result) == 4

    assert all(
        len(chunk["content"]) <= 100
        for chunk in result
    )

    assert all(
        chunk["content"].startswith("3.1 Férias Anuais")
        for chunk in result
    )

    assert all(
        chunk["page_number"] == 1
        for chunk in result
    )


def test_split_into_chunks_preserves_global_indexes_and_pages():
    pages = [
        {
            "page_number": 1,
            "content": (
                "1.1 Introdução\n\n"
                "Texto sobre a introdução do documento."
            ),
        },
        {
            "page_number": 2,
            "content": (
                "2.1 Benefícios\n\n"
                "Texto sobre os benefícios oferecidos."
            ),
        },
    ]

    result = split_into_chunks(
        pages,
        chunk_size=100,
        overlap=0,
    )

    assert len(result) == 2

    assert [chunk["chunk_index"] for chunk in result] == [0, 1]

    assert [chunk["page_number"] for chunk in result] == [1, 2]    


def test_split_into_chunks_preserves_overlap():
    content = "ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 10

    pages = [
        {
            "page_number": 1,
            "content": content,
        }
    ]

    result = split_into_chunks(
        pages,
        chunk_size=100,
        overlap=20,
    )

    assert len(result) > 1

    for previous, current in zip(result, result[1:]):
        assert previous["content"][-20:] == current["content"][:20]

    assert all(
        len(chunk["content"]) <= 100
        for chunk in result
    )