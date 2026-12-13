// Body of the revised Public Transport builder; concatenated after pt4_helpers.js by make_pt4.sh
const staticSections = require('./pt4_static.js');
const resultSections = require('./pt4_results.js');
const REFS = require('./pt4_refs.js');
const F = require('./pt4_front.js')(S);

const AUTHOR = 'Abdul Samad Shibghatullah';
const AUTHORS = [
  { name: 'Abdul Samad Shibghatullah', short: 'A.S. Shibghatullah', aff: 'a', corr: true, email: 'abdul.samad@uniten.edu.my', orcid: '0000-0001-9114-7945' },
  { name: 'Tillal Eldabi', short: 'T. Eldabi', aff: 'b', email: 't.a.eldabi@bradford.ac.uk', orcid: '0000-0002-0045-4075' },
  { name: 'Samer Muthana Sarsam', short: 'S.M. Sarsam', aff: 'c', email: 'samer.sarsam@coventry.ac.uk', orcid: '0000-0002-7404-1150' },
];
const AFFILS = [
  ['a', 'College of Computing and Informatics, Universiti Tenaga Nasional, Jalan IKRAM-UNITEN, 43000 Kajang, Selangor, Malaysia'],
  ['b', 'School of Management, University of Bradford, Bradford, United Kingdom'],
  ['c', 'School of Management, Coventry University, Coventry, United Kingdom'],
];
const AUTHOR_LIST = AUTHORS.map(a => a.name).join(', ');
const EMAIL = AUTHORS[0].email;
const CREDIT = 'Abdul Samad Shibghatullah: Conceptualization, Methodology, Software, Formal analysis, Investigation, Data curation, Writing – original draft, Funding acquisition, Project administration. Tillal Eldabi: Methodology, Validation, Writing – review & editing. Samer Muthana Sarsam: Validation, Visualization, Writing – review & editing.';
const wc = s => s.split(/\s+/).filter(Boolean).length;
console.log('title chars', F.TITLE.length, '| abstract words', wc(F.ABSTRACT), '| keywords', F.KEYWORDS.length);
if (wc(F.ABSTRACT) > 250 || wc(F.ABSTRACT) < 150 || F.KEYWORDS.length < 4 || F.KEYWORDS.length > 6) throw new Error('front matter outside Springer limits');

function titlePage(C) {
  C.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: BL }, children: [T(F.TITLE, { bold: true, size: 28 })] }));
  const r = [];
  AUTHORS.forEach((a, i) => { r.push(T(a.name)); r.push(T(a.aff + (a.corr ? ',*' : ''), { superScript: true })); if (i < AUTHORS.length - 1) r.push(T(', ')); });
  C.push(new Paragraph({ alignment: AlignmentType.CENTER, children: r }));
  AFFILS.forEach(([k, txt], i) => C.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: i === 0 ? BL : 0 }, children: [T(k, { superScript: true }), T(txt)] })));
  C.push(new Paragraph({ spacing: { before: BL * 2 }, children: [T('*', { superScript: true }), T('Corresponding author: ' + AUTHOR + '. E-mail: ' + EMAIL)] }));
  C.push(new Paragraph({ children: [T('E-mail addresses: ' + AUTHORS.map(a => `${a.email} (${a.short})`).join(', ') + '.')] }));
  C.push(new Paragraph({ children: [T('ORCID: ' + AUTHORS.map(a => `${a.short} ${a.orcid}`).join('; ') + '.')] }));
}

const C = [];
titlePage(C);
C.push(new Paragraph({ children: [new PageBreak()] }));
C.push(new Paragraph({ spacing: { after: BL }, children: [T('Abstract', { bold: true })] }));
C.push(P(F.ABSTRACT, { noIndent: true }));
C.push(new Paragraph({ spacing: { before: BL }, children: [T('Keywords: ', { bold: true }), T(F.KEYWORDS.join(' · '))] }));
const H = { C, P, T, H1, H2, EQ, B, N, TABLE, FIG, S };
staticSections(H, S);
resultSections(H, S);

C.push(H1('Statements and declarations'));
C.push(P([T('Funding. ', { italics: true }), T('This work was supported by Universiti Tenaga Nasional (UNITEN), Malaysia, through the REC research grant.')], { noIndent: true }));
C.push(P([T('Competing interests. ', { italics: true }), T('The authors have no relevant financial or non-financial interests to disclose.')], { noIndent: true }));
C.push(P([T('Author contributions. ', { italics: true }), T(CREDIT + ' All authors read and approved the final manuscript.')], { noIndent: true }));
C.push(P([T('Data and code availability. ', { italics: true }), T(F.DATA_AVAIL)], { noIndent: true, left: true }));
C.push(P([T('Use of generative AI. ', { italics: true }), T('Claude (Anthropic) assisted with writing and revising the experiment and analysis code, including the exhaustive check of the agent search, and with language editing. The authors designed the study, checked the code and all results, and take full responsibility for the content.')], { noIndent: true }));
C.push(P([T('Ethics approval. ', { italics: true }), T('Not applicable. The study uses public timetable and benchmark data and involves no human participants.')], { noIndent: true }));
C.push(H1('References'));
REFS.forEach(r => C.push(new Paragraph({ alignment: AlignmentType.LEFT, spacing: { after: 0 }, indent: { left: 360, hanging: 360 }, children: [T(r)] })));

const styles = {
  default: { document: { run: { font: FONT, size: SZ } } },
  paragraphStyles: [
    { id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', quickFormat: true,
      run: { font: FONT, size: SZ, bold: true }, paragraph: { spacing: { before: BL, after: BL }, keepNext: true, outlineLevel: 0 } },
    { id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', quickFormat: true,
      run: { font: FONT, size: SZ, italics: true }, paragraph: { spacing: { before: BL, after: BL }, keepNext: true, outlineLevel: 1 } },
  ],
};
const numbering = { config: [
  { reference: 'bul', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 720, hanging: 360 } } } }] },
  { reference: 'num', levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '(%1)', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 720, hanging: 360 } } } }] },
] };
const A4 = { size: { width: 11906, height: 16838 }, margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } };
const footer = () => ({ default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT] })] })] }) });
function save(name, children, lineNumbers) {
  const props = { page: A4 };
  if (lineNumbers) props.lineNumbers = { countBy: 1, restart: LineNumberRestartFormat.CONTINUOUS };
  const doc = new Document({ creator: AUTHOR_LIST, title: F.TITLE, styles, numbering, sections: [{ properties: props, footers: footer(), children }] });
  return Packer.toBuffer(doc).then(fixMath).then(b => { fs.writeFileSync(path.join(OUT, name), b); console.log('written', name); });
}

const TP = []; titlePage(TP);
TP.push(new Paragraph({ spacing: { before: BL * 2 }, children: [T('Funding: ', { bold: true }), T('This work was supported by Universiti Tenaga Nasional (UNITEN), Malaysia, through the REC research grant.')] }));
TP.push(new Paragraph({ children: [T('Competing interests: ', { bold: true }), T('The authors have no relevant financial or non-financial interests to disclose.')] }));
TP.push(new Paragraph({ children: [T('Author contributions: ', { bold: true }), T(CREDIT)] }));



(async () => {
  await save('Manuscript.docx', C, true);
  await save('Title page.docx', TP, false);
})();
