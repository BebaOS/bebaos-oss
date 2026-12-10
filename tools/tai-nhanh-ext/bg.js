// Nen: menu chuot phai "Tai nhanh" cho moi link; tu bat link .iso/.deb cua ota.bebaos.io.vn sang trang tai nhieu luong.
// Chrome/Edge chay file nay la service worker, Firefox chay la background script.
const api = globalThis.browser ?? chrome;
const OTA = /^https:\/\/ota\.bebaos\.io\.vn\/.+\.(iso|deb)$/i;

const open = (url) =>
  api.tabs.create({ url: api.runtime.getURL("tai.html") + (url ? "#" + encodeURIComponent(url) : "") });

api.runtime.onInstalled.addListener(() => {
  api.contextMenus.create({
    id: "tai-nhanh",
    title: "Tải nhanh bằng BebaOS",
    contexts: ["link"],
  });
});
api.contextMenus.onClicked.addListener((info) => open(info.linkUrl));
api.action.onClicked.addListener(() => open(""));

// Bam link tai binh thuong tren ota.bebaos.io.vn: huy luot tai mot luong cua trinh duyet, tai lai nhieu luong.
// File cuoi cung extension luu ra la link blob:, khong khop OTA nen khong bi bat lai.
api.downloads.onCreated.addListener(async (d) => {
  const url = d.finalUrl || d.url;
  if (!OTA.test(url)) return;
  try {
    await api.downloads.cancel(d.id);
    await api.downloads.erase({ id: d.id });
  } catch (_) { /* luot tai da xong hoac da bi huy */ }
  open(url);
});
