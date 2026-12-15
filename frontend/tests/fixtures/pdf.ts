export function fixturePdf(lines = ['Osmosis moves water through a membrane.', 'The membrane regulates transport.']) {
  const stream = (text: string) => {
    const content = 'BT /F1 16 Tf 72 720 Td (' + text + ') Tj ET'
    return '<< /Length ' + content.length + ' >>\nstream\n' + content + '\nendstream'
  }
  const page = (contents: number) => '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] ' +
    '/Resources << /Font << /F1 5 0 R >> >> /Contents ' + contents + ' 0 R >>'
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Count 2 /Kids [3 0 R 4 0 R] >>',
    page(6),
    page(7),
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    stream(lines[0]),
    stream(lines[1]),
  ]
  let pdf = '%PDF-1.4\n'
  const offsets = objects.map((object, index) => {
    const offset = pdf.length
    pdf += (index + 1) + ' 0 obj\n' + object + '\nendobj\n'
    return offset
  })
  const xref = pdf.length
  pdf += 'xref\n0 8\n0000000000 65535 f \n'
  pdf += offsets.map((offset) => String(offset).padStart(10, '0') + ' 00000 n \n').join('')
  pdf += 'trailer\n<< /Size 8 /Root 1 0 R >>\nstartxref\n' + xref + '\n%%EOF\n'
  return Buffer.from(pdf)
}
