// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { pieces as chuFaces, promotion as chuPromotion } from "../../../docs/m4/chu/profile.json";
import { pieces as tenjikuFaces, promotion as tenjikuPromotion } from "../../../docs/m4/tenjiku/profile.json";
import type { ChuSnapshot, GamePiece, GameSnapshot, MovementInspection, TenjikuSnapshot, XiangqiSnapshot } from "../sessionTypes";
import { oriented } from "../testing/snapshots";
import { square } from "../testing/helpers";
import { rulesProfiles } from "../wire.generated";
import chessPromotion from "../__fixtures__/shared-chess-promotion.json";
import chess from "../__fixtures__/shared-chess-standard.json";
import shogi from "../__fixtures__/shared-shogi-standard.json";
import xiangqi from "../__fixtures__/shared-xiangqi-standard.json";
import tori from "../__fixtures__/shared-tori-contract.json";
import chu from "../__fixtures__/shared-chu-royals.json";
import chuInspection from "../__fixtures__/shared-chu-inspection.json";
import tenjikuCompound from "../__fixtures__/shared-tenjiku-adams-compound.json";
import tenjiku from "../__fixtures__/shared-tenjiku-adams-all-faces.json";
import { pieceMovement, promotionPreviews } from "./pieceMovement";
import { SquareBoard } from "./SquareBoard";
import { XiangqiBoard } from "./XiangqiBoard";

afterEach(cleanup);

it("teaches a boxed-in Chu opening lance without any inspection destinations and rotates with the board", async () => {
  const snapshot = chu as unknown as ChuSnapshot;
  const owner = snapshot.sides.find(side => side.id.side === "sente")!;
  // The actual 12l start has a friendly reverse chariot at 12k, directly ahead.
  const lance = { kind: "L", square: "12l", owner: owner.key, promoted: false, text: "L", label: "12l, Sente Lance" };
  const blocker = { ...lance, kind: "RC", square: "12k", text: "RC", label: "12k, Sente ReverseChariot" };
  const position: ChuSnapshot = { ...snapshot, choices: [], pieces: [lance, blocker], chu: { ...snapshot.chu,
    selected: { ...snapshot.chu.selected, identities: [
      { square: "12l", face: "Lance", piece: { side: "sente", base: "L", promoted: false } },
      { square: "12k", face: "ReverseChariot", piece: { side: "sente", base: "RC", promoted: false } },
    ] } } };
  const response = { ...chuInspection, origin: "12l", label: "Sente Lance", choices: [] } as unknown as MovementInspection;
  const props = { disabled: false, onPlay: vi.fn(), onInspect: vi.fn().mockResolvedValue(response) };
  const { rerender, container } = render(<SquareBoard snapshot={position} {...props} />);
  fireEvent.keyDown(square("12l"), { key: "Enter" });
  expect(await screen.findByText("Inspecting Sente Lance · Esc clears")).toBeTruthy();
  expect(within(screen.getByRole("region", { name: "Lance" })).getByRole("img", { name: /Slide until blocked: up/ })).toBeTruthy();
  const flip = screen.getByRole("button", { name: "Preview promotion to White horse", description: /Lance movement pattern.*Slide until blocked: up/ });
  fireEvent.click(flip.querySelector("svg")!);
  const promoted = screen.getByRole("region", { name: "White horse" });
  expect(within(promoted).getByRole("img").getAttribute("aria-label")).toMatch(/up and left/);
  expect(promoted.querySelector(".piece-tile.promoted")?.textContent).toBe("白駒");
  expect(square("12l").querySelector(".piece-tile")?.textContent).toBe("香車");
  expect(screen.getByText("Inspecting Sente Lance · Esc clears")).toBeTruthy();
  expect(container.querySelector(".inspection-marker,.move-marker")).toBeNull();
  fireEvent.click(within(promoted).getByRole("button", { name: "Back to Lance movement", description: /White horse movement pattern.*up and left/ }));
  expect(screen.getByRole("region", { name: "Lance" })).toBeTruthy();
  rerender(<SquareBoard snapshot={oriented(position, "gote")} {...props} />);
  expect(screen.queryByRole("region", { name: "Lance" })).toBeNull();
  fireEvent.click(square("12l"));
  expect(await screen.findByText("Inspecting Sente Lance · Esc clears")).toBeTruthy();
  expect(screen.getByRole("img", { name: /Lance movement pattern.*Slide until blocked: down/ })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Preview promotion to White horse" }));
  expect(screen.getByRole("img", { name: /White horse movement pattern.*down and right/ })).toBeTruthy();
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Back to Lance movement" }));
  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  expect(document.activeElement).toBe(square("12l"));
  expect(screen.queryByRole("region", { name: "White horse" })).toBeNull();
  expect(screen.queryByRole("region", { name: "Lance" })).toBeNull();
  expect(props.onPlay).not.toHaveBeenCalled();
});

it("follows playable selections on the intersection board and clears after a move", () => {
  const snapshot = xiangqi as unknown as XiangqiSnapshot;
  const play = vi.fn();
  render(<XiangqiBoard snapshot={snapshot} disabled={false} onPlay={play} />);
  fireEvent.click(square("b0"));
  expect(within(screen.getByRole("region", { name: "Horse" })).getByText(/first point must be empty/)).toBeTruthy();
  fireEvent.click(square("b2"));
  expect(screen.queryByRole("region", { name: "Horse" })).toBeNull();
  expect(within(screen.getByRole("region", { name: "Cannon" })).getByText(/exactly one piece/)).toBeTruthy();
  const choice = snapshot.choices.find(c => c.from === "b2")!;
  fireEvent.click(square(choice.steps[0]!));
  expect(play).toHaveBeenCalledExactlyOnceWith(choice.action);
  expect(screen.queryByRole("region", { name: "Cannon" })).toBeNull();
});

it("covers every current face including promoted identities and the two Tenjiku profiles", () => {
  const promotions: Record<string, string> = chuPromotion;
  const chuSnapshot = chu as unknown as ChuSnapshot;
  for (const { face, english } of chuFaces) {
    const base = Object.keys(promotions).find(kind => promotions[kind] === face);
    const piece = { ...chuSnapshot.pieces[0]!, kind: base ?? face, promoted: base !== undefined };
    expect(pieceMovement(chuSnapshot, piece)?.name).toBe(english);
  }
  for (const profile of [rulesProfiles.TenjikuAdamsModernV1, rulesProfiles.TenjikuMullerCompletedV1]) {
    const snapshot = { ...tenjiku, profile } as unknown as TenjikuSnapshot;
    for (const piece of snapshot.pieces) {
      const face = snapshot.tenjiku.selected.identities.find(item => item.square === piece.square)!.face;
      expect(pieceMovement(snapshot, piece)?.name).toBe(tenjikuFaces.find(item => item.face === face)!.name);
    }
    const guide = (face: string) => {
      const square = snapshot.tenjiku.selected.identities.find(item => item.face === face)!.square;
      return pieceMovement(snapshot, snapshot.pieces.find(item => item.square === square)!)!;
    };
    const muller = profile === rulesProfiles.TenjikuMullerCompletedV1;
    expect(guide("FEg").jump).toHaveLength(muller ? 0 : 4);
    expect(guide("FEg").route ?? []).toHaveLength(muller ? 4 : 0);
    expect(guide("HT").skipSlide).toHaveLength(muller ? 6 : 4);
    expect(guide("FiD").note).toContain(muller ? "cancelled" : "after its own burn");
    expect(guide("VGn").note).toContain(muller ? "except a King" : "target must also rank below");
    expect(guide("LHk").jump).toHaveLength(16);
    expect(guide("LHk").route).toHaveLength(8);
  }
});

it("distinguishes capture directions, jumps, blocked landings and promoted movement", () => {
  const pattern = (fixture: unknown, kind: string, promoted = false) => {
    const snapshot = fixture as GameSnapshot;
    const piece: GamePiece = { ...snapshot.pieces.find(item => item.kind === kind)!, kind, promoted };
    return pieceMovement(snapshot, piece)!;
  };
  for (const fixture of [chess, shogi, tori, xiangqi]) {
    const snapshot = fixture as unknown as GameSnapshot;
    for (const piece of snapshot.pieces) expect(pieceMovement(snapshot, piece)).toBeDefined();
  }
  expect(pattern(chess, "pawn").capture).toEqual([[-1,-1], [1,-1]]);
  expect(pattern(chess, "knight").jump).toHaveLength(8);
  expect(pattern(shogi, "pawn", true).step).toEqual(pattern(shogi, "gold").step);
  expect(pattern(shogi, "bishop", true).step).toHaveLength(4);
  expect(pattern(tori, "LQ").slide).toContainEqual([1,1]);
  expect(pattern(tori, "RQ").slide).toContainEqual([-1,1]);
  expect(pattern(tori, "Ea").limited).toEqual([[-1,1], [1,1]]);
  expect(pattern(xiangqi, "horse").jump).toBeUndefined();
  expect(pattern(xiangqi, "horse").landing).toHaveLength(8);
});


it("offers the promotion table for each base exactly once and never promotes Xiangqi pieces", () => {
  for (const [fixture, table, faces] of [[chu, chuPromotion, chuFaces], [tenjiku, tenjikuPromotion, tenjikuFaces]] as const) {
    const snapshot = fixture as unknown as GameSnapshot;
    for (const row of faces) {
      const piece = { ...snapshot.pieces[0]!, kind: row.face, promoted: false };
      const target = (table as Record<string, string>)[row.face];
      expect(promotionPreviews(snapshot, piece).map(option => option.face)).toEqual(target ? [target] : []);
      expect(promotionPreviews(snapshot, { ...piece, promoted: true })).toEqual([]);
    }
  }
  for (const [fixture, expected] of [[shogi, { pawn:"Tokin", lance:"Promoted lance", knight:"Promoted knight",
    silver:"Promoted silver", rook:"Dragon", bishop:"Horse" }], [tori, { Fa:"Eagle", Sw:"Goose" }], [xiangqi, {}]] as const) {
    const snapshot = fixture as unknown as GameSnapshot;
    for (const piece of snapshot.pieces) {
      const name = (expected as Record<string,string>)[piece.kind];
      expect(promotionPreviews(snapshot, piece).map(option => option.name)).toEqual(name ? [name] : []);
      expect(promotionPreviews(snapshot, { ...piece, promoted: true })).toEqual([]);
    }
  }
});

it("previews the selected Tenjiku profile’s Free Eagle movement", () => {
  for (const profile of [rulesProfiles.TenjikuAdamsModernV1, rulesProfiles.TenjikuMullerCompletedV1]) {
    const snapshot = { ...tenjiku, profile } as unknown as TenjikuSnapshot;
    const king = snapshot.pieces.find(piece => piece.kind === "FK" && !piece.promoted)!;
    const target = promotionPreviews(snapshot, king)[0]!;
    expect(target.face).toBe("FEg");
    expect(target.name).toBe("Free Eagle");
    if (profile === rulesProfiles.TenjikuMullerCompletedV1) {
      expect(target.pattern.route).toHaveLength(4);
      expect(target.pattern.jump).toHaveLength(0);
      expect(target.pattern.note).toContain("Each step can capture");
    } else {
      expect(target.pattern.jump).toHaveLength(4);
      expect(target.pattern.route).toBeUndefined();
    }
  }
});

it("lets a Chess pawn preview all four choices independently of real promotion", () => {
  const snapshot = chessPromotion as unknown as Extract<GameSnapshot, {game: "chess"}>;
  const choices = snapshot.choices.filter(item => item.completion);
  const pawn = choices[0]!.from, destination = choices[0]!.steps[0]!;
  const play = vi.fn();
  render(<SquareBoard snapshot={snapshot} disabled={false} onPlay={play} />);
  fireEvent.click(square(pawn));
  const select = screen.getByRole("combobox", { name:"Preview promotion" });
  expect([...select.querySelectorAll("option")].map(item => item.textContent)).toEqual(["Queen", "Rook", "Bishop", "Knight"]);
  for (const [index, name, glyph] of [[0,"Queen","♛"], [1,"Rook","♜"], [2,"Bishop","♝"], [3,"Knight","♞"]] as const) {
    fireEvent.change(select, {target:{value:String(index)}});
    const card = screen.getByRole("region", {name});
    expect(card.querySelector(".movement-origin-glyph")?.textContent).toBe(glyph);
    expect(square(destination).getAttribute("aria-label")).toContain("legal destination");
  }
  expect(play).not.toHaveBeenCalled();
  fireEvent.click(square(destination));
  expect(screen.queryByText("Promotion preview")).toBeNull();
  const dialog = screen.getByRole("dialog");
  expect(within(dialog).getByRole("button", {name:/knight/i})).toBeTruthy();
  fireEvent.click(within(dialog).getByRole("button", { name:/cancel/i }));
  expect(play).not.toHaveBeenCalled();
  fireEvent.click(square(pawn));
  expect(screen.getByRole("region", {name:"Pawn"})).toBeTruthy();
  expect((screen.getByRole("combobox") as HTMLSelectElement).value).toBe("0");
});


it("preserves a partial Lion route while previewing its promotion, then submits the selected route", () => {
  const snapshot = tenjikuCompound as unknown as TenjikuSnapshot;
  const route = snapshot.choices.find(c => c.from === "8h" && c.steps.join(",") === "7g,6f")!;
  const play = vi.fn();
  const {container} = render(<SquareBoard snapshot={snapshot} disabled={false} onPlay={play} />);
  fireEvent.click(square(route.from));
  fireEvent.click(square(route.steps[0]!));
  const help = container.querySelector(".route-selection")!.textContent;
  const marks = [...container.querySelectorAll(".move-marker,.capture-marker")];
  fireEvent.click(screen.getByRole("button", {name:"Preview promotion to Lion Hawk"}));
  const preview = screen.getByRole("region", {name:"Lion Hawk"});
  expect(preview.querySelector(".piece-tile.promoted")?.textContent).toBe("獅鷹");
  expect(square("8h").querySelector(".piece-tile")?.getAttribute("data-face")).toBe("Ln");
  expect(container.querySelector(".route-selection")!.textContent).toBe(help);
  expect([...container.querySelectorAll(".move-marker,.capture-marker")]).toEqual(marks);
  expect(play).not.toHaveBeenCalled();
  fireEvent.click(square(route.steps[1]!));
  expect(play).toHaveBeenCalledExactlyOnceWith(route.action);
  expect(screen.queryByRole("region", {name:"Lion Hawk"})).toBeNull();
});
