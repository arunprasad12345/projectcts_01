import os
from typing import List, Tuple
from PyPDF2 import PdfReader
from sqlalchemy.orm import Session
from .models import PDFDoc, PDFPage
from .config import PDF_FOLDER


def list_pdf_files(folder: str = PDF_FOLDER) -> List[str]:
    return [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith('.pdf')]


def extract_pages(pdf_path: str) -> List[Tuple[int, str]]:
    reader = PdfReader(pdf_path)
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        pages.append((i, text))
    return pages


def ingest_pdfs(db: Session, folder: str = PDF_FOLDER) -> int:
    os.makedirs(folder, exist_ok=True)
    count = 0
    for path in list_pdf_files(folder):
        title = os.path.basename(path)
        existing = db.query(PDFDoc).filter(PDFDoc.path == path).first()
        if existing:
            continue
        doc = PDFDoc(title=title, path=path)
        db.add(doc)
        db.flush()
        for page_num, text in extract_pages(path):
            db.add(PDFPage(doc_id=doc.id, page_num=page_num, text=text))
        count += 1
    db.commit()
    return count
