# Woogle FOIA Chat Viewer

Zoek WOO-dossiers, extraheer SMS/WhatsApp-berichten en bekijk ze als iMessage-bubbels.

---

## Installatie (eenmalig, ~10 minuten)

### Stap 1 — Installeer Docker Desktop
Ga naar https://www.docker.com/products/docker-desktop  
Download de **Mac** versie en installeer het (sleep naar Applications).  
Start Docker Desktop. Je ziet een walvis-icoontje in je menubalk als het draait.

### Stap 2 — Open dit project in VS Code
1. Open VS Code
2. Klik op **File → Open Folder**
3. Kies de map `woogle-foia-app`

### Stap 3 — Open een terminal in VS Code
Klik op **Terminal → New Terminal** (of druk op `` Ctrl+` ``)

### Stap 4 — Start de app
Typ dit commando en druk op Enter:

```bash
docker compose up --build
```

De eerste keer duurt dit 3–5 minuten (het installeert Tesseract, Python packages, etc.).  
Je ziet veel tekst voorbijkomen — dat is normaal.

### Stap 5 — Open de app
Als je ziet: `Local: http://localhost:3000`  
Open dan je browser en ga naar: **http://localhost:3000**

---

## Gebruik

1. **Zoek** een dossier — typ bijv. `Rutte Grapperhaus` of `avondklok berichtenverkeer`
2. **Klik** op een zoekresultaat om de documenten te bekijken
3. **Klik op "Berichten extraheren"** — de pipeline start automatisch
4. Volg de **live voortgang** in het logvenster
5. Berichten verschijnen als **iMessage-bubbels** zodra ze gevonden worden

---

## De app stoppen

Druk in de terminal op `Ctrl+C`, dan:

```bash
docker compose down
```

## De app later opnieuw starten

```bash
docker compose up
```

(Zonder `--build` — dat is alleen de eerste keer nodig)

---

## Projectstructuur

```
woogle-foia-app/
├── docker-compose.yml      ← start alles met 1 commando
├── backend/
│   ├── main.py             ← Python pipeline (FastAPI)
│   ├── requirements.txt
│   └── Dockerfile
└── frontend/
    ├── src/App.jsx         ← React interface
    └── Dockerfile
```

De pipeline-code staat in `backend/main.py` — dit is dezelfde logica als je Colab notebook, maar nu als een API die de frontend aanroept.

---

## Problemen?

| Probleem | Oplossing |
|----------|-----------|
| "Cannot connect to Docker daemon" | Start Docker Desktop app |
| Pagina laadt niet op localhost:3000 | Wacht tot je `Local: http://localhost:3000` ziet in terminal |
| "Port already in use" | `docker compose down` en opnieuw proberen |
| Geen zoekresultaten | Controleer je internetverbinding |
