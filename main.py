import re
import os
import json
import requests
import asyncio
import tempfile
import pytesseract
import pdfplumber

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from bs4 import BeautifulSoup
from pdf2image import convert_from_path

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/search")
def search_woogle(q: str = Query(...)):
    url = "https://woogle.wooverheid.nl/search"
    params = {"q": q, "page": 1, "country": "nl"}
    try:
        r = requests.get(url, params=params, timeout=15)
        soup = BeautifulSoup(r.text, "html.parser")
        results = []
        for item in soup.select("li.sui-result"):
            title_tag = item.select_one("h3.woogle-result-title a")
            desc_tag = item.select_one(".woogle-result-description span")
            tags = [t.text.strip() for t in item.select("span#tags")]
            if title_tag:
                results.append({
                    "title": title_tag.text.strip(),
                    "url": title_tag.get("href", ""),
                    "pid": title_tag.get("data-resource", ""),
                    "description": desc_tag.text.strip() if desc_tag else "",
                    "tags": tags,
                })
        return {"results": results}
    except Exception as e:
        return {"results": [], "error": str(e)}


@app.get("/api/dossier/{pid:path}")
def fetch_dossier(pid: str):
    url = f"https://pid.wooverheid.nl/?pid={pid}"
    try:
        r = requests.get(url, timeout=15)
        soup = BeautifulSoup(r.text, "html.parser")
        documents = []
        for card in soup.select("li.woo-doc-card"):
            title_tag = card.select_one(".woo-doc-card-title a")
            meta_tag = card.select_one(".woo-doc-meta")
            if title_tag:
                doc_id = title_tag["href"].strip("/")
                meta = meta_tag.text.strip() if meta_tag else ""
                pages_match = re.search(r'\d+', meta) if meta else None
                pages = int(pages_match.group()) if pages_match else 0
                documents.append({
                    "title": title_tag.text.strip(),
                    "doc_id": doc_id,
                    "meta": meta,
                    "pages": pages,
                })
        return {"documents": documents}
    except Exception as e:
        return {"documents": [], "error": str(e)}


def detect_comm_type(text):
    signals = {
        "sms":      ["sms.db", "FG ProMax", "Native Messages", "smsberichten"],
        "whatsapp": ["WhatsApp", "appberichten", "whatsapp"],
        "email":    ["From:", "To:", "Subject:", "Sent:"],
    }
    detected = []
    for comm_type, keywords in signals.items():
        if any(kw.lower() in text.lower() for kw in keywords):
            detected.append(comm_type)
    return detected if detected else ["unknown"]


def detect_rejection(text):
    rejection_signals = [
        "wijs uw verzoek", "wijs het verzoek", "afgewezen",
        "niet openbaar", "geen documenten", "buiten behandeling",
    ]
    return any(s.lower() in text.lower() for s in rejection_signals)


def extract_participants(full_text):
    participants = []
    header_text = "\n".join(full_text.split("--- PAGE")[:4])
    name_patterns = [
        r'([A-Z][a-z]+\s+[A-Z][a-z]+)\*',
        r'([A-Z]\.[A-Z]\.\s*[A-Z]\.\s*[A-Z][a-z]+)\*',
        r'((?:[A-Z]\.)+\s*[A-Z]\.\s*[A-Z][a-z]+)\*',
        r'(F\.\s*B\.\s*J\.\s*Grapperhaus)\*',
    ]
    for pattern in name_patterns:
        matches = re.findall(pattern, header_text)
        for match in matches:
            clean = match.strip()
            if clean not in participants and len(clean) > 3:
                participants.append(clean)
    if not participants:
        fallback = re.findall(r'([A-Za-z][a-zA-Z\.\s]{4,30})\*', header_text)
        for match in fallback:
            clean = match.strip()
            if clean not in participants:
                participants.append(clean)
    return participants


def ocr_all_pages(pdf_path):
    pages = convert_from_path(pdf_path, dpi=300)
    full_text = ""
    for i, page in enumerate(pages):
        text = pytesseract.image_to_string(page, lang="nld")
        full_text += f"\n--- PAGE {i+1} ---\n" + text
    return full_text


def parse_messages(full_text, participants):
    messages = []
    p1 = participants[0] if len(participants) > 0 else "Person 1"
    p2 = participants[1] if len(participants) > 1 else "Person 2"

    NOISE = re.compile(
        r'^\s*('
        r'Source\s+Info|Source\s+file|FG\s+ProMax|sms\.db|Body\s+file|'
        r'Participants|Participant\b|Chats?\s*\(|Native\s+Messages|'
        r'Start\s+Time|Last\s+Activity|Number\s+of\s+attach|Account|Name[:\|]|'
        r'Status:|Delivered|Played|Read\b|PAGE\s+\d+|'
        r'Table:|Size:|chat-\d|0x[0-9A-Fa-f]+|'
        r'\b000[0-9]\b|owner\b|'
        r'These\s+details|cross-referenced|'
        r'5\.1\.2[ei]|5\.12[ei]|512[ei]|'
        r'\b83\d{5,}\b'
        r')\s*',
        re.IGNORECASE
    )

    # Split on "Source Info:" — the end-of-message marker in Cellebrite
    blocks = re.split(r'Source\s+Info\s*:', full_text, flags=re.IGNORECASE)

    for block in blocks:
        msg = {}

        # Timestamp
        time_match = re.search(
            r'(\d{1,2}[-/]\d{1,2}[-/]\d{4}\s+\d{1,2}:\d{2}:\d{2})\s*A?\s*\(UTC',
            block
        )
        if not time_match:
            time_match = re.search(
                r'(\d{1,2}[-/]\d{1,2}[-/]\d{4}\s+\d{1,2}:\d{2}:\d{2})',
                block
            )
        if not time_match:
            continue

        msg["timestamp"] = time_match.group(1).strip().replace("/", "-")
        # Only redacted if body content is redacted, not just metadata (phone numbers etc.)
        body_area = re.split(r'Status:', block)[0]
        has_redaction_marker = bool(re.search(r'5\.1\.2[ei]|5\.12[ei]|512[ei]', body_area, re.IGNORECASE))
        has_real_text = bool(re.search(r'[A-Za-z]{10,}', body_area))
        msg["redacted"] = has_redaction_marker and not has_real_text

        # Direction: "owner" = sent by phone owner = p2
        has_owner = bool(re.search(r'\bowner\b', block, re.IGNORECASE))
        status_sent = bool(re.search(r'Status:\s*Sent', block, re.IGNORECASE))

        if has_owner and status_sent:
            msg["from"] = p2
            msg["to"] = p1
        elif status_sent:
            msg["from"] = p2
            msg["to"] = p1
        elif has_owner:
            msg["from"] = p1
            msg["to"] = p2
        else:
            msg["from"] = p1
            msg["to"] = p2

        status_match = re.search(r'Status:\s*(Sent|Read|Delivered)', block, re.IGNORECASE)
        msg["status"] = status_match.group(1).capitalize() if status_match else "?"

        # Extract body lines
        body_lines = []
        for line in block.split("\n"):
            stripped = line.strip()
            if not stripped or len(stripped) <= 2:
                continue
            if NOISE.search(stripped):
                continue
            if re.match(r'^(From|To)\s*[:\|]', stripped, re.IGNORECASE):
                continue
            if re.match(r'^0x[0-9A-Fa-f]+', stripped):
                continue
            if re.match(r'^---\s*PAGE', stripped):
                continue
            if re.match(r'^\d{1,2}[-/]\d{1,2}[-/]\d{4}', stripped):
                continue
            if re.match(r'^[\d\s\-/:.()UTC+]+$', stripped):
                continue
            body_lines.append(stripped)

        body = " ".join(body_lines).strip()
        body = re.sub(r'\b5\.1\.2[ei]\b', '', body, flags=re.IGNORECASE)
        body = re.sub(r'\bowner\b', '', body, flags=re.IGNORECASE)
        body = re.sub(r'\s{2,}', ' ', body).strip()

        msg["body"] = body

        if msg["body"] and len(msg["body"]) > 3:
            messages.append(msg)

    return messages


@app.get("/api/extract/{pid:path}")
async def extract_dossier(pid: str):
    async def generate():
        def send(event: str, data: dict):
            return f"event: {event}\ndata: {json.dumps(data)}\n\n"

        yield send("status", {"message": f"📁 Dossier ophalen: {pid}"})
        await asyncio.sleep(0)

        try:
            url = f"https://pid.wooverheid.nl/?pid={pid}"
            r = requests.get(url, timeout=15)
            soup = BeautifulSoup(r.text, "html.parser")
            docs = []
            for card in soup.select("li.woo-doc-card"):
                title_tag = card.select_one(".woo-doc-card-title a")
                meta_tag = card.select_one(".woo-doc-meta")
                if title_tag:
                    doc_id = title_tag["href"].strip("/")
                    meta = meta_tag.text.strip() if meta_tag else ""
                    pages_match = re.search(r'\d+', meta) if meta else None
                    pages = int(pages_match.group()) if pages_match else 0
                    if pages >= 3:
                        docs.append({"title": title_tag.text.strip(), "doc_id": doc_id, "meta": meta})
        except Exception as e:
            yield send("error", {"message": f"Kan dossier niet ophalen: {e}"})
            return

        yield send("status", {"message": f"📄 {len(docs)} document(en) gevonden"})
        await asyncio.sleep(0)

        all_messages = []

        with tempfile.TemporaryDirectory() as tmpdir:
            for doc in docs:
                doc_id = doc["doc_id"]
                title = doc["title"]
                yield send("status", {"message": f"⬇️ Downloaden: {title}"})
                await asyncio.sleep(0)

                pdf_path = os.path.join(tmpdir, f"{doc_id.replace('/', '_')}.pdf")
                try:
                    resp = requests.get(f"https://pid.wooverheid.nl/{doc_id}", timeout=30)
                    resp.raise_for_status()
                    with open(pdf_path, "wb") as f:
                        f.write(resp.content)
                except Exception as e:
                    yield send("status", {"message": f"⚠️ Download mislukt: {e}"})
                    continue

                try:
                    first_page = convert_from_path(pdf_path, dpi=300, last_page=1)[0]
                    first_text = pytesseract.image_to_string(first_page, lang="nld")
                except Exception as e:
                    yield send("status", {"message": f"⚠️ OCR eerste pagina mislukt: {e}"})
                    continue

                if detect_rejection(first_text):
                    yield send("status", {"message": f"❌ Overgeslagen — Woo-verzoek afgewezen"})
                    continue

                comm_types = detect_comm_type(first_text)
                yield send("status", {"message": f"📡 Type gedetecteerd: {', '.join(comm_types)}"})

                if "sms" not in comm_types and "whatsapp" not in comm_types:
                    yield send("status", {"message": f"⏭️ Overgeslagen — geen interne communicatie"})
                    continue

                yield send("status", {"message": f"🔎 OCR op alle pagina's — even geduld..."})
                await asyncio.sleep(0)

                try:
                    full_text = ocr_all_pages(pdf_path)
                except Exception as e:
                    yield send("status", {"message": f"⚠️ OCR mislukt: {e}"})
                    continue

                participants = extract_participants(full_text)
                yield send("status", {"message": f"👥 Deelnemers: {', '.join(participants) or 'onbekend'}"})
                await asyncio.sleep(0)

                messages = parse_messages(full_text, participants)
                yield send("status", {"message": f"✅ {len(messages)} berichten gevonden in '{title}'"})
                await asyncio.sleep(0)

                for m in messages:
                    m["dossier"] = pid
                    m["source_doc"] = doc_id
                    m["participants"] = ", ".join(participants)
                    all_messages.append(m)
                    yield send("message", m)
                    await asyncio.sleep(0)

        yield send("done", {"total": len(all_messages)})

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )
