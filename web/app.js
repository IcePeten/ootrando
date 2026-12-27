const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const BUILD = (document.currentScript && new URL(document.currentScript.src).searchParams.get("v")) || "dev";
const T = window.T || ((s, ...a) => s.replace(/\{(\d+)\}/g, (m, i) => (i < a.length ? a[i] : m)));
const LANG = document.documentElement.lang || "en";

const reported = new Set();
function reportError(where, err, extra) {
  if (!window.OOT_ENGINE || /bot|crawl|spider|slurp|lighthouse/i.test(navigator.userAgent)) return;
  const message = String((err && err.message) || err || "Unknown error").slice(0, 1000);
  const key = where + "|" + message;
  if (reported.has(key) || reported.size >= 25) return;
  reported.add(key);
  const field = id => ($(id) ? $(id).value : "");
  let info = null;
  try { info = state.gameInfo; } catch {}
  const body = JSON.stringify(Object.assign({
    where, message,
    detail: String((err && (err.detail || err.stack)) || "").slice(-12000),
    step: (err && err.step) || "",
    seed: field("seed"),
    settings: field("settings-string"),
    game: info ? `${info.version}, ${info.size_gb} GB` : "",
    build: BUILD,
    lang: LANG,
    memory: navigator.deviceMemory || "",
    cores: navigator.hardwareConcurrency || "",
    screen: `${screen.width}x${screen.height}`,
  }, extra || {}));
  try {
    fetch("log.php", { method: "POST", headers: { "Content-Type": "application/json" }, body, keepalive: body.length < 60000 }).catch(() => {});
  } catch {}
}
window.OOT_REPORT = reportError;
window.addEventListener("error", e => {
  if (!e.filename || !e.filename.startsWith(location.origin)) return;
  reportError("page", e.error || e.message, { source: `${e.filename || ""}:${e.lineno || 0}:${e.colno || 0}` });
});
window.addEventListener("unhandledrejection", e => reportError("promise", e.reason));
const OWN_SOURCES = [location.origin, "https://cdn.jsdelivr.net"];
document.addEventListener("securitypolicyviolation", e => {
  if (e.originalPolicy && !e.originalPolicy.includes("https://cdn.jsdelivr.net")) return;
  const uri = e.blockedURI || "", from = e.sourceFile || "";
  const ours = OWN_SOURCES.some(s => uri.startsWith(s)) ||
    (/^(blob|data):/.test(uri) && OWN_SOURCES.some(s => from.startsWith(s)));
  if (!ours) return;
  reportError("blocked", `Blocked ${e.blockedURI} by ${e.violatedDirective}`, { source: `${e.sourceFile || ""}:${e.lineNumber || 0}` });
});

const api = window.OOT_ENGINE || {
  hosted: false,
  onStatus() {},
  defaults: async () => (await fetch("/api/defaults")).json(),
  randomSeed: async () => (await (await fetch("/api/random_seed")).json()).seed,
  openGame: async () => null,
  generate: async options => (await fetch("/api/generate", { method: "POST", body: JSON.stringify(options) })).json(),
};

const GROUPS = [
  ["main", "Main Rules", "How carefully items are placed, and which roadblocks are cleared before you start."],
  ["shuffle", "Shuffle", "Pick which kinds of places get a random item."],
  ["world", "Hidden Items", "Things lying on the ground, and anything you can break, cut or pick up. Anything Anywhere lets these hold real items too."],
  ["items", "Items & Traps", "What shows up, and whether some of it bites back."],
  ["time", "Timesavers", "Cut down on waiting so more of your time goes to exploring."],
  ["help", "Hints & Help", "Tools for when you get stuck."],
  ["cosmetics", "Cosmetics", "Colors and body swaps for Link."],
];

const SETTINGS = [
  { key: "logic", group: "main", label: "Logic", type: "choice",
    options: [["safe", "Safe"], ["relaxed", "Relaxed"], ["none", "No Logic"]],
    desc: { safe: "The most forgiving option. Past a dungeon's first room, logic also expects you to have that dungeon's main item, like the Bow in the Forest Temple, so you never have to explore a dungeon without it.",
            relaxed: "Logic expects exactly what each room needs and nothing more, so a dungeon may want you to go deep before you find its main item.",
            none: "Items go anywhere with no checks at all. Some seeds cannot be finished." } },
  { key: "open_forest", group: "main", label: "Kokiri Forest", type: "choice",
    options: [["open", "Open"], ["closed_deku", "Closed Deku"], ["closed", "Closed"]],
    desc: { open: "Nobody blocks the way. You can leave the forest or visit the Deku Tree immediately.",
            closed_deku: "You can leave the forest, but Mido still guards the Deku Tree until you have a sword and shield equipped.",
            closed: "Mido and the bridge guard both keep you in until you've earned it, like the original game." } },
  { key: "kakariko_gate", group: "main", label: "Kakariko Gate", type: "choice",
    options: [["closed", "Open with Zelda's Letter"], ["open", "Open"]],
    desc: { closed: "Young Link needs to show Zelda's Letter before the guard lets him onto the mountain path.",
            open: "The guard waves young Link through from the start." } },
  { key: "door_of_time", group: "main", label: "Door of Time", type: "choice",
    options: [["closed", "Closed"], ["open", "Open"]],
    desc: { closed: "Opens the normal way, after collecting the three stones and playing the Song of Time.",
            open: "Already open, with the Master Sword waiting. The story steps for the door are skipped." } },
  { key: "zora_fountain", group: "main", label: "Zora's Fountain", type: "choice",
    options: [["closed", "Closed"], ["open", "Open"]],
    desc: { closed: "King Zora only shifts over after you give him Ruto's Letter.",
            open: "King Zora has already shifted over, so you can walk straight to the fountain." } },
  { key: "gerudo_fortress", group: "main", label: "Gerudo Fortress", type: "choice",
    options: [["vanilla", "Rescue All Carpenters"], ["fast", "Rescue One Carpenter"], ["open", "Open"]],
    desc: { vanilla: "Rescue all four carpenters to earn your membership card.",
            fast: "Only one carpenter is still locked up. Free him to earn the card.",
            open: "The carpenters are already home and the card is in your pocket." } },
  { key: "bridge", group: "main", label: "Rainbow Bridge", type: "choice",
    options: [["vanilla", "Shadow & Spirit Medallions"], ["open", "Always Open"]],
    desc: { vanilla: "The bridge to Ganon's Castle forms once you hold the Shadow and Spirit Medallions.",
            open: "The bridge is already there the first time you visit as an adult." } },
  { key: "ganon_boss_key", group: "main", label: "Ganon's Boss Key", type: "choice",
    options: [["vanilla", "In Ganon's Castle"], ["start", "Start With It"]],
    desc: { vanilla: "The key to Ganondorf's tower is somewhere inside his castle.",
            start: "You already carry the key to Ganondorf's tower." } },
  { key: "trials", group: "main", label: "Ganon's Trials", type: "choice",
    options: [["0", "None"], ["1", "One"], ["2", "Two"], ["3", "Three"], ["4", "Four"], ["5", "Five"], ["6", "All Six"]],
    desc: "How many of the six barrier rooms inside Ganon's Castle you must clear. Which ones are skipped is random, and the spoiler log says which." },
  { key: "shuffle_chests", group: "shuffle", label: "Chests", type: "toggle", desc: "Treasure chests anywhere in the world." },
  { key: "cutscene_chests", group: "shuffle", label: "Cutscene Chests", type: "toggle", desc: "The large chests that usually show a special scene when you open them.", needs: { shuffle_chests: true } },
  { key: "shuffle_npcs", group: "shuffle", label: "Gifts & Rewards", type: "toggle", desc: "Items that characters hand you, such as Darunia, three Great Fairies, the fishing pond and the Skull Kid." },
  { key: "shuffle_shops", group: "shuffle", label: "Shop Stock", type: "toggle", desc: "Shop shelves stock different items." },
  { key: "shuffle_floor", group: "world", label: "Heart Pieces & Containers", type: "toggle", desc: "Heart Pieces sitting out in the open, plus each boss's Heart Container." },
  { key: "shuffle_rupees", group: "world", label: "Floor Rupees", type: "toggle", desc: "Rupees lying on the ground may turn into something else." },
  { key: "shuffle_hearts", group: "world", label: "Floor Hearts", type: "toggle", desc: "Hearts lying on the ground may turn into rupees, items or traps." },
  { key: "shuffle_pots", group: "world", label: "Pots & Jars", type: "toggle", desc: "Breaking a pot or jar may reveal an item." },
  { key: "shuffle_crates", group: "world", label: "Crates", type: "toggle", desc: "Breaking a wooden crate may reveal an item." },
  { key: "shuffle_beehives", group: "world", label: "Beehives", type: "toggle", desc: "Knocking down a beehive may drop an item." },
  { key: "shuffle_grass", group: "world", label: "Grass", type: "toggle", desc: "Cutting certain grass may uncover an item." },
  { key: "shuffle_rocks", group: "world", label: "Rocks & Boulders", type: "toggle",
    desc: "Any rock you can lift or boulder you can blow up may hide an item, and the ones that do are painted gold. Logic expects the Goron Bracelet or adult Link for lifting, and bombs or the Megaton Hammer for boulders." },
  { key: "small_anything", group: "world", label: "Anything Anywhere", type: "toggle", desc: "The hidden spots above can hold anything, like a sword, the Hookshot, progressive upgrades, small keys, boss keys, maps and compasses. It's all in logic. Big items pop out and are collected just by walking into them." },
  { key: "big_anywhere", group: "world", label: "Even More Anywhere", type: "toggle",
    desc: "Takes Anything Anywhere further. Gold Skulltulas and every pot, rock and crate can hold the big stuff too, not just the safe spots. Needs Anything Anywhere on.", needs: { small_anything: true } },
  { key: "merge_age_twins", group: "world", label: "One Check Per Spot", type: "toggle",
    desc: "Lots of rocks and pots are in the same place for young and adult Link. With this on they count as one check, so once you grab it as either age it's gone for both." },
  { key: "shuffle_maps_compasses", group: "shuffle", label: "Maps & Compasses", type: "toggle", desc: "Each dungeon's map and compass move to a random chest in that same dungeon.", needs: { shuffle_chests: true } },
  { key: "shuffle_songs", group: "shuffle", label: "Songs", type: "toggle",
    desc: "Ten songs swap teachers, so Saria, Malon, Sheik, the windmill and the Royal Tomb each teach a different song. Zelda's Lullaby and the Song of Time don't move.", needs: { songs_anywhere: false } },
  { key: "songs_anywhere", group: "shuffle", label: "Songs Anywhere", type: "toggle",
    desc: "Songs leave their teachers and join the item pool, so you could find Song of Storms in a chest or a pot. The teachers give you something random instead.", needs: { shuffle_npcs: true } },
  { key: "tokens", group: "shuffle", label: "Gold Skulltula Tokens", type: "choice",
    options: [["off", "Off"], ["dungeons", "Dungeons"], ["overworld", "Overworld"], ["all", "All"]],
    desc: { off: "Every Gold Skulltula leaves its normal token.",
            dungeons: "Gold Skulltulas inside dungeons leave a random item, and their tokens are hidden elsewhere.",
            overworld: "Gold Skulltulas outside dungeons leave a random item, and their tokens are hidden elsewhere.",
            all: "Every Gold Skulltula leaves a random item, and all 100 tokens are hidden around the world." } },
  { key: "scrubs", group: "shuffle", label: "Deku Scrub Sales", type: "toggle",
    desc: "The five Deku Scrubs that sell a Heart Piece or a stick or nut upgrade sell a random item instead." },
  { key: "shuffle_gerudo_card", group: "shuffle", label: "Gerudo Card", type: "toggle",
    desc: "Freeing the carpenters gives a random item, and the membership card itself can be anywhere.", needs: { shuffle_npcs: true } },
  { key: "shuffle_ocarinas", group: "shuffle", label: "Ocarinas", type: "toggle",
    desc: "The Ocarina of Time at the castle moat becomes a random item, and both Ocarinas join the pool. With Progressive Items on, the first one you find is the Fairy Ocarina and the second is the Ocarina of Time.", needs: { shuffle_npcs: true } },
  { key: "shuffle_frogs", group: "shuffle", label: "Frog Rewards", type: "toggle",
    desc: "Both Heart Pieces from the singing frogs on Zora's River become random items.", needs: { shuffle_npcs: true } },
  { key: "shuffle_minigames", group: "shuffle", label: "Minigame Prizes", type: "toggle",
    desc: "First-time prizes from both shooting galleries, the Lost Woods targets, horseback archery, the rolling Goron and Bombchu Bowling.", needs: { shuffle_npcs: true } },
  { key: "shuffle_sidequests", group: "shuffle", label: "Side Quest Rewards", type: "toggle",
    desc: "Rewards from the Cucco Lady, Talon, the dog lady, the Poe buyer, the potion shop and the Happy Mask Shop, the two Kokiri yard chores, the man on Kakariko's roof and the Lakeside Laboratory dive, plus the Forest Stage upgrades.", needs: { shuffle_npcs: true } },
  { key: "shuffle_skulltula_rewards", group: "shuffle", label: "Skulltula House", type: "toggle",
    desc: "The family's rewards for 10 through 50 tokens. These never hold anything required to finish.", needs: { shuffle_npcs: true } },
  { key: "shuffle_great_fairies", group: "shuffle", label: "Great Fairy Upgrades", type: "toggle",
    desc: "The magic meter, double magic and double defense can be anywhere. Logic makes sure you have magic before the final battle.", needs: { shuffle_npcs: true } },
  { key: "shuffle_story_gifts", group: "shuffle", label: "Story Gifts", type: "toggle",
    desc: "Malon's egg, Zelda's Letter and the Light Arrows become random items, and the real ones are hidden in the world.", needs: { shuffle_npcs: true } },
  { key: "shuffle_trade_rewards", group: "shuffle", label: "Trading Quest Reward", type: "toggle",
    desc: "The final reward from Biggoron is random. Every trade along the way works as normal.", needs: { shuffle_npcs: true } },
  { key: "small_keys", group: "shuffle", label: "Small Keys", type: "choice",
    options: [["vanilla", "Where They Were"], ["anywhere", "Keysanity"], ["keysy", "Doors Unlocked"]],
    desc: { vanilla: "Small keys sit in their normal chests.",
            anywhere: "Small keys from the temples, the well, the training ground and Ganon's Castle can be in any chest, or in pots, rocks and the other hidden spots with Anything Anywhere on. Each key is labeled with its dungeon and counts there no matter where you find it, and logic never expects you to use a key you haven't found.",
            keysy: "Each dungeon starts with all of its keys, so locked doors open right away." } },
  { key: "boss_keys", group: "shuffle", label: "Boss Keys", type: "choice",
    options: [["vanilla", "Where They Were"], ["dungeon", "Own Dungeon"], ["anywhere", "Keysanity"], ["start", "Start With Them"]],
    desc: { vanilla: "Each boss key sits in its temple's big chest.",
            dungeon: "Each boss key is in a random chest inside its own temple.",
            anywhere: "Boss keys can be in any chest outside the other temples, and logic makes sure you have one before you face its boss.",
            start: "You begin with every temple's boss key." } },
  { key: "traps", group: "items", label: "Traps", type: "choice",
    options: [["off", "Off"], ["5", "5%"], ["10", "10%"], ["20", "20%"], ["30", "30%"], ["40", "40%"], ["50", "50%"]],
    desc: Object.fromEntries([["off", "Nothing is a trap."], ...["5", "10", "20", "30", "40", "50"].map(p => [p,
      `About ${p}% of the filler items in pots, rocks, crates, Gold Skulltulas and chests are traps. Traps are disguised: in pots, rocks and crates they look like gold treasure but release an enemy, and in chests they are Rupoors that take 10 rupees.`])]) },
  { key: "pot_traps", group: "items", label: "Dungeon Pot Traps", type: "choice",
    options: [["off", "Off"], ["5", "5%"], ["10", "10%"], ["20", "20%"], ["30", "30%"], ["40", "40%"], ["50", "50%"]],
    desc: Object.fromEntries([["off", "Dungeon pots that aren't part of the shuffle hold what they always do."], ...["5", "10", "20", "30", "40", "50"].map(p => [p,
      `About ${p}% of the dungeon pots that would be empty or hold a heart have a trap inside, an enemy or a Rupoor, and they look like any other pot. This comes on top of Traps. Pots with ammo, magic or a fairy stay as they are, and no items move.`])]) },
  { key: "rupoors", group: "items", label: "Rupoors", type: "toggle",
    desc: "Black Rupoors mix in with the rupees in pots, rocks, crates and on the ground. Touching one takes 10 rupees." },
  { key: "color_breakables", group: "items", label: "Gold Hidden Treasure", type: "toggle",
    desc: "Pots, rocks and crates with something worth having are painted gold. A few are decoys." },
  { key: "item_pool", group: "items", label: "Item Pool", type: "choice",
    options: [["balanced", "Balanced"], ["plentiful", "Plentiful"], ["scarce", "Scarce"]],
    desc: { balanced: "The same items as the original game, one of each.",
            plentiful: "An extra copy of each important item takes the place of some rupee chests.",
            scarce: "Half the Heart Pieces become rupees." } },
  { key: "progressive_items", group: "items", label: "Progressive Upgrades", type: "toggle",
    desc: "Upgrades always arrive in order. The first strength item you find is the Goron's Bracelet, then the Silver and Golden Gauntlets. The same goes for scales, bomb bags, quivers, bullet bags and wallets." },
  { key: "ammo_needs_holder", group: "items", label: "No Ammo Without the Bag", type: "toggle",
    desc: "You won't find bombs, Bombchus or arrows lying around before you have something to carry them in." },
  { key: "shop_bombs_with_bag", group: "items", label: "Shop Bombs With the Bag", type: "toggle",
    desc: "The Market shop sells bombs as soon as you have a bomb bag, instead of waiting until Dodongo's Cavern is done." },
  { key: "falling_hearts", group: "items", label: "Falling Hearts", type: "toggle",
    desc: "A Piece of Heart or Heart Container that comes out of a Gold Skulltula, pot, rock or crate drops to the ground. Off, it stays where it appears, like a Gold Skulltula token. Either way, the Boomerang and Hookshot can grab it." },
  { key: "starting_items", group: "items", label: "Starting Inventory", type: "multi",
    desc: "Equipment you start a new file with. Logic counts these as already found." },

  { key: "skip_intro", group: "time", label: "Skippable Opening", type: "toggle", desc: "Press the skip button during the opening movie, just like other cutscenes." },
  { key: "skip_area_intros", group: "time", label: "Skip Area Intros", type: "toggle", desc: "No camera tour or name banner the first time you enter an area." },
  { key: "skip_owls", group: "time", label: "Skip Owls", type: "toggle", desc: "Kaepora Gaebora no longer stops you in Hyrule Field, the Lost Woods or Zora's River. His rides at Lake Hylia and Death Mountain still work." },
  { key: "skip_saria_gift", group: "time", label: "Skip Saria's Farewell", type: "toggle", desc: "Saria's bridge goodbye is skipped. You hold up her randomized gift right away instead of watching the full scene." },
  { key: "skip_tutorials", group: "time", label: "Skip Kokiri Tutorials", type: "toggle", desc: "The targeting lesson above the Kokiri Shop no longer stops you." },
  { key: "skip_zelda", group: "time", label: "Skip Child Zelda", type: "toggle", desc: "Begin with Zelda's Letter and her lullaby, as if you've already been to the castle. Talon and Malon are back at the ranch." },
  { key: "free_scarecrow", group: "time", label: "Free Scarecrow", type: "toggle", desc: "The scarecrow's song is already learned. Still experimental." },
  { key: "chest_size", group: "time", label: "Chest Size", type: "choice",
    options: [["match", "Matches Contents"], ["small", "All Small"], ["vanilla", "Original"]],
    desc: { match: "Large chests mean something important or a boss key. Everything else comes in a small, quick chest.",
            small: "Every chest is small and opens quickly.",
            vanilla: "Every chest keeps its normal size." } },
  { key: "skulltulas_anytime", group: "time", label: "Gold Skulltulas Any Time", type: "toggle",
    desc: "Every Gold Skulltula is out day or night. No waiting for nighttime or playing the Sun's Song." },
  { key: "open_fairy_fountains", group: "time", label: "Open Fairy Fountains", type: "toggle",
    desc: "The rocks and walls in front of every Great Fairy Fountain are already gone, so you can walk in at any age. Logic counts them as open." },
  { key: "mask_quest", group: "time", label: "Complete Mask Quest", type: "toggle", desc: "The Happy Mask Shop lends all eight masks from the start." },

  { key: "map_markers", group: "help", label: "Map Markers", type: "toggle", desc: "Every chest, and every important item outside a chest, gets a chest icon on the pause map that disappears once collected. Each area's name shows how many there are." },
  { key: "help_button", group: "help", label: "Item Help", type: "toggle",
    desc: "Adds Item Help to the System menu, under Unstuck. It tells you where the next item you need is, or any item you pick, and how to get there. It can also give it to you. It's a spoiler, so it asks first." },
  { key: "spoiler", group: "help", label: "Spoiler Log", type: "always", desc: "A file listing every item's location and one order you could collect them in." },
  { key: "places", group: "help", label: "Plain-English Locations", type: "always", desc: "Locations are described with nearby landmarks, like \"near the Kokiri Shop, on the west side\"." },
  { key: "hints", group: "help", label: "Gossip Stone Hints", type: "choice",
    options: [["balanced", "Balanced"], ["strong", "Strong"], ["very_strong", "Very Strong"], ["off", "Off"]],
    desc: { balanced: "Twenty hints, each repeated on two stones. They point to areas worth visiting, areas with nothing important, and where key items are.",
            strong: "The same as Balanced, but hints about items name the exact spot.",
            very_strong: "Forty different hints, nearly all naming the exact spot.",
            off: "Gossip Stones say what they normally say." } },
  { key: "logo", group: "cosmetics", label: "Randomizer Title Logo", type: "always", desc: "The word Randomizer appears under the title logo." },
];

const PRESETS = [
  ["Beginner", "Forgiving logic, no traps", { logic: "safe", traps: "off", small_anything: false, shuffle_pots: false, shuffle_crates: false, shuffle_beehives: false, shuffle_grass: false, shuffle_rocks: false, shuffle_rupees: false, open_forest: "open" }],
  ["Standard", "What I usually play", null],
  ["Full Randomizer", "Everything shuffled, with logic", { logic: "relaxed", traps: "5", small_anything: true,
    shuffle_chests: true, cutscene_chests: true, shuffle_npcs: true, shuffle_shops: true, shuffle_floor: true,
    shuffle_rupees: true, shuffle_hearts: true, shuffle_pots: true, shuffle_crates: true, shuffle_beehives: true,
    shuffle_grass: true, shuffle_rocks: true, shuffle_maps_compasses: true, shuffle_songs: true, tokens: "all",
    scrubs: true, shuffle_gerudo_card: true, shuffle_ocarinas: true, shuffle_frogs: true, small_keys: "anywhere", boss_keys: "anywhere",
    shuffle_minigames: true, shuffle_sidequests: true, shuffle_skulltula_rewards: true, shuffle_great_fairies: true,
    shuffle_story_gifts: true, shuffle_trade_rewards: true,
    color_breakables: true, map_markers: true, hints: "balanced" }],
  ["Chaos", "No logic, everything shuffled, many traps", { logic: "none", traps: "30", small_anything: true,
    shuffle_pots: true, shuffle_crates: true, shuffle_beehives: true, shuffle_grass: true, shuffle_rocks: true, shuffle_rupees: true, shuffle_hearts: true, shuffle_floor: true, open_forest: "open", shuffle_songs: true,
    tokens: "all", scrubs: true, small_keys: "anywhere", boss_keys: "anywhere", chest_size: "match", hints: "balanced",
    shuffle_gerudo_card: true, shuffle_ocarinas: true, shuffle_frogs: true, shuffle_minigames: true, shuffle_sidequests: true,
    shuffle_skulltula_rewards: true, shuffle_great_fairies: true, shuffle_story_gifts: true,
    shuffle_trade_rewards: true }],
];

const LEGACY_TRAPS = { some: "5", lots: "20" };
const TITLE_ID = "0400486024DEC000";
const EMULATORS = [
  ["Lichii", "Tested", `%APPDATA%\\lichii\\load\\${TITLE_ID}\\`, `~/.local/share/lichii/load/${TITLE_ID}/`],
  ["Fritchii", "yuzu family", `%APPDATA%\\fritchii\\load\\${TITLE_ID}\\`, `~/.local/share/fritchii/load/${TITLE_ID}/`],
  ["Eden", "yuzu family",`%APPDATA%\\eden\\load\\${TITLE_ID}\\`, `~/.local/share/eden/load/${TITLE_ID}/`],
  ["Citron", "yuzu family", `%APPDATA%\\citron\\load\\${TITLE_ID}\\`, `~/.local/share/citron/load/${TITLE_ID}/`],
  ["Sudachi", "yuzu family", `%APPDATA%\\sudachi\\load\\${TITLE_ID}\\`, `~/.local/share/sudachi/load/${TITLE_ID}/`],
  ["Suyu", "yuzu family", `%APPDATA%\\suyu\\load\\${TITLE_ID}\\`, `~/.local/share/suyu/load/${TITLE_ID}/`],
  ["yuzu", "yuzu family", `%APPDATA%\\yuzu\\load\\${TITLE_ID}\\`, `~/.local/share/yuzu/load/${TITLE_ID}/`],
  ["Ryujinx / Ryubing", "Ryujinx family", `%APPDATA%\\Ryujinx\\mods\\contents\\${TITLE_ID}\\`,
    `~/.config/Ryujinx/mods/contents/${TITLE_ID}/ (macOS: ~/Library/Application Support/Ryujinx/mods/contents/${TITLE_ID}/)`],
];

function renderInstall() {
  const html = `
    <ol class="install-steps">
      <li>Download the mod zip above.</li>
      <li>${T("Open your emulator's mod folder for Ocarina of Time. The quickest way is to right-click the game in the emulator's game list and choose <b>Open Mod Data Location</b> (yuzu family) or <b>Open Mods Directory</b> (Ryujinx family). The folders are listed below.")}</li>
      <li>${T("If an <b>OoT Randomizer</b> folder is already there from an older seed, delete it first. Unzipping over it leaves old files behind, and those can break chests and cutscenes.")}</li>
      <li>${T("Unzip the download into that folder. You should end up with <code>{0}/OoT Randomizer/romfs/</code>.", TITLE_ID)}</li>
      <li>${T("Start the game and begin a <b>new save file</b>.")}</li>
    </ol>
    <div class="emu-table">
      <div class="emu-row head"><span>Emulator</span><span>Windows</span><span>Linux</span></div>
      ${EMULATORS.map(([name, tag, win, linux]) => `
        <div class="emu-row">
          <span class="emu-name">${esc(name)}<i class="badge ${tag === "Tested" ? "works" : "planned"}">${esc(tag)}</i></span>
          <code>${esc(win)}</code>
          <code>${esc(linux)}</code>
        </div>`).join("")}
    </div>
    <p class="note">Lichii is the emulator this randomizer is tested on. Other emulators need to support Nintendo Switch 2 games to run it. On Android, use the emulator's mod or add-on option for the game and point it at the unzipped folder.</p>`;
  document.querySelectorAll("[data-install]").forEach(el => el.innerHTML = html);
}

const SPECIAL = ["Default", "Random Choice", "Completely Random", "Custom"];
const state = { defaults: null, options: {}, group: "main", gameReady: !api.hosted, busy: false };

const hex = rgb => "#" + rgb.map(c => c.toString(16).padStart(2, "0")).join("").toUpperCase();
const descFor = (s, v) => typeof s.desc === "string" ? s.desc : s.desc[v] || "";

function switchEl(on, disabled, onToggle) {
  const b = document.createElement("button");
  b.className = "switch" + (on ? " on" : "");
  b.disabled = !!disabled;
  if (!disabled) b.onclick = onToggle;
  return b;
}

function renderGroups() {
  const nav = $("groups");
  nav.innerHTML = GROUPS.map(([id, name]) => `<button data-g="${id}" class="${id === state.group ? "on" : ""}">${name}</button>`).join("");
  nav.querySelectorAll("button").forEach(b => b.onclick = () => { state.group = b.dataset.g; renderGroups(); renderSettings(); });
  $("group-desc").textContent = GROUPS.find(g => g[0] === state.group)[2];
}

function renderSettings() {
  const box = $("settings");
  box.innerHTML = "";
  const list = SETTINGS.filter(s => s.group === state.group);
  if (state.group === "cosmetics") renderColors(box);
  for (const s of list) {
    const el = document.createElement("div");
    // A setting that only does something while another one is on (or off) is greyed out, with a line saying why.
    const blocker = s.needs && Object.entries(s.needs).find(([k, want]) => Boolean(state.options[k]) !== want);
    const off = !!s.soon || !!blocker;
    el.className = "setting" + (s.soon ? " planned" : "") + (blocker ? " blocked" : "");
    const value = s.soon ? (s.options ? s.options[0][0] : false) : state.options[s.key];
    el.innerHTML = `<div class="head"><span class="label">${esc(s.label)}</span>${s.soon ? '<i class="badge planned">Coming Soon</i>' : ""}</div>`;
    if (s.type === "choice") {
      const sel = document.createElement("select");
      sel.setAttribute("aria-label", s.label);
      sel.innerHTML = s.options.map(([v, l]) => `<option value="${v}"${String(v) === String(value) ? " selected" : ""}>${esc(l)}</option>`).join("");
      sel.disabled = off;
      sel.onchange = () => { state.options[s.key] = sel.value; renderSettings(); updateString(); };
      el.appendChild(sel);
    } else if (s.type === "multi") {
      const chosen = state.options[s.key] || [];
      const grid = document.createElement("div");
      grid.className = "checks";
      for (const [k, label] of Object.entries(state.defaults.starting_choices)) {
        const lab = document.createElement("label");
        lab.innerHTML = `<input type="checkbox"${chosen.includes(k) ? " checked" : ""}>${esc(label)}`;
        lab.querySelector("input").onchange = e => {
          const cur = new Set(state.options[s.key] || []);
          e.target.checked ? cur.add(k) : cur.delete(k);
          state.options[s.key] = [...cur];
          updateString();
        };
        grid.appendChild(lab);
      }
      el.appendChild(grid);
      const actions = document.createElement("div");
      actions.className = "check-actions";
      actions.innerHTML = `<button type="button" data-a="all">Select All</button><button type="button" data-a="none">Clear</button>`;
      actions.querySelectorAll("button").forEach(b => b.onclick = () => {
        state.options[s.key] = b.dataset.a === "all" ? Object.keys(state.defaults.starting_choices) : [];
        renderSettings();
        updateString();
      });
      el.appendChild(actions);
    } else if (s.type === "toggle") {
      const sw = switchEl(value, off, () => { state.options[s.key] = !state.options[s.key]; renderSettings(); updateString(); });
      sw.setAttribute("role", "switch");
      sw.setAttribute("aria-checked", value ? "true" : "false");
      sw.setAttribute("aria-label", s.label);
      el.appendChild(sw);
    } else {
      el.insertAdjacentHTML("beforeend", `<span class="always">Always on</span>`);
    }
    el.insertAdjacentHTML("beforeend", `<div class="desc">${esc(descFor(s, value))}</div>`);
    if (blocker) {
      const other = SETTINGS.find(x => x.key === blocker[0]);
      const why = blocker[1] ? T("Turn on {0} to use this.", T(other.label)) : T("Turn off {0} to use this.", T(other.label));
      el.insertAdjacentHTML("beforeend", `<div class="needs">${esc(why)}</div>`);
    }
    box.appendChild(el);
  }
}

function renderModels(box) {
  for (const [key, slot] of Object.entries(state.defaults.model_slots || {})) {
    const el = document.createElement("div");
    el.className = "setting";
    const current = state.options.cosmetics[key] || slot.default;
    el.innerHTML = `<div class="head"><span class="label">${esc(slot.label)}</span></div>
      <select>${slot.choices.map(n => `<option value="${esc(n)}"${n === current ? " selected" : ""}>${esc(n)}</option>`).join("")}</select>
      ${slot.desc ? `<div class="desc">${esc(slot.desc)}</div>` : ""}`;
    el.querySelector("select").onchange = e => { state.options.cosmetics[key] = e.target.value; updateString(); };
    box.appendChild(el);
  }
}

function renderColors(box) {
  const slots = state.defaults.cosmetic_slots;
  state.options.cosmetics = state.options.cosmetics || {};
  renderModels(box);
  for (const [key, slot] of Object.entries(slots)) {
    const el = document.createElement("div");
    el.className = "setting";
    const fallback = slot.match ? "Contrast" : "Default";
    if (!state.options.cosmetics[key]) state.options.cosmetics[key] = fallback;
    const current = state.options.cosmetics[key];
    const isCustom = current.startsWith("#");
    const specials = slot.match ? ["Contrast", "Match Tunic", ...SPECIAL] : SPECIAL;
    el.innerHTML = `<div class="head"><span class="label">${esc(slot.label)}</span></div>
      <div class="color-row"><div class="swatch"></div><select>${
        [...specials, ...Object.keys(slot.palette)].map(n => `<option value="${esc(n)}"${(isCustom ? n === "Custom" : n === current) ? " selected" : ""}>${esc(n)}</option>`).join("")
      }</select><input type="color" style="display:none"></div>
      <div class="desc">${slot.match ? "Contrast picks a complementary trim color for the chosen tunic." : "Classic color names, a random pick tied to the seed, or any color you like."}</div>`;
    const sel = el.querySelector("select"), pick = el.querySelector("input"), swatch = el.querySelector(".swatch");
    const paint = () => {
      const v = state.options.cosmetics[key] || "Default";
      pick.style.display = sel.value === "Custom" ? "block" : "none";
      if (v.startsWith("#")) swatch.style.background = v;
      else if (v === "Contrast") swatch.style.background = "linear-gradient(135deg, #1E691B 50%, #95308A 50%)";
      else if (v === "Match Tunic") swatch.style.background = "linear-gradient(135deg, #1E691B 50%, #2a3a33 50%)";
      else if (v === "Default") swatch.style.background = hex(slot.palette[slot.default]);
      else if (slot.palette[v]) swatch.style.background = hex(slot.palette[v]);
      else swatch.style.background = "conic-gradient(red, yellow, lime, cyan, blue, magenta, red)";
    };
    pick.value = isCustom ? current : hex(slot.palette[slot.default]);
    sel.onchange = () => { state.options.cosmetics[key] = sel.value === "Custom" ? pick.value.toUpperCase() : sel.value; paint(); updateString(); };
    pick.oninput = () => { state.options.cosmetics[key] = pick.value.toUpperCase(); paint(); updateString(); };
    paint();
    box.appendChild(el);
  }
}

function liveKeys() {
  return SETTINGS.filter(s => !s.soon && s.type !== "always").map(s => s.key);
}

function updateString() {
  const out = {};
  for (const k of liveKeys()) out[k] = state.options[k];
  out.cosmetics = state.options.cosmetics;
  $("settings-string").value = btoa(unescape(encodeURIComponent(JSON.stringify(out)))).replace(/=+$/, "");
  markPreset();
}

// Choice menus hand back strings, so Ganon's Trials reads "6" while the defaults say 6. Both mean the same thing.
const same = (a, b) => (a !== null && typeof a === "object") || (b !== null && typeof b === "object")
  ? JSON.stringify(a) === JSON.stringify(b) : String(a) === String(b);

function presetMatches(values) {
  const want = Object.assign({}, state.defaults, values || {});
  return liveKeys().every(k => same(state.options[k], want[k]));
}

function markPreset() {
  const buttons = [...$("presets").children];
  const match = PRESETS.findIndex(p => presetMatches(p[2]));
  buttons.forEach((b, i) => {
    b.classList.toggle("on", i === match);
    b.setAttribute("aria-pressed", i === match ? "true" : "false");
  });
}

// The value a settings string holds for one setting, or undefined when it isn't one this setting can take.
function cleanValue(s, v) {
  if (s.type === "choice") {
    const hit = s.options.find(([o]) => String(o) === String(v));
    return hit ? hit[0] : undefined;
  }
  if (s.type === "toggle") return typeof v === "boolean" ? v : undefined;
  if (s.type === "multi") {
    const known = (state.defaults && state.defaults.starting_choices) || {};
    return Array.isArray(v) ? v.filter(x => typeof x === "string" && x in known) : undefined;
  }
  return undefined;
}

// Reads a settings string into the settings above. Returns false when it can't be read at all.
function loadString(text, quiet) {
  const input = String(text === undefined ? $("settings-string").value : text).trim();
  try {
    const data = JSON.parse(decodeURIComponent(escape(atob(input))));
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new TypeError(Array.isArray(data) ? "array" : typeof data);
    if ("shuffle_breakables" in data) {  // strings from before pots, crates, beehives and grass were split up
      for (const k of ["shuffle_pots", "shuffle_crates", "shuffle_beehives", "shuffle_grass"]) if (!(k in data)) data[k] = data.shuffle_breakables;
    }
    if (data.traps in LEGACY_TRAPS) data.traps = LEGACY_TRAPS[data.traps];
    let skipped = 0;
    for (const s of SETTINGS) {
      if (s.soon || s.type === "always" || !(s.key in data)) continue;
      const v = cleanValue(s, data[s.key]);
      if (v === undefined) skipped++;
      else state.options[s.key] = v;
    }
    if (data.cosmetics && typeof data.cosmetics === "object" && !Array.isArray(data.cosmetics)) {
      state.options.cosmetics = Object.fromEntries(Object.entries(data.cosmetics).filter(([, v]) => typeof v === "string"));
    }
    $("settings-string").value = input;
    renderSettings();
    // Keep the string exactly as given, so two players can compare theirs, unless part of it had to be dropped.
    if (skipped) updateString();
    else markPreset();
    if (!quiet) {
      setStatus(skipped ? "Settings loaded. A few values in the string weren't recognized, so those settings kept their current values." : "Settings loaded.");
    }
    return true;
  } catch (e) {
    reportError("settings-string", e, { input: input.slice(0, 2000) });
    setStatus("That settings string could not be read.", "error");
    return false;
  }
}

async function copyText(text, done) {
  try {
    await navigator.clipboard.writeText(text);
    setStatus(done);
  } catch {
    setStatus("Your browser wouldn't let the page copy. Select the text and copy it yourself.", "error");
  }
}

function applyPreset(values) {
  for (const k of liveKeys()) state.options[k] = state.defaults[k];
  Object.assign(state.options, values || {});
  renderSettings();
  updateString();
}

function renderPresets() {
  const box = $("presets");
  box.innerHTML = "";
  for (const [name, desc, values] of PRESETS) {
    const b = document.createElement("button");
    b.className = "preset";
    b.innerHTML = `<div class="name">${name}</div><div class="desc">${desc}</div>`;
    b.onclick = () => { applyPreset(values); setStatus(`${name} settings applied.`); };
    box.appendChild(b);
  }
  const s = document.createElement("button");
  s.className = "preset";
  s.classList.add("surprise");
  s.innerHTML = `<div class="name">Surprise Me</div><div class="desc">Random rules, still beatable</div>`;
  s.onclick = surprise;
  box.appendChild(s);
  renderMyPresets();
}

// Rolls the rule settings at random, leaving timesavers, help and cosmetics as they are. Logic is never turned off,
// and chests and gifts stay shuffled so there's always room to place everything.
function surprise() {
  const pick = list => list[Math.floor(Math.random() * list.length)];
  for (const s of SETTINGS) {
    if (s.soon || !["main", "shuffle", "world", "items"].includes(s.group)) continue;
    if (s.type === "choice") state.options[s.key] = pick(s.options)[0];
    else if (s.type === "toggle") state.options[s.key] = Math.random() < 0.5;
  }
  Object.assign(state.options, {
    logic: pick(["safe", "relaxed"]), traps: pick(["off", "5", "5", "10"]), shuffle_chests: true, shuffle_npcs: true,
  });
  renderSettings();
  updateString();
  setStatus("Random rules rolled. Logic still makes sure the seed can be finished. Peek at the settings, or don't.");
}

const MY_PRESETS_KEY = "ootrando-my-presets";

function myPresets() {
  try {
    const list = JSON.parse(localStorage.getItem(MY_PRESETS_KEY) || "[]");
    return Array.isArray(list) ? list.filter(p => p && typeof p.name === "string" && typeof p.string === "string") : [];
  } catch { return []; }
}

function storeMyPresets(list) {
  try { localStorage.setItem(MY_PRESETS_KEY, JSON.stringify(list.slice(0, 12))); return true; } catch { return false; }
}

function renderMyPresets(naming) {
  const box = $("my-presets");
  if (!box) return;
  const list = myPresets();
  const chips = list.map((p, i) => `<span class="my-preset"><button type="button" class="link" data-use="${i}" translate="no">${esc(p.name)}</button><button type="button" class="x" data-del="${i}" aria-label="${esc(T("Delete {0}", p.name))}">&times;</button></span>`).join("");
  const tail = naming
    ? `<span class="my-name"><input id="my-name" type="text" maxlength="40" spellcheck="false" aria-label="${esc(T("Preset name"))}" value="${esc(T("My settings {0}", list.length + 1))}"><button type="button" class="link" id="my-ok">Save</button><button type="button" class="link" id="my-cancel">Cancel</button></span>`
    : `<button type="button" class="link" id="my-save">${list.length ? "Save current settings" : "Save these settings as your own preset"}</button>`;
  box.innerHTML = (list.length ? `<span class="my-label">Your presets:</span>` : "") + chips + tail;
  box.querySelectorAll("[data-use]").forEach(b => b.onclick = () => {
    const p = myPresets()[+b.dataset.use];
    if (p && loadString(p.string, true)) setStatus(T("{0} settings applied.", p.name));
  });
  box.querySelectorAll("[data-del]").forEach(b => b.onclick = () => {
    const all = myPresets();
    const [gone] = all.splice(+b.dataset.del, 1);
    storeMyPresets(all);
    renderMyPresets();
    if (gone) setStatus(T("Deleted the preset {0}.", gone.name));
  });
  if (naming) {
    const input = $("my-name");
    const save = () => {
      const name = input.value.trim().slice(0, 40);
      if (!name) return input.focus();
      const all = myPresets().filter(p => p.name !== name);
      all.unshift({ name, string: $("settings-string").value });
      const ok = storeMyPresets(all);
      renderMyPresets();
      if (ok) setStatus(T("Saved as {0}. It stays in this browser.", name));
      else setStatus("Your browser wouldn't let the page save it.", "error");
    };
    $("my-ok").onclick = save;
    $("my-cancel").onclick = () => renderMyPresets();
    input.onkeydown = e => { if (e.key === "Enter") save(); else if (e.key === "Escape") renderMyPresets(); };
    input.focus();
    input.select();
  } else {
    $("my-save").onclick = () => renderMyPresets(true);
  }
}

function renderPicker(info, error, warning) {
  const box = $("game-box");
  box.className = "game-box picker" + (info ? "" : " missing");
  const meta = info && [info.size_gb ? `${info.size_gb} GB` : info.source, T("Title {0}", info.title_id), info.version].filter(Boolean).map(esc).join(" &middot; ");
  box.innerHTML = info
    ? `<div class="name"><span class="ok-dot"></span>${esc(info.name)}</div>
       <div class="meta">${meta}</div>
       ${warning ? `<div class="pick-warn">${esc(warning)}</div>` : ""}
       <div class="pick-buttons">
         <button class="ghost" id="pick-game">Choose a Different File</button>
         <button class="ghost" id="pick-folder">Choose a Different Folder</button>
       </div>`
    : `<div class="name">Choose your game</div>
       <div class="meta">Your game is read on your computer and never uploaded.</div>
       <div class="pick-buttons">
         <button class="primary" id="pick-game">Choose Game File</button>
         <button class="ghost" id="pick-folder">Choose Extracted Folder</button>
       </div>
       <div class="meta">${T("Fully supported: <b>.nup</b> files and extracted <b>RomFS folders</b>.")}</div>
       <div class="meta">NSP, XCI and similar files: it will try. If it can't read one, it sends me a short note about how the file is laid out so I can add support. No game data is ever sent.</div>
       ${error ? `<div class="pick-error">${esc(error)}</div>` : ""}`;
  const input = document.createElement("input");
  input.type = "file";
  input.hidden = true;
  const folderInput = document.createElement("input");
  folderInput.type = "file";
  folderInput.webkitdirectory = true;
  folderInput.hidden = true;
  box.append(input, folderInput);
  $("pick-game").onclick = () => input.click();
  $("pick-folder").onclick = async () => {
    if (!window.showDirectoryPicker) return folderInput.click();
    let dir;
    try {
      dir = await window.showDirectoryPicker({ id: "oot-romfs", mode: "read" });
    } catch (e) {
      if (e.name !== "AbortError") reportError("folder-picker", e);
      return;
    }
    loadGame("folder", () => window.OOT_FILES.fromHandle(dir, text => setStatus(text, "busy")));
  };
  folderInput.onchange = () => {
    if (folderInput.files.length) loadGame("folder", () => window.OOT_FILES.fromList(folderInput.files));
  };
  input.onchange = () => {
    const file = input.files[0];
    if (file) loadGame("file", () => file, file);
  };
}

async function loadGame(kind, getSource, file) {
  state.gameReady = false;
  state.gameInfo = null;
  updateGenerate();
  setStatus(kind === "file" ? "Reading your game file" : "Looking through the folder", "busy");
  try {
    const source = await getSource();
    const info = kind === "file" ? await api.openGame(source) : await api.openFolder(source);
    state.gameReady = true;
    state.gameInfo = info;
    window.dispatchEvent(new CustomEvent("oot-game"));
    let warning = "";
    if (info.known_version === false) {
      warning = "I couldn't recognise this game version. The mod may not match it, so if anything goes wrong, try a .nup file instead. A short report was sent to me so I can look into it.";
      reportError("folder-version", "Unknown RomFS folder version", { detail: JSON.stringify({ hashes: info.hashes, missing: info.missing }) });
    } else if (info.missing && info.missing.length) {
      reportError("folder-missing", `RomFS folder is missing ${info.missing.length} files`, { detail: info.missing.join("\n") });
    }
    renderPicker(info, null, warning);
    setStatus("Game found. Pick your settings and generate a seed.");
  } catch (e) {
    const what = file ? { file: `${file.name.includes(".") ? file.name.split(".").pop() : "no extension"} file, ${(file.size / 1e9).toFixed(2)} GB` } : {};
    if (e.unsupported) {
      reportError("unsupported-format", e, what);
      const known = e.format !== "unknown";
      const ext = file && file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
      const OTHER = { n64: "N64", z64: "N64", v64: "N64", "3ds": "3DS", cia: "3DS", cci: "3DS", iso: "GameCube or Wii", gcm: "GameCube", rvz: "GameCube or Wii", wbfs: "Wii", wad: "Wii" };
      const message = (ext === "exe"
        ? [T("That's a program, not the game. Choose your Ocarina of Time .nup file or the romfs folder you extracted from it.")]
        : OTHER[ext]
        ? [T("This looks like a {0} ROM. This randomizer only works with the Nintendo Switch 2 version of Ocarina of Time.", OTHER[ext]),
           OTHER[ext] === "N64" ? T("For the N64 version, the original randomizer at ootrandomizer.com is what you want.") : ""]
        : [known ? T("This looks like an {0} file ({1}). It is encrypted, so it can't be read in the browser yet.", e.format, e.contents)
                 : T("This isn't a game format we recognise yet."),
           known ? T("A short report about how the file is laid out (file names and sizes only, no game data) was sent to me so I can add support.")
                 : T("A short report about how the file is laid out (no game data) was sent to me so I can add support."),
           T("For now, please use a .nup file or an extracted RomFS folder.")]).filter(Boolean).join(" ");
      renderPicker(null, message);
      setStatus(ext === "exe" ? "That file isn't the game." : OTHER[ext] ? "That's not the Switch 2 version of the game." : "This game format isn't supported yet.", "error");
    } else {
      reportError(kind === "file" ? "open-game" : "open-folder", e, what);
      renderPicker(null, e.message);
      setStatus(e.message, "error");
    }
  }
  updateGenerate();
}

function updateGenerate() {
  $("generate").disabled = state.busy || state.trackerBusy || !state.gameReady || !state.defaults;
  if (!$("track-old")) return;
  const off = $("generate").disabled;
  $("track-old").hidden = !api.webTracker;
  $("track-only").disabled = off;
  $("track-zip").disabled = off;
  $("track-zip-label").classList.toggle("disabled", off);
}

function renderGame(g) {
  if (g.picker) return renderPicker(null);
  const box = $("game-box");
  if (!g.found) {
    box.className = "game-box missing";
    box.innerHTML = `<div class="name">No game found</div><div class="meta">Place your Ocarina of Time .nup next to the OoT Studio folder.</div>`;
    return;
  }
  box.className = "game-box";
  box.innerHTML = `<div class="name"><span class="ok-dot"></span>${esc(g.name)}</div>
    <div class="meta">${g.size_gb} GB &middot; Title ${esc(g.title_id)} &middot; ${esc(g.version)}</div>`;
}

function setStatus(text, kind) {
  const el = $("status");
  el.className = "status" + (kind === "error" ? " error" : "");
  el.innerHTML = kind === "busy" ? `<span class="spinner"></span>${esc(text)}` : esc(text);
}

function renderResult(r) {
  $("result").hidden = false;
  $("r-title").textContent = `Seed ${r.seed}`;
  const noLogic = state.options.logic === "none";
  const stats = [[r.locations, "Locations"], [r.moved, "Items Moved"], [r.hidden, "Gold Treasures"], [r.traps, "Traps"]];
  if (!noLogic) stats.push([r.rounds.length, "Rounds"]);
  $("r-stats").innerHTML = stats.map(([n, l]) => `<div class="stat"><div class="n">${n}</div><div class="l">${l}</div></div>`).join("");
  const code = Array.isArray(r.code) ? r.code : [];
  $("r-verify").hidden = !code.length;
  $("r-code").textContent = code.join(" · ");
  $("r-download").href = r.download;
  $("r-spoiler").href = r.spoiler_url;
  if (r.download_name) $("r-download").download = r.download_name;
  if (r.spoiler_name) $("r-spoiler").download = r.spoiler_name;
  $("r-installed").textContent = r.mods_dir
    ? `Already installed for Lichii in ${r.mods_dir}. Start a new save file to play.`
    : noLogic ? "No Logic seeds have no guaranteed route, so this seed may not be beatable." : "";
  $("r-installed").hidden = !$("r-installed").textContent;
  $("result").scrollIntoView({ behavior: "smooth" });
}

function setTrackerStatus(text, kind, id) {
  const el = $(id || state.trackerStatus || "r-tracker-status");
  el.hidden = false;
  el.className = "note" + (kind === "error" ? " error" : "");
  el.innerHTML = kind === "busy" ? `<span class="spinner"></span>${esc(text)}` : esc(text);
}

function resetTracker(seed) {
  state.trackerData = null;
  $("tracker-part").hidden = !(api.tracker || api.webTracker);
  $("t-title").textContent = T("Tracker for seed {0}", seed);
  $("t-open").hidden = true;
  $("t-save").hidden = true;
  $("t-status").hidden = true;
  $("r-tracker-box").hidden = !api.tracker;
  $("r-tracker").hidden = false;
  $("r-tracker").disabled = false;
  $("r-tracker-file").hidden = true;
  $("r-tracker-status").hidden = true;
}

async function buildWebTracker() {
  if (!api.webTracker) return;
  state.trackerBusy = true;
  state.trackerStatus = "t-status";
  updateGenerate();
  setTrackerStatus("Drawing the maps for your tracker", "busy");
  try {
    const data = await api.buildWebTracker();
    state.trackerData = data;
    $("t-save").hidden = false;
    let stored = false;
    try {
      await window.OOT_TRACKERS.save(data);
      stored = true;
    } catch (e) {
      reportError("tracker-store", e);
    }
    if (stored) {
      $("t-open").href = `tracker.html#seed=${encodeURIComponent(data.seed)}`;
      $("t-open").hidden = false;
      $("t-status").hidden = true;
    } else {
      setTrackerStatus("Your browser wouldn't let the site save the tracker, so it can't open in a new tab. Download it instead and open the file.", "error");
    }
  } catch (e) {
    reportError("web-tracker", e);
    setTrackerStatus(e.message, "error");
  } finally {
    state.trackerBusy = false;
    state.trackerStatus = null;
    updateGenerate();
  }
}

async function saveWebTracker() {
  if (!state.trackerData) return;
  $("t-save").disabled = true;
  try {
    const html = await window.OOT_TRACKERS.html(state.trackerData);
    const url = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `OoT-Randomizer-${state.trackerData.seed}-tracker.html` });
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (e) {
    reportError("tracker-html", e);
    setTrackerStatus(e.message, "error", "t-status");
  } finally {
    $("t-save").disabled = false;
  }
}

const SEEDS_KEY = "ootrando-seed-settings";
// The player's answer to "Remember the seeds you make in this browser?": "yes", "no", or nothing yet. The spoiler page
// reads and changes it too. Seeds made on this visit are always held in memory, for Tracker only.
const REMEMBER_KEY = "ootrando-remember-seeds";
const heldSeeds = {};

function rememberChoice() {
  try { return localStorage.getItem(REMEMBER_KEY) || ""; } catch { return ""; }
}

function storedSeeds() {
  try { return JSON.parse(localStorage.getItem(SEEDS_KEY) || "{}") || {}; } catch { return {}; }
}

function seedBook() {
  return Object.assign(storedSeeds(), heldSeeds);
}

function storeSeeds(book) {
  const keep = Object.entries(book).sort((a, b) => b[1].saved - a[1].saved).slice(0, 60);
  try { localStorage.setItem(SEEDS_KEY, JSON.stringify(Object.fromEntries(keep))); } catch {}
}

// The spoiler page reads this list too. The code lets it tell when a later randomizer would place the items elsewhere.
// On the site the list is only kept once the player says yes. The copy of the site that runs on your own computer
// always keeps it.
function rememberSeed(typed, seed, string, code) {
  const entry = { string, saved: Date.now() };
  if (code) entry.code = code;
  const add = { [String(seed)]: entry };
  const word = String(typed || "").trim().toLowerCase();
  if (word && word !== String(seed)) add[word] = entry;
  Object.assign(heldSeeds, add);
  const choice = api.hosted ? rememberChoice() : "yes";
  if (choice === "yes") storeSeeds(Object.assign(storedSeeds(), add));
  $("r-remember").hidden = choice !== "";
  $("r-remembered").hidden = true;
}

function answerRemember(yes) {
  try { localStorage.setItem(REMEMBER_KEY, yes ? "yes" : "no"); } catch {}
  if (yes) storeSeeds(Object.assign(storedSeeds(), heldSeeds));
  else try { localStorage.removeItem(SEEDS_KEY); } catch {}
  $("r-remember").hidden = true;
  $("r-remembered").hidden = !yes;
}

function setTrackWarn(text, kind) {
  const el = $("track-warn");
  el.hidden = !text;
  el.className = "note" + (kind === "error" ? " error" : "");
  el.textContent = text || "";
}

function clearTrackWarn() {
  state.trackWarned = null;
  setTrackWarn("");
  $("track-only").textContent = T("Tracker only");
}

function trackSeedClick() {
  const typed = $("seed").value.trim();
  if (!typed) {
    setTrackWarn(T("Type the seed you want a tracker for first."), "error");
    return;
  }
  const saved = seedBook()[typed.toLowerCase()];
  if (saved) {
    if (saved.string !== $("settings-string").value) {
      $("settings-string").value = saved.string;
      loadString();
    }
    clearTrackWarn();
    setTrackWarn(T("This browser made seed {0}, so its tracker uses the exact settings it was made with.", typed));
  } else {
    const key = typed + "|" + $("settings-string").value;
    if (state.trackWarned !== key) {
      state.trackWarned = key;
      setTrackWarn(T("This browser didn't make seed {0}, so the tracker will use the settings string above. If it isn't exactly the one the seed was made with, the map won't match your game. Loading the mod .zip is the safer choice for seeds made after December 2, 2026.", typed), "error");
      $("track-only").textContent = T("Build it anyway");
      return;
    }
    clearTrackWarn();
  }
  trackerOnly(() => api.trackFromSeed(seedOptions()));
}

async function trackerOnly(load) {
  if (state.busy || state.trackerBusy || !state.gameReady) return;
  state.trackerBusy = true;
  state.trackerStatus = "status";
  updateGenerate();
  setStatus("Getting the seed ready", "busy");
  try {
    const info = await load();
    $("seed").value = info.seed;
    $("result").hidden = true;
    setStatus(T("Seed {0} is loaded. Building its tracker below.", info.seed));
    resetTracker(info.seed);
    $("tracker-part").scrollIntoView({ behavior: "smooth" });
  } catch (e) {
    reportError("track-old", e);
    setStatus(e.message, "error");
    return;
  } finally {
    state.trackerBusy = false;
    state.trackerStatus = null;
    updateGenerate();
  }
  await buildWebTracker();
}

async function downloadTracker() {
  if (state.busy || state.trackerBusy) return;
  state.trackerBusy = true;
  state.trackerStatus = "r-tracker-status";
  $("r-tracker").disabled = true;
  updateGenerate();
  setTrackerStatus("Building the tracker pack from your game files. This takes about a minute.", "busy");
  try {
    const pack = await api.trackerPack();
    const link = $("r-tracker-file");
    link.href = pack.url;
    link.download = pack.name;
    link.hidden = false;
    $("r-tracker").hidden = true;
    $("r-tracker-status").hidden = true;
    link.click();
  } catch (e) {
    reportError("tracker", e);
    setTrackerStatus(e.message, "error");
    $("r-tracker").disabled = false;
  } finally {
    state.trackerBusy = false;
    state.trackerStatus = null;
    updateGenerate();
  }
}

function usage(seed, secs, code) {
  const match = PRESETS.find(p => presetMatches(p[2]));
  const settings = {};
  for (const k of liveKeys()) {
    const v = state.options[k];
    if (["string", "number", "boolean"].includes(typeof v)) settings[k] = String(v);
  }
  const cosmetics = {};
  for (const [k, v] of Object.entries(state.options.cosmetics || {})) if (typeof v === "string") cosmetics[k] = v;
  return { seed: String(seed || ""), string: $("settings-string").value, code: code || "", preset: match ? match[0] : "Custom", secs, settings, cosmetics, models: window.OOT_LAB ? window.OOT_LAB.usage() : {}, lang: LANG };
}

async function generate() {
  state.busy = true;
  updateGenerate();
  setStatus("Placing items, checking the playthrough and building the mod. This takes a minute or two.", "busy");
  const options = seedOptions();
  const madeWith = $("settings-string").value;
  if (window.OOT_LAB) options.custom_models = window.OOT_LAB.queued();
  const started = performance.now();
  let made = null;
  try {
    const r = await api.generate(options);
    if (!r.ok) { setStatus(r.error, "error"); return; }
    $("seed").value = r.seed;
    setStatus(`Seed ${r.seed} is ready.`);
    state.made = { seed: r.seed, string: madeWith };
    renderResult(r);
    $("r-spoiler-again").hidden = !api.hosted;
    $("r-spoiler-page").href = spoilerLink(r.seed, madeWith, r.code_key);
    rememberSeed(options.seed, r.seed, madeWith, r.code_key);
    clearTrackWarn();
    resetTracker(r.seed);
    made = r.seed;
    if (api.hosted) fetch("count.php", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: JSON.stringify(usage(r.seed, Math.round((performance.now() - started) / 100) / 10, r.code_key)) }).catch(() => {});
  } catch (e) {
    reportError("generate", e);
    setStatus(api.hosted ? e.message : "The generator stopped responding. Is the OoT Website window still open?", "error");
  } finally {
    state.busy = false;
    updateGenerate();
  }
  if (made !== null) await buildWebTracker();
}

// A link that opens the site with this seed and settings filled in, ready to generate the same game.
function shareLink(seed, string) {
  const url = new URL(location.href);
  url.hash = new URLSearchParams({ seed: String(seed), s: string }).toString();
  return url.toString();
}

// Makes the seed's spoiler log again on the spoiler page, in the page's language, for as long as the code still matches.
function spoilerLink(seed, string, code) {
  const url = new URL("spoiler.html", location.href);
  const params = { seed: String(seed), s: string };
  if (code) params.code = code;
  url.hash = new URLSearchParams(params).toString();
  return url.toString();
}

function loadFromLink() {
  const params = new URLSearchParams(location.hash.slice(1));
  const seed = (params.get("seed") || "").trim().slice(0, 100), string = params.get("s");
  if (!seed && !string) return false;
  if (!state.defaults || state.busy) return false;
  history.replaceState(null, "", location.pathname + location.search);
  if (string && !loadString(string, true)) return true;
  if (seed) $("seed").value = seed;
  clearTrackWarn();
  setStatus(seed && string ? T("Loaded seed {0} and its settings from the link. Same seed and settings make the same game.", seed)
    : seed ? T("Loaded seed {0} from the link.", seed) : "Loaded the settings from the link.");
  return true;
}

function seedOptions() {
  const options = { cosmetics: state.options.cosmetics, seed: $("seed").value };
  for (const k of liveKeys()) options[k] = state.options[k];
  return options;
}

const CONTACT = "IcePeten@gmail.com";
const DISCORD = "https://discord.gg/Tg7pqHkNaF";

function setupCarousels() {
  document.querySelectorAll(".carousel").forEach(box => {
    const track = box.querySelector(".carousel-track");
    const slides = [...track.children];
    const prev = box.querySelector(".prev"), next = box.querySelector(".next");
    const dots = slides.map((_, i) => {
      const dot = document.createElement("button");
      dot.type = "button";
      dot.setAttribute("aria-label", `Picture ${i + 1}`);
      dot.onclick = () => go(i);
      box.querySelector(".carousel-dots").append(dot);
      return dot;
    });
    const current = () => track.clientWidth ? Math.round(track.scrollLeft / track.clientWidth) : 0;
    const go = i => track.scrollTo({ left: Math.max(0, Math.min(slides.length - 1, i)) * track.clientWidth });
    const sync = () => {
      const i = current();
      dots.forEach((d, n) => d.classList.toggle("on", n === i));
      prev.disabled = i <= 0;
      next.disabled = i >= slides.length - 1;
    };
    prev.onclick = () => go(current() - 1);
    next.onclick = () => go(current() + 1);
    track.addEventListener("scroll", () => requestAnimationFrame(sync), { passive: true });
    sync();
  });
}

// What's New, at the top of the page: the Fixes entries of the last week. Entries with a data-highlight headline
// become the cards (newest first, the first one wide), and the rest fold away underneath.
const NEWS_DAYS = 7;
const NEWS_CARDS = 4;

const fixDay = fix => Date.parse(fix.querySelector(".fix-date").textContent);
const fixSummary = fix => fix.dataset.summary || fix.querySelector("p:not(.request-from)").textContent.replace(/^[^:]+:\s*/, "");

function localDay(ms) {
  try {
    return new Intl.DateTimeFormat(document.documentElement.lang || undefined, { month: "long", day: "numeric" }).format(new Date(ms));
  } catch {
    return new Date(ms).toDateString();
  }
}

function openFix(fix) {
  showView("fixes");
  fix.scrollIntoView({ behavior: "smooth", block: "center" });
  fix.classList.remove("flash");
  void fix.offsetWidth;
  fix.classList.add("flash");
}

function fixLink(fix, text) {
  const a = document.createElement("a");
  a.href = "#";
  a.textContent = text;
  a.onclick = e => { e.preventDefault(); openFix(fix); };
  return a;
}

function testingNote(fix, className) {
  if (!fix.querySelector(".fix-tag.testing")) return [];
  const note = document.createElement("span");
  note.className = className;
  note.textContent = T("needs testing");
  return [" ", note];
}

function setupNews() {
  const cards = $("highlights"), more = $("update-list");
  if (!cards || !more) return;
  const fixes = [...document.querySelectorAll("#view-fixes .fix:not(.roadmap)")]
    .filter(fix => !fix.querySelector(".fix-tag.broken") && !isNaN(fixDay(fix)));
  if (!fixes.length) return;
  const newest = Math.max(...fixes.map(fixDay));
  const recent = fixes.filter(fix => fixDay(fix) > newest - NEWS_DAYS * 864e5);
  const top = recent.filter(fix => fix.dataset.highlight).slice(0, NEWS_CARDS);
  cards.style.setProperty("--cols", Math.max(1, top.length - 1));
  top.forEach(fix => {
    const li = document.createElement("li");
    li.className = "highlight";
    const meta = document.createElement("p");
    meta.className = "highlight-meta";
    const time = document.createElement("time");
    time.textContent = localDay(fixDay(fix));
    meta.append(time, ...testingNote(fix, "highlight-testing"));
    const title = document.createElement("h3");
    title.className = "highlight-title";
    title.append(fixLink(fix, fix.dataset.highlight));
    const text = document.createElement("p");
    text.className = "highlight-text";
    text.textContent = fixSummary(fix);
    li.append(meta, title, text);
    cards.append(li);
  });
  cards.hidden = !top.length;
  const rest = recent.filter(fix => !top.includes(fix));
  rest.forEach(fix => {
    const li = document.createElement("li");
    li.append(fixLink(fix, fixSummary(fix)), ...testingNote(fix, "update-testing"));
    more.append(li);
  });
  const since = localDay(Math.min(...recent.map(fixDay)));
  $("update-more").textContent = rest.length === 1 ? T("Also new since {0}: one more fix", since)
    : T("Also new since {0}: {1} more fixes and additions", since, rest.length);
  $("update-news").hidden = !rest.length;
}

function setupFeedback() {
  const modal = $("feedback"), form = $("feedback-form"), status = $("fb-status"), send = $("fb-send");
  const say = (html, error) => { status.className = "status" + (error ? " error" : ""); status.innerHTML = html; };
  const open = () => { modal.hidden = false; say(""); form.message.focus(); };
  const close = () => { modal.hidden = true; };
  $("open-feedback").onclick = open;
  document.querySelectorAll("[data-open-feedback]").forEach(a => a.onclick = e => { e.preventDefault(); open(); });
  if (DISCORD) {
    document.querySelectorAll("[data-discord]").forEach(a => a.href = DISCORD);
    document.querySelectorAll(".discord-only").forEach(el => el.hidden = false);
  }
  document.querySelectorAll("[data-report-logic]").forEach(a => a.onclick = e => {
    e.preventDefault();
    form.kind.value = "Logic Problem";
    if (!form.message.value) form.message.value = "Where I got stuck, and the item I expected to reach:\n";
    open();
  });
  document.querySelectorAll("[data-goto]").forEach(a => a.onclick = e => {
    e.preventDefault();
    showView(a.dataset.goto);
    $("views").scrollIntoView({ behavior: "smooth" });
  });
  $("close-feedback").onclick = close;
  modal.onclick = e => { if (e.target === modal) close(); };
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !modal.hidden) close(); });
  form.onsubmit = async e => {
    e.preventDefault();
    if (form.message.value.trim().length < 5) return say("Please write a little more before sending.", true);
    const data = new FormData(form);
    if ($("fb-attach").checked) {
      data.append("seed", $("seed").value);
      data.append("settings", $("settings-string").value);
    }
    send.disabled = true;
    say(`<span class="spinner"></span>Sending`);
    const fallback = T("You can also email {0} directly.", `<a href="mailto:${CONTACT}?subject=${encodeURIComponent("OoT Randomizer " + data.get("kind"))}">${CONTACT}</a>`);
    try {
      const res = await fetch("feedback.php", { method: "POST", body: data });
      const r = await res.json();
      if (!r.ok) {
        if (res.status >= 500) reportError("feedback", r.error, { status: res.status });
        return say(`${esc(T(r.error))} ${fallback}`, true);
      }
      form.message.value = "";
      if (data.get("kind") === "Logic Problem" && !String(data.get("email") || "").trim()) {
        say(T(`Thanks, I got it. Since there's no email, I'll answer on the <a href="#" data-goto-logic>Logic Help</a> tab.`));
        status.querySelector("[data-goto-logic]").onclick = ev => { ev.preventDefault(); close(); showView("logic"); $("views").scrollIntoView({ behavior: "smooth" }); };
      } else {
        say("Thanks, I got it. I'll read it soon.");
      }
    } catch (e) {
      reportError("feedback", e);
      say(`${T("The message could not be sent from here.")} ${fallback}`, true);
    } finally {
      send.disabled = false;
    }
  };
}

function setupGallery() {
  const box = $("lightbox");
  if (!box) return;
  const img = $("lb-img"), cap = $("lb-caption"), dots = $("lb-dots");
  let items = [], index = 0;
  const show = i => {
    index = (i + items.length) % items.length;
    const it = items[index];
    img.src = it.src;
    img.alt = it.alt;
    cap.innerHTML = `<b>${esc(it.title)}</b>${esc(it.text)}`;
    [...dots.children].forEach((d, n) => d.classList.toggle("on", n === index));
    [index - 1, index + 1].forEach(n => { new Image().src = items[(n + items.length) % items.length].src; });
  };
  const open = (group, i) => {
    items = group;
    dots.innerHTML = items.map((it, n) => `<button type="button" aria-label="Screenshot ${n + 1}: ${esc(it.title)}"></button>`).join("");
    [...dots.children].forEach((d, n) => { d.onclick = () => show(n); });
    show(i);
    box.hidden = false;
    document.body.style.overflow = "hidden";
    $("lb-next").focus();
  };
  const close = () => { box.hidden = true; document.body.style.overflow = ""; };
  document.querySelectorAll(".showcase .shots").forEach(strip => {
    const shots = [...strip.querySelectorAll(".shot")];
    const group = shots.map(f => ({
      src: f.querySelector("a").getAttribute("href"),
      alt: f.querySelector("img").alt,
      title: f.querySelector("figcaption b").textContent,
      text: f.querySelector("figcaption").lastChild.textContent.trim(),
    }));
    shots.forEach((f, i) => { f.querySelector("a").onclick = e => { e.preventDefault(); open(group, i); }; });
  });
  $("lb-prev").onclick = () => show(index - 1);
  $("lb-next").onclick = () => show(index + 1);
  $("lb-close").onclick = close;
  box.onclick = e => { if (e.target === box || e.target.classList.contains("lb-stage")) close(); };
  document.addEventListener("keydown", e => {
    if (box.hidden) return;
    if (e.key === "ArrowLeft") show(index - 1);
    else if (e.key === "ArrowRight") show(index + 1);
    else if (e.key === "Escape") close();
  });
  let startX = null;
  box.addEventListener("touchstart", e => { startX = e.touches[0].clientX; }, { passive: true });
  box.addEventListener("touchend", e => {
    if (startX === null) return;
    const dx = e.changedTouches[0].clientX - startX;
    startX = null;
    if (Math.abs(dx) > 45) show(index + (dx < 0 ? 1 : -1));
  });
}

function showView(name) {
  document.querySelectorAll("#views button").forEach(b => b.classList.toggle("on", b.dataset.view === name));
  document.querySelectorAll(".view").forEach(v => v.hidden = v.id !== `view-${name}`);
  document.querySelectorAll(".view[hidden] video").forEach(v => v.pause());
  window.dispatchEvent(new CustomEvent("oot-view", { detail: name }));
}

async function init() {
  renderInstall();
  setupNews();
  setupCarousels();
  setupFeedback();
  setupGallery();
  document.querySelectorAll("#views button").forEach(b => b.onclick = () => showView(b.dataset.view));
  api.onStatus(text => state.trackerBusy && state.trackerStatus !== "status" ? setTrackerStatus(text, "busy")
    : window.OOT_LAB && window.OOT_LAB.busy() ? window.OOT_LAB.status(text) : setStatus(text, "busy"));
  $("r-tracker").onclick = downloadTracker;
  $("t-save").onclick = saveWebTracker;
  $("track-only").onclick = trackSeedClick;
  $("seed").addEventListener("input", clearTrackWarn);
  $("track-zip").onchange = () => {
    const file = $("track-zip").files[0];
    $("track-zip").value = "";
    clearTrackWarn();
    if (file) trackerOnly(() => api.trackFromZip(file));
  };
  $("generate").disabled = true;
  if (api.hosted) setStatus("Loading the randomizer engine. The first visit downloads about 15 MB.", "busy");
  let d;
  try {
    d = await api.defaults();
  } catch (e) {
    reportError("engine-load", e);
    setStatus([T("The randomizer engine could not load."), T(e.message), /reload/i.test(e.message) ? "" : T("Reloading the page usually fixes this.")].filter(Boolean).join(" "), "error");
    return;
  }
  state.defaults = d;
  for (const k of liveKeys()) state.options[k] = d[k];
  state.options.cosmetics = {};
  $("seed").value = d.seed;
  renderGame(d.game);
  renderPresets();
  renderGroups();
  renderSettings();
  updateString();
  $("reroll").onclick = async () => { $("seed").value = await api.randomSeed(); };
  $("copy-string").onclick = () => copyText($("settings-string").value, "Settings string copied.");
  $("load-string").onclick = () => loadString();
  $("settings-string").addEventListener("keydown", e => { if (e.key === "Enter") loadString(); });
  $("r-share").onclick = () => state.made && copyText(shareLink(state.made.seed, state.made.string),
    "Link copied. Anyone who opens it gets this seed with these settings.");
  $("r-copy-code").onclick = () => copyText($("r-code").textContent, "Verification code copied.");
  $("r-remember-yes").onclick = () => answerRemember(true);
  $("r-remember-no").onclick = () => answerRemember(false);
  $("use-video-seed").onclick = () => {
    showView("generate");
    $("seed").value = "145878048";
    $("settings-string").value = document.querySelector(".seed-used code.long").textContent.trim();
    loadString();
    setStatus("Loaded the seed and settings from the video.");
    $("seed").scrollIntoView({ behavior: "smooth", block: "center" });
  };
  $("generate").onclick = generate;
  updateGenerate();
  setStatus(api.hosted ? "Ready. Choose your game file to begin." : "");
  loadFromLink();
  window.addEventListener("hashchange", () => { if (loadFromLink()) showView("generate"); });
}

init();
