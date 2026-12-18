// Work only from decoded pixels. Never include the source file, URL or metadata.
function surface(width, height) {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  return canvas;
}

function arrow(ctx, m, width) {
  const dx = m.x2 - m.x1, dy = m.y2 - m.y1;
  const angle = Math.atan2(dy, dx), head = Math.min(18, Math.hypot(dx, dy) / 2);
  ctx.lineWidth = Math.max(3, width / 400);
  ctx.strokeStyle = '#ae312a';
  ctx.beginPath();
  ctx.moveTo(m.x1, m.y1);
  ctx.lineTo(m.x2, m.y2);
  for (const a of [angle - 0.55, angle + 0.55]) {
    ctx.moveTo(m.x2, m.y2);
    ctx.lineTo(m.x2 - head * Math.cos(a), m.y2 - head * Math.sin(a));
  }
  ctx.stroke();
}

export function flatten(image, marks, caption = '') {
  const w = image.naturalWidth || image.width, h = image.naturalHeight || image.height;
  const canvas = surface(w, h + (caption ? 44 : 0));
  const ctx = canvas.getContext('2d', {alpha: false});
  ctx.fillStyle = 'white';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, 0, 0, w, h);
  for (const m of marks) {
    if (![m.x1, m.y1, m.x2, m.y2].every(Number.isFinite)) throw Error('Invalid mark bounds.');
    if (m.type === 'highlight') {
      ctx.fillStyle = 'rgba(255,212,0,.5)';
      ctx.fillRect(m.x1, m.y1, m.x2 - m.x1, m.y2 - m.y1);
    } else if (m.type === 'arrow') {
      arrow(ctx, m, w);
    } else if (m.type !== 'redact') throw Error('Unknown mark.');
  }
  // Redact last; round outward before any scaling or lossy compression.
  ctx.fillStyle = 'black';
  for (const m of marks) {
    if (m.type !== 'redact') continue;
    const x = Math.floor(Math.min(m.x1, m.x2)), y = Math.floor(Math.min(m.y1, m.y2));
    ctx.fillRect(x, y, Math.ceil(Math.max(m.x1, m.x2)) - x, Math.ceil(Math.max(m.y1, m.y2)) - y);
  }
  if (caption) {
    ctx.fillStyle = '#222';
    ctx.font = '20px sans-serif';
    ctx.fillText(caption, 8, h + 29, Math.max(1, w - 16));
  }
  return canvas;
}

export async function encodePage(canvas, quality, maxWidth) {
  if (!(quality >= 0 && quality <= 1 && maxWidth >= 1 && canvas.width && canvas.height)) {
    throw Error('Invalid export size or quality.');
  }
  const width = Math.min(canvas.width, Math.round(maxWidth));
  const height = Math.max(1, Math.round(canvas.height * width / canvas.width));
  const output = surface(width, height);
  try {
    const ctx = output.getContext('2d', {alpha: false});
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(canvas, 0, 0, width, height);
    const blob = await new Promise(resolve => output.toBlob(resolve, 'image/jpeg', quality));
    if (blob?.type !== 'image/jpeg') throw Error('JPEG encoding failed.');
    return {bytes: new Uint8Array(await blob.arrayBuffer()), width, height};
  } finally {
    output.width = output.height = 1;
  }
}

export function buildPDF(pages) {
  if (!pages.length || pages.length > 20) throw Error('Invalid packet size.');
  const chunks = [], offsets = [0], encoder = new TextEncoder();
  let length = 0;
  function append(data) {
    const bytes = typeof data === 'string' ? encoder.encode(data) : data;
    chunks.push(bytes);
    length += bytes.length;
  }
  function object(id, ...body) {
    offsets[id] = length;
    append(`${id} 0 obj\n`);
    body.forEach(append);
    append('\nendobj\n');
  }
  append('%PDF-1.4\n');
  append(Uint8Array.of(37, 226, 227, 207, 211, 10)); // Binary file marker.
  object(1, '<< /Type /Catalog /Pages 2 0 R >>');
  const kids = pages.map((_, i) => `${3 + 3*i} 0 R`).join(' ');
  object(2, `<< /Type /Pages /Count ${pages.length} /Kids [${kids}] >>`);
  pages.forEach(({bytes, width, height}, i) => {
    const id = 3 + 3*i, w = width * 0.75, h = height * 0.75;
    object(id, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${w} ${h}] /Resources << /XObject << /Im ${id+1} 0 R >> >> /Contents ${id+2} 0 R >>`);
    object(id+1, `<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${bytes.length} >>\nstream\n`, bytes, '\nendstream');
    const draw = `q ${w} 0 0 ${h} 0 0 cm /Im Do Q\n`;
    object(id+2, `<< /Length ${draw.length} >>\nstream\n${draw}endstream`);
  });
  const start = length;
  append(`xref\n0 ${offsets.length}\n0000000000 65535 f \n`);
  for (const offset of offsets.slice(1)) append(`${String(offset).padStart(10, '0')} 00000 n \n`);
  append(`trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${start}\n%%EOF\n`);
  const output = new Uint8Array(length);
  let pos = 0;
  for (const chunk of chunks) { output.set(chunk, pos); pos += chunk.length; }
  return output;
}
