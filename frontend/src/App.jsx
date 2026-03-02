import { useState, useRef, useEffect, useCallback } from "react";

const API = "http://localhost:8000/api";

// ─── Utilities ─────────────────────────────────────────────────────────────
function formatTime(ts) {
  if (!ts) return "";
  const d = new Date(ts.replace(/(\d{2})-(\d{2})-(\d{4})/, "$3-$2-$1"));
  if (isNaN(d)) return ts;
  return d.toLocaleString("nl-NL", {
    day: "2-digit", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

function formatDateLabel(ts) {
  if (!ts) return "";
  const date = ts.split(" ")[0];
  const [d, m, y] = date.split("-");
  return new Date(`${y}-${m}-${d}`).toLocaleDateString("nl-NL", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  });
}

function initials(name) {
  return (name || "?").split(" ").filter(Boolean).map(w => w[0]).join("").slice(0, 2).toUpperCase();
}

function avatarColor(name) {
  const p = ["#1a6fb5","#d4601a","#1f8f5a","#7a3fa0","#b52a2a","#0f7a6e","#3a4a5c","#b54400"];
  return p[(name || "").split("").reduce((a, c) => a + c.charCodeAt(0), 0) % p.length];
}

function groupMessagesByDate(messages) {
  const groups = {};
  messages.forEach(m => {
    const key = (m.timestamp || "").split(" ")[0] || "?";
    if (!groups[key]) groups[key] = [];
    groups[key].push(m);
  });
  return groups;
}

// ─── Design tokens ─────────────────────────────────────────────────────────
const C = {
  bg:          "#ffffff",
  sidebarBg:   "#f5f5f7",
  border:      "rgba(0,0,0,0.08)",
  blue:        "#007AFF",
  bubbleSelf:  "#007AFF",
  bubbleOther: "#e9e9eb",
  textDark:    "#1c1c1e",
  textMid:     "#48484a",
  textLight:   "#8e8e93",
  red:         "#ff3b30",
  orange:      "#ff9500",
  green:       "#34c759",
};

const FONT = "'SF Pro Text', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif";
const FONT_DISPLAY = "'SF Pro Display', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif";

// ─── Tiny sub-components ───────────────────────────────────────────────────
function Avatar({ name, size = 32 }) {
  return (
    <div style={{
      width: size, height: size, borderRadius: "50%",
      background: avatarColor(name),
      display: "flex", alignItems: "center", justifyContent: "center",
      color: "#fff", fontSize: size * 0.34, fontWeight: 700,
      flexShrink: 0, fontFamily: FONT,
      letterSpacing: "-0.3px",
    }}>
      {initials(name)}
    </div>
  );
}

function Spinner({ size = 16, color = C.blue }) {
  return (
    <div style={{
      width: size, height: size, borderRadius: "50%",
      border: `2px solid ${color}22`,
      borderTopColor: color,
      animation: "spin 0.7s linear infinite",
      flexShrink: 0,
    }} />
  );
}

function Tag({ children, color = C.blue }) {
  return (
    <span style={{
      display: "inline-block",
      background: color + "18", color,
      border: `1px solid ${color}33`,
      borderRadius: 20, padding: "1px 8px",
      fontSize: 10, fontWeight: 600, letterSpacing: "0.3px",
      fontFamily: FONT,
    }}>
      {children}
    </span>
  );
}

// ─── Search panel ──────────────────────────────────────────────────────────
function SearchPanel({ onSelectDossier }) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState("");

  const doSearch = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    setSearched(false);
    try {
      const res = await fetch(`${API}/search?q=${encodeURIComponent(query)}`);
      const data = await res.json();
      setResults(data.results || []);
      setSearched(true);
      if (data.error) setError(data.error);
    } catch (e) {
      setError("Kan backend niet bereiken: " + e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", fontFamily: FONT }}>
      {/* Header */}
      <div style={{ padding: "20px 18px 14px", borderBottom: `1px solid ${C.border}` }}>
        <div style={{
          fontSize: 11, fontWeight: 600, color: C.textLight,
          letterSpacing: "0.7px", textTransform: "uppercase", marginBottom: 12,
          fontFamily: FONT_DISPLAY,
        }}>
          Woogle FOIA Viewer
        </div>
        <div style={{ display: "flex", gap: 6 }}>
          <input
            value={query}
            onChange={e => setQuery(e.target.value)}
            onKeyDown={e => e.key === "Enter" && doSearch()}
            placeholder="Zoek dossier... bijv. Rutte Grapperhaus"
            style={{
              flex: 1, padding: "8px 12px", borderRadius: 9,
              border: `1px solid ${C.border}`,
              background: "rgba(116,116,128,0.1)",
              fontSize: 13, color: C.textDark, fontFamily: FONT,
              outline: "none",
            }}
          />
          <button
            onClick={doSearch}
            disabled={loading}
            style={{
              padding: "8px 14px", borderRadius: 9,
              background: C.blue, color: "#fff", border: "none",
              fontSize: 13, fontWeight: 600, cursor: "pointer",
              display: "flex", alignItems: "center", gap: 6,
              opacity: loading ? 0.6 : 1,
            }}
          >
            {loading ? <Spinner size={13} color="#fff" /> : "🔍"}
          </button>
        </div>
        {error && (
          <div style={{ marginTop: 8, fontSize: 11, color: C.red }}>⚠️ {error}</div>
        )}
      </div>

      {/* Results */}
      <div style={{ flex: 1, overflowY: "auto", padding: "6px 0" }}>
        {!searched && !loading && (
          <div style={{
            padding: "32px 18px", textAlign: "center",
            color: C.textLight, fontSize: 13,
          }}>
            <div style={{ fontSize: 36, marginBottom: 10 }}>🗂️</div>
            Zoek naar een Woogle dossier om berichten te extraheren
          </div>
        )}

        {searched && results.length === 0 && (
          <div style={{ padding: "32px 18px", textAlign: "center", color: C.textLight, fontSize: 13 }}>
            Geen resultaten gevonden
            {error && <div style={{ marginTop: 8, fontSize: 10, color: C.red, wordBreak: "break-word" }}>{error}</div>}
          </div>
        )}

        {results.map((r, i) => (
          <button
            key={i}
            onClick={() => onSelectDossier(r)}
            style={{
              width: "100%", textAlign: "left", background: "transparent",
              border: "none", cursor: "pointer",
              padding: "10px 16px", borderRadius: 0,
              borderBottom: `1px solid ${C.border}`,
              transition: "background 0.12s",
            }}
            onMouseEnter={e => e.currentTarget.style.background = "rgba(0,122,255,0.06)"}
            onMouseLeave={e => e.currentTarget.style.background = "transparent"}
          >
            <div style={{ display: "flex", alignItems: "flex-start", gap: 10 }}>
              <div style={{
                width: 36, height: 36, borderRadius: 8,
                background: "rgba(0,122,255,0.1)",
                display: "flex", alignItems: "center", justifyContent: "center",
                fontSize: 18, flexShrink: 0,
              }}>
                📁
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{
                  fontSize: 13, fontWeight: 600, color: C.textDark,
                  marginBottom: 2, lineHeight: 1.3,
                }}>
                  {r.title}
                </div>
                {r.description && (
                  <div style={{
                    fontSize: 11, color: C.textLight,
                    overflow: "hidden", display: "-webkit-box",
                    WebkitLineClamp: 2, WebkitBoxOrient: "vertical",
                    lineHeight: 1.4,
                  }}>
                    {r.description}
                  </div>
                )}
                {r.tags?.length > 0 && (
                  <div style={{ marginTop: 5, display: "flex", flexWrap: "wrap", gap: 3 }}>
                    {r.tags.slice(0, 3).map((t, ti) => <Tag key={ti}>{t}</Tag>)}
                  </div>
                )}
              </div>
              <div style={{ color: C.blue, fontSize: 16, marginTop: 2 }}>›</div>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}

// ─── Dossier detail panel ──────────────────────────────────────────────────
function DossierPanel({ dossier, onExtract, onBack }) {
  const [docs, setDocs] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    fetch(`${API}/dossier/${dossier.pid}`)
      .then(r => r.json())
      .then(data => { setDocs(data.documents || []); setLoading(false); })
      .catch(() => { setDocs([]); setLoading(false); });
  }, [dossier.pid]);

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", fontFamily: FONT }}>
      <div style={{ padding: "14px 16px", borderBottom: `1px solid ${C.border}` }}>
        <button
          onClick={onBack}
          style={{
            background: "none", border: "none", color: C.blue,
            fontSize: 13, cursor: "pointer", padding: "0 0 8px",
            display: "flex", alignItems: "center", gap: 4,
          }}
        >
          ‹ Terug
        </button>
        <div style={{ fontSize: 13, fontWeight: 600, color: C.textDark, lineHeight: 1.35 }}>
          {dossier.title}
        </div>
        <div style={{ fontSize: 11, color: C.textLight, marginTop: 2, wordBreak: "break-all" }}>
          {dossier.pid}
        </div>
      </div>

      <div style={{ flex: 1, overflowY: "auto", padding: "8px 0" }}>
        {loading && (
          <div style={{ padding: 24, display: "flex", justifyContent: "center" }}>
            <Spinner size={22} />
          </div>
        )}

        {!loading && docs?.length === 0 && (
          <div style={{ padding: 20, color: C.textLight, fontSize: 13, textAlign: "center" }}>
            Geen documenten gevonden
          </div>
        )}

        {!loading && docs?.map((doc, i) => (
          <div key={i} style={{
            padding: "9px 14px", borderBottom: `1px solid ${C.border}`,
          }}>
            <div style={{ fontSize: 12, fontWeight: 500, color: C.textDark, marginBottom: 2 }}>
              {doc.title}
            </div>
            <div style={{ fontSize: 10, color: C.textLight }}>{doc.meta}</div>
          </div>
        ))}
      </div>

      <div style={{ padding: 14, borderTop: `1px solid ${C.border}` }}>
        <button
          onClick={() => onExtract(dossier)}
          style={{
            width: "100%", padding: "11px",
            background: C.blue, color: "#fff",
            border: "none", borderRadius: 10,
            fontSize: 14, fontWeight: 600, cursor: "pointer",
            fontFamily: FONT,
          }}
        >
          ⚡ Berichten extraheren
        </button>
      </div>
    </div>
  );
}

// ─── Message bubble ─────────────────────────────────────────────────────────
function MessageBubble({ msg, isSelf, showName }) {
  const isRedacted = msg.redacted === true || msg.redacted === "true" || msg.redacted === "TRUE";

  return (
    <div style={{
      display: "flex",
      flexDirection: isSelf ? "row-reverse" : "row",
      alignItems: "flex-end",
      gap: 7, marginBottom: 2, padding: "0 14px",
    }}>
      <div style={{ width: 26, flexShrink: 0 }}>
        {!isSelf && showName && <Avatar name={msg.from} size={26} />}
      </div>

      <div style={{
        display: "flex", flexDirection: "column",
        alignItems: isSelf ? "flex-end" : "flex-start",
        maxWidth: "70%",
      }}>
        {!isSelf && showName && (
          <span style={{ fontSize: 10, color: C.textLight, marginBottom: 2, marginLeft: 4, fontWeight: 500 }}>
            {msg.from}
          </span>
        )}

        <div style={{
          background: isRedacted
            ? `${C.red}0f`
            : isSelf ? C.bubbleSelf : C.bubbleOther,
          color: isRedacted ? C.red : isSelf ? "#fff" : C.textDark,
          borderRadius: isSelf ? "18px 18px 4px 18px" : "18px 18px 18px 4px",
          padding: "8px 13px", fontSize: 14.5, lineHeight: 1.45,
          fontFamily: FONT, fontWeight: 400,
          border: isRedacted ? `1px dashed ${C.red}55` : "none",
          boxShadow: "0 1px 2px rgba(0,0,0,0.07)",
          wordBreak: "break-word",
        }}>
          {isRedacted
            ? <span style={{ fontStyle: "italic", opacity: 0.75 }}>████████████</span>
            : msg.body}
        </div>

        <div style={{
          display: "flex", alignItems: "center", gap: 5,
          marginTop: 3, padding: "0 4px",
          flexDirection: isSelf ? "row-reverse" : "row",
        }}>
          <span style={{ fontSize: 10, color: C.textLight }}>{formatTime(msg.timestamp)}</span>
          {isRedacted && (
            <span style={{
              fontSize: 9, background: `${C.red}15`, color: C.red,
              border: `1px solid ${C.red}30`, borderRadius: 20,
              padding: "1px 6px", fontWeight: 600, letterSpacing: "0.3px",
            }}>
              🔒 ART. 5.1.2e WOO
            </span>
          )}
          {!isRedacted && msg.status && (
            <span style={{ fontSize: 9, color: isSelf ? "rgba(255,255,255,0.6)" : C.textLight }}>
              {msg.status === "Read" ? "✓✓" : msg.status === "Delivered" ? "✓" : ""}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

function DateDivider({ dateKey }) {
  const label = (() => {
    const [d, m, y] = dateKey.split("-");
    const date = new Date(`${y}-${m}-${d}`);
    return isNaN(date) ? dateKey : date.toLocaleDateString("nl-NL", {
      weekday: "long", day: "numeric", month: "long", year: "numeric",
    });
  })();

  return (
    <div style={{
      display: "flex", alignItems: "center", gap: 10,
      padding: "14px 18px 6px",
    }}>
      <div style={{ flex: 1, height: 1, background: C.border }} />
      <span style={{
        fontSize: 10, color: C.textLight, fontWeight: 500,
        textTransform: "capitalize", whiteSpace: "nowrap",
        letterSpacing: "0.2px", fontFamily: FONT,
      }}>{label}</span>
      <div style={{ flex: 1, height: 1, background: C.border }} />
    </div>
  );
}

// ─── Chat view ──────────────────────────────────────────────────────────────
function ChatView({ dossier, messages, log, extracting, onNewSearch }) {
  const endRef = useRef(null);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, log]);

  const sorted = [...messages].sort((a, b) => (a.timestamp || "").localeCompare(b.timestamp || ""));
  const grouped = groupMessagesByDate(sorted);
  const participants = (messages[0]?.participants || "").split(",").map(s => s.trim());
  const owner = participants[1] || "";
  const redactedCount = messages.filter(m => m.redacted === true || m.redacted === "true" || m.redacted === "TRUE").length;

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", background: C.bg }}>
      {/* Chat header */}
      <div style={{
        padding: "12px 18px", borderBottom: `1px solid ${C.border}`,
        background: "rgba(248,248,248,0.95)", backdropFilter: "blur(20px)",
        display: "flex", alignItems: "center", gap: 12,
      }}>
        <div style={{ display: "flex" }}>
          {participants.slice(0, 2).map((p, i) => (
            <div key={i} style={{ marginLeft: i > 0 ? -8 : 0 }}>
              <Avatar name={p} size={36} />
            </div>
          ))}
        </div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 14, fontWeight: 600, color: C.textDark, fontFamily: FONT_DISPLAY }}>
            {participants.slice(0, 2).join(" & ") || dossier?.title || "Extractie"}
          </div>
          <div style={{ fontSize: 11, color: C.textLight, fontFamily: FONT }}>
            {messages.length} berichten
            {redactedCount > 0 && ` · 🔒 ${redactedCount} geredacteerd`}
          </div>
        </div>
        <button
          onClick={onNewSearch}
          style={{
            background: "rgba(116,116,128,0.12)", border: "none",
            color: C.textMid, borderRadius: 8, padding: "6px 12px",
            fontSize: 12, fontWeight: 500, cursor: "pointer", fontFamily: FONT,
          }}
        >
          Nieuw zoeken
        </button>
        <button
          onClick={() => {
            const docId = (messages && messages.length > 0 && messages[0].source_doc) ? messages[0].source_doc : dossier.pid;
            window.open(`${API}/download/${encodeURIComponent(docId)}`, "_blank");
          }}
          style={{
            marginLeft: 8,
            background: "transparent",
            border: `1px solid ${C.border}`,
            color: C.textMid, borderRadius: 8, padding: "6px 12px",
            fontSize: 12, fontWeight: 500, cursor: "pointer", fontFamily: FONT,
          }}
        >
          Bekijk origineel
        </button>
      </div>

      {/* Log / messages */}
      <div style={{ flex: 1, overflowY: "auto", background: C.bg }}>
        {/* Live log */}
        {log.length > 0 && (
          <div style={{
            margin: "12px 14px", padding: "10px 14px",
            background: "#f5f5f7", borderRadius: 10,
            border: `1px solid ${C.border}`,
          }}>
            <div style={{ fontSize: 10, fontWeight: 600, color: C.textLight, marginBottom: 6, letterSpacing: "0.5px", textTransform: "uppercase" }}>
              Pipeline log
            </div>
            {log.map((l, i) => (
              <div key={i} style={{ fontSize: 11, color: C.textMid, lineHeight: 1.6, fontFamily: "monospace" }}>
                {l}
              </div>
            ))}
            {extracting && (
              <div style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 6 }}>
                <Spinner size={11} color={C.blue} />
                <span style={{ fontSize: 11, color: C.blue, fontFamily: FONT }}>Bezig...</span>
              </div>
            )}
          </div>
        )}

        {/* Messages */}
        {Object.entries(grouped).map(([date, msgs]) => (
          <div key={date}>
            <DateDivider dateKey={date} />
            {msgs.map((msg, i) => {
              const prev = msgs[i - 1];
              return (
                <MessageBubble
                  key={i}
                  msg={msg}
                  isSelf={msg.from === owner}
                  showName={!prev || prev.from !== msg.from}
                />
              );
            })}
          </div>
        ))}

        {messages.length === 0 && !extracting && log.length === 0 && (
          <div style={{
            display: "flex", flexDirection: "column",
            alignItems: "center", justifyContent: "center",
            height: "60%", color: C.textLight, fontSize: 14,
          }}>
            <div style={{ fontSize: 40, marginBottom: 10 }}>💬</div>
            Geen berichten gevonden
          </div>
        )}

        <div ref={endRef} style={{ height: 20 }} />
      </div>

      {/* Footer */}
      <div style={{
        padding: "6px 16px", borderTop: `1px solid ${C.border}`,
        background: "#f5f5f7", fontSize: 10, color: C.textLight,
        fontFamily: FONT, display: "flex", gap: 10, flexWrap: "wrap",
      }}>
        <span>📁 {dossier?.pid}</span>
        <span style={{ opacity: 0.4 }}>·</span>
        <span>Woogle / Cellebrite pipeline</span>
      </div>
    </div>
  );
}

// ─── App shell ──────────────────────────────────────────────────────────────
export default function App() {
  const [view, setView] = useState("search"); // search | dossier | chat
  const [selectedDossier, setSelectedDossier] = useState(null);
  const [messages, setMessages] = useState([]);
  const [log, setLog] = useState([]);
  const [extracting, setExtracting] = useState(false);
  const esRef = useRef(null);

  const handleSelectDossier = (dossier) => {
    setSelectedDossier(dossier);
    setView("dossier");
  };

  const handleExtract = useCallback((dossier) => {
    setMessages([]);
    setLog([]);
    setExtracting(true);
    setView("chat");

    if (esRef.current) esRef.current.close();

    // Use the pid as-is in the path (FastAPI {pid:path} handles decoding)
    const es = new EventSource(`${API}/extract/${dossier.pid}`);
    esRef.current = es;

    es.addEventListener("status", e => {
      const data = JSON.parse(e.data);
      setLog(prev => [...prev, data.message]);
    });

    es.addEventListener("message", e => {
      const msg = JSON.parse(e.data);
      setMessages(prev => [...prev, msg]);
    });

    es.addEventListener("error", e => {
      try {
        const data = JSON.parse(e.data);
        setLog(prev => [...prev, `❌ ${data.message}`]);
      } catch {}
      setExtracting(false);
      es.close();
    });

    es.addEventListener("done", e => {
      const data = JSON.parse(e.data);
      setLog(prev => [...prev, `✅ Klaar — ${data.total} berichten geëxtraheerd`]);
      setExtracting(false);
      es.close();
    });
  }, []);

  return (
    <>
      <style>{`
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { background: ${C.bg}; overflow: hidden; }
        @keyframes spin { to { transform: rotate(360deg); } }
        ::-webkit-scrollbar { width: 5px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: rgba(0,0,0,0.13); border-radius: 3px; }
        input::placeholder { color: #aeaeb2; }
        button:focus { outline: none; }
      `}</style>

      <div style={{ display: "flex", height: "100vh", width: "100vw", fontFamily: FONT }}>
        {/* Left sidebar */}
        <div style={{
          width: 300, flexShrink: 0,
          borderRight: `1px solid ${C.border}`,
          background: C.sidebarBg,
          display: "flex", flexDirection: "column",
        }}>
          {view === "search" && (
            <SearchPanel onSelectDossier={handleSelectDossier} />
          )}
          {view === "dossier" && selectedDossier && (
            <DossierPanel
              dossier={selectedDossier}
              onExtract={handleExtract}
              onBack={() => setView("search")}
            />
          )}
          {view === "chat" && (
            <SearchPanel onSelectDossier={handleSelectDossier} />
          )}
        </div>

        {/* Main chat area */}
        <div style={{ flex: 1, minWidth: 0 }}>
          {view === "chat" && selectedDossier ? (
            <ChatView
              dossier={selectedDossier}
              messages={messages}
              log={log}
              extracting={extracting}
              onNewSearch={() => setView("search")}
            />
          ) : (
            <div style={{
              display: "flex", flexDirection: "column",
              alignItems: "center", justifyContent: "center",
              height: "100%", color: C.textLight, gap: 12,
              userSelect: "none",
            }}>
              <div style={{ fontSize: 56 }}>🔍</div>
              <div style={{ fontSize: 17, fontWeight: 500, color: C.textMid }}>
                Woogle FOIA Chat Viewer
              </div>
              <div style={{ fontSize: 13, maxWidth: 280, textAlign: "center", lineHeight: 1.5 }}>
                Zoek een dossier links, selecteer het en klik op "Berichten extraheren"
              </div>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
