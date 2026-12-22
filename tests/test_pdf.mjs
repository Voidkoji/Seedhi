// Optional standalone test of the browser's local summary and recall logic.
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { test } from 'node:test';
const pdfModule = readFileSync(new URL('../public/pdf.js', import.meta.url)).toString('base64');
const { extractive } = await import('data:text/javascript;base64,' + pdfModule);
test('The chapter and terms come from the PDF pages', () => {
  const lines = [
    [3, 'Damping is the loss of mechanical energy in an oscillating system.', 'Damping'],
    [5, 'Potential difference is the work done per unit charge.', 'Potential difference'],
    [
      6,
      'Photosynthesis is the process by which green plants turn sunlight into chemical energy.',
      'Photosynthesis',
    ],
    [9, 'किसी वस्तु के वेग में परिवर्तन की दर को त्वरण कहते हैं।', 'त्वरण'],
  ];
  const guide = extractive(
    lines.map(([page, text]) => ({ page, text })),
    'Chapter',
  );
  assert.equal(guide.sections.length, lines.length);
  lines.forEach(([page, text, term], i) => {
    const r = guide.sections[i];
    assert.equal(r.term, term);
    assert.equal(r.page, page);
    assert.equal(r.question.replace('_____', r.term), text);
  });
});
test('An image alone never becomes invented notes in local mode', () => {
  assert.throws(() => extractive([{ page: 1, image: 'test' }], 'Scan'), /No usable text/);
});
const { coursePage, recurring } = await import('data:text/javascript;base64,' + pdfModule);
function item(str, y) {
  return { str, transform: [1, 0, 0, 1, 50, y], height: 12 };
}
test('Remove repeated headers, split credits and page numbers without losing the truth table', () => {
  const pages = Array.from({ length: 8 }, (_, i) => ({
    page: i + 1,
    view: [0, 0, 900, 540],
    items: [
      item('Class handout 2026', 531),
      item('Gates', 440),
      item('A B Y', 350),
      item('0 1 1', 305),
      item('1 1 0', 265),
      item('Professor J. Example', 32),
      item('Fictional University', 25),
      item('Somewhere', 12),
      item(String(i + 1), 8),
    ],
  }));
  const rep = recurring(pages);
  for (const p of pages) {
    const x = coursePage(p, rep);
    assert.match(x.text, /0 1 1/);
    assert.match(x.text, /1 1 0/);
    assert.doesNotMatch(x.text, /University|Professor|Somewhere|handout/);
    assert.equal(x.diagram, true);
  }
});
test('Administrative titles never become recall terms', () => {
  const guide = extractive(
    [
      {
        page: 3,
        text: 'Fictional College\nDr. Albert\nAn encoder performs the inverse operation of a decoder.',
      },
    ],
    'Fictional College',
  );
  assert.doesNotMatch(JSON.stringify(guide), /College|Albert/);
  assert.equal(guide.sections[0].term, 'encoder');
});
