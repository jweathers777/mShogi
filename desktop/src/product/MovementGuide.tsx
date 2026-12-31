import { createContext, useContext, useId, useLayoutEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import type { GamePiece, GameSnapshot } from "../sessionTypes";
import { bottomSide } from "../sessionState";
import { markLabels, pieceMovement, promotionPreviews, type Mark, type Offset, type PromotionPreview } from "./pieceMovement";
import "./movement-guide.css";

// A physical slot only. The choice controller still owns the selected square.
export const MovementGuideSlot = createContext<HTMLDivElement | null>(null);

function SymbolMark({ kind }: { kind: Mark }) {
  switch (kind) {
    case "step": return <circle r=".15" fill="currentColor" />;
    case "jump": return <path d="M0 -.23 .23 0 0 .23 -.23 0Z" />;
    case "route": return <rect x="-.18" y="-.18" width=".36" height=".36" rx=".055" />;
    case "landing": return <circle r=".18" />;
    case "conditional": return <path d="m0 -.22 .21 .38h-.42Z" />;
    case "capture": return <path d="m-.15 -.15 .3 .3m0 -.3-.3 .3" />;
    case "slide": case "skipSlide": return <path d="M-.37 0h.69M.08 -.21 .32 0 .08 .21" />;
    case "limited": return <path d="M-.37 0h.64m0 -.19v.38" />;
  }
}
function markAt(kind: Mark, x: number, y: number, radius: number) {
  if (kind === "slide" || kind === "limited" || kind === "skipSlide") {
    const length = kind === "limited" ? 2 : radius + .36;
    const end = length * Math.hypot(x, y), start = kind === "skipSlide" ? 1.65 * Math.hypot(x,y) : .42;
    return <g transform={`rotate(${Math.atan2(y, x) * 180/Math.PI})`}>
      <path d={`M${start} 0H${end}`} />
      <path d={kind === "limited" ? `M${end} -.16v.32` : `M${end-.22} -.16L${end} 0l-.22 .16`} />
    </g>;
  }
  return <g transform={`translate(${x} ${y})`}><SymbolMark kind={kind} /></g>;
}
function offsetDescription(kind: Mark, [x, y]: Offset) {
  if (kind === "slide" || kind === "skipSlide" || kind === "limited") {
    const vertical = y === 0 ? "" : y < 0 ? "up" : "down";
    const horizontal = x === 0 ? "" : x < 0 ? "left" : "right";
    return [vertical, horizontal].filter(Boolean).join(" and ");
  }
  return [x && `${Math.abs(x)} ${x > 0 ? "right" : "left"}`, y && `${Math.abs(y)} ${y > 0 ? "down" : "up"}`].filter(Boolean).join(" and ");
}

interface GuideProps {
  snapshot: GameSnapshot;
  onCancel: () => void;
  renderPiece: (piece: GamePiece, rotated: boolean, preview?: PromotionPreview) => ReactNode;
}

export function MovementGuide({ selected, ...props }: GuideProps & { selected: string | null }) {
  const slot = useContext(MovementGuideSlot);
  const piece = props.snapshot.pieces.find(item => item.square === selected);
  useLayoutEffect(() => {
    // Show a new selection even when the player previously scrolled to Moves.
    if (piece && slot?.parentElement) slot.parentElement.scrollTop = 0;
  }, [piece?.square, slot]);
  if (!piece) return null;
  const card = <GuideCard key={piece.square} {...props} piece={piece} />;
  return slot ? createPortal(card, slot) : card;
}

function GuideCard({ snapshot, piece, renderPiece, onCancel }: GuideProps & { piece: GamePiece }) {
  const title = useId(), grid = useId(), descriptionId = useId();
  const [flipped, setFlipped] = useState(false);
  const [choice, setChoice] = useState(0);
  const current = pieceMovement(snapshot, piece);
  if (!current) return null;
  const promotions = promotionPreviews(snapshot, piece);
  const target = promotions[choice];
  const preview = flipped ? target : undefined;
  const pattern = preview?.pattern ?? current;
  const side = snapshot.sides.find(item => item.key === piece.owner)!;
  const rotated = side.key !== bottomSide(snapshot).key;
  const direction = rotated ? -1 : 1;
  const marks = (Object.keys(markLabels) as Mark[]).filter(kind => pattern[kind]?.length);
  // Paint line moves first so jump/route symbols stay readable on a shared ray.
  const lines: Mark[] = ["slide", "limited", "skipSlide"];
  const drawOrder = [...marks.filter(kind => lines.includes(kind)), ...marks.filter(kind => !lines.includes(kind))];
  const radius = Math.max(1, ...marks.flatMap(kind => pattern[kind]!.map(([x,y]) =>
    lines.includes(kind) ? 2 : Math.max(Math.abs(x), Math.abs(y)))));
  const span = 2*radius + 1;
  // The snapshot's accessible label also identifies promoted Tori and Shogi pieces.
  const label = piece.label.replace(`${piece.square}, ${side.label} `, "");
  const currentName = current.name ?? label.charAt(0).toUpperCase() + label.slice(1);
  const name = preview?.name ?? currentName;
  const description = `${name} movement pattern. ` + marks.map(kind =>
    `${markLabels[kind]}: ${pattern[kind]!.map(([x,y]) => offsetDescription(kind, [x*direction, y*direction])).join(", ")}.`).join(" ");
  const diagram = (
    <svg className="movement-diagram" role="img" aria-label={description}
      viewBox={`${-span/2} ${-span/2} ${span} ${span}`}>
      <defs><pattern id={grid} x="-.5" y="-.5" width="1" height="1" patternUnits="userSpaceOnUse">
        <path d="M0 1V0H1" fill="none" stroke="#ad9374" strokeWidth=".044" /></pattern></defs>
      <rect x={-span/2} y={-span/2} width={span} height={span} fill={`url(#${grid})`} />
      <g transform={rotated ? "rotate(180)" : undefined} className="movement-marks">
        {drawOrder.map(kind => <g key={kind} data-mark={kind}>
          {pattern[kind]!.map(([x,y]) => <g key={`${x},${y}`}>{markAt(kind, x, y, radius)}</g>)}
        </g>)}
      </g>
      <g transform="translate(-.46 -.46) scale(.0092)">{renderPiece(piece, rotated, preview)}</g>
    </svg>
  );
  return <section className="shell-card movement-guide" aria-labelledby={title} onKeyDown={event => {
    if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); onCancel(); }
  }}>
    <p className="movement-heading">{preview ? "Promotion preview" : "Piece movement"}</p>
    <h2 id={title} aria-live="polite">{name}</h2>
    <p className="movement-position">{side.label} · {piece.square} <span>Forward {rotated ? "↓" : "↑"}</span></p>
    <div className="movement-body">
      {target ? <button className="movement-flip" type="button" aria-describedby={descriptionId}
        aria-label={preview ? `Back to ${currentName} movement` : `Preview promotion to ${target.name}`}
        onClick={event => {
          // WebKit can leave focus on the document body after a pointer click.
          event.currentTarget.focus({ preventScroll: true });
          setFlipped(!flipped);
        }}>
        {diagram}<span className="movement-flip-caption"><span aria-hidden="true">⇄</span>
          <span>{preview ? "Back to" : "Promotes to"}<strong>{preview ? currentName : target.name}</strong></span></span>
      </button> : diagram}
      <ul aria-label="Diagram symbols">{marks.map(kind => <li key={kind}>
        <svg viewBox="-.5 -.5 1 1" aria-hidden="true" className="movement-key"><SymbolMark kind={kind} /></svg>
        {markLabels[kind]}</li>)}</ul>
    </div>
    {target && <span hidden id={descriptionId}>{description}</span>}
    {promotions.length > 1 && <label className="movement-choices">Preview promotion
      <select value={choice} onChange={event => {
        setChoice(Number(event.currentTarget.value));
        setFlipped(true);
      }}>
        {promotions.map((option, index) => <option key={option.face} value={index}>{option.name}</option>)}
      </select>
    </label>}
    {pattern.note && <p className="movement-note">{pattern.note}</p>}
  </section>;
}
