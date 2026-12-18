import { flatten, encodePage, buildPDF } from "./core.mjs";
import { verifyLicense } from "./license.mjs";
const $ = (id) => document.getElementById(id),
  pages = [],
  downloads = new Set();
let selected = -1,
  pro = false,
  revision = 0,
  renderID = 0,
  result = null,
  previewURL = "",
  drag = null,
  timer,
  encoding = false,
  pending = false,
  accepting = false;
const page = () => pages[selected],
  canExport = () => !!page() && (pro || pages.length === 1);
const say = (msg) => {
    $("status").textContent = msg;
  },
  fail = (e) => say(e.message || "Could not finish.");
const imageOf = async (src) => {
  const im = new Image();
  im.src = src;
  await im.decode();
  return im;
};
const release = (c) => {
  c.width = c.height = 1;
};
async function flat(p, caption) {
  const im = await imageOf(p.image);
  try {
    return await flatten(im, p.marks, caption ? p.caption : "");
  } finally {
    im.removeAttribute("src");
  }
}
function clearPreview() {
  if (previewURL) URL.revokeObjectURL(previewURL);
  previewURL = "";
  $("preview").removeAttribute("src");
  $("preview").hidden = true;
}
function fileSize(bytes) {
  const size = bytes < 1e6 ? `${(bytes / 1000).toFixed(1)} kB` : `${(bytes / 1e6).toFixed(2)} MB`;
  return `${size} (${bytes.toLocaleString()} bytes)`;
}
function preview() {
  clearPreview();
  if (!result || !page()) return;
  if (!pro) {
    $("size").textContent = `PDF: ${fileSize(result.pdf.byteLength)}.`;
    return;
  }
  const enc = result.encoded[selected],
    bytes = result.pdf.byteLength,
    goal = +$("target").value;
  previewURL = URL.createObjectURL(
    new Blob([enc.bytes], { type: "image/jpeg" }),
  );
  $("preview").src = previewURL;
  $("preview").hidden = false;
  $("size").textContent =
    `${fileSize(bytes)} for ${pages.length} ${pages.length === 1 ? "page" : "pages"}. ${goal ? (bytes <= goal ? "Within target." : "Over target at the smallest preset.") : ""} Previewing page ${selected + 1} at ${enc.width} × ${enc.height}.`;
}
function invalidate() {
  revision++;
  result = null;
  clearPreview();
  $("pdf").disabled = true;
  clearTimeout(timer);
  pending = false;
  $("size").textContent = canExport()
    ? "Encoding edited pages…"
    : "Add a capture to preview.";
  if (canExport()) timer = setTimeout(calculate, 220);
}
async function calculate() {
  if (encoding) {
    pending = true;
    return;
  }
  if (!canExport()) return;
  encoding = true;
  const gen = revision,
    list = pages.slice(),
    paid = pro,
    goal = paid ? +$("target").value : 0;
  // Flatten at native resolution before resizing. Preview and download use the same encoded bytes.
  const settings = goal
    ? [
        [0.86, 2400],
        [0.76, 1800],
        [0.65, 1440],
        [0.55, 1100],
        [0.45, 850],
        [0.38, 650],
      ]
    : [paid ? [+$("quality").value, +$("width").value] : [0.82, 2000]];
  try {
    for (const [quality, width] of settings) {
      const encoded = [];
      for (const p of list) {
        if (gen !== revision) return;
        const c = await flat(p, paid);
        try {
          if (gen !== revision) return;
          encoded.push(await encodePage(c, quality, width));
        } finally {
          release(c);
        }
      }
      if (gen !== revision) return;
      const pdf = buildPDF(encoded);
      if (!goal || pdf.byteLength <= goal || width === settings.at(-1)[1]) {
        result = { encoded, pdf };
        preview();
        $("pdf").disabled = false;
        return;
      }
    }
  } catch (e) {
    if (gen === revision) {
      $("size").textContent = "Encoding failed.";
      fail(e);
    }
  } finally {
    encoding = false;
    if (pending) {
      pending = false;
      clearTimeout(timer);
      timer = setTimeout(calculate, 0);
    }
  }
}
function controls() {
  const p = page(),
    has = !!p;
  $("tier").textContent = pro ? "Pro" : "Free";
  $("count").textContent = `${pages.length} / ${pro ? 20 : 1}`;
  $("target").disabled = !pro;
  $("quality").disabled = $("width").disabled = !pro || +$("target").value !== 0;
  $("caption").disabled = !pro || !has;
  if ($("caption").value !== (p?.caption || ""))
    $("caption").value = p?.caption || "";
  $("editing").disabled = !has;
  $("empty").hidden = has;
  $("stage").hidden = !has;
  $("dims").textContent = has ? `${p.width} × ${p.height}` : "No capture";
  $("previewPanel").hidden = !pro;
  $("up").disabled = !pro || selected <= 0;
  $("down").disabled = !pro || !has || selected >= pages.length - 1;
  $("remove").disabled = !has;
  $("undo").disabled = $("clear").disabled = !p?.marks.length;
  $("png").disabled = !has;
  $("pdf").disabled = !canExport() || !result;
  $("pages").replaceChildren(
    ...pages.map((item, i) => {
      const li = document.createElement("li"),
        b = document.createElement("button");
      b.textContent = `${i + 1}. ${(pro && item.caption) || "Capture"}`;
      b.setAttribute("aria-current", String(i === selected));
      b.onclick = () => select(i);
      b.draggable = pro;
      b.ondragstart = (e) => {
        if (pro) e.dataTransfer.setData("application/x-slimshot-page", item.id);
      };
      li.ondragover = (e) => {
        if (pro && e.dataTransfer.types.includes("application/x-slimshot-page"))
          e.preventDefault();
      };
      li.ondrop = (e) => {
        e.preventDefault();
        move(
          pages.findIndex(
            (pg) =>
              pg.id === e.dataTransfer.getData("application/x-slimshot-page"),
          ),
          i,
        );
      };
      li.append(b);
      return li;
    }),
  );
}
async function draw() {
  const id = ++renderID,
    p = page(),
    c = $("editor"),
    o = $("overlay");
  drag = null;
  release(c);
  release(o);
  o.dataset.ready = "no";
  if (!p) return;
  try {
    const img = await flat(p, false);
    try {
      if (id !== renderID) return;
      c.width = o.width = img.width;
      c.height = o.height = img.height;
      c.getContext("2d").drawImage(img, 0, 0);
      o.dataset.ready = "yes";
    } finally {
      release(img);
    }
  } catch (e) {
    fail(e);
  }
}
function select(i) {
  selected = i;
  controls();
  draw();
  preview();
}
function changed() {
  invalidate();
  controls();
  draw();
}
function move(from, to) {
  if (!pro || from < 0 || to < 0 || to >= pages.length || from === to) return;
  pages.splice(to, 0, pages.splice(from, 1)[0]);
  selected = to;
  changed();
}
$("up").onclick = () => move(selected, selected - 1);
$("down").onclick = () => move(selected, selected + 1);
$("remove").onclick = () => {
  if (!page()) return;
  pages.splice(selected, 1);
  selected = Math.min(selected, pages.length - 1);
  changed();
  say("Page deleted from this workspace.");
};
$("undo").onclick = () => {
  if (page()?.marks.length) {
    page().marks.pop();
    changed();
  }
};
$("clear").onclick = () => {
  if (
    page()?.marks.length &&
    confirm("Remove all marks, including redactions, from this page?")
  ) {
    page().marks = [];
    changed();
  }
};
$("caption").oninput = () => {
  if (!pro || !page()) return;
  page().caption = $("caption").value;
  invalidate();
  controls();
};
$("quality").onchange = $("width").onchange = invalidate;
$("target").onchange = () => {
  if (!pro) $("target").value = "0";
  controls();
  invalidate();
};
$("actual").onchange = () =>
  $("preview").classList.toggle("actual", $("actual").checked);
const overlay = $("overlay");
function point(e) {
  const r = overlay.getBoundingClientRect();
  return [
    Math.max(
      0,
      Math.min(overlay.width, ((e.clientX - r.left) * overlay.width) / r.width),
    ),
    Math.max(
      0,
      Math.min(
        overlay.height,
        ((e.clientY - r.top) * overlay.height) / r.height,
      ),
    ),
  ];
}
function draft() {
  const ctx = overlay.getContext("2d");
  ctx.clearRect(0, 0, overlay.width, overlay.height);
  if (!drag) return;
  const { type, x1, y1, x2, y2 } = drag.mark;
  ctx.lineWidth = Math.max(2, overlay.width / 500);
  if (type === "arrow") {
    ctx.strokeStyle = "#ae312a";
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  } else {
    ctx.fillStyle = type === "redact" ? "#000" : "rgba(255,212,0,0.5)";
    ctx.fillRect(x1, y1, x2 - x1, y2 - y1);
  }
}
overlay.onpointerdown = (e) => {
  if (e.button !== 0 || drag || !page() || overlay.dataset.ready !== "yes")
    return;
  const [x, y] = point(e);
  drag = {
    id: e.pointerId,
    p: page(),
    mark: {
      type: document.querySelector("input[name=tool]:checked").value,
      x1: x,
      y1: y,
      x2: x,
      y2: y,
    },
  };
  overlay.setPointerCapture(e.pointerId);
};
overlay.onpointermove = (e) => {
  if (drag?.id !== e.pointerId) return;
  [drag.mark.x2, drag.mark.y2] = point(e);
  draft();
};
overlay.onpointerup = (e) => {
  if (drag?.id !== e.pointerId) return;
  const { mark, p } = drag;
  [mark.x2, mark.y2] = point(e);
  drag = null;
  draft();
  if (p !== page()) return;
  const dx = Math.abs(mark.x2 - mark.x1),
    dy = Math.abs(mark.y2 - mark.y1);
  if (mark.type === "arrow" ? dx + dy < 2 : dx < 1 || dy < 1) return;
  if (mark.type !== "arrow") {
    const { x1, x2, y1, y2 } = mark;
    Object.assign(mark, {
      x1: Math.floor(Math.min(x1, x2)),
      x2: Math.ceil(Math.max(x1, x2)),
      y1: Math.floor(Math.min(y1, y2)),
      y2: Math.ceil(Math.max(y1, y2)),
    });
  }
  p.marks.push(mark);
  changed();
};
overlay.onpointercancel = overlay.onlostpointercapture = (e) => {
  if (drag?.id === e.pointerId) {
    drag = null;
    draft();
  }
};
function download(blob, name) {
  if (!blob) throw Error("Export failed.");
  const url = URL.createObjectURL(blob),
    a = document.createElement("a");
  downloads.add(url);
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => {
    downloads.delete(url);
    URL.revokeObjectURL(url);
  }, 30000);
}
$("pdf").onclick = () => {
  if (!canExport() || !result || drag) return;
  download(new Blob([result.pdf], { type: "application/pdf" }), "slimshot.pdf");
};
$("png").onclick = async () => {
  if (!page() || drag) return;
  const gen = revision,
    p = page(),
    index = selected;
  try {
    const c = await flat(p, pro);
    let blob;
    try {
      blob = await new Promise((resolve) => c.toBlob(resolve, "image/png"));
    } finally {
      release(c);
    }
    if (gen === revision && page() === p) {
      download(blob, `slimshot-${index + 1}.png`);
      say(`PNG: ${fileSize(blob.size)}.`);
    }
  } catch (e) {
    fail(e);
  }
};
async function license() {
  const { licenseToken = "" } = await browser.storage.local.get("licenseToken");
  pro =
    !!licenseToken && (await verifyLicense(licenseToken).catch(() => false));
  if (!pro) $("target").value = "0";
  $("licenseStatus").textContent = pro
    ? "Pro license verified on this device."
    : "Free mode. No valid license is active.";
  invalidate();
  controls();
}
$("activate").onclick = async () => {
  try {
    const token = $("token").value.trim();
    $("token").value = "";
    if (!(await verifyLicense(token))) {
      $("licenseStatus").textContent =
        "Invalid signed license. No change made.";
      return;
    }
    await browser.storage.local.set({ licenseToken: token });
    await license();
  } catch (e) {
    fail(e);
  }
};
$("forget").onclick = async () => {
  try {
    if (
      pages.length > 1 &&
      !confirm(
        "Forget this license? Packet export will be disabled until only one page remains.",
      )
    )
      return;
    await browser.storage.local.remove("licenseToken");
    $("token").value = "";
    await license();
  } catch (e) {
    fail(e);
  }
};
browser.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes.licenseToken) license().catch(fail);
});
function erase() {
  pages.length = 0;
  selected = -1;
  invalidate();
  controls();
  draw();
  for (const u of downloads) URL.revokeObjectURL(u);
  downloads.clear();
  $("token").value = "";
}
$("close").onclick = async () => {
  if (
    pages.length &&
    !confirm(
      "Discard all captures and close this workspace? Downloaded files and the saved license are not affected.",
    )
  )
    return;
  erase();
  const t = await browser.tabs.getCurrent();
  await browser.tabs.remove(t.id);
};
window.addEventListener("pagehide", erase);
// Raw pixels and captions stay in memory. The only persistent value is the signed license.
async function receive(image) {
  if (accepting)
    return { ok: false, reason: "Another capture is being added. Try again." };
  accepting = true;
  try {
    if (pages.length >= (pro ? 20 : 1))
      throw Error(
        pro
          ? "Packet is full (20 pages). Delete a page first."
          : "Free mode allows one page. Open the workspace and delete the existing page first.",
      );
    if (
      typeof image !== "string" ||
      !image.startsWith("data:image/png;base64,iVBORw0KGgo") ||
      image.length > 48000000 ||
      pages.reduce((n, p) => n + p.image.length, image.length) > 160000000
    )
      throw Error(
        "Capture exceeds the local memory limit. Use a smaller window or a shorter packet.",
      );
    const u = Uint8Array.from(atob(image.slice(22, 54)), (c) =>
      c.charCodeAt(0),
    );
    const view = new DataView(u.buffer),
      width = view.getUint32(16),
      height = view.getUint32(20);
    if (
      !width ||
      !height ||
      width * height > 20000000 ||
      Math.max(width, height) > 12000
    )
      throw Error("Capture too large. Use a smaller window.");
    const im = await imageOf(image);
    if (im.naturalWidth !== width || im.naturalHeight !== height)
      throw Error("Invalid capture.");
    im.removeAttribute("src");
    if (pages.length >= (pro ? 20 : 1)) throw Error("Packet is full.");
    pages.push({
      id: crypto.randomUUID(),
      image,
      width,
      height,
      caption: "",
      marks: [],
    });
    selected = pages.length - 1;
    changed();
    say(`Added page ${selected + 1}.`);
    return { ok: true };
  } catch (e) {
    return { ok: false, reason: e.message || "Invalid capture." };
  } finally {
    accepting = false;
  }
}
const tab = await browser.tabs.getCurrent();
let workspaceWindow = tab.windowId;
browser.tabs.onAttached.addListener((id, info) => {
  if (id === tab.id) workspaceWindow = info.newWindowId;
});
await license();
controls();
browser.runtime.onMessage.addListener((msg, sender) => {
  if (
    sender.id !== browser.runtime.id ||
    sender.url !== browser.runtime.getURL("popup.html")
  )
    return;
  if (msg?.kind === "probe" && msg.windowId === workspaceWindow)
    return Promise.resolve({ id: tab.id });
  if (msg?.kind === "capture" && msg.tabId === tab.id)
    return receive(msg.image);
});
