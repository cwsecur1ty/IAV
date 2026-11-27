// A deliberately small Markdown renderer for lab briefings and API messages.
// It builds React elements directly (never HTML strings, never dangerouslySetInnerHTML), so any HTML in
// the source is shown as text. Supported: paragraphs, "-"/"*" and "1." lists, "#" headings (rendered as
// h4), `inline code`, **bold** and _emphasis_/*emphasis*. Everything else stays literal.
import type { ReactNode } from "react";

// Emphasis markers only count at word boundaries, so snake_case names and "a * b" stay literal.
const INLINE =
  /(`[^`\n]+`|\*\*[^*\n]+\*\*|(?<!\w)__[^_\n]+__(?!\w)|(?<![\w*])\*[^*\s][^*\n]*\*(?![\w*])|(?<!\w)_[^_\s][^_\n]*_(?!\w))/g;

export function renderInline(text: string, keyPrefix = "i"): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let n = 0;
  for (const m of text.matchAll(INLINE)) {
    const tok = m[0];
    const start = m.index ?? 0;
    if (start > last) out.push(text.slice(last, start));
    const key = `${keyPrefix}-${n++}`;
    if (tok.startsWith("`")) {
      out.push(
        <code key={key} className="mono">
          {tok.slice(1, -1)}
        </code>,
      );
    } else if (tok.startsWith("**") || tok.startsWith("__")) {
      out.push(<b key={key}>{renderInline(tok.slice(2, -2), key)}</b>);
    } else {
      out.push(<em key={key}>{renderInline(tok.slice(1, -1), key)}</em>);
    }
    last = start + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

type Block =
  | { kind: "p"; lines: string[] }
  | { kind: "ul"; items: string[] }
  | { kind: "ol"; items: string[] }
  | { kind: "h"; text: string };

const UL = /^\s*[-*+]\s+(.*)$/;
const OL = /^\s*\d+[.)]\s+(.*)$/;
const H = /^\s*#{1,6}\s+(.*)$/;

function parseBlocks(src: string): Block[] {
  const blocks: Block[] = [];
  let cur: Block | null = null;
  const flush = () => {
    if (cur) blocks.push(cur);
    cur = null;
  };
  for (const raw of src.replace(/\r\n?/g, "\n").split("\n")) {
    const line = raw.trimEnd();
    if (!line.trim()) {
      flush();
      continue;
    }
    const h = H.exec(line);
    const ul = UL.exec(line);
    const ol = OL.exec(line);
    if (h) {
      flush();
      blocks.push({ kind: "h", text: h[1] ?? "" });
    } else if (ul) {
      if (!cur || cur.kind !== "ul") {
        flush();
        cur = { kind: "ul", items: [] };
      }
      cur.items.push(ul[1] ?? "");
    } else if (ol) {
      if (!cur || cur.kind !== "ol") {
        flush();
        cur = { kind: "ol", items: [] };
      }
      cur.items.push(ol[1] ?? "");
    } else if (cur && (cur.kind === "ul" || cur.kind === "ol") && /^\s+/.test(raw)) {
      // indented continuation of the previous list item
      const items = cur.items;
      items[items.length - 1] = `${items[items.length - 1] ?? ""} ${line.trim()}`;
    } else {
      if (!cur || cur.kind !== "p") {
        flush();
        cur = { kind: "p", lines: [] };
      }
      cur.lines.push(line.trim());
    }
  }
  flush();
  return blocks;
}

export function Markdown({ source, className }: { source: string | null | undefined; className?: string }) {
  if (!source || !source.trim()) return null;
  const blocks = parseBlocks(source);
  return (
    <div className={["md", className].filter(Boolean).join(" ")}>
      {blocks.map((b, i) => {
        const k = `b${i}`;
        switch (b.kind) {
          case "h":
            return <h4 key={k}>{renderInline(b.text, k)}</h4>;
          case "ul":
            return (
              <ul key={k}>
                {b.items.map((it, j) => (
                  <li key={j}>{renderInline(it, `${k}-${j}`)}</li>
                ))}
              </ul>
            );
          case "ol":
            return (
              <ol key={k}>
                {b.items.map((it, j) => (
                  <li key={j}>{renderInline(it, `${k}-${j}`)}</li>
                ))}
              </ol>
            );
          default:
            return <p key={k}>{renderInline(b.lines.join(" "), k)}</p>;
        }
      })}
    </div>
  );
}

/** One line of inline Markdown (for API messages such as notLaunchableReason). */
export function InlineMd({ text }: { text: string | null | undefined }) {
  if (!text) return null;
  return <>{renderInline(text)}</>;
}
