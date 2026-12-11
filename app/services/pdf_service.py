

from typing import TypedDict

from pypdf import PdfReader


class PDFPage(TypedDict):
    page_number: int
    content: str


def extract_text_from_pdf(file_path: str) -> list[PDFPage]:
    """
    Extrai o texto de um arquivo PDF, página por página.

    Retorna uma lista contendo o número da página
    e o texto extraído.
    """

    reader = PdfReader(file_path)

    pages = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""

        text = text.strip()

        if text:
            pages.append({
                "page_number": page_number,
                "content": text,
            })

    return pages
