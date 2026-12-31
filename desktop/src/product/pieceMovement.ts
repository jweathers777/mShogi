import { pieces as chuPieces, promotion as chuPromotion } from "../../../docs/m4/chu/profile.json";
import { pieces as tenjikuPieces, promotion as tenjikuPromotion } from "../../../docs/m4/tenjiku/profile.json";
import type { GamePiece, GameSnapshot } from "../sessionTypes";
import { rulesProfiles } from "../wire.generated";

// Teaching diagrams use mover-relative screen offsets: right is positive x,
// forward is negative y. Only the board's complete choices authorize actions.
export type Offset = readonly [number, number];
export type Mark = "step" | "slide" | "jump" | "limited" | "route" | "capture" | "conditional" | "landing" | "skipSlide";
export type Pattern = Partial<Record<Mark, readonly Offset[]>> & { name?: string; note?: string };
export const markLabels: Record<Mark, string> = {
  step: "One step", slide: "Slide until blocked", jump: "Jump", limited: "Slide one or two",
  route: "Route step", capture: "Capture only", conditional: "Special move", landing: "Landing",
  skipSlide: "Slide from two away",
};
const forward: Offset[] = [[0, -1]], back: Offset[] = [[0, 1]], sideways: Offset[] = [[-1, 0], [1, 0]];
const forwardDiagonals: Offset[] = [[-1, -1], [1, -1]], backDiagonals: Offset[] = [[-1, 1], [1, 1]];
const diagonals = [...forwardDiagonals, ...backDiagonals], straight = [...forward, ...back, ...sideways];
const adjacent = [...diagonals, ...straight];
const knight: Offset[] = [[-1,-2], [1,-2], [-2,-1], [2,-1], [-2,1], [2,1], [-1,2], [1,2]];

function twice(offsets: readonly Offset[]): Offset[] {
  return offsets.map(([x, y]) => [2*x, 2*y]);
}
function offsets(values: number[][]): Offset[] {
  return values.map(([x, y]) => [x!, y!]);
}
const king = { step: adjacent }, bishop = { slide: diagonals }, rook = { slide: straight };
const gold = { step: [...straight, ...forwardDiagonals] };
const chess: Record<string, Pattern> = {
  king: { ...king, note: "To castle, move the king two squares toward an unmoved rook. Both pieces must be unmoved, with an empty path. The king must start, cross and finish on safe squares." },
  queen: { slide: adjacent }, bishop, rook, knight: { jump: knight },
  pawn: { step: forward, conditional: [[0,-2]], capture: forwardDiagonals,
    note: "Advance into an empty square, or two from the starting rank if both are empty. Capture diagonally. An adjacent pawn that just advanced two squares can be taken en passant on the next move." },
};
const shogi: Record<string, Pattern> = {
  king, gold, bishop, rook, pawn: { step: forward }, lance: { slide: forward },
  knight: { jump: [[-1,-2], [1,-2]] }, silver: { step: [...forward, ...diagonals] },
};
const tori: Record<string, Pattern> = {
  Ph: king, Sw: { step: forward }, Fa: { step: [...forward, ...sideways, ...diagonals] },
  Cr: { step: [...forward, ...back, ...diagonals] },
  Pt: { jump: twice(forward), step: backDiagonals }, Go: { jump: twice([...forwardDiagonals, ...back]) },
  LQ: { step: [[-1,1]], slide: [[0,-1], [1,1]] }, RQ: { step: [[1,1]], slide: [[0,-1], [-1,1]] },
  Ea: { step: [...forward, ...sideways], slide: [...forwardDiagonals, ...back], limited: backDiagonals },
};
const xiangqi: Record<string, Pattern> = {
  rook, cannon: { ...rook, note: "Move along a clear line. To capture, jump over exactly one piece of either side on that line." },
  horse: { landing: knight, note: "Go one point straight, then one diagonally outward. The first point must be empty." },
  elephant: { landing: twice(diagonals), note: "Move two points diagonally. The middle point must be empty. Stay on your side of the river." },
  general: { step: straight, note: "Stay inside your palace. The two generals cannot face each other along an open file." },
  advisor: { step: diagonals, note: "Stay inside your palace." },
  soldier: { step: forward, conditional: sideways, note: "After crossing the river, you can also step one point sideways." },
};

function lionPower(directions: Offset[], fullLion: boolean): Pattern {
  return {
    route: directions,
    jump: fullLion ? [...twice(adjacent), ...knight] : twice(directions),
    note: fullLion
      ? "Take one or two steps in any direction, or jump straight to the outer ring. Each step can capture. The second step can return to the start."
      : "In the marked route direction, take one step, jump two squares, or take two steps. The second step can continue straight or return to the start. Each step can capture.",
  };
}

const chuPromotions: Record<string, string> = chuPromotion;
const tenjikuPromotions: Record<string, string> = tenjikuPromotion;

function chuPattern(face: string | undefined): Pattern | undefined {
  const row = chuPieces.find(entry => entry.face === face);
  if (!row) return;
  const pattern: Pattern = { name: row.english, step: offsets(row.step_offsets), jump: offsets(row.jump_offsets), slide: offsets(row.ray_directions) };
  switch (row.special) {
    case "full_lion": {
      const lion = lionPower(adjacent, true);
      return { ...pattern, ...lion, note: lion.note + " A defended Lion two squares away usually needs an extra capture on the first step. An unpromoted Pawn or Go-between does not count." };
    }
    case "forward_lion": return { ...pattern, ...lionPower(forward, false) };
    case "forward_diagonal_lion": return { ...pattern, ...lionPower(forwardDiagonals, false) };
    default: return pattern;
  }
}

function tenjikuPattern(face: string, muller: boolean): Pattern | undefined {
  const row = tenjikuPieces.find(entry => entry.face === face);
  if (!row) return;
  const pattern: Pattern = {
    name: row.name, step: offsets(row.steps), slide: offsets(row.rays), jump: offsets(row.jumps),
    limited: offsets(row.limited_rays.map(ray => ray.direction)),
  };
  if (face === "FEg" && muller) return { ...pattern, jump: [], route: diagonals,
    note: "You may also take one or two diagonal steps. The second can turn or return to the start. Each step can capture." };
  const area = "Take up to three steps in any direction, turning at each step. A capture ends the route.";
  const ranked = "On a clear line, capture any enemy. To jump for a capture, cross only pieces below your rank. "
    + (muller ? "After a jump, capture any enemy except a King or Crown Prince." : "After a jump, the target must also rank below yours.")
    + " Ranks descend from royals to Great General, Vice General, Rook or Bishop General, then all other pieces.";
  switch (row.special) {
    case "lion": return { ...pattern, ...lionPower(adjacent, true) };
    case "limited_lion_forward": return { ...pattern, ...lionPower(forward, false) };
    case "limited_lion_diagonal": return { ...pattern, ...lionPower(forwardDiagonals, false) };
    case "ranked": return { ...pattern, note: ranked };
    case "ranked_area3": return { ...pattern, route: adjacent, note: area + " " + ranked };
    case "area3": return { ...pattern, route: adjacent, note: area + " At the end, burn adjacent enemies except Fire Demons. "
      + (muller ? "If an adjacent enemy Demon burns this mover, its own burn is cancelled." : "An adjacent enemy Demon burns this mover after its own burn.") };
    case "tetrarch": return { name: row.name, skipSlide: muller ? [...diagonals, ...forward, ...back] : diagonals, jump: twice(sideways),
      conditional: [[-3,0], [3,0]], capture: adjacent,
      note: "Capture an adjacent enemy while staying put. For travel, skip the adjacent square. Sideways, land two away, or three if the second square is empty." };
    default: return pattern;
  }
}

function promotedShogi(kind: string): Pattern | undefined {
  switch (kind) {
    case "rook": return { name: "Dragon", ...rook, step: diagonals };
    case "bishop": return { name: "Horse", ...bishop, step: straight };
    case "pawn": return { name: "Tokin", ...gold, note: "The promoted pawn moves like a gold general." };
    case "lance": case "knight": case "silver":
      return { name: `Promoted ${kind}`, ...gold, note: "This promoted piece moves like a gold general." };
  }
}

export function pieceMovement(snapshot: GameSnapshot, piece: GamePiece): Pattern | undefined {
  switch (snapshot.game) {
    case "chess": return chess[piece.kind];
    case "xiangqi": return xiangqi[piece.kind];
    case "tori": return tori[piece.kind];
    case "shogi":
      return piece.promoted ? promotedShogi(piece.kind) : shogi[piece.kind];
    case "chu": return chuPattern(piece.promoted ? chuPromotions[piece.kind] : piece.kind);
    case "tenjiku": {
      const identity = snapshot.tenjiku.selected.identities.find(item => item.square === piece.square);
      return identity && tenjikuPattern(identity.face, snapshot.profile === rulesProfiles.TenjikuMullerCompletedV1);
    }
  }
}

// A diagram face is display data only. Promotion eligibility on the current move
// belongs to the rules. Look up future forms even when the piece is blocked.
export interface PromotionPreview { face: string; name: string; pattern: Pattern }

export function promotionPreviews(snapshot: GameSnapshot, piece: GamePiece): PromotionPreview[] {
  if (piece.promoted) return [];
  switch (snapshot.game) {
    case "chu": {
      const face = chuPromotions[piece.kind];
      const pattern = chuPattern(face);
      return face && pattern?.name ? [{ face, name: pattern.name, pattern }] : [];
    }
    case "tenjiku": {
      const face = tenjikuPromotions[piece.kind];
      if (!face) return [];
      const pattern = tenjikuPattern(face, snapshot.profile === rulesProfiles.TenjikuMullerCompletedV1);
      return pattern?.name ? [{ face, name: pattern.name, pattern }] : [];
    }
    case "shogi": {
      const pattern = promotedShogi(piece.kind);
      return pattern?.name ? [{ face: piece.kind, name: pattern.name, pattern }] : [];
    }
    case "tori":
      if (piece.kind === "Fa") return [{ face: "Ea", name: "Eagle", pattern: tori.Ea! }];
      if (piece.kind === "Sw") return [{ face: "Go", name: "Goose", pattern: tori.Go! }];
      return [];
    case "chess":
      return piece.kind === "pawn" ? ["queen", "rook", "bishop", "knight"].map(face => ({
        face, name: face.charAt(0).toUpperCase() + face.slice(1), pattern: chess[face]!,
      })) : [];
    case "xiangqi": return [];
  }
}
