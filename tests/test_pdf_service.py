
from pypdf import PdfWriter
from reportlab.pdfgen import canvas
from app.services.pdf_service import extract_text_from_pdf


def test_extract_text_from_pdf(tmp_path):
    pdf_path = tmp_path / "documento_teste.pdf"

    writer = PdfWriter()

    writer.add_blank_page(width=595, height=842)

    writer.add_blank_page(width=595, height=842)

    with open(pdf_path, "wb") as pdf_file:
        writer.write(pdf_file)

    result = extract_text_from_pdf(str(pdf_path))

    assert result == []


def test_extract_text_from_pdf_with_content(tmp_path):
    pdf_path = tmp_path / "documento_com_texto.pdf"

    pdf = canvas.Canvas(str(pdf_path))

    pdf.drawString(100, 750, "Primeira página do documento.")
    pdf.showPage()

    pdf.drawString(100, 750, "Segunda página do documento.")
    pdf.showPage()

    pdf.save()

    result = extract_text_from_pdf(str(pdf_path))

    assert len(result) == 2

    assert result[0]["page_number"] == 1
    assert "Primeira página do documento." in result[0]["content"]

    assert result[1]["page_number"] == 2
    assert "Segunda página do documento." in result[1]["content"]    



def test_extract_text_from_pdf_preserves_page_numbers(tmp_path):
    pdf_path = tmp_path / "documento_paginas_vazias.pdf"

    pdf = canvas.Canvas(str(pdf_path))

    pdf.drawString(100, 750, "Conteúdo da página 1.")
    pdf.showPage()

    # Página 2 propositalmente vazia.
    pdf.showPage()

    pdf.drawString(100, 750, "Conteúdo da página 3.")
    pdf.showPage()

    pdf.save()

    result = extract_text_from_pdf(str(pdf_path))

    assert len(result) == 2

    assert result[0]["page_number"] == 1
    assert "Conteúdo da página 1." in result[0]["content"]

    assert result[1]["page_number"] == 3
    assert "Conteúdo da página 3." in result[1]["content"]