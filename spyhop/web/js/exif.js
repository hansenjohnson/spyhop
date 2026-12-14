// 0.101: the few EXIF fields Spyhop keeps from a JPEG (Images): when it was taken (and the clock's offset),
// its orientation, the camera, its size, and its GPS position. Reads the APP1 "Exif" block only; anything else
// (or a file that isn't a JPEG) gives {}.

const TAGS = {
  0x010f: 'Make', 0x0110: 'Model', 0x0112: 'Orientation', 0x0132: 'DateTime',
  0x9003: 'DateTimeOriginal', 0x9011: 'OffsetTimeOriginal', 0x9010: 'OffsetTime',
  0xa002: 'PixelXDimension', 0xa003: 'PixelYDimension',
};
const GPS = { 1: 'GPSLatitudeRef', 2: 'GPSLatitude', 3: 'GPSLongitudeRef', 4: 'GPSLongitude' };
const SIZES = { 1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8 };

function readIfd(v, tiff, off, le, names, out) {
  const n = v.getUint16(off, le);
  const next = {};
  for (let i = 0; i < n; i++) {
    const e = off + 2 + i * 12;
    const tag = v.getUint16(e, le), type = v.getUint16(e + 2, le), count = v.getUint32(e + 4, le);
    if (tag === 0x8769 || tag === 0x8825) { next[tag] = v.getUint32(e + 8, le); continue; }
    const name = names[tag];
    if (!name) continue;
    const size = (SIZES[type] || 1) * count;
    const at = size > 4 ? tiff + v.getUint32(e + 8, le) : e + 8;
    if (at + size > v.byteLength) continue;
    if (type === 2) {                      // ASCII
      let s = '';
      for (let k = 0; k < count; k++) { const c = v.getUint8(at + k); if (!c) break; s += String.fromCharCode(c); }
      out[name] = s.trim();
    } else if (type === 3) out[name] = v.getUint16(at, le);
    else if (type === 4) out[name] = v.getUint32(at, le);
    else if (type === 5 || type === 10) {  // rationals: GPS degrees, minutes, seconds
      const vals = [];
      for (let k = 0; k < count; k++) {
        const a = type === 5 ? v.getUint32(at + 8 * k, le) : v.getInt32(at + 8 * k, le);
        const b = type === 5 ? v.getUint32(at + 8 * k + 4, le) : v.getInt32(at + 8 * k + 4, le);
        vals.push(b ? a / b : 0);
      }
      out[name] = vals;
    }
  }
  return next;
}

// the EXIF of a JPEG (an ArrayBuffer)
export function readExif(buf) {
  const out = {};
  try {
    const v = new DataView(buf);
    if (v.getUint16(0) !== 0xffd8) return out;
    let p = 2;
    while (p + 4 < v.byteLength) {
      const marker = v.getUint16(p), len = v.getUint16(p + 2);
      if ((marker & 0xff00) !== 0xff00 || marker === 0xffda) break;     // start of scan: no more headers
      if (marker === 0xffe1 && v.getUint32(p + 4) === 0x45786966) {   // "Exif"
        const tiff = p + 10, le = v.getUint16(tiff) === 0x4949;
        const next = readIfd(v, tiff, tiff + v.getUint32(tiff + 4, le), le, TAGS, out);
        if (next[0x8769]) readIfd(v, tiff, tiff + next[0x8769], le, TAGS, out);
        if (next[0x8825]) {
          const g = {};
          readIfd(v, tiff, tiff + next[0x8825], le, GPS, g);
          const deg = (a) => (Array.isArray(a) && a.length >= 3 ? a[0] + a[1] / 60 + a[2] / 3600 : null);
          const la = deg(g.GPSLatitude), lo = deg(g.GPSLongitude);
          if (la !== null && lo !== null && (la || lo)) {
            out.GPSLatitude = +(g.GPSLatitudeRef === 'S' ? -la : la).toFixed(6);
            out.GPSLongitude = +(g.GPSLongitudeRef === 'W' ? -lo : lo).toFixed(6);
          }
        }
        break;
      }
      p += 2 + len;
    }
  } catch { /* a damaged header: what was read so far */ }
  return out;
}
