// Finds the files the randomizer needs in an extracted RomFS folder. The main page and the rescue page both use it.
window.OOT_FILES = (() => {
  let neededFiles = null;
  async function needed() {
    neededFiles = neededFiles || (await (await fetch("romfs-files.json")).json());
    return neededFiles;
  }

  const MARKER = "Pack/ZsDic.pack.zs";

  async function fromHandle(dir, say) {
    const list = await needed();
    const dirs = new Map();
    const dirFor = async (root, parts) => {
      let handle = root, key = "";
      for (const part of parts) {
        key += part + "/";
        if (!dirs.has(key)) dirs.set(key, handle.getDirectoryHandle(part));
        handle = await dirs.get(key);
      }
      return handle;
    };
    const fileAt = async (root, path) => {
      const parts = path.split("/");
      const name = parts.pop();
      return (await (await dirFor(root, parts)).getFileHandle(name)).getFile();
    };
    const isRoot = async d => {
      try { await (await d.getDirectoryHandle("Pack")).getFileHandle("ZsDic.pack.zs"); return true; } catch { return false; }
    };
    let root = null;
    let level = [dir];
    for (let depth = 0; depth < 4 && level.length && !root; depth++) {
      const next = [];
      for (const d of level) {
        if (await isRoot(d)) { root = d; break; }
        if (depth < 3) {
          try {
            for await (const [, h] of d.entries()) if (h.kind === "directory" && next.length < 200) next.push(h);
          } catch {}
        }
      }
      level = next;
    }
    if (!root && list.dirs.some(d => d.split("/")[0] === dir.name)) throw new Error("That folder is inside the RomFS. Choose the romfs folder that contains it instead.");
    if (!root) throw new Error("Couldn't find the game files in that folder. Choose the romfs folder you extracted from Ocarina of Time.");
    dirs.clear();
    const found = new Map();
    for (const folder of list.dirs) {
      say(`Finding game files in ${folder}`);
      try {
        const handle = await dirFor(root, folder.split("/"));
        const pending = [];
        for await (const [name, h] of handle.entries()) {
          if (h.kind === "file") pending.push(h.getFile().then(f => found.set(`${folder}/${name}`, f)));
        }
        await Promise.all(pending);
      } catch {}
    }
    const rest = list.files.filter(path => !found.has(path));
    for (let i = 0; i < rest.length; i += 48) {
      say(`Finding game files (${Math.min(i + 48, rest.length)} of ${rest.length})`);
      await Promise.all(rest.slice(i, i + 48).map(path => fileAt(root, path).then(f => found.set(path, f), () => null)));
    }
    return [...found];
  }

  async function fromList(fileList) {
    const list = await needed();
    const wanted = new Set(list.files), folders = new Set(list.dirs);
    const files = [...fileList];
    const marker = files.find(f => (f.webkitRelativePath || f.name).endsWith("/" + MARKER));
    if (!marker) throw new Error("Couldn't find the game files in that folder. Choose the romfs folder you extracted from Ocarina of Time.");
    const prefix = marker.webkitRelativePath.slice(0, -MARKER.length);
    const entries = [];
    for (const f of files) {
      const rel = f.webkitRelativePath;
      if (!rel.startsWith(prefix)) continue;
      const path = rel.slice(prefix.length);
      if (wanted.has(path) || folders.has(path.slice(0, path.lastIndexOf("/")))) entries.push([path, f]);
    }
    return entries;
  }

  return { fromHandle, fromList };
})();
