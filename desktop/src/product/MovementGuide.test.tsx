// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { pieces as chuFaces, promotion as chuPromotion } from "../../../docs/m4/chu/profile.json";
import { pieces as tenjikuFaces } from "../../../docs/m4/tenjiku/profile.json";
import type { ChuSnapshot, GamePiece, GameSnapshot, MovementInspection, TenjikuSnapshot, XiangqiSnapshot } from "../sessionTypes";
import { oriented } from "../testing/snapshots";
import { square } from "../testing/helpers";
import { rulesProfiles } from "../wire.generated";
import chess from "../__fixtures__/shared-chess-standard.json";
import shogi from "../__fixtures__/shared-shogi-standard.json";
import xiangqi from "../__fixtures__/shared-xiangqi-standard.json";
import tori from "../__fixtures__/shared-tori-contract.json";
import chu from "../__fixtures__/shared-chu-royals.json";
import chuInspection from "../__fixtures__/shared-chu-inspection.json";
import tenjiku from "../__fixtures__/shared-tenjiku-adams-all-faces.json";
import { pieceMovement } from "./pieceMovement";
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
  expect(container.querySelector(".inspection-marker,.move-marker")).toBeNull();
  rerender(<SquareBoard snapshot={oriented(position, "gote")} {...props} />);
  expect(screen.queryByRole("region", { name: "Lance" })).toBeNull();
  fireEvent.click(square("12l"));
  expect(await screen.findByText("Inspecting Sente Lance · Esc clears")).toBeTruthy();
  expect(screen.getByRole("img", { name: /Lance movement pattern.*Slide until blocked: down/ })).toBeTruthy();
  fireEvent.keyDown(square("12l"), { key: "Escape" });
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
