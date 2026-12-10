// Convert a HWP "distribution document" (ViewText, AES-128 encrypted) into a plain HWP (BodyText)
// so hwp.js can render it. Algorithm as in hwplib / pyhwp (MSVC rand seeded key → SHA1 head → AES-ECB).
import CFB from "cfb";
import aesjs from "aes-js";

function msvcRand(seed) {
  let s = seed >>> 0;
  return () => { s = (Math.imul(s, 214013) + 2531011) >>> 0; return (s >>> 16) & 0x7fff; };
}

function decryptSection(buf) {
  const head = buf[0] | (buf[1] << 8) | (buf[2] << 16) | (buf[3] << 24);
  const tag = head & 0x3ff, size = (head >>> 20) & 0xfff;
  if (tag !== 28 || size !== 256) throw new Error("not a distribution section");
  const data = buf.slice(4, 260);
  const seed = (data[0] | (data[1] << 8) | (data[2] << 16) | (data[3] << 24)) >>> 0;
  const rand = msvcRand(seed);
  let n = 0, key = 0;
  for (let i = 0; i < 256; i++, n--) {
    if (n === 0) { key = rand() & 0xff; n = (rand() & 0xf) + 1; }
    if (i >= 4) data[i] ^= key;
  }
  const off = 4 + (data[0] & 0xf);
  const aesKey = data.slice(off, off + 16);
  const body = buf.slice(260);
  const len = body.length - (body.length % 16);
  const ecb = new aesjs.ModeOfOperation.ecb(aesKey);
  return ecb.decrypt(body.slice(0, len));
}

export function undistribute(bytes) {
  const cfb = CFB.read(bytes, { type: "array" });
  const view = cfb.FullPaths.filter((p) => /ViewText\/Section\d+$/.test(p));
  if (!view.length) return bytes;
  for (const p of view) {
    const entry = CFB.find(cfb, p);
    const plain = decryptSection(Uint8Array.from(entry.content));
    CFB.utils.cfb_add(cfb, p.replace("ViewText", "BodyText").replace(/^Root Entry\//, "/"), plain);
  }
  const fh = CFB.find(cfb, "FileHeader");
  const c = Uint8Array.from(fh.content);
  c[36] &= ~0x04; // clear the "distribution document" property bit
  fh.content = c;
  return new Uint8Array(CFB.write(cfb, { type: "array" }));
}
