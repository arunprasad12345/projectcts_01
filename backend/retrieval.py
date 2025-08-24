from typing import List, Tuple
from sqlalchemy.orm import Session
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

from .models import PDFPage, PDFDoc

class Retriever:
    def __init__(self, texts: List[str]):
        self.vectorizer = TfidfVectorizer(stop_words='english')
        self.matrix = self.vectorizer.fit_transform(texts)
        self.texts = texts

    def query(self, q: str, top_k: int = 5) -> List[int]:
        q_vec = self.vectorizer.transform([q])
        sims = cosine_similarity(q_vec, self.matrix).ravel()
        idxs = np.argsort(-sims)[:top_k]
        return idxs.tolist()


def build_retriever(db: Session) -> Tuple[Retriever, List[Tuple[int, int, str, str]]]:
    rows = db.query(PDFPage).all()
    corpus = [r.text for r in rows]
    meta = []  # (page_id, page_num, doc_title, snippet)
    for r in rows:
        doc = db.query(PDFDoc).filter(PDFDoc.id == r.doc_id).first()
        snippet = r.text[:300].replace('\n', ' ')
        meta.append((r.id, r.page_num, doc.title if doc else 'Unknown', snippet))
    retriever = Retriever(corpus) if corpus else None
    return retriever, meta


def retrieve_with_pages(db: Session, retriever: Retriever, meta, q: str, k: int = 5):
    if retriever is None:
        return []
    idxs = retriever.query(q, top_k=k)
    results = []
    for i in idxs:
        page = db.query(PDFPage).offset(i).limit(1).first()
        if not page:
            continue
        doc = db.query(PDFDoc).filter(PDFDoc.id == page.doc_id).first()
        results.append({
            'text': page.text,
            'page': page.page_num,
            'doc_title': doc.title if doc else 'Unknown'
        })
    return results
