import React from "react";

interface MarkdownMessageProps {
  content: string;
  className?: string;
}

function renderInline(text: string): React.ReactNode[] {
  const tokenRegex = /(\*\*[^*]+\*\*|`[^`]+`|\[Source\s+\d+(?:[^\]]*)\]|\*[^*\n]+\*)/g;
  const parts: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      parts.push(
        <strong key={key++} className="font-semibold text-slate-900">
          {token.slice(2, -2)}
        </strong>,
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      parts.push(
        <code key={key++} className="px-1 py-0.5 rounded bg-slate-100 text-emerald-800 font-mono text-[11px]">
          {token.slice(1, -1)}
        </code>,
      );
    } else if (token.startsWith("[Source")) {
      parts.push(
        <span
          key={key++}
          className="inline-flex items-center px-1.5 py-0.5 mx-0.5 rounded bg-emerald-100 border border-emerald-300/70 text-emerald-900 text-[10px] font-semibold align-baseline"
        >
          {token}
        </span>,
      );
    } else if (token.startsWith("*") && token.endsWith("*")) {
      parts.push(
        <em key={key++} className="italic">
          {token.slice(1, -1)}
        </em>,
      );
    } else {
      parts.push(token);
    }
    lastIndex = tokenRegex.lastIndex;
  }
  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

function isTableRow(line: string): boolean {
  const s = line.trim();
  return s.startsWith("|") && s.endsWith("|") && s.length >= 3;
}

function isTableSeparator(line: string): boolean {
  const s = line.trim();
  return isTableRow(s) && /^\|(?:\s*:?-{2,}:?\s*\|)+$/.test(s);
}

function parseTableCells(line: string): string[] {
  return line
    .trim()
    .slice(1, -1)
    .split("|")
    .map((c) => c.trim());
}

export const MarkdownMessage: React.FC<MarkdownMessageProps> = ({ content, className = "" }) => {
  const lines = (content || "").replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockKey = 0;

  while (i < lines.length) {
    const trimmed = lines[i].trim();

    if (!trimmed) {
      i++;
      continue;
    }

    if (/^-{3,}$/.test(trimmed)) {
      blocks.push(<hr key={blockKey++} className="my-2.5 border-slate-200" />);
      i++;
      continue;
    }

    if (i + 1 < lines.length && isTableRow(trimmed) && isTableSeparator(lines[i + 1])) {
      const headers = parseTableCells(trimmed);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && isTableRow(lines[i])) {
        rows.push(parseTableCells(lines[i]));
        i++;
      }
      blocks.push(
        <div key={blockKey++} className="my-2 overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-100 text-slate-800">
                {headers.map((h, idx) => (
                  <th key={idx} className="px-2.5 py-1.5 font-semibold border-b border-slate-200">
                    {renderInline(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rIdx) => (
                <tr key={rIdx} className="border-t border-slate-200 odd:bg-slate-50/70">
                  {headers.map((_, cIdx) => (
                    <td key={cIdx} className="px-2.5 py-1.5 align-top">
                      {renderInline(row[cIdx] ?? "")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const sizeCls = level <= 2 ? "text-sm" : "text-[13px]";
      blocks.push(
        <div key={blockKey++} className={`font-semibold text-emerald-900 mt-2.5 mb-1 first:mt-0 ${sizeCls}`}>
          {renderInline(headingMatch[2].trim())}
        </div>,
      );
      i++;
      continue;
    }

    const boldHeadingMatch = /^\*\*([^*]{2,80})\*\*:?$/.exec(trimmed);
    if (boldHeadingMatch) {
      blocks.push(
        <div key={blockKey++} className="font-semibold text-emerald-900 text-[13px] mt-2.5 mb-1 first:mt-0">
          {boldHeadingMatch[1].replace(/:$/, "")}
        </div>,
      );
      i++;
      continue;
    }

    if (/^[-•*]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^[-•*]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-•*]\s+/, ""));
        i++;
      }
      blocks.push(
        <ul key={blockKey++} className="my-1.5 pl-4 space-y-1 list-disc marker:text-emerald-700">
          {items.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderInline(item)}
            </li>
          ))}
        </ul>,
      );
      continue;
    }

    if (/^\d+[.)]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+[.)]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+[.)]\s+/, ""));
        i++;
      }
      blocks.push(
        <ol key={blockKey++} className="my-1.5 pl-4 space-y-1 list-decimal marker:text-emerald-700">
          {items.map((item, idx) => (
            <li key={idx} className="leading-relaxed">
              {renderInline(item)}
            </li>
          ))}
        </ol>,
      );
      continue;
    }

    const paraLines: string[] = [trimmed];
    i++;
    while (i < lines.length) {
      const next = lines[i].trim();
      if (
        !next ||
        /^-{3,}$/.test(next) ||
        /^(#{1,4})\s+/.test(next) ||
        /^\*\*([^*]{2,80})\*\*:?$/.test(next) ||
        /^[-•*]\s+/.test(next) ||
        /^\d+[.)]\s+/.test(next) ||
        isTableRow(next)
      ) {
        break;
      }
      paraLines.push(next);
      i++;
    }
    blocks.push(
      <p key={blockKey++} className="my-1.5 leading-relaxed first:mt-0 last:mb-0">
        {renderInline(paraLines.join(" "))}
      </p>,
    );
  }

  return <div className={`space-y-1 ${className}`}>{blocks}</div>;
};
