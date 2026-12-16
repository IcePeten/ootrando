(() => {
  const DB = "ootrando-trackers";
  const STORE = "trackers";
  const KEEP = 8;

  const open = () => new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "seed" });
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });

  const run = async (mode, fn) => {
    const db = await open();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, mode);
      const out = fn(tx.objectStore(STORE));
      tx.oncomplete = () => { db.close(); resolve(out && "result" in out ? out.result : undefined); };
      tx.onerror = () => { db.close(); reject(tx.error); };
    });
  };

  async function list() {
    const all = await run("readonly", s => s.getAll());
    return (all || []).map(r => ({ seed: r.seed, saved: r.saved })).sort((a, b) => b.saved - a.saved);
  }

  async function save(data) {
    await run("readwrite", s => s.put({ seed: String(data.seed), saved: Date.now(), data }));
    const old = (await list()).slice(KEEP);
    if (old.length) await run("readwrite", s => old.forEach(r => s.delete(r.seed)));
  }

  async function get(seed) {
    const rec = await run("readonly", s => s.get(String(seed)));
    return rec ? rec.data : null;
  }

  const text = async url => {
    const r = await fetch(url, { cache: "no-cache" });
    if (!r.ok) throw new Error(`Couldn't load ${url.split("/").pop()} (server said ${r.status}).`);
    return r.text();
  };

  async function html(data) {
    const pageUrl = new URL("tracker.html", location.href).href;
    const page = await text(pageUrl);
    const css = page.match(/<link rel="stylesheet" href="(tracker\.css[^"]*)">/);
    const store = page.match(/<script src="(tracker-store\.js[^"]*)"><\/script>/);
    const app = page.match(/<script src="(tracker\.js[^"]*)"><\/script>/);
    if (!css || !store || !app) throw new Error("The tracker page on the server looks different than expected. Reload and try again.");
    const [cssText, storeText, appText] = await Promise.all([css, store, app].map(m => text(new URL(m[1], pageUrl).href)));
    const safe = s => s.replace(/<\/script/gi, "<\\/script");
    const json = JSON.stringify(data).replace(/</g, "\\u003c");
    return page
      .replace(/<link rel="icon"[^>]*>\n?/, "")
      .replace(css[0], () => `<style>\n${cssText}\n</style>`)
      .replace(store[0], () => `<script>\n${safe(storeText)}\n</script>`)
      .replace(app[0], () => `<script>window.TRACKER_DATA = ${json};</script>\n<script>\n${safe(appText)}\n</script>`);
  }

  window.OOT_TRACKERS = { list, save, get, html };
})();
