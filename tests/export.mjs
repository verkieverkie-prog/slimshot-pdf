import {flatten, encodePage, buildPDF} from './core.mjs';

const as64 = bytes => new Promise(resolve => {
  const r = new FileReader();
  r.onload = () => resolve(r.result.split(',')[1]);
  r.readAsDataURL(new Blob([bytes]));
});
export async function run() {
  const marks = [
    {type:'redact', x1:111.7,y1:95.7,x2:48.3,y2:32.3},
    {type:'highlight', x1:20,y1:10,x2:70,y2:60},
    {type:'arrow', x1:30,y1:20,x2:80,y2:70},
  ];
  const outputs = [];
  for (const variant of ['A','B']) {
    const image = new Image();
    image.src = `/private-source-marker-${variant}.png`;
    await image.decode();
    const canvas = flatten(image, marks, 'QA caption');
    const png = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
    const hi = await encodePage(canvas, 0.94, 256);
    const lo = await encodePage(canvas, 0.35, 256);
    const small = await encodePage(canvas, 0.75, 128);
    outputs.push({png:await as64(png), pdf:await as64(buildPDF([hi,small])), hi:hi.bytes.length, lo:lo.bytes.length});
  }
  return outputs;
}
