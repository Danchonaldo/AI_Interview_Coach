// Hand-made pixel sprites. Each map is a list of equal-length rows; "." is transparent and every
// other character is a palette key. Rendered as SVG rects with crisp edges, so they stay sharp
// at any scale and need no image files.

const INK = "#121517";
const PAL = {
  K: INK, // outline
  L: "#c9d0d4", // light metal
  M: "#7d868c", // metal
  D: "#25292d", // screen
  G: "#5cff8a", // neon
  g: "#2f9e57", // neon shade
  R: "#ff6b5b", // coral
  r: "#a8392e", // coral shade
  W: "#eef1ec", // white
  H: "#c98b4e", // hair
  S: "#e8b98f", // skin
  B: "#5b6670", // trousers
  Y: "#ffc857", // gold
};

// Interviewer: a friendly terminal-headed robot. Two eye states: looking at you, thinking.
const ROBOT = [
  "........G.......",
  "........K.......",
  "...KKKKKKKKKK...",
  "..KLLLLLLLLLLK..",
  "..KLDDDDDDDDLK..",
  "..KLDGGDDGGDLK..",
  "..KLDGGDDGGDLK..",
  "..KLDDDDDDDDLK..",
  "..KLDDGGGGDDLK..",
  "..KLLLLLLLLLLK..",
  "...KKKKKKKKKK...",
  ".....KMMMMK.....",
  "...KKKKKKKKKK...",
  "..KMMMMGGMMMMK..",
  "..KMMMMMMMMMMK..",
  "..KKKKKKKKKKKK..",
];
const ROBOT_THINK = [
  "........G.......",
  "........K.......",
  "...KKKKKKKKKK...",
  "..KLLLLLLLLLLK..",
  "..KLDDDDDGGDLK..",
  "..KLDDDDDGGDLK..",
  "..KLDDDDDDDDLK..",
  "..KLDDDDDDDDLK..",
  "..KLDDDGGDDDLK..",
  "..KLLLLLLLLLLK..",
  "...KKKKKKKKKK...",
  ".....KMMMMK.....",
  "...KKKKKKKKKK...",
  "..KMMMMGGMMMMK..",
  "..KMMMMMMMMMMK..",
  "..KKKKKKKKKKKK..",
];
// Boss: same chassis, horns, coral eyes.
const BOSS = [
  ".K............K.",
  ".KR..........RK.",
  "..KR..KKKK..RK..",
  "..KKKKKKKKKKKK..",
  "..KLLLLLLLLLLK..",
  "..KLDDDDDDDDLK..",
  "..KLDRRDDRRDLK..",
  "..KLDDRDDRDDLK..",
  "..KLDDDDDDDDLK..",
  "..KLDRDRDRDRLK..",
  "..KLLLLLLLLLLK..",
  "...KKKKKKKKKK...",
  "...KKKKKKKKKK...",
  "..KMMMMRRMMMMK..",
  "..KMMMMMMMMMMK..",
  "..KKKKKKKKKKKK..",
];
const PLAYER = [
  "...HHHH...",
  "..HHHHHH..",
  "..HSSSSH..",
  "..SKSSKS..",
  "..SSSSSS..",
  "...SSSS...",
  "..GGGGGG..",
  ".GGGGGGGG.",
  ".SGGGGGGS.",
  "..GGGGGG..",
  "..BB..BB..",
  "..BB..BB..",
];
const SWORD = [
  "..........LW",
  ".........LW.",
  "........LW..",
  ".......LW...",
  "......LW....",
  "..G..LW.....",
  "...GLW......",
  "....G.......",
  "...B.G......",
  "..B...G.....",
  ".Y..........",
  "............",
];
const SKULL = [
  "..KKKKKK..",
  ".KWWWWWWK.",
  "KWWWWWWWWK",
  "KWRRWWRRWK",
  "KWRRWWRRWK",
  "KWWWWWWWWK",
  ".KWWKKWWK.",
  "..KWWWWK..",
  "..KWKWKWK.",
  "...KKKKK..",
];
const CHART = [
  "..........",
  "........G.",
  "........G.",
  ".....G..G.",
  ".....G..G.",
  "..G..G..G.",
  "..G..G..G.",
  "..G..G..G.",
  "LLLLLLLLLL",
  "..........",
];
const PAGE = [
  "KKKKKK..",
  "KWWWWKK.",
  "KWWWWKWK",
  "KWWWWKKK",
  "KWMMMMWK",
  "KWWWWWWK",
  "KWMMMMWK",
  "KWWWWWWK",
  "KWMMMWWK",
  "KKKKKKKK",
];

export const MAPS = { ROBOT, ROBOT_THINK, BOSS, PLAYER, SWORD, SKULL, CHART, PAGE };

// Merge horizontal runs of one colour into one rect: fewer nodes, same picture.
function runs(map) {
  const out = [];
  map.forEach((row, y) => {
    let x = 0;
    while (x < row.length) {
      const c = row[x];
      let end = x + 1;
      while (end < row.length && row[end] === c) end++;
      if (c !== ".") out.push({ x, y, w: end - x, c });
      x = end;
    }
  });
  return out;
}

export function Sprite({ map, scale = 4, label, className = "" }) {
  const w = map[0].length;
  const h = map.length;
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      width={w * scale}
      height={h * scale}
      shapeRendering="crispEdges"
      className={className}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
    >
      {runs(map).map((r) => (
        <rect key={`${r.x}-${r.y}`} x={r.x} y={r.y} width={r.w} height="1" fill={PAL[r.c]} />
      ))}
    </svg>
  );
}

// Small one-colour icons for buttons: drawn in the current text colour.
const ICONS = {
  mic: [
    "..XXX..",
    ".XXXXX.",
    ".XXXXX.",
    ".XXXXX.",
    "X.XXX.X",
    "X.....X",
    ".X...X.",
    "..XXX..",
    "...X...",
    ".XXXXX.",
  ],
  speaker: [
    "....X....",
    "...XX..X.",
    "XXXXX...X",
    "XXXXX.X.X",
    "XXXXX.X.X",
    "XXXXX...X",
    "...XX..X.",
    "....X....",
  ],
  stop: [
    "XXXXXXX",
    "XXXXXXX",
    "XXXXXXX",
    "XXXXXXX",
    "XXXXXXX",
    "XXXXXXX",
    "XXXXXXX",
  ],
};

export function Icon({ name, scale = 2, className = "" }) {
  const map = ICONS[name];
  return (
    <svg
      viewBox={`0 0 ${map[0].length} ${map.length}`}
      width={map[0].length * scale}
      height={map.length * scale}
      shapeRendering="crispEdges"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      {runs(map).map((r) => (
        <rect key={`${r.x}-${r.y}`} x={r.x} y={r.y} width={r.w} height="1" fill="currentColor" />
      ))}
    </svg>
  );
}

// The interviewer, with an idle bob and a thinking face plus three blinking pixels.
export function Interviewer({ boss = false, thinking = false, scale = 5 }) {
  const map = boss ? BOSS : thinking ? ROBOT_THINK : ROBOT;
  const label = boss ? "Boss interviewer" : thinking ? "Interviewer, thinking" : "Interviewer";
  return (
    <div className="relative inline-flex flex-col items-center">
      <div className={thinking ? "" : "bob"}>
        <Sprite map={map} scale={scale} label={label} />
      </div>
      <div className="mt-2 flex h-2 gap-1.5" aria-hidden="true">
        {thinking &&
          [0, 150, 300].map((d) => (
            <span key={d} className="dot block size-2 bg-neon" style={{ "--delay": `${d}ms` }} />
          ))}
      </div>
    </div>
  );
}
