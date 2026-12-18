// WhatsApp's own markup in a reply: *bold* (the API's plain_text() turns Markdown into it).
export interface TextPiece {
  text: string;
  bold: boolean;
}

const BOLD = /\*([^*\n]+)\*/g;

/** "Your order *ORD-1* left" → plain, bold, plain. A lone asterisk stays as typed. */
export function whatsAppPieces(text: string): TextPiece[] {
  const pieces: TextPiece[] = [];
  let from = 0;
  for (const match of text.matchAll(BOLD)) {
    if (match.index > from) pieces.push({ text: text.slice(from, match.index), bold: false });
    pieces.push({ text: match[1], bold: true });
    from = match.index + match[0].length;
  }
  if (from < text.length) pieces.push({ text: text.slice(from), bold: false });
  return pieces;
}
