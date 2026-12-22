// File bytes stay here. Text and (only for scans) page images require explicit opt-in.
let active, source;
export async function closePdf() {
  source = null;
  if (active) {
    const old = active;
    active = null;
    await old.destroy().catch(() => {});
  }
}
export async function openPdf(file, onProgress) {
  if (!file || !/\.pdf$/i.test(file.name) || file.size > 16 * 1024 * 1024)
    throw Error('Choose a PDF up to 16 MB.');
  const data = new Uint8Array(await file.arrayBuffer());
  if (String.fromCharCode(...data.slice(0, 5)) !== '%PDF-')
    throw Error('This file does not have a PDF header.');
  await closePdf();
  const pdf = await import('./vendor/pdf.min.mjs');
  ops = pdf.OPS;
  pdf.GlobalWorkerOptions.workerSrc = new URL('./vendor/pdf.worker.min.mjs', import.meta.url).href;
  active = pdf.getDocument({
    data,
    isEvalSupported: false,
    useWasm: false,
    enableXfa: false,
    disableFontFace: true,
    useSystemFonts: true,
    maxImageSize: 12000000,
  });
  const timer = setTimeout(closePdf, 60000);
  try {
    source = await active.promise;
    const index = await inspect(source, onProgress);
    return { ...index, title: file.name.replace(/\.pdf$/i, '').slice(0, 90), count: source.numPages };
  } catch {
    throw Error('Could not read this PDF. Try an unlocked copy.');
  } finally {
    clearTimeout(timer);
  }
}
function pageText(items) {
  let text = '',
    prior;
  for (const item of items) {
    if (!item.str) continue;
    const t = item.transform,
      dy = prior ? Math.abs(t[5] - prior.transform[5]) : 0;
    text += (dy > Math.max(item.height * 0.6, 4) ? '\n' : ' ') + item.str;
    prior = item;
    if (text.length > 55000) break;
  }
  return text
    .replace(/-\n(?=[a-z])/g, '')
    .replace(/[ \t]+/g, ' ')
    .trim();
}
// Classify layout in the browser so peripheral text is removed before consent.
const admin =
  /\b(?:university|college|professor|faculty of|institute of (?:technology|science|engineering)|department of|dept\.? of|(?:prepared|presented|submitted|compiled|taught) by|instructor|course code|roll no|copyright|all rights reserved|office hours|academic year)\b|^(?:Prof\.|Dr\.|©|https?:|www\.)|[\w.-]+@[\w.-]+\.|महाविद्यालय|विश्वविद्यालय/iu;
const marginNumber = /^(?:(?:page|slide)\s*)?\d{1,4}(?:\s*(?:of|\/)\s*\d+)?$/i;
const clean = (s) =>
  s
    .replace(/[\u200b\u00ad]/g, '')
    .replace(/[ \t]+/g, ' ')
    .trim();
function lineKey(s) {
  return clean(s)
    .toLowerCase()
    .replace(/\s*[-|·]?\s*\d{1,3}\s*$/, '');
}
function margin(item, view) {
  const y = item.transform[5],
    p = (y - view[1]) / (view[3] - view[1]);
  return p < 0.078 || p > 0.945;
}
export function recurring(pages) {
  const count = new Map(),
    suffix = new Set();
  for (const p of pages) {
    const seen = new Set();
    for (const item of p.items) {
      if (!item.str || !margin(item, p.view)) continue;
      const key = lineKey(item.str);
      if (admin.test(key)) {
        const piece = key.split(' ').at(-1);
        if (piece?.length >= 4) suffix.add(piece);
      }
      if (key.length >= 9 && key.length <= 128 && !/[=+∑∫→]/.test(key)) seen.add(key);
    }
    for (const k of seen) count.set(k, (count.get(k) || 0) + 1);
  }
  return new Set([
    ...suffix,
    ...[...count].filter(([, n]) => n >= Math.max(3, pages.length * 0.35)).map(([k]) => k),
  ]);
}
export function coursePage(page, repeated = new Set()) {
  const keep = [],
    mask = [];
  let previous = false;
  for (const item of page.items) {
    if (!item.str || !item.str.trim()) continue;
    const s = clean(item.str),
      edge = margin(item, page.view);
    const administrative = s.length < 190 && admin.test(s);
    if (
      administrative ||
      (edge && previous && /^[\p{Lu}][\p{L}. -]{2,28}$/u.test(s)) ||
      (edge &&
        (repeated.has(lineKey(s)) ||
          (marginNumber.test(s) && (Number(s) === page.page || /page|slide|of|\//i.test(s)))))
    )
      mask.push(item);
    else keep.push(item);
    previous = administrative;
  }
  let text = pageText(keep)
    .split('\n')
    .map(clean)
    .filter((l) => l && !(l.length < 190 && admin.test(l)))
    .join('\n');
  const tokens = text.match(/[\p{L}\p{M}]{3,}/gu) || [];
  const symbols = (text.match(/\b[01xXYABCDE]\b|[=∑∫Ω→]/gu) || []).length;
  const titleOnly =
    tokens.length < 8 && text.length < 105 && symbols < 3 && !/[=+×÷∫→]|\bis\b|[।?!]/iu.test(text);
  const diagram =
    symbols >= 6 || (!titleOnly && (text.match(/\n/g) || []).length > 10 && tokens.length < 16);
  const title = text
    .split('\n')
    .find(
      (t) =>
        t.length < 78 && /[\p{L}]{4,}/u.test(t) && !admin.test(t) && !/^example$|^figure\b/i.test(t),
    );
  return { page: page.page, text, mask, titleOnly, diagram, title, words: tokens.length };
}
let recurringText = new Set(),
  ops;
async function inspect(doc, onProgress) {
  const sample = [],
    n = Math.min(doc.numPages, 100);
  let total = 0;
  for (let i = 1; i <= n && total < 350000; i++) {
    const p = await doc.getPage(i);
    const items = (await p.getTextContent()).items.filter((item) => item.str);
    sample.push({ page: i, items, view: p.view });
    total += items.reduce((v, x) => v + x.str.length, 0);
    p.cleanup();
    if (i % 5 === 0) onProgress?.(i, n);
  }
  recurringText = recurring(sample);
  const pages = sample.map((p) => coursePage(p, recurringText));
  const groups = [];
  for (let i = 0; i < pages.length; i += 5) {
    const group = pages.slice(i, i + 5);
    const useful = group.filter((p) => !p.titleOnly);
    const caption =
      useful.find((p) => p.title && p.title.length < 50)?.title || useful.find((p) => p.title)?.title;
    if (!useful.length && group.every((p) => p.words > 0)) continue;
    groups.push({
      first: i + 1,
      last: i + group.length,
      caption: caption || 'Visual pages',
      visual: group.some((p) => p.diagram || !p.text),
      count: useful.length,
    });
  }
  const first = pages.find((p) => !p.titleOnly || !p.text)?.page || 1;
  return {
    groups,
    first,
    visual: pages.slice(first - 1, first + 4).some((p) => p.diagram || !p.text),
    inspected: pages.length,
    filtered: pages.filter((p) => p.mask.length).length,
  };
}
function hideFurniture(canvas, vp, items) {
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = 'white';
  for (const item of items) {
    const [x, y] = vp.convertToViewportPoint(item.transform[4], item.transform[5]);
    const height = Math.max(8, item.height * vp.scale);
    ctx.fillRect(x - 2, y - height - 2, item.width * vp.scale + 4, height * 1.3 + 3);
  }
}
async function hasDrawing(p) {
  const { fnArray, argsArray } = await p.getOperatorList();
  let paths = 0;
  for (let i = 0; i < fnArray.length; i++) {
    const op = fnArray[i],
      a = argsArray[i];
    if (op === ops.paintImageXObject && a[1] * a[2] > 120000) return true;
    if (op === ops.paintInlineImageXObject && a[0]?.width * a[0]?.height > 120000) return true;
    if (op === ops.constructPath && ++paths > 14) return true;
  }
  return false;
}

export async function extract(from, to, forceScan = false) {
  if (
    !source ||
    !Number.isInteger(from) ||
    !Number.isInteger(to) ||
    from < 1 ||
    to > source.numPages ||
    from > to ||
    to - from >= 12
  )
    throw Error('Choose 1 to 12 consecutive pages in this PDF.');
  let size = 0,
    scans = 0;
  const rows = [];
  const timer = setTimeout(closePdf, 45000);
  try {
    for (let n = from; n <= to; n++) {
      const p = await source.getPage(n);
      const items = (await p.getTextContent()).items;
      const info = coursePage({ page: n, items, view: p.view }, recurringText);
      let text = info.text;
      const sparse = info.titleOnly;
      const visual = sparse && !!forceScan && (await hasDrawing(p));
      if (sparse && !visual && text && forceScan !== 'all') {
        p.cleanup();
        continue;
      }
      let image = '';
      const scan = !!forceScan && (visual || !text || forceScan === 'all' || info.diagram);
      if (scan && scans < 5) {
        scans++;
        const view = p.getViewport({ scale: 1 });
        const vp = p.getViewport({ scale: Math.min(2, 1350 / Math.max(view.width, view.height)) });
        const canvas = document.createElement('canvas');
        canvas.width = Math.ceil(vp.width);
        canvas.height = Math.ceil(vp.height);
        await p.render({ canvas, viewport: vp }).promise;
        hideFurniture(canvas, vp, info.mask);
        image = canvas.toDataURL('image/jpeg', 0.76).split(',')[1];
        if (image.length > 720000) throw Error('A scan is too detailed. Try a compressed PDF.');
        canvas.width = canvas.height = 0;
      }
      size += text.length;
      if (size > 50000) throw Error('This selection exceeds 50,000 characters. Select fewer pages.');
      if (scan && !image) throw Error('Choose five visual pages at a time, or switch to text only.');
      if (text || image) {
        const row = { page: n, text, image };
        rows.push(row);
        try {
          previews.set(row, await buildPreview(p, info, items, image));
        } catch {
          /* A font or canvas error must not block readable text. */
        }
      }
      p.cleanup();
    }
    if (!rows.length)
      throw Error(
        'No readable course text in this range. Choose other pages or use Gemini with page images.',
      );
    return rows;
  } finally {
    clearTimeout(timer);
  }
}
const stop = new Set(
  'certain earlier design method maps performs used subject learn table problem using result implement smaller larger another number separate given many approach having explain show extra function leading remaining considering forward usually same highest following general often most main each should value values alternative that from this with have will their which what when where about given such than they into these only called also under hence therefore between there more above below here other first each figure example using chapter through would been same section value page then were does because must while these could should further total change called before after during being every often general thus form used given terms page table using through किसी किसी होता होती करते कहलाता जिससे इसमें इससे उनके इसके इसका उसको होगी होता इनमें इनका साथ तथा करता सकते हैं जिन्हे अनुसार कहते समय क्योंकि '.split(
    ' ',
  ),
);
const words = (s) => (s.toLowerCase().match(/[\p{L}\p{M}]{4,}/gu) || []).filter((x) => !stop.has(x));
export function extractive(rows, title) {
  // Local extractive summary: favor definitions and sentences with repeated topic words.
  const sections = [];
  for (const row of rows) {
    if (!row.text) continue;
    const sentences = row.text
      .split('\n')
      .map(clean)
      .filter(
        (x) =>
          !admin.test(x) &&
          !marginNumber.test(x) &&
          x.split(' ').filter((w) => w.length <= 1).length < Math.max(5, x.split(' ').length * 0.45) &&
          ((x.match(/[\p{L}\p{M}]{3,}/gu) || []).length >= 3 ||
            (/^[\p{L}\p{M}]+[ ,]/u.test(x) && x.length > 18)),
      )
      .join(' ')
      .replace(/(\S{3,})\s+(?=[A-Z][a-z]+ (?:is |are |means ))/g, '$1 ')

      .replace(/\s+/g, ' ')
      .split(/(?<=[.!?।])\s+/)
      .filter(
        (s) =>
          s.length >= 22 &&
          /\b(is|are|means|because|when|as|can|from|into|with|called|has|performs?|generat\w*|uses?|maps?|must|used|produce\w*|through|by|will|does|both|requires?|consists?|if|output|converts?|remains?)\b|[=।]|है/i.test(
            s,
          ),
      )
      .flatMap((s) => s.match(/.{1,460}(?:\s+|$)|.{1,460}/gu) || [])
      .slice(0, 160);
    const freq = new Map();
    for (const w of words(row.text)) freq.set(w, 1 + (freq.get(w) || 0));
    const scored = sentences
      .map((s, i) => {
        const tokens = words(s),
          unique = [...new Set(tokens)];
        const score =
          unique.reduce((v, w) => v + Math.log1p(freq.get(w) || 0), 0) / Math.sqrt(tokens.length + 1) +
          (/\b(is|means|called|refers to|defined|because|proportional)\b|[=∝]/i.test(s) ? 3 : 0);
        const defined =
          s.match(
            /^(?:(?:a|an|the) )?([a-z][a-z-]*(?: [a-z][a-z-]*){0,2}) (?:is|are|means|refers to) /i,
          )?.[1] || s.match(/(?:को|से) ([\p{L}\p{M}]+) (?:कहते|कहा)/u)?.[1];
        return {
          s,
          i,
          score,
          term:
            defined && defined.length >= 3 && !stop.has(defined.toLowerCase())
              ? defined
              : unique.sort((a, b) => (freq.get(b) || 0) - (freq.get(a) || 0))[0],
        };
      })
      .filter((x) => x.term)
      .sort((a, b) => b.score - a.score);
    if (!scored.length) continue;
    const top = scored.slice(0, 3),
      lead = top[0],
      term = lead.term;
    const cleanTerm = lead.s.match(/[\p{L}\p{M}]{4,}/gu)?.find((w) => w.toLowerCase() === term) || term;
    const excerpt = lead.s.trim(),
      heading = cleanTerm[0].toUpperCase() + cleanTerm.slice(1);
    const gap = excerpt.replace(
      new RegExp('(?<![\\p{L}\\p{M}])' + term + '(?![\\p{L}\\p{M}])', 'giu'),
      '_____',
    );
    sections.push({
      page: row.page,
      heading,
      term: cleanTerm,
      excerpt,
      definition: excerpt,
      question: gap,
      ideas: [cleanTerm],
      explanation: top
        .sort((a, b) => a.i - b.i)
        .map((x) => x.s.trim())
        .join(' '),
    });
  }
  if (!sections.length)
    throw Error('No usable text found. For image-only pages, enable Gemini or choose a text PDF.');
  return { title: admin.test(title) ? 'Course practice' : title, sections, local: true };
}

// Redacted local previews. Never add canvases, thumbnails or coordinates to API payloads.
const previews = new WeakMap();
export function previewOf(row) {
  return previews.get(row);
}
async function buildPreview(p, info, items, image) {
  const viewport = p.getViewport({ scale: 1 });
  const vp = p.getViewport({ scale: Math.min(2, 1050 / Math.max(viewport.width, viewport.height)) });
  const c = document.createElement('canvas');
  c.width = Math.ceil(vp.width);
  c.height = Math.ceil(vp.height);
  const ctx = c.getContext('2d');
  try {
    if (image) {
      const img = new Image();
      img.src = 'data:image/jpeg;base64,' + image;
      await img.decode();
      ctx.drawImage(img, 0, 0, c.width, c.height);
    } else {
      await p.render({ canvas: c, viewport: vp }).promise;
      hideFurniture(c, vp, info.mask);
    }
    const hidden = new Set(info.mask);
    const rect = (item) => {
      const [x, y] = vp.convertToViewportPoint(item.transform[4], item.transform[5]);
      const h = Math.max(6, item.height * vp.scale);
      return [x, y - h, item.width * vp.scale, 1.26 * h];
    };
    const masks = info.mask.map(rect);
    for (const [x, y, w, h] of masks) {
      ctx.fillStyle = '#e9e5d9';
      ctx.fillRect(x, y, w, h);
      ctx.fillStyle = '#9b977f';
      ctx.fillRect(x, y + h * 0.42, w, Math.max(h * 0.13, 1.5));
    }
    const url = c.toDataURL('image/jpeg', 0.84);
    let stream = '';
    const lines = [];
    for (const i of items) {
      if (!i.str || hidden.has(i)) continue;
      const token = clean(i.str).replace(/\s/g, '');
      if (!token) continue;
      lines.push({ start: stream.length, end: stream.length + token.length, rect: rect(i) });
      stream += token;
    }
    return { url, stream, lines, masked: masks.length };
  } finally {
    c.width = c.height = 0;
  }
}
export async function paintPage(canvas, row, quote) {
  const page = previewOf(row);
  if (!page) return;
  const img = new Image();
  img.src = page.url;
  await img.decode();
  if (!canvas.isConnected) return;
  canvas.width = img.naturalWidth;
  canvas.height = img.naturalHeight;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(img, 0, 0);
  const search = clean(quote || '').replace(/\s/g, '');
  const start = page.stream.indexOf(search);
  if (start < 0 || !search) return;
  ctx.fillStyle = 'rgba(253,192,50,.47)';
  ctx.globalCompositeOperation = 'multiply';
  let first;
  for (const l of page.lines) {
    if (l.start >= start + search.length || l.end <= start) continue;
    const [x, y, w, h] = l.rect;
    const left = Math.max(0, start - l.start) / (l.end - l.start),
      right = Math.min(1, (start + search.length - l.start) / (l.end - l.start));
    ctx.fillRect(x + w * left, y, w * (right - left), h);
    first ??= y;
  }
  if (first != null && canvas.parentElement)
    canvas.parentElement.scrollTop = Math.max(0, (first * canvas.clientHeight) / canvas.height - 45);
}
