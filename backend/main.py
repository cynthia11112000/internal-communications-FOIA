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

WOOGLE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "nl-NL,nl;q=0.9,en;q=0.8",
}


@app.get("/api/search")
def search_woogle(q: str = Query(...)):
    url = "https://woogle.wooverheid.nl/search"
    params = {"q": q, "page": 1, "country": "nl"}
    try:
        r = requests.get(url, params=params, timeout=15, headers=WOOGLE_HEADERS)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        results = []

        # Try multiple possible selectors since the site may have changed
        items = soup.select("li.sui-result")
        if not items:
            items = soup.select("li[class*='result']")
        if not items:
            items = soup.select(".search-result")

        for item in items:
            # Try multiple title selectors
            title_tag = (
                item.select_one("h3.woogle-result-title a") or
                item.select_one("h3 a") or
                item.select_one("a[data-resource]") or
                item.select_one("a[href*='pid']")
            )
            desc_tag = (
                item.select_one(".woogle-result-description span") or
                item.select_one(".woogle-result-description") or
                item.select_one("p")
            )
            tags = [t.text.strip() for t in item.select("span#tags") + item.select(".tag")]

            if title_tag:
                href = title_tag.get("href", "")
                # pid can be in data-resource, or embedded in href like /pid/nl.xxx
                pid = title_tag.get("data-resource", "")
                if not pid and "pid=" in href:
                    pid = href.split("pid=")[-1].split("&")[0]
                if not pid and "/pid/" in href:
                    pid = href.split("/pid/")[-1].strip("/")
                if not pid:
                    # Use the href path itself as the pid
                    pid = href.strip("/").replace("?pid=", "")

                results.append({
                    "title": title_tag.text.strip(),
                    "url": href,
                    "pid": pid,
                    "description": desc_tag.text.strip() if desc_tag else "",
                    "tags": tags,
                })

        return {"results": results, "debug_html_snippet": str(soup)[:500] if not results else ""}
    except Exception as e:
        return {"results": [], "error": str(e)}


@app.get("/api/dossier/{pid:path}")
def fetch_dossier(pid: str):
    # pid could be like "nl.mnre1058.2i.2024.135"
    url = f"https://pid.wooverheid.nl/?pid={pid}"
    try:
        r = requests.get(url, timeout=15, headers=WOOGLE_HEADERS)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        documents = []

        cards = soup.select("li.woo-doc-card")
        if not cards:
            cards = soup.select("[class*='doc-card']")
        if not cards:
            cards = soup.select("li[class*='doc']")

        for card in cards:
            title_tag = (
                card.select_one(".woo-doc-card-title a") or
                card.select_one("a")
            )
            meta_tag = (
                card.select_one(".woo-doc-meta") or
                card.select_one(".meta") or
                card.select_one("span")
            )
            if title_tag:
                doc_href = title_tag.get("href", "").strip("/")
                doc_id = doc_href
                meta = meta_tag.text.strip() if meta_tag else ""
                pages_match = re.search(r'\d+', meta) if meta else None
                pages = int(pages_match.group()) if pages_match else 0
                documents.append({
                    "title": title_tag.text.strip(),
                    "doc_id": doc_id,
                    "meta": meta,
                    "pages": pages,
                })

        return {"documents": documents, "dossier_url": url}
    except Exception as e:
        return {"documents": [], "error": str(e)}


def detect_comm_type(text):
    signals = {
        "sms":      ["sms.db", "FG ProMax", "Native Messages", "smsberichten", "SMS", "iMessage"],
        "whatsapp": ["WhatsApp", "appberichten", "whatsapp", "WA"],
        "email":    ["From:", "To:", "Subject:", "Sent:", "Van:", "Aan:", "Onderwerp:"],
        "signal":   ["Signal", "signal"],
        "telegram": ["Telegram", "telegram"],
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
        "niet in behandeling",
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


def try_pdfplumber_text(pdf_path):
    """Try to extract text using pdfplumber first (faster than OCR if text layer exists)."""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            text = ""
            for i, page in enumerate(pdf.pages):
                page_text = page.extract_text() or ""
                text += f"\n--- PAGE {i+1} ---\n" + page_text
            # If we got substantial text, use it
            if len(text.strip()) > 200:
                return text
    except Exception:
        pass
    return None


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

    blocks = re.split(r'Source\s+Info\s*:', full_text, flags=re.IGNORECASE)

    for block in blocks:
        msg = {}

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
        body_area = re.split(r'Status:', block)[0]
        has_redaction_marker = bool(re.search(r'5\.1\.2[ei]|5\.12[ei]|512[ei]', body_area, re.IGNORECASE))
        has_real_text = bool(re.search(r'[A-Za-z]{10,}', body_area))
        msg["redacted"] = has_redaction_marker and not has_real_text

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
            return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

        yield send("status", {"message": f"📁 Dossier ophalen: {pid}"})
        await asyncio.sleep(0)

        try:
            url = f"https://pid.wooverheid.nl/?pid={pid}"
            r = requests.get(url, timeout=15, headers=WOOGLE_HEADERS)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
            docs = []

            cards = soup.select("li.woo-doc-card")
            if not cards:
                cards = soup.select("[class*='doc-card']")

            for card in cards:
                title_tag = card.select_one(".woo-doc-card-title a") or card.select_one("a")
                meta_tag = card.select_one(".woo-doc-meta") or card.select_one(".meta")
                if title_tag:
                    doc_id = title_tag.get("href", "").strip("/")
                    meta = meta_tag.text.strip() if meta_tag else ""
                    pages_match = re.search(r'\d+', meta) if meta else None
                    pages = int(pages_match.group()) if pages_match else 0
                    # Include all docs (removed pages >= 3 filter to not miss short SMS docs)
                    docs.append({"title": title_tag.text.strip(), "doc_id": doc_id, "meta": meta, "pages": pages})
        except Exception as e:
            yield send("error", {"message": f"Kan dossier niet ophalen: {e}"})
            return

        yield send("status", {"message": f"📄 {len(docs)} document(en) gevonden"})
        await asyncio.sleep(0)

        if not docs:
            yield send("done", {"total": 0, "message": "Geen documenten in dit dossier gevonden."})
            return

        all_messages = []

        with tempfile.TemporaryDirectory() as tmpdir:
            for doc in docs:
                doc_id = doc["doc_id"]
                title = doc["title"]
                yield send("status", {"message": f"⬇️ Downloaden: {title} ({doc_id})"})
                await asyncio.sleep(0)

                if not doc_id:
                    yield send("status", {"message": f"⚠️ Geen doc_id gevonden, overgeslagen"})
                    continue

                pdf_path = os.path.join(tmpdir, f"{doc_id.replace('/', '_')}.pdf")
                try:
                    doc_url = f"https://pid.wooverheid.nl/{doc_id}"
                    resp = requests.get(doc_url, timeout=30, headers=WOOGLE_HEADERS)
                    resp.raise_for_status()

                    content_type = resp.headers.get("Content-Type", "")
                    if "html" in content_type:
                        yield send("status", {"message": f"⚠️ Geen PDF ontvangen (HTML terug), doc_url={doc_url}"})
                        continue

                    with open(pdf_path, "wb") as f:
                        f.write(resp.content)
                except Exception as e:
                    yield send("status", {"message": f"⚠️ Download mislukt: {e}"})
                    continue

                # First try fast text extraction
                yield send("status", {"message": f"📖 Tekst extraheren: {title}"})
                first_text = None
                try:
                    extracted = try_pdfplumber_text(pdf_path)
                    if extracted:
                        first_text = extracted[:3000]
                        full_text_fast = extracted
                    else:
                        first_page = convert_from_path(pdf_path, dpi=200, last_page=1)[0]
                        first_text = pytesseract.image_to_string(first_page, lang="nld")
                        full_text_fast = None
                except Exception as e:
                    yield send("status", {"message": f"⚠️ Tekst extractie eerste pagina mislukt: {e}"})
                    continue

                if detect_rejection(first_text):
                    yield send("status", {"message": f"❌ Overgeslagen — Woo-verzoek afgewezen"})
                    continue

                comm_types = detect_comm_type(first_text)
                yield send("status", {"message": f"📡 Type gedetecteerd: {', '.join(comm_types)}"})

                is_comm = any(t in comm_types for t in ["sms", "whatsapp", "signal", "telegram"])

                if not is_comm:
                    # Also check a few more pages before skipping
                    try:
                        more_pages = convert_from_path(pdf_path, dpi=150, last_page=min(3, doc["pages"] or 3))
                        more_text = " ".join(pytesseract.image_to_string(p, lang="nld") for p in more_pages[1:])
                        extra_types = detect_comm_type(more_text)
                        if any(t in extra_types for t in ["sms", "whatsapp", "signal", "telegram"]):
                            comm_types = extra_types
                            is_comm = True
                    except Exception:
                        pass

                if not is_comm:
                    yield send("status", {"message": f"⏭️ Overgeslagen — geen bekende communicatie ({', '.join(comm_types)})"})
                    continue

                yield send("status", {"message": f"🔎 OCR op alle pagina's — even geduld..."})
                await asyncio.sleep(0)

                try:
                    if full_text_fast:
                        full_text = full_text_fast
                    else:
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


@app.get("/api/download/{doc_id:path}")
def download_doc(doc_id: str):
    url = f"https://pid.wooverheid.nl/{doc_id}"
    try:
        resp = requests.get(url, stream=True, timeout=30, headers=WOOGLE_HEADERS)
        resp.raise_for_status()
        filename = doc_id.replace('/', '_') + '.pdf'
        headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
        return StreamingResponse(resp.iter_content(chunk_size=8192),
                                 media_type=resp.headers.get('Content-Type', 'application/pdf'),
                                 headers=headers)
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/debug/search-html")
def debug_search_html(q: str = Query(...)):
    """Debug endpoint: returns raw HTML snippet from search for selector debugging."""
    url = "https://woogle.wooverheid.nl/search"
    params = {"q": q, "page": 1, "country": "nl"}
    try:
        r = requests.get(url, params=params, timeout=15, headers=WOOGLE_HEADERS)
        soup = BeautifulSoup(r.text, "html.parser")
        # Find all list items and links as clue
        items = soup.select("li")[:5]
        return {
            "status_code": r.status_code,
            "url": r.url,
            "li_count": len(soup.select("li")),
            "first_5_li": [str(i)[:300] for i in items],
            "title": soup.title.text if soup.title else "",
        }
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/debug/dossier-html")
def debug_dossier_html(pid: str = Query(...)):
    """Debug endpoint: returns raw HTML snippet from dossier page for selector debugging."""
    url = f"https://pid.wooverheid.nl/?pid={pid}"
    try:
        r = requests.get(url, timeout=15, headers=WOOGLE_HEADERS)
        soup = BeautifulSoup(r.text, "html.parser")
        items = soup.select("li")[:5]
        return {
            "status_code": r.status_code,
            "url": r.url,
            "li_count": len(soup.select("li")),
            "first_5_li": [str(i)[:400] for i in items],
            "title": soup.title.text if soup.title else "",
            "all_classes": list(set(c for tag in soup.find_all(class_=True) for c in tag.get("class", []))),
        }
    except Exception as e:
        return {"error": str(e)}

