// Builds the revised Public Transport (Springer) manuscript and title page (revision 4).
// Usage: sh make_pt3.sh RESULTS_DIR OUT_DIR
const fs = require('fs'); const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, AlignmentType,
  WidthType, BorderStyle, HeadingLevel, LevelFormat, Footer, PageNumber, PageBreak,
  LineNumberRestartFormat, TabStopType,
} = require('docx');
const R = process.argv[2]; const OUT = process.argv[3];
fs.mkdirSync(OUT, { recursive: true });
const S = JSON.parse(fs.readFileSync(path.join(R, 'summary4.json')));
const FIGDIR = path.join(R, 'fig4');
// ------------------------------------------------------------------ IJTST formatting helpers
// Times Roman 12 pt, single spacing, no justification, first-line indent 0.5 in, no blank
// line between paragraphs, one blank line before/after headings, equations, figures, tables.
const FONT = 'Times New Roman'; const SZ = 24; const BL = 276;   // one blank 12 pt line
// Markup: _{...} subscript, ^{...} superscript (braces may nest), _x and ^x for one character.
// Inside a script, a nested _ or ^ marker is dropped, so _{b∈Ω_k} prints "b∈Ωk" as one subscript
// (Word cannot stack a second level of scripts in a text run).
function rich(text, opt = {}) {
  const out = []; let buf = '';
  const flush = () => { if (buf) { out.push(new TextRun({ text: buf, ...opt })); buf = ''; } };
  const strip = s => s.replace(/[_^]\{([^{}]*)\}/g, '$1').replace(/[_^]\{([^{}]*)\}/g, '$1').replace(/[_^](?=[^\s])/g, '');
  let i = 0;
  while (i < text.length) {
    const ch = text[i];
    if ((ch === '_' || ch === '^') && i + 1 < text.length) {
      let content = null, j = i + 1;
      if (text[j] === '{') {
        let depth = 0, k = j;
        for (; k < text.length; k++) { if (text[k] === '{') depth++; else if (text[k] === '}' && --depth === 0) break; }
        if (k < text.length) { content = text.slice(j + 1, k); j = k + 1; }
      } else if (/[A-Za-z0-9*]/.test(text[j])) { content = text[j]; j += 1; }
      if (content !== null) {
        flush();
        out.push(new TextRun({ text: strip(content), ...(ch === '_' ? { subScript: true } : { superScript: true }), ...opt }));
        i = j; continue;
      }
    }
    buf += ch; i++;
  }
  flush();
  return out;
}
const runs = t => (Array.isArray(t) ? t : [t]).flatMap(x => typeof x === 'string' ? rich(x) : [x]);
let firstAfterHeading = false;
const P = (text, o = {}) => new Paragraph({ alignment: o.left ? AlignmentType.LEFT : AlignmentType.JUSTIFIED, spacing: { before: 0, after: 0, line: 240 },
  indent: o.noIndent ? undefined : { firstLine: 720 }, children: runs(text) });
const T = (t, o = {}) => new TextRun({ text: t, ...o });
const H1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const H2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
// Display equations are written as Word equation objects (OMML), built from the same markup:
// the base of a script is the preceding character, or a preceding "max"/"min".
const { Math: OMath, MathRun, MathSubScript, MathSuperScript, MathSubSuperScript } = require('docx');
function mathify(text) {
  const out = []; let buf = '';
  // words set upright (marked with U+2060 and given m:sty="p" after packing, see fixMath)
  const flush = () => {
    if (!buf) return;
    for (const part of buf.split(/(max|min|s\.t\.|dual|UB|for all)/)) if (part)
      out.push(new MathRun((/^(max|min|s\.t\.|dual|UB|for all)$/.test(part) ? '\u2060' : '') + part.replace(/\*/g, '∗')));
    buf = '';
  };
  const script = (i) => {        // parse a script starting at text[i] ('_' or '^'); returns [content, next index]
    let j = i + 1;
    if (text[j] === '{') {
      let depth = 0, k = j;
      for (; k < text.length; k++) { if (text[k] === '{') depth++; else if (text[k] === '}' && --depth === 0) break; }
      return [text.slice(j + 1, k), k + 1];
    }
    return [text[j], j + 1];
  };
  let i = 0;
  while (i < text.length) {
    const ch = text[i];
    if ((ch === '_' || ch === '^') && i + 1 < text.length && (text[i + 1] === '{' || /[A-Za-z0-9*]/.test(text[i + 1]))) {
      let base;
      const mm = buf.match(/(?:^|[^A-Za-z])(max|min)$/);
      if (mm) { base = mm[1]; buf = buf.slice(0, -3); } else { base = buf.slice(-1); buf = buf.slice(0, -1); }
      flush();
      const baseRun = /^(max|min)$/.test(base) ? '\u2060' + base : base;
      const [c1, n1] = script(i);
      let sub = ch === '_' ? c1 : null, sup = ch === '^' ? c1 : null, nx = n1;
      const other = ch === '_' ? '^' : '_';
      if (text[nx] === other && nx + 1 < text.length) { const [c2, n2] = script(nx); if (other === '^') sup = c2; else sub = c2; nx = n2; }
      const b = [new MathRun(baseRun)];
      if (sub !== null && sup !== null) out.push(new MathSubSuperScript({ children: b, subScript: mathify(sub), superScript: mathify(sup) }));
      else if (sub !== null) out.push(new MathSubScript({ children: b, subScript: mathify(sub) }));
      else out.push(new MathSuperScript({ children: b, superScript: mathify(sup) }));
      i = nx; continue;
    }
    buf += ch; i++;
  }
  flush();
  return out;
}
const EQ = (t, n) => new Paragraph({ spacing: { before: BL, after: BL, line: 240 },
  tabStops: [{ type: TabStopType.CENTER, position: 4680 }, { type: TabStopType.RIGHT, position: 9360 }],
  children: [new TextRun('\t'), new OMath({ children: mathify(t) }), ...(n ? [new TextRun({ text: `\t(${n})` })] : [])] });
const B = t => new Paragraph({ numbering: { reference: 'bul', level: 0 }, alignment: AlignmentType.JUSTIFIED, spacing: { after: 0, line: 240 }, children: runs(t) });
const N = t => new Paragraph({ numbering: { reference: 'num', level: 0 }, alignment: AlignmentType.JUSTIFIED, spacing: { after: 0, line: 240 }, children: runs(t) });
// Figure: image then caption below, centred: "Fig. 1. Sentence."
const FIG = (f, w, h, cap) => [
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: BL }, keepNext: true, children: [new ImageRun({ type: 'png', data: fs.readFileSync(path.join(FIGDIR, f)), transformation: { width: w, height: h } })] }),
  new Paragraph({ alignment: AlignmentType.LEFT, spacing: { before: 120, after: BL }, children: (m => [T(m[1], { bold: true }), T(' ' + m[2])])(cap.match(/^(Fig\. \d+)\. (.*)$/)) })];
// Table: caption above in two left-justified lines; no vertical rules, no shading
const rule = { style: BorderStyle.SINGLE, size: 6, color: '000000' }; const none = { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' };
function TABLE(num, cap, head, rows, widths, note, leftAll) {
  const W = widths.reduce((a, b) => a + b, 0);
  const cell = (t, i, top, bottom, hdr) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA },
    borders: { top: top ? rule : none, bottom: bottom ? rule : none, left: none, right: none },
    margins: { top: 30, bottom: 30, left: 80, right: 80 },
    children: [new Paragraph({ alignment: (i === 0 || leftAll) ? AlignmentType.LEFT : AlignmentType.CENTER, children: /_\{|\^\{|\^[A-Za-z0-9*]/.test(String(t)) ? rich(String(t), { bold: !!hdr, size: 20 }) : [new TextRun({ text: String(t), bold: !!hdr, size: 20 })] })],
  });
  const out = [
    ...(num === null ? [] : [new Paragraph({ spacing: { before: BL }, keepNext: true, children: [T(`Table ${num}`)] })]),
    new Paragraph({ spacing: { before: num === null ? BL : 0, after: 60 }, keepNext: true, children: runs(cap) }),
    new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: widths,
      rows: [new TableRow({ tableHeader: true, children: head.map((h, i) => cell(h, i, true, true, true)) }),
        ...rows.map((r, k) => new TableRow({ children: r.map((c, i) => cell(c, i, false, k === rows.length - 1, false)) }))] }),
  ];
  out.push(new Paragraph({ spacing: { before: note ? 60 : 0, after: BL }, children: note ? rich(note, { size: 20 }) : [] }));
  return out;
}



// After packing: runs marked with U+2060 become upright (m:sty p), so "max", "s.t." and "UB" are not italic.
async function fixMath(buf) {
  let JSZip; try { JSZip = require('jszip'); } catch (e) { JSZip = require(require.resolve('jszip', { paths: [path.dirname(require.resolve('docx')), '/opt/npm-tools/node_modules'] })); }
  const z = await JSZip.loadAsync(buf);
  let x = await z.file('word/document.xml').async('string');
  x = x.replace(/<m:r>(<m:t(?: xml:space="preserve")?>)\u2060/g, '<m:r><m:rPr><m:sty m:val="p"/></m:rPr>$1');
  z.file('word/document.xml', x);
  return z.generateAsync({ type: 'nodebuffer' });
}
