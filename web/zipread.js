// Reads one small file out of a .zip without loading the rest, for the Spoiler Log page: a mod is hundreds of megabytes,
// and all the page needs is its tracker.json. Errors carry a code instead of text, so the page words them.
(function (root) {
  "use strict";
  const END = 0x06054b50, END64 = 0x06064b50, LOCATOR = 0x07064b50, ENTRY = 0x02014b50, LOCAL = 0x04034b50;
  const FULL = 0xffffffff;

  function fail(code) {
    return Object.assign(new Error(code), { code });
  }

  const u64 = (view, at) => view.getUint32(at, true) + view.getUint32(at + 4, true) * 2 ** 32;

  async function view(blob, start, end) {
    return new DataView(await blob.slice(start, end).arrayBuffer());
  }

  // The text of the first file called `name`, in any folder, or null if the .zip has none. Throws "not-zip" for a file
  // that isn't a .zip and "no-inflate" when the browser can't unpack it.
  async function entry(blob, name) {
    const tailStart = Math.max(0, blob.size - 65557);
    const tail = await view(blob, tailStart, blob.size);
    let end = -1;
    for (let i = tail.byteLength - 22; i >= 0; i--) {
      if (tail.getUint32(i, true) === END) { end = i; break; }
    }
    if (end < 0) throw fail("not-zip");
    let size = tail.getUint32(end + 12, true);
    let offset = tail.getUint32(end + 16, true);
    if (offset === FULL || size === FULL || tail.getUint16(end + 10, true) === 0xffff) {
      // Zip64: the real numbers are in a second end record, which a locator just before this one points at.
      const at = end - 20;
      if (at < 0 || tail.getUint32(at, true) !== LOCATOR) throw fail("not-zip");
      const where = u64(tail, at + 8);
      const rec = await view(blob, where, where + 56);
      if (rec.byteLength < 56 || rec.getUint32(0, true) !== END64) throw fail("not-zip");
      size = u64(rec, 40);
      offset = u64(rec, 48);
    }
    const dir = await view(blob, offset, offset + size);
    const decoder = new TextDecoder();
    let p = 0;
    while (p + 46 <= dir.byteLength && dir.getUint32(p, true) === ENTRY) {
      const nameLen = dir.getUint16(p + 28, true), extraLen = dir.getUint16(p + 30, true);
      const path = decoder.decode(new Uint8Array(dir.buffer, dir.byteOffset + p + 46, nameLen));
      if (path === name || path.endsWith("/" + name)) {
        const method = dir.getUint16(p + 10, true);
        let packed = dir.getUint32(p + 20, true);
        let local = dir.getUint32(p + 42, true);
        if (packed === FULL || local === FULL) {
          // The zip64 extra field holds the full sizes and offset, each only when its usual field is full.
          for (let q = p + 46 + nameLen, stop = q + extraLen; q + 4 <= stop; q += 4 + dir.getUint16(q + 2, true)) {
            if (dir.getUint16(q, true) !== 1) continue;
            let r = q + 4;
            if (dir.getUint32(p + 24, true) === FULL) r += 8;
            if (packed === FULL) { packed = u64(dir, r); r += 8; }
            if (local === FULL) local = u64(dir, r);
          }
        }
        const head = await view(blob, local, local + 30);
        if (head.byteLength < 30 || head.getUint32(0, true) !== LOCAL) throw fail("not-zip");
        const start = local + 30 + head.getUint16(26, true) + head.getUint16(28, true);
        const data = blob.slice(start, start + packed);
        if (method === 0) return data.text();
        if (method !== 8) throw fail("no-inflate");
        let stream;
        try {
          stream = data.stream().pipeThrough(new DecompressionStream("deflate-raw"));
        } catch {
          throw fail("no-inflate");
        }
        return new Response(stream).text();
      }
      p += 46 + nameLen + extraLen + dir.getUint16(p + 32, true);
    }
    return null;
  }

  const api = { entry };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.OOT_ZIP = api;
})(this);
