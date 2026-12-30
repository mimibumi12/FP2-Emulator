// A diagnostic map of 16-bit words from a guest OSD surface, not an LCD composite.
const fs = require('node:fs')
const zlib = require('node:zlib')
const crypto = require('node:crypto')

function u32(n) {
  const bytes = Buffer.alloc(4)
  bytes.writeUInt32BE(n >>> 0)
  return bytes
}

function chunk(name, bytes) {
  const data = Buffer.concat([Buffer.from(name), bytes])
  return Buffer.concat([u32(bytes.length), data, u32(zlib.crc32(data))])
}

function plot(input, output) {
  const raw = fs.readFileSync(input)
  const data = input.endsWith('.gz') ? zlib.gunzipSync(raw) : raw
  const width = 1024, height = 682
  const stride = data.length === width*height*2 ? width*2 : 3200
  if (stride === 3200 && data.length !== 4800 * height) throw Error('Unexpected surface size')
  const histogram = new Map()
  const samples = new Uint16Array(width*height)
  for (let y=0;y<height;y++) {
    for (let x=0;x<width;x++) {
      const word = data.readUInt16LE(y*stride + x*2)
      histogram.set(word, (histogram.get(word) || 0)+1)
      samples[y*width+x] = word
    }
  }
  if (histogram.size<2) throw Error('Uniform plane')
  const sorted = [...histogram.keys()].sort((a,b)=>a-b)
  const lookup = new Map(sorted.map((w,i)=>[w, Math.round(255*i/(sorted.length-1))]))
  const gray = Buffer.alloc((width+1)*height)
  for (let y=0;y<height;y++) {
    for(let x=0;x<width;x++) gray[y*(width+1)+1+x]=lookup.get(samples[y*width+x])
  }
  const layer = process.argv.indexOf('--under')
  const background = layer>0 ? fs.readFileSync(process.argv[layer+1]) : null
  if (background && background.length!==width*height*2) throw Error('Bad background')
  const rgba = process.argv.includes('--rgba')
  const black = process.argv.includes('--black')
  const channels = black ? 3 : 4
  const pixels = rgba ? Buffer.alloc((width*channels+1)*height) : gray
  if (rgba) {
    for (let i=0;i<samples.length;i++) {
      const pos = channels*i+1+Math.floor(i/width)
      const word = samples[i]
      for (let c=0;c<channels;c++) {
        const v=((word >>> (12-4*c)) & 15)*17
        const under=background ? background.readUInt16LE(i*2) : 0
        const base=((under >>> (12-4*c)) & 15)*17
        const alpha=word & 15
        pixels[pos+c]=black ? Math.round((v*alpha*15+base*(under&15)*(15-alpha))/225) : v
      }
    }
  }
  const header = Buffer.concat([u32(width),u32(height),Buffer.from([8,rgba?(black?2:6):0,0,0,0])])
  const png = Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'), chunk('IHDR',header),
    chunk('IDAT',zlib.deflateSync(pixels)),chunk('IEND',Buffer.alloc(0))])
  fs.writeFileSync(output,png)
  console.log(JSON.stringify({width,height,stride,sha256:crypto.createHash('sha256').update(data).digest('hex'),
    entries:histogram.size,counts:[...histogram].slice(0,16)}))
}
plot(process.argv[2],process.argv[3])
