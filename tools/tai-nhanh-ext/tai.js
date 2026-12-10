// Tai 1 file (bat ky trang nao) bang nhieu yeu cau Range song song, ghi vao bo nho rieng cua extension (OPFS),
// kiem SHA-256 neu cung thu muc co SHA256SUMS, roi hoi nguoi dung noi luu (hop thoai Luu thanh).
const api = globalThis.browser ?? chrome;
const PIECE = 8 * 1024 * 1024;   // moi doan 8MB, giong tools/tai-nhanh.py
const WORKERS = 8;               // trinh duyet tu gioi han ket noi moi may chu, nhieu hon khong nhanh them
const TRIES = 5;
const OTA = /^https:\/\/ota\.bebaos\.io\.vn\//;   // co san quyen trong manifest
const ALL = { origins: ["*://*/*"] };                // trang khac: xin quyen 1 lan khi nguoi dung bam Tai

const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function human(n) {
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return n.toFixed(i ? 1 : 0) + " " + u[i];
}
function say(text, cls = "") { $("msg").textContent = text; $("msg").className = cls; }

// Ten file an toan cho moi he dieu hanh
const clean = (n) => n.replace(/[\\/:*?"<>|\x00-\x1f]+/g, "_").replace(/^[.\s]+|[.\s]+$/g, "").slice(0, 200);

// Hoi thu 1 byte: tong dung luong (null neu may chu khong ho tro Range), link that sau chuyen huong, ten file
async function probe(url) {
  const r = await fetch(url, { headers: { Range: "bytes=0-0" }, cache: "no-store" });
  r.body?.cancel();
  if (!r.ok) throw new Error(`Máy chủ trả lỗi ${r.status} cho ${url}`);
  const m = /\/(\d+)$/.exec(r.headers.get("Content-Range") || "");
  const cd = r.headers.get("Content-Disposition") || "";
  const star = /filename\*\s*=\s*[^']*'[^']*'([^;]+)/i.exec(cd), plain = /filename\s*=\s*"?([^";]+)"?/i.exec(cd);
  let name = star ? decodeURIComponent(star[1]) : plain ? plain[1] : "";
  if (!name) { try { name = decodeURIComponent(new URL(r.url || url).pathname.split("/").pop()); } catch (_) {} }
  return { total: r.status === 206 && m ? Number(m[1]) : null, url: r.url || url, name: clean(name) || "download" };
}

// SHA-256 cong bo trong SHA256SUMS cung thu muc (moi thu muc phien ban tren ota deu co)
async function publishedSha(url, name) {
  try {
    const r = await fetch(new URL("SHA256SUMS", url), { cache: "no-store" });
    if (!r.ok) return null;
    for (const line of (await r.text()).split("\n")) {
      const [sum, file] = line.trim().split(/\s+\*?/);
      if (file === name && /^[0-9a-f]{64}$/i.test(sum)) return sum.toLowerCase();
    }
  } catch (_) { /* khong co SHA256SUMS: bo qua buoc kiem */ }
  return null;
}

// Don file tam bo lai tu tab da dong giua chung (khong dung toi trong 1 gio)
async function sweep(root) {
  for await (const [name, h] of root.entries()) {
    if (h.kind !== "file") continue;
    const f = await h.getFile().catch(() => null);
    if (f && Date.now() - f.lastModified > 3600e3) await root.removeEntry(name).catch(() => {});
  }
}

async function fetchPiece(url, s, e) {
  for (let k = 1; ; k++) {
    try {
      const r = await fetch(url, { headers: { Range: `bytes=${s}-${e}` }, cache: "no-store" });
      if (r.status !== 206) throw new Error(`HTTP ${r.status}`);
      const buf = await r.arrayBuffer();
      if (buf.byteLength !== e - s + 1) throw new Error("thiếu dữ liệu");
      return buf;
    } catch (err) {
      if (k >= TRIES) throw new Error(`Đoạn tại ${human(s)} lỗi sau ${TRIES} lần thử: ${err.message}`);
      await sleep(1000 * k);
    }
  }
}

async function download(link) {
  say("Đang chuẩn bị...");
  const { total, url, name } = await probe(link);
  $("name").textContent = name;
  const root = await navigator.storage.getDirectory();
  await sweep(root);
  const tmp = `tai-${Date.now()}`;   // ten tam rieng: hai tab tai cung ten file khong de len nhau
  const fh = await root.getFileHandle(tmp, { create: true });
  const w = await fh.createWritable();

  const bar = $("bar");
  bar.hidden = false;
  bar.max = total || 1;
  let done = 0;
  const t0 = performance.now();
  const show = () => {
    const speed = done / Math.max((performance.now() - t0) / 1000, 0.001);
    bar.value = done;
    $("stat").textContent = `${human(done)} / ${total ? human(total) : "?"}  ·  ${human(speed)}/s`;
  };
  const timer = setInterval(show, 500);

  try {
    if (total === null) {
      say("Máy chủ không hỗ trợ tải từng đoạn, tải một luồng.");
      const r = await fetch(url, { cache: "no-store" });
      if (!r.ok) throw new Error(`Máy chủ trả lỗi ${r.status}`);
      const reader = r.body.getReader();
      for (;;) {
        const { done: end, value } = await reader.read();
        if (end) break;
        await w.write(value);
        done += value.length;
      }
    } else {
      say(`Đang tải ${WORKERS} luồng song song...`);
      let next = 0, failed = false, writes = Promise.resolve();
      const worker = async () => {
        while (!failed && next < total) {
          const s = next, e = Math.min(s + PIECE, total) - 1;
          next = e + 1;
          try {
            const buf = await fetchPiece(url, s, e);
            // Moi lan chi 1 lenh ghi vao file tam, cac doan xep hang theo thu tu tai xong
            writes = writes.then(() => w.write({ type: "write", position: s, data: buf }));
            await writes;
            done += buf.byteLength;
          } catch (err) { failed = true; throw err; }
        }
      };
      await Promise.all(Array.from({ length: WORKERS }, worker));
    }
    await w.close();
  } catch (err) {
    clearInterval(timer);
    await w.abort().catch(() => {});
    await root.removeEntry(tmp).catch(() => {});
    throw err;
  }
  clearInterval(timer);
  show();

  const file = await fh.getFile();
  if (total !== null && file.size !== total) throw new Error(`File thiếu: ${file.size}/${total} byte.`);
  const want = await publishedSha(url, name);
  if (want) {
    say("Đang kiểm SHA-256 với SHA256SUMS của máy chủ...");
    const h = new Sha256(), STEP = 16 * 1024 * 1024;
    for (let o = 0; o < file.size; o += STEP) {
      h.update(new Uint8Array(await file.slice(o, o + STEP).arrayBuffer()));
      bar.value = Math.min(o + STEP, file.size);
      $("stat").textContent = `Kiểm tra ${human(bar.value)} / ${human(file.size)}`;
    }
    if (h.hex() !== want) {
      await root.removeEntry(tmp).catch(() => {});
      throw new Error("SHA-256 không khớp: file tải về bị hỏng và đã bị xóa. Hãy tải lại.");
    }
  }

  const note = want ? " (SHA-256 khớp với máy chủ)" : "";
  // Nguoi dung tu chon noi luu; bam Huy thi giu file tam va hien nut de chon lai, khong phai tai lai
  for (;;) {
    say(`Chọn nơi lưu ${name}...`);
    if (await save(file, name)) break;
    say("Chưa lưu. File vẫn được giữ, bấm \"Chọn nơi lưu\" để lưu.", "err");
    $("save").hidden = false;
    await new Promise((r) => $("save").addEventListener("click", r, { once: true }));
    $("save").hidden = true;
  }
  say(`Xong: ${name}${note}.`, "ok");
  await root.removeEntry(tmp).catch(() => {});
}

// Giao file cho trinh duyet luu qua hop thoai Luu thanh; true neu luu xong
async function save(file, name) {
  // File tu OPFS khong co MIME: Chrome tu doan la van ban va doi duoi thanh .txt. Khai nhi phan de giu nguyen ten goc.
  const blobUrl = URL.createObjectURL(new Blob([file], { type: "application/octet-stream" }));
  try {
    const id = await api.downloads.download({ url: blobUrl, filename: name, saveAs: true });
    return await new Promise((resolve) => {
      api.downloads.onChanged.addListener(function on(c) {
        if (c.id !== id || !c.state || c.state.current === "in_progress") return;
        api.downloads.onChanged.removeListener(on);
        resolve(c.state.current === "complete");
      });
    });
  } catch (_) {
    return false;   // Firefox: nguoi dung dong hop thoai Luu thanh
  } finally {
    URL.revokeObjectURL(blobUrl);
  }
}

let busy = false;
addEventListener("beforeunload", (ev) => { if (busy) ev.preventDefault(); });
async function start(url) {
  busy = true;
  $("go").disabled = true;
  try { await download(url); }
  catch (err) { say(err.message, "err"); }
  finally { busy = false; $("go").disabled = false; }
}

$("f").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const url = $("url").value.trim();
  if (!/^https?:\/\//i.test(url)) { say("Chỉ tải được link http:// hoặc https://", "err"); return; }
  // Xin quyen ngay trong luot bam (khong await truoc): Firefox chi hien hop thoai xin quyen trong thao tac cua nguoi dung
  const allowed = OTA.test(url) ? true : api.permissions.request(ALL);
  if (!(await allowed)) { say("Cần cho phép extension tải từ trang này thì mới tải được.", "err"); return; }
  start(url);
});

// Mo tu menu chuot phai / link bebaos: tu bat dau neu da co quyen, chua co thi cho nguoi dung bam Tai
const preset = decodeURIComponent(location.hash.slice(1));
if (preset) {
  $("url").value = preset;
  (OTA.test(preset) ? Promise.resolve(true) : api.permissions.contains(ALL)).then((ok) => {
    if (ok) start(preset);
    else say("Bấm Tải, rồi cho phép extension tải từ trang này (chỉ hỏi một lần).");
  });
}
