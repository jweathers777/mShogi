import type { CompletedActionGeometry, GamePiece, GameSnapshot, HandPiece, Side, XiangqiSnapshot } from "../sessionTypes";
import type { InspectMovement } from "./movementInspection";
import { Board } from "../Board";
import { bottomSide } from "../sessionState";
import type { PromotionPreview } from "./pieceMovement";
import { MovementGuide } from "./MovementGuide";
import { GameFrame } from "./GameFrame";
import { HandTray } from "./HandTray";
import { chuFaceNames, Piece } from "./Piece";

import "./large-board.css";

const chessGlyphs: Record<string, string> = { king: "♚", queen: "♛", rook: "♜", bishop: "♝", knight: "♞", pawn: "♟" };

export function SquareBoard({ snapshot, disabled, onPlay, onInspect, inspectionDisabled = disabled, completedAction = null }: {
  snapshot: Exclude<GameSnapshot, XiangqiSnapshot>; disabled: boolean; onPlay: (action: string) => void;
  onInspect?: InspectMovement | undefined; inspectionDisabled?: boolean; completedAction?: CompletedActionGeometry | null;
}) {
  const bottom = bottomSide(snapshot);
  const top = snapshot.sides.find(side => side.key !== bottom.key)!;
  const orientation = snapshot.orientations.find(o => o.side.key === bottom.key)!;
  const firstOwner = snapshot.sides.find(side => side.first_mover)!.key;
  const game = snapshot.game;
  const hasTrays = game === "shogi" || game === "tori";
  const surface = hasTrays ? "shogi" : game === "chess" ? "checkered" : "large";
  const hands = (owner: string) => snapshot.hands.filter(hand => hand.owner === owner && hand.count > 0);
  const topHand = hands(top.key), bottomHand = hands(bottom.key);
  const identities = game === "chu" ? snapshot.chu.selected.identities : game === "tenjiku" ? snapshot.tenjiku.selected.identities : [];

  function renderTile(piece: GamePiece, rotated: boolean, preview?: PromotionPreview) {
    const face = preview?.face ?? piece.kind;
    const promoted = preview !== undefined || piece.promoted;
    if (game === "chess") return <text className={`piece movement-origin-glyph ${piece.owner === firstOwner ? "first-owner" : "second-owner"}`} x="50" y="79" textAnchor="middle">{chessGlyphs[face]}</text>;
    if (game === "shogi" || game === "tori") {
      return <g transform="translate(5 3) scale(.9)"><Piece game={game} face={face} promoted={promoted} rotated={rotated} first={piece.owner === firstOwner} /></g>;
    }
    if (game === "chu" || game === "tenjiku") {
      const identity = identities.find(identity => identity.square === piece.square);
      if (!identity) return null;
      const previewFace = preview && (game === "chu" ? chuFaceNames[preview.face] : preview.face);
      return <Piece game={game} face={previewFace ?? identity.face} base={identity.piece.base}
        promoted={preview !== undefined || identity.piece.promoted} rotated={rotated} />;
    }
  }

  return <Board pieces={snapshot.pieces} choices={snapshot.choices} files={orientation.files} ranks={orientation.ranks}
    label={`${snapshot.board.label}, ${orientation.side.label} at bottom`} initialFocus={snapshot.board.initial_focus}
    bottomOwner={bottom.key} firstOwner={firstOwner} contextKey={JSON.stringify([game, snapshot.profile, snapshot.edition, snapshot.token, bottom.key])}
    humanOwner={snapshot.local_actor.key} disabled={disabled || !snapshot.capabilities.board_action} inspectionDisabled={inspectionDisabled}
    onInspect={onInspect} onPlay={onPlay} completedAction={completedAction} promotion={hasTrays || game === "chess"} surface={surface}
    handGroups={hasTrays ? [topHand, bottomHand] : []}
    {...(game === "chess" ? { glyphs: chessGlyphs } : { renderPiece: renderTile })}
    frame={({ board, footer, interaction }) => {
      function tray(side: Side, hand: HandPiece[]) {
        return hasTrays && <HandTray side={side} hands={hand} interaction={interaction}
          renderPiece={piece => <Piece game={game} face={piece.kind} first={side.first_mover} rotated={side.key !== bottom.key} />} />;
      }
      let framed = <div className="board-wrap"><div className="board-fit">{board}</div></div>;
      if (surface === "shogi") framed = <div className={`shogi-board-frame${game === "tori" ? " tori-board-frame" : ""}`}>{board}</div>;
      if (surface === "large") framed = <div className={`large-board-frame ${game}-board-frame`}>{framed}</div>;
      return <GameFrame snapshot={snapshot} help={footer} movementGuide={<MovementGuide snapshot={snapshot} selected={interaction.completions.length ? null : interaction.selected} onCancel={interaction.cancel} renderPiece={renderTile} />} onFocusCapture={interaction.onFocusCapture} onBlurCapture={interaction.onBlurCapture}
        className={hasTrays ? `shogi-stage${game === "tori" ? " tori-stage" : ""}` : ""}
        board={framed} upperContent={tray(top, topHand)} lowerContent={tray(bottom, bottomHand)} />;
    }} />;
}
