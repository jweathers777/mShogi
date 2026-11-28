import type { HandPiece, Side } from "../sessionTypes";
import type { BoardChoiceController } from "../interaction/useBoardChoiceController";
import type { ReactNode } from "react";

export function HandTray({ side, hands, renderPiece, interaction }: {
  side: Side; hands: HandPiece[]; renderPiece: (hand: HandPiece) => ReactNode; interaction: BoardChoiceController;
}) {
  const { selected, inspection, inspectionPending } = interaction;
  return <div className="shogi-hand" role="group" aria-label={`${side.label} pieces in hand`}>
    {!hands.length && <span className="empty-hand">No pieces in hand</span>}
    {hands.map(hand => {
      const pressed = selected === hand.origin;
      const status = inspection ? `, Inspecting ${inspection.label}` : inspectionPending ? ", loading movement inspection" : ", selected for drop";
      const selectionClass = inspection ? " inspecting" : inspectionPending ? "" : " selected";
      return <button key={hand.origin} ref={node => interaction.register(hand.origin, node)}
        className={`hand-piece${pressed ? selectionClass : ""}`} title={hand.label}
        data-hand={hand.kind} data-hand-piece={hand.kind} data-owner={side.id.side}
        disabled={interaction.interactionDisabled || !interaction.canInteractOrigin(hand.origin)}
        aria-label={hand.label + (pressed ? status : "")} aria-pressed={pressed}
        onFocus={() => interaction.onFocus(hand.origin)} onClick={() => interaction.select(hand.origin)}
        onKeyDown={event => interaction.keyDown(event, hand.origin)}>
        <svg viewBox="0 0 100 100" aria-hidden="true">{renderPiece(hand)}</svg>
        <span className="hand-count">{hand.count}</span>
      </button>;
    })}
  </div>;
}
