import { Fragment, ReactNode } from "react";

// Just the Markdown the report uses: headings, bullets, quotes, **bold** and _italic_.
// Builds React elements (never raw HTML), so nothing in the text can inject markup.

function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|_[^_]+_|\*[^*]+\*)/g).map((part, i) => {
    if (/^\*\*.+\*\*$/.test(part)) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (/^(_.+_|\*.+\*)$/.test(part)) return <em key={i}>{part.slice(1, -1)}</em>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}

export default function Markdown({ text, typing = false }: { text: string; typing?: boolean }) {
  const blocks: ReactNode[] = [];
  let bullets: string[] = [];
  const flush = () => {
    if (bullets.length) blocks.push(<ul key={blocks.length}>{bullets.map((b, i) => <li key={i}>{inline(b)}</li>)}</ul>);
    bullets = [];
  };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (/^[-*] /.test(line)) { bullets.push(line.slice(2)); continue; }
    flush();
    if (!line) continue;
    if (line.startsWith("### ") || line.startsWith("## ")) blocks.push(<h3 key={blocks.length}>{line.replace(/^#+ /, "")}</h3>);
    else if (line.startsWith("> ")) blocks.push(<blockquote key={blocks.length}>{inline(line.slice(2))}</blockquote>);
    else if (/^_Data as of .*_$/.test(line)) blocks.push(<p key={blocks.length} className="as-of">{line.slice(1, -1)}</p>);
    else blocks.push(<p key={blocks.length}>{inline(line)}</p>);
  }
  flush();
  return <div className="note">{blocks}{typing && <span className="cursor" />}</div>;
}
