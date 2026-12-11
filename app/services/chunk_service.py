
import re
from typing import TypedDict

from app.services.pdf_service import PDFPage


class TextChunk(TypedDict):
    page_number: int
    chunk_index: int
    content: str


def split_into_chunks(
    pages: list[PDFPage],
    chunk_size: int = 1000,
    overlap: int = 200,
) -> list[TextChunk]:

    if chunk_size <= 0:
        raise ValueError("chunk_size deve ser maior que zero.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "overlap deve ser maior ou igual a zero e menor que chunk_size."
        )

    chunks: list[TextChunk] = []
    chunk_index = 0

    for page in pages:
        sections = _extract_sections(page["content"])

        for title, paragraphs in sections:
            section_chunks = _build_section_chunks(
                title=title,
                paragraphs=paragraphs,
                chunk_size=chunk_size,
                overlap=overlap,
            )

            for content in section_chunks:
                chunks.append({
                    "page_number": page["page_number"],
                    "chunk_index": chunk_index,
                    "content": content,
                })

                chunk_index += 1

    return chunks



def _extract_sections(content: str) -> list[tuple[str, list[str]]]:
    """
    Separa o texto em seções, identificando títulos numerados.
    Também trata PDFs que utilizam apenas quebras de linha simples.
    """

    sections: list[tuple[str, list[str]]] = []

    current_title = ""
    current_paragraphs: list[str] = []
    current_lines: list[str] = []

    def finish_paragraph() -> None:
        if current_lines:
            paragraph = " ".join(current_lines).strip()

            if paragraph:
                current_paragraphs.append(paragraph)

            current_lines.clear()

    def finish_section() -> None:
        finish_paragraph()

        if current_paragraphs:
            sections.append((
                current_title,
                current_paragraphs.copy(),
            ))

            current_paragraphs.clear()

    for line in content.splitlines():
        line = line.strip()

        if not line:
            finish_paragraph()
            continue

        if _is_section_title(line):
            finish_section()
            current_title = line
        else:
            current_lines.append(line)

    finish_section()

    return sections


def _is_section_title(text: str) -> bool:
    """
    Identifica títulos como:
    CAPÍTULO 3 — FÉRIAS
    3.1 Férias Anuais
    2.10 Programa de PLR
    """

    patterns = [
        r"^CAPÍTULO\s+\d+\s*[—–-].+",
        r"^\d+(?:\.\d+)+\s+.+",
    ]

    return any(
        re.match(pattern, text, re.IGNORECASE)
        for pattern in patterns
    )



def _build_section_chunks(
    title: str,
    paragraphs: list[str],
    chunk_size: int,
    overlap: int,
) -> list[str]:

    prefix = f"{title}\n\n" if title else ""
    available_size = chunk_size - len(prefix)

    if available_size <= 0:
        raise ValueError(
            "O título da seção é maior ou igual ao chunk_size."
        )

    text = "\n\n".join(paragraphs)

    if not text:
        return []

    chunks: list[str] = []
    start = 0

    while start < len(text):
        end = min(start + available_size, len(text))

        content = text[start:end].strip()

        if content:
            chunks.append(prefix + content)

        if end >= len(text):
            break

        next_start = end - overlap

        if next_start <= start:
            raise ValueError(
                "Não foi possível avançar na divisão dos chunks."
            )

        start = next_start

    return chunks
