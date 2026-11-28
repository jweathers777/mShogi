import type { CompletedActionGeometry, BoardChoice, HandPiece } from "./sessionTypes";
import type { InspectMovement } from "./product/movementInspection";
import type { ReactNode } from "react";

import { type BoardChoiceController, gridNeighbor, useBoardChoiceController } from "./interaction/useBoardChoiceController";

import { BoardFooter, CompletionDialog, pointLabel } from "./BoardControls";
import { CompletedActionCue } from "./CompletedActionCue";
import "./movement-inspection.css";

/** A piece on a grid board: its square, owner key and accessible label. */
export interface GridPiece { square: string; owner: string; kind: string; label: string; text?: string }
interface BoardContent {
  board: ReactNode;
  footer: ReactNode;
  interaction: BoardChoiceController;
}
// All coordinates below are in SVG units for a 100 × 100 square.
const checkered = {
  padding: 20, board: "chess-board", field: { className: "board-border", rx: 8 }, fill: "square-fill",
  focus: { className: "focus-ring" }, inspection: { x: 7, y: 7, width: 86, height: 86, rx: 5 }, captureRadius: 43,
  coordinates: null,
};
const surfaces = {
  checkered,
  large: {
    ...checkered, padding: 40, board: "chess-board outside-coordinates",
    coordinates: { className: "coordinate", bottomInset: 8, rightInset: 20, rankBaseline: 62 },
  },
  shogi: {
    padding: 28, board: "shogi-board", field: { className: "shogi-field", rx: 7 }, fill: "shogi-cell",
    focus: { className: "shogi-focus-ring", rx: 3 }, inspection: { x: 5, y: 5, width: 90, height: 90, rx: 3 }, captureRadius: 46,
    coordinates: { className: "shogi-coordinate", bottomInset: 7, rightInset: 13, rankBaseline: 59 },
  },
};
interface Props<P extends GridPiece> {
  pieces: P[];
  choices: BoardChoice[];
  // Coordinates in display order, bottom owner's view.
  files: string[];
  ranks: string[];
  label: string;
  initialFocus: string;
  bottomOwner: string;
  firstOwner: string;
  contextKey: string;
  disabled: boolean;
  onPlay: (action: string) => void;
  humanOwner?: string | undefined;
  onInspect?: InspectMovement | undefined;
  inspectionDisabled?: boolean;
  completedAction?: CompletedActionGeometry | null;
  // Text glyphs by piece kind; the piece text otherwise.
  glyphs?: Record<string, string>;
  // Piece artwork that replaces the glyph; the controller still owns choices.
  renderPiece?: (piece: P, rotated: boolean) => ReactNode;
  surface?: keyof typeof surfaces;
  handGroups?: HandPiece[][];
  promotion?: boolean;
  // Places the board, its footer and focus handlers; inline by default.
  frame?: (content: BoardContent) => ReactNode;
}
/** Display-order square geometry and interaction for every square board. */
export function Board<P extends GridPiece>({ pieces, choices, files, ranks, label, initialFocus, bottomOwner, firstOwner, contextKey, disabled,
  onPlay, humanOwner, onInspect, inspectionDisabled = disabled, completedAction, glyphs = {}, renderPiece, surface = "checkered", handGroups = [], promotion = false,
  frame = ({ board, footer, interaction }) => <div className="board-wrap" onFocusCapture={interaction.onFocusCapture} onBlurCapture={interaction.onBlurCapture}><div className="board-fit">{board}</div>{footer}</div> }: Props<P>) {
  const squares = ranks.flatMap(rank => files.map(file => `${file}${rank}`));
  const columns = files.length, rows = ranks.length;
  const interaction = useBoardChoiceController({
    contextKey: JSON.stringify([contextKey, files, ranks]),
    choices, origins: [
      ...pieces.map(piece => ({ key: piece.square, label: piece.label, owner: piece.owner, inspectable: true })),
      ...handGroups.flat().map(hand => ({ key: hand.origin, label: hand.label, owner: hand.owner, inspectable: true })),
    ],
    handGroups: handGroups.map(group => group.map(hand => hand.origin)),
    humanOwner, disabled, inspectionDisabled, onInspect, onPlay, initialFocus, boardKeys: squares,
    neighbor: (key, direction) => gridNeighbor(squares, columns, key, direction),
  });
  const { selected, prefix, inspection, inspectionPending, destinations } = interaction;
  const selectedChoices = (inspection?.choices ?? choices).filter(choice => choice.from === selected && prefix.every((step, index) => choice.steps[index] === step));
  const stationarySelection = selectedChoices.length > 0 && selectedChoices.every(choice => choice.tenjiku?.kind === "stationary_capture");
  const shogi = surface === "shogi";
  const style = surfaces[surface];
  const { padding, coordinates } = style;
  const tabStop = squares.includes(interaction.focused) ? interaction.focused : initialFocus;
  const piecesBySquare = new Map(pieces.map(piece => [piece.square, piece]));
  const availableOrigins = new Set(choices.map(choice => choice.from));
  const width = padding * 2 + columns * 100, height = padding * 2 + rows * 100;
  function center(key: string): [number, number] | null {
    const index = squares.indexOf(key);
    if (index < 0) return null;
    return [padding + 50 + index % columns * 100, padding + 50 + Math.floor(index / columns) * 100];
  }
  const board = <>
    <svg className={style.board} viewBox={`0 0 ${width} ${height}`} role="group" aria-label={label}>
      {shogi && <defs><linearGradient id="shogi-wood" x1="0" x2="1"><stop stopColor="#e4c38d" /><stop offset="0.5" stopColor="#ebd09d" /><stop offset="1" stopColor="#dfbc82" /></linearGradient></defs>}
      <rect width={width} height={height} {...style.field} />
      {squares.map((square, index) => {
        const piece = piecesBySquare.get(square);
        const row = Math.floor(index / columns), column = index % columns;
        const target = destinations.includes(square);
        const actionable = target && !inspection;
        const cellClass = shogi ? "shogi-square" : (row + column) % 2 === 0 ? "square light" : "square dark";
        return <g key={square} data-square={square} ref={node => interaction.register(square, node)} transform={`translate(${padding + column * 100}, ${padding + row * 100})`}
          role="button" tabIndex={tabStop === square ? 0 : -1}
          aria-label={pointLabel(square, piece, interaction)} aria-pressed={selected === square} aria-disabled={interaction.interactionDisabled}
          className={`${cellClass}${selected === square && !inspection && !inspectionPending ? " selected" : ""}${actionable ? " target" : ""}${!disabled && availableOrigins.has(square) ? " available" : ""}`}
          onFocus={() => interaction.onFocus(square)} onClick={() => interaction.select(square)} onKeyDown={event => interaction.keyDown(event, square)}>
          {shogi && piece && <title>{piece.label}</title>}
          <rect width="100" height="100" className={style.fill} />
          {shogi && <rect className="shogi-selection-ring" x="5" y="5" width="90" height="90" rx="3" />}
          {piece && (renderPiece ? renderPiece(piece, piece.owner !== bottomOwner)
            : <text x="50" y="74" textAnchor="middle" data-owner={piece.owner} className={`piece ${piece.owner === firstOwner ? "first-owner" : "second-owner"}`} aria-hidden="true">{glyphs[piece.kind] ?? piece.text ?? "?"}</text>)}
          {actionable && (shogi
            ? <g className="shogi-destination" aria-hidden="true" pointerEvents="none"><path d="M9 28V9H28 M72 9H91V28 M91 72V91H72 M28 91H9V72" />{!piece && <circle cx="50" cy="50" r="9" />}</g>
            : <circle cx="50" cy="50" r={piece ? 40 : 12} className={piece ? "capture-marker" : "move-marker"} aria-hidden="true" pointerEvents="none" />)}
          {inspection?.origin === square && <rect className="inspection-origin-ring" {...style.inspection} aria-hidden="true" />}
          {target && inspection && <circle cx="50" cy="50" r={piece ? style.captureRadius : 19} className="inspection-marker" aria-hidden="true" />}
          {!coordinates && column === 0 && <text x="7" y="20" className="coordinate" aria-hidden="true">{ranks[row]}</text>}
          {!coordinates && row === rows - 1 && <text x="82" y="93" className="coordinate" aria-hidden="true">{files[column]}</text>}
          <rect x="3" y="3" width="94" height="94" {...style.focus} />
        </g>;
      })}
      {coordinates && <g className="coordinate-frame" aria-hidden="true" pointerEvents="none">
        {files.map((file, index) => <text key={`file-${index}`} className={coordinates.className} data-coordinate-axis="file" x={padding + index * 100 + 50} y={height - coordinates.bottomInset} textAnchor="middle">{file}</text>)}
        {ranks.map((rank, index) => <text key={`rank-${index}`} className={coordinates.className} data-coordinate-axis="rank" x={width - coordinates.rightInset} y={padding + index * 100 + coordinates.rankBaseline} textAnchor="middle">{rank}</text>)}
      </g>}
      {!shogi && selected && prefix.length > 0 && !inspection && !stationarySelection && <g className="selected-route" aria-hidden="true" pointerEvents="none" data-selected-route={[selected, ...prefix].join(">")}>
        <polyline points={[selected, ...prefix].map(key => center(key)?.join(",")).join(" ")} />
        {prefix.map((key, index) => { const [x, y] = center(key)!; return <g key={index} transform={`translate(${x + 34} ${y - 34})`}><circle r="14" /><text textAnchor="middle" y="5">{index + 1}</text></g>; })}
      </g>}
      <CompletedActionCue action={completedAction} center={center} />
    </svg>
    <CompletionDialog interaction={interaction} promotion={promotion} />
  </>;
  return frame({ board, footer: <BoardFooter interaction={interaction} disabled={disabled} />, interaction });
}
