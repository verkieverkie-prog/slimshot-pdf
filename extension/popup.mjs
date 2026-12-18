const $ = (id) => document.getElementById(id);
const send = (msg) => browser.runtime.sendMessage(msg);
async function workspace(windowId) {
  const probe = () => send({ kind: "probe", windowId }).catch(() => undefined);
  let info = await probe();
  if (info) return info;
  await browser.tabs.create({
    windowId,
    url: browser.runtime.getURL("workspace.html"),
    active: false,
  });
  for (let i = 0; i < 60; i++) {
    info = await probe();
    if (info) return info;
    await new Promise((r) => setTimeout(r, 75));
  }
  throw new Error(
    "Workspace did not open. Inspect the workspace tab and try again.",
  );
}
async function run(capture) {
  $("capture").disabled = $("open").disabled = true;
  try {
    const [tab] = await browser.tabs.query({
      active: true,
      currentWindow: true,
    });
    let image;
    if (capture) {
      if (!/^https?:\/\//i.test(tab?.url || "") || tab.incognito)
        throw new Error(
          "Open a regular website first. Browser pages and private windows are not captured.",
        );
      image = await browser.tabs.captureVisibleTab(tab.windowId, {
        format: "png",
      });
      const [after] = await browser.tabs.query({
        active: true,
        windowId: tab.windowId,
      });
      if (after?.id !== tab.id || after?.url !== tab.url)
        throw new Error("The active page changed. Try again.");
    }
    const info = await workspace(tab.windowId);
    if (capture) {
      const result = await send({ kind: "capture", tabId: info.id, image });
      if (!result?.ok)
        throw new Error(result?.reason || "Capture was not added.");
    }
    await browser.tabs.update(info.id, { active: true });
    window.close();
  } catch (e) {
    $("status").textContent =
      e.message || "Capture unavailable. Try a regular website.";
    $("open").disabled = $("capture").disabled = false;
  }
}
$("open").onclick = () => run(false);
$("capture").onclick = () => run(true);
