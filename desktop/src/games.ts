import { rulesProfiles } from "./wire.generated";
import type { GameKind, RulesProfile, TaggedSide, TenjikuProfile } from "./wire.generated";
export type { GameKind, RulesProfile, TenjikuProfile } from "./wire.generated";
export type GameSide<K extends GameKind> = Extract<TaggedSide, { game_kind: K }>["side"];

const white = { side: "white", label: "White" } as const;
const black = { side: "black", label: "Black" } as const;
const red = { side: "red", label: "Red" } as const;
const shogiSides = [{ side: "sente", label: "Sente" }, { side: "gote", label: "Gote" }] as const;

export const tenjikuProfiles = [
  { id: rulesProfiles.TenjikuAdamsModernV1, label: "Adams 1999 Modern" },
  { id: rulesProfiles.TenjikuMullerCompletedV1, label: "Muller Completed" },
] as const satisfies ReadonlyArray<{ id: TenjikuProfile; label: string }>;

export const games = {
  chess: { name: "Chess", sides: [white, black], profile: rulesProfiles.ChessMatchV1 },
  shogi: { name: "Shogi", sides: shogiSides, profile: rulesProfiles.ShogiCsa36V1 },
  xiangqi: { name: "Xiangqi", sides: [red, black], profile: rulesProfiles.XiangqiWxf2018V1 },
  tori: { name: "Tori Shogi", sides: shogiSides, profile: rulesProfiles.ToriModernV1 },
  chu: { name: "Chu Shogi", header: "CHU", sides: shogiSides, profile: rulesProfiles.ChuJcsa2019V1 },
  tenjiku: { name: "Tenjiku Shogi", header: "TENJIKU", sides: shogiSides, profile: tenjikuProfiles[0].id },
} as const satisfies {
  [K in GameKind]: { name: string; header?: string; sides: ReadonlyArray<{ side: GameSide<K>; label: string }>; profile: RulesProfile }
};

export function gameHeader(kind: GameKind): string {
  const game = games[kind];
  return "header" in game ? game.header : game.name.toUpperCase();
}

export function sideLabel<K extends GameKind>(game: K, side: GameSide<K>): string {
  return games[game].sides.find(entry => entry.side === side)!.label;
}
