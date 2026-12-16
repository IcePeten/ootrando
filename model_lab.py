import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import webview
from webview.dom import DOMEventHandler

import bfres
import lab_export
from game import ROOT, Game

sys.path.insert(0, str(ROOT / "tools"))
import model_export

MODELS = ROOT.parent / "Models"
TOOLS = ROOT / "tools"
SERVED = ROOT / "ui" / "lab"
FORMATS = (".blend", ".fbx", ".glb", ".gltf", ".obj")
IMAGES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
BUDGET_SHARE = 0.92
EXPORT_ATTEMPTS = 3
EXPORT_MARGIN = 0.93
PRESETS = MODELS / "Presets"
TARGETS = {
    "impa": {"actor": "Npc_Hylia_WU_Impa", "label": "Impa", "desc": "Adult · Hyrule Castle"},
    "zelda": {"actor": "Npc_Hylia_WU_Zelda_Child", "label": "Young Zelda", "desc": "Child · Castle Courtyard"},
    "link_child": {"actor": "Player_Child", "label": "Young Link", "desc": "Player · Child"},
    "link_adult": {"actor": "Player_Adult", "label": "Adult Link", "desc": "Player · Adult"},
    "navi": {"actor": "Npc_Navi", "label": "Navi", "desc": "Fairy · Any model or image", "kind": "prop",
             "models": ["Model/Npc_Navi.Npc_Navi.bfres.zs", "Model/Npc_Navi.Dm_Npc_Navi.bfres.zs"],
             "only": ["Mt_Body"], "keep": ["Mt_Wings"],
             "mute": ["Npc_Navi_Wait_00", "Npc_Navi_Wait_01", "Npc_Navi_Talk_00", "Npc_Navi_Talk_01"],
             "presets": [{"id": "lunk", "label": "Use Lunk's Face"}]},
}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def blender():
    roots = [Path(os.environ.get(k, "")) / "Blender Foundation" for k in ("ProgramFiles", "ProgramW6432")]
    found = sorted({p for r in roots if r.exists() for p in r.glob("Blender*/blender.exe")})
    if not found:
        raise RuntimeError("Blender was not found. Install Blender from blender.org and try again.")
    return found[-1]


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "model"


class Api:
    def __init__(self):
        self._window = None
        self._game = None
        self._busy = threading.Lock()

    def _js(self, fn, payload):
        if self._window:
            self._window.evaluate_js(f"window.{fn}({json.dumps(payload)})")

    def _game_data(self):
        if self._game is None:
            self._game = Game()
        return self._game

    def _target_dir(self, key):
        info = TARGETS[key]
        folder = MODELS / info["actor"]
        if not (folder / "model.json").exists():
            self._js("labProgress", {"stage": f"Extracting {info['label']} from the game (first time only)"})
            model_export.export(self._game_data(), info["actor"], folder)
        if not (folder / f"{info['actor']}.blend").exists():
            self._js("labProgress", {"stage": f"Building {info['label']} in Blender (first time only)"})
            self._run([str(blender()), "-b", "--python-exit-code", "1", "--python", str(TOOLS / "blender_build.py"), "--", str(folder)])
        meta = folder / "lab_target.json"
        if not meta.exists():
            data = self._game_data().read(f"Model/{info['actor']}.{info['actor']}.bfres.zs")
            room = bfres.rlt_sections(data)[1][1]
            keep = tuple(info.get("keep", ()))
            found = {"budget": int(room // 6 * BUDGET_SHARE)}
            if keep:
                sections = bfres.rlt_sections(data)
                vroom = sections[2][0] + sections[2][1] - sections[1][0] - room
                kept = [s for s in bfres.shapes(data) if s["name"].split("__", 1)[-1].startswith(keep)]
                room -= sum(len(bfres.indices(data, s)) * 2 + bfres.BUFFER_ALIGN for s in kept)
                vroom -= sum(s["count"] * s["stride"] + bfres.BUFFER_ALIGN for s in kept)
                stride = max(s["stride"] for s in bfres.shapes(data) if s not in kept)
                found = {"budget": int(room // 6 * BUDGET_SHARE), "verts": int(vroom // stride * BUDGET_SHARE)}
            meta.write_text(json.dumps(found))
        return folder, json.loads(meta.read_text())

    def _run(self, cmd):
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        error, crash, tail = None, None, []
        for line in proc.stdout:
            line = line.rstrip()
            tail = (tail + [line])[-12:]
            if re.match(r"\w+Error: ", line):
                crash = line
            if line.startswith("LAB stage "):
                self._js("labProgress", {"stage": line[10:]})
            elif line.startswith("LABERROR "):
                error = line[9:]
        proc.wait()
        if error:
            raise RuntimeError(error)
        if proc.returncode != 0:
            raise RuntimeError(f"Blender hit an error: {crash}" if crash
                               else "Blender stopped unexpectedly:\n" + "\n".join(tail))

    def targets(self):
        return [{"id": k, "label": v["label"], "desc": v["desc"], "kind": v.get("kind", "body"),
                 "presets": v.get("presets", [])} for k, v in TARGETS.items()]

    def browse(self):
        kind = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        picked = self._window.create_file_dialog(
            kind, file_types=("3D models (*.blend;*.fbx;*.glb;*.gltf;*.obj)",
                              "Images for Navi (*.png;*.jpg;*.jpeg;*.webp;*.bmp)", "All files (*.*)"))
        return picked[0] if picked else None

    def preset(self, name):
        if not self._busy.acquire(blocking=False):
            return {"ok": False, "error": "Please wait for the current job to finish."}
        try:
            if name != "lunk":
                return {"ok": False, "error": f"Unknown preset '{name}'."}
            out = PRESETS / "Lunk_Head"
            blend = out / "Lunk_Head.blend"
            if not blend.exists():
                folder, _ = self._target_dir("link_child")
                self._js("labProgress", {"stage": "Taking young Link's head from the game (first time only)"})
                import lunk_head
                lunk_head.build(self._game_data(), folder, out)
                self._run([str(blender()), "-b", "--python-exit-code", "1", "--python",
                           str(TOOLS / "blender_build.py"), "--", str(out)])
            return {"ok": True, "path": str(blend)}
        except Exception as e:
            return {"ok": False, "error": str(e)}
        finally:
            self._busy.release()

    def reference(self, key):
        try:
            folder, _ = self._target_dir(key)
            SERVED.mkdir(parents=True, exist_ok=True)
            glb = SERVED / f"reference_{key}.glb"
            if not glb.exists():
                self._run([str(blender()), "-b", "--python-exit-code", "1", "--python", str(TOOLS / "blender_lab.py"), "--", "reference",
                           str(folder), str(glb)])
            return {"ok": True, "url": f"lab/{glb.name}"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def fit(self, path, key):
        path = Path(path or "")
        if not path.is_file():
            return {"ok": False, "error": "That file could not be found."}
        allowed = FORMATS + (IMAGES if TARGETS[key].get("kind") == "prop" else ())
        if path.suffix.lower() not in allowed:
            return {"ok": False, "error": f"'{path.suffix}' files aren't supported here. Use {', '.join(allowed)}."}
        if not self._busy.acquire(blocking=False):
            return {"ok": False, "error": "A model is already being fitted."}
        threading.Thread(target=self._fit, args=(path, key), daemon=True).start()
        return {"ok": True}

    def _fit(self, path, key):
        try:
            started = time.time()
            folder, meta = self._target_dir(key)
            job = f"{slug(path.stem)}_{key}"
            out = MODELS / "Lab" / job
            if out.exists():
                shutil.rmtree(out)
            script = "blender_prop.py" if TARGETS[key].get("kind") == "prop" else "blender_lab.py"
            self._run([str(blender()), "-b", "--python-exit-code", "1", "--python", str(TOOLS / script), "--", str(path),
                       str(folder), str(out), str(meta["budget"]), job] + ([str(meta["verts"])] if "verts" in meta else []))
            result = json.loads((out / "result.json").read_text())
            result.setdefault("kind", "body")
            SERVED.mkdir(parents=True, exist_ok=True)
            for old in SERVED.glob(f"{job}_*.glb"):
                old.unlink(missing_ok=True)
            served = SERVED / f"{job}_{int(started)}.glb"
            shutil.copyfile(result["glb"], served)
            result.update({"ok": True, "url": f"lab/{served.name}", "source": path.name, "target": key,
                           "target_label": TARGETS[key]["label"], "folder": str(out),
                           "seconds": round(time.time() - started, 1)})
            self._js("labDone", result)
        except Exception as e:
            self._js("labDone", {"ok": False, "error": str(e)})
        finally:
            self._busy.release()

    def seeds(self, key):
        mods = lab_export.installed_mods()
        actor = TARGETS[key]["actor"]
        return [{"name": m, "backup": lab_export.has_backup(m, actor)} for m in mods]

    def export(self, folder, key, mod):
        folder = Path(folder or "")
        if not (folder / f"{folder.name}.blend").exists():
            return {"ok": False, "error": "Fit a model first."}
        if not self._busy.acquire(blocking=False):
            return {"ok": False, "error": "Please wait for the current job to finish."}
        threading.Thread(target=self._export, args=(folder, key, mod), daemon=True).start()
        return {"ok": True}

    def _export(self, folder, key, mod):
        try:
            started = time.time()
            info = TARGETS[key]
            parts = folder / "parts"
            game = self._game_data()
            ratio = 1.0
            self._js("labExportProgress", {"stage": "Reading the fitted model"})
            for attempt in range(EXPORT_ATTEMPTS):
                self._run([str(blender()), "-b", "--python-exit-code", "1", "--python",
                           str(TOOLS / "blender_parts.py"), "--", str(folder / f"{folder.name}.blend"), str(parts),
                           f"{ratio:.4f}"])
                self._js("labExportProgress", {"stage": f"Packing into {info['label']}'s model and textures"})
                try:
                    files, summary = {}, None
                    for model in info.get("models", [lab_export.model_path(info["actor"])]):
                        built, slots = lab_export.build(game, info["actor"], parts, model, info.get("only"),
                                                        info.get("keep", ()))
                        files.update(built)
                        summary = summary or slots
                    break
                except lab_export.TooLarge as e:
                    if attempt == EXPORT_ATTEMPTS - 1:
                        raise
                    ratio *= e.ratio * EXPORT_MARGIN
                    self._js("labExportProgress", {"stage": f"Slightly over {info['label']}'s memory budget. "
                                                            f"Thinning the mesh to {ratio:.0%} and retrying"})
            if info.get("mute"):
                files.update(lab_export.mute_effects(game, info["mute"]))
            self._js("labExportProgress", {"stage": f"Installing into {mod}"})
            lab_export.install(game, files, mod, info["actor"])
            self._js("labExported", {"ok": True, "mod": mod, "target_label": info["label"], "slots": summary,
                                     "files": len(files), "seconds": round(time.time() - started, 1)})
        except Exception as e:
            self._js("labExported", {"ok": False, "error": str(e)})
        finally:
            self._busy.release()

    def restore(self, key, mod):
        if not self._busy.acquire(blocking=False):
            return {"ok": False, "error": "Please wait for the current job to finish."}
        try:
            count = lab_export.restore(mod, TARGETS[key]["actor"])
            return {"ok": True, "files": count, "target_label": TARGETS[key]["label"]}
        except Exception as e:
            return {"ok": False, "error": str(e)}
        finally:
            self._busy.release()

    def open_folder(self, path):
        if path and Path(path).exists():
            os.startfile(path)


def bind(window):
    def ignore(_):
        pass

    def dropped(event):
        files = event.get("dataTransfer", {}).get("files", [])
        paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
        if paths:
            window.evaluate_js(f"window.labDropped({json.dumps(paths[0])})")

    doc = window.dom.document
    doc.events.dragenter += DOMEventHandler(ignore, True, True)
    doc.events.dragstart += DOMEventHandler(ignore, True, True)
    doc.events.dragover += DOMEventHandler(ignore, True, True, debounce=500)
    doc.events.drop += DOMEventHandler(dropped, True, True)


def main():
    os.chdir(ROOT)
    api = Api()
    window = webview.create_window("OoT Model Lab", "ui/model_lab.html", js_api=api, width=1360, height=880,
                                   min_size=(1040, 700), background_color="#0d1411")
    api._window = window
    webview.start(bind, window, http_server=True)


if __name__ == "__main__":
    main()
