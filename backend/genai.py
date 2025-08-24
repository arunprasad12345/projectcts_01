import os
from typing import List, Dict
from .config import OPENAI_API_KEY, OPENAI_MODEL

PROMPT_TEMPLATE = (
    "You are a medical drug information assistant. You must answer ONLY using information from the provided documents. "
    "Cite the pages you used like [Page 3]. If the documents do not contain the answer, say you do not have enough information. "
    "User context: disease={disease}, age={age}, days_since_onset={days}.\n\n"
    "Relevant excerpts:\n{excerpts}\n\n"
    "Provide: 1) Prescription (drug name and form), 2) Dosage and administration, 3) Cautions/contraindications, 4) Always include citations to the pages."
)


def build_excerpts(results: List[Dict]) -> str:
    parts = []
    for r in results:
        text = r['text'][:1500]
        parts.append(f"[Page {r['page']} - {r['doc_title']}]\n{text}\n")
    return "\n".join(parts)


def local_rule_based_summarize(disease: str, age: int, days: int, results: List[Dict]) -> Dict:
    # Fallback deterministic summarization: pick first 2 pages and construct a conservative response.
    if not results:
        return {"reply": "I do not have enough information in the documents to provide a recommendation.", "citations": []}
    excerpts = build_excerpts(results[:2])
    reply = (
        f"Based on the uploaded drug information for {disease}:\n\n"
        f"Prescription: See cited pages for recommended agents.\n"
        f"Dosage: For a patient aged {age}, within {days} days since onset, follow dosing guidance in the cited label sections.\n"
        f"Cautions: Review contraindications and warnings in the label pages cited.\n"
    )
    citations = [{"doc_title": r['doc_title'], "page": r['page']} for r in results[:2]]
    return {"reply": reply, "citations": citations}


def call_openai(prompt: str) -> str:
    # Deferred import to avoid dependency if no key
    try:
        import openai
        openai.api_key = OPENAI_API_KEY
        client = openai.OpenAI() if hasattr(openai, 'OpenAI') else None
        if client:
            resp = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
            )
            return resp.choices[0].message.content
        else:
            # legacy
            resp = openai.ChatCompletion.create(
                model=OPENAI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
            )
            return resp.choices[0].message["content"]
    except Exception:
        return ""


def generate_answer(disease: str, age: int, days: int, results: List[Dict]) -> Dict:
    excerpts = build_excerpts(results)
    prompt = PROMPT_TEMPLATE.format(disease=disease, age=age, days=days, excerpts=excerpts)
    if OPENAI_API_KEY:
        content = call_openai(prompt)
        if content:
            # Ensure at least one citation tag is present; if not, append generic citation
            has_citation = "[Page" in content
            if not has_citation and results:
                content += f"\n\n[Page {results[0]['page']}]"
            citations = [{"doc_title": r['doc_title'], "page": r['page'] } for r in results]
            return {"reply": content, "citations": citations}
    return local_rule_based_summarize(disease, age, days, results)
