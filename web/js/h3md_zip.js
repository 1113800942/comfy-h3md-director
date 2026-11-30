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
