// H3MD 0.6.7 RH: read an H3MD plan .zip in the browser, so its media can be uploaded with ComfyUI's own
// /upload/image (the Director's "+" route).  On RunningHub the web page and the machine that runs the task are
// different machines; only files uploaded through /upload/image reach the task machine.
// No library: the zip's central directory is read here and deflated members are unpacked with the browser's own
// DecompressionStream("deflate-raw").  Only what H3MD plan zips use: stored (0) and deflate (8), no encryption,
// ZIP64 sizes read when present.

const EOCD = 0x06054b50, CEN = 0x02014b50, LOC = 0x04034b50;

function u16(dv, o) { return dv.getUint16(o, true); }
function u32(dv, o) { return dv.getUint32(o, true); }

async function slice(file, start, end) {
  return new DataView(await file.slice(start, end).arrayBuffer());
}

function zip64Extra(dv, off, len, need) {
  // ZIP64 extended information (id 0x0001): the 0xFFFFFFFF fields in order (usize, csize, local header offset)
  for (let p = off; p + 4 <= off + len;) {
    const id = u16(dv, p), sz = u16(dv, p + 2);
    if (id === 1) {
      const out = {};
      let q = p + 4;
      for (const k of need) { out[k] = Number(dv.getBigUint64(q, true)); q += 8; }
      return out;
    }
    p += 4 + sz;
  }
  return {};
}

export async function readZipIndex(file) {
  const tail = Math.min(file.size, 65557);
  const dv = await slice(file, file.size - tail, file.size);
  let e = -1;
  for (let i = tail - 22; i >= 0; i--) if (u32(dv, i) === EOCD) { e = i; break; }
  if (e < 0) throw new Error("not a zip file");
  let count = u16(dv, e + 10), cdSize = u32(dv, e + 12), cdOff = u32(dv, e + 16);
  if (cdOff === 0xffffffff || count === 0xffff) {
    // ZIP64 end of central directory locator sits right before the EOCD
    const loc = e - 20;
    if (loc >= 0 && u32(dv, loc) === 0x07064b50) {
      const z64 = Number(dv.getBigUint64(loc + 8, true));
      const r = await slice(file, z64, z64 + 56);
      count = Number(r.getBigUint64(32, true)); cdSize = Number(r.getBigUint64(40, true)); cdOff = Number(r.getBigUint64(48, true));
    }
  }
  const cd = await slice(file, cdOff, cdOff + cdSize);
  const dec = new TextDecoder("utf-8");
  const entries = [];
  for (let p = 0, n = 0; n < count && p + 46 <= cd.byteLength; n++) {
    if (u32(cd, p) !== CEN) throw new Error("broken zip directory");
    const flags = u16(cd, p + 8), method = u16(cd, p + 10);
    let csize = u32(cd, p + 20), usize = u32(cd, p + 24);
    const nl = u16(cd, p + 28), xl = u16(cd, p + 30), cl = u16(cd, p + 32);
    let off = u32(cd, p + 42);
    const name = dec.decode(new Uint8Array(cd.buffer, cd.byteOffset + p + 46, nl));
    const need = [];
    if (usize === 0xffffffff) need.push("usize");
    if (csize === 0xffffffff) need.push("csize");
    if (off === 0xffffffff) need.push("off");
    if (need.length) {
      const x = zip64Extra(cd, p + 46 + nl, xl, need);
      if (x.usize !== undefined) usize = x.usize;
      if (x.csize !== undefined) csize = x.csize;
      if (x.off !== undefined) off = x.off;
    }
    if (!name.endsWith("/")) entries.push({ name, method, csize, usize, off, encrypted: !!(flags & 1) });
    p += 46 + nl + xl + cl;
  }
  return entries;
}

// one member as a Blob (unpacked)
export async function readZipEntry(file, entry) {
  if (entry.encrypted) throw new Error(`${entry.name}: encrypted zip members are not supported`);
  const h = await slice(file, entry.off, entry.off + 30);
  if (u32(h, 0) !== LOC) throw new Error(`${entry.name}: broken zip entry`);
  const start = entry.off + 30 + u16(h, 26) + u16(h, 28);
  const raw = file.slice(start, start + entry.csize);
  if (entry.method === 0) return raw;
  if (entry.method !== 8) throw new Error(`${entry.name}: zip method ${entry.method} is not supported`);
  if (typeof DecompressionStream === "undefined") throw new Error("this browser cannot unpack zip files (no DecompressionStream)");
  const out = await new Response(raw.stream().pipeThrough(new DecompressionStream("deflate-raw"))).blob();
  if (entry.usize && out.size !== entry.usize) throw new Error(`${entry.name}: unpacked size does not match the zip`);
  return out;
}

export async function readZipText(file, entry) {
  return await (await readZipEntry(file, entry)).text();
}

// ------------------------------------------------------------------ 0.6.91: writing a zip in the browser
// For the plan packages (INIT_ / PLAN_) on cloud platforms: the server that builds the package cannot see the media
// the user uploaded (on RunningHub they live in the user's storage, not on that machine), so the page adds them and
// writes the zip again.  Stored members only (no compression - the media are already compressed), no ZIP64: a
// package over 4 GB is refused with a clear message.

let CRC_TABLE = null;
function crcTable() {
  if (CRC_TABLE) return CRC_TABLE;
  CRC_TABLE = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    CRC_TABLE[n] = c >>> 0;
  }
  return CRC_TABLE;
}

export function crc32(bytes) {
  const t = crcTable();
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) c = t[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function dosTime(d) {
  return {
    time: ((d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1)) & 0xffff,
    date: (((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate()) & 0xffff,
  };
}

/** entries: [{name, data: Blob | Uint8Array | string}] -> Blob (application/zip), stored members, UTF-8 names. */
export async function writeZip(entries) {
  const enc = new TextEncoder();
  const { time, date } = dosTime(new Date());
  const parts = [], central = [];
  let offset = 0;
  for (const e of entries) {
    const bytes = typeof e.data === "string" ? enc.encode(e.data)
      : e.data instanceof Uint8Array ? e.data : new Uint8Array(await e.data.arrayBuffer());
    const name = enc.encode(e.name);
    const crc = crc32(bytes), size = bytes.length;
    if (offset + size + 30 + name.length > 0xfffffff0) throw new Error("the package is over 4 GB - leave out big videos");
    const loc = new DataView(new ArrayBuffer(30));
    loc.setUint32(0, 0x04034b50, true); loc.setUint16(4, 20, true); loc.setUint16(6, 0x0800, true);  // UTF-8 names
    loc.setUint16(8, 0, true); loc.setUint16(10, time, true); loc.setUint16(12, date, true);
    loc.setUint32(14, crc, true); loc.setUint32(18, size, true); loc.setUint32(22, size, true);
    loc.setUint16(26, name.length, true); loc.setUint16(28, 0, true);
    parts.push(loc.buffer, name, bytes);
    const cen = new DataView(new ArrayBuffer(46));
    cen.setUint32(0, 0x02014b50, true); cen.setUint16(4, 20, true); cen.setUint16(6, 20, true);
    cen.setUint16(8, 0x0800, true); cen.setUint16(10, 0, true); cen.setUint16(12, time, true); cen.setUint16(14, date, true);
    cen.setUint32(16, crc, true); cen.setUint32(20, size, true); cen.setUint32(24, size, true);
    cen.setUint16(28, name.length, true); cen.setUint32(42, offset, true);
    central.push(cen.buffer, name);
    offset += 30 + name.length + size;
  }
  const cdSize = central.reduce((s, p) => s + (p.byteLength ?? p.length), 0);
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, entries.length, true); end.setUint16(10, entries.length, true);
  end.setUint32(12, cdSize, true); end.setUint32(16, offset, true);
  return new Blob([...parts, ...central, end.buffer], { type: "application/zip" });
}
