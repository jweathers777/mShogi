# Human console board presentation

The `show` command prints a compact board in each game. Chess, Standard
Shogi and Xiangqi distinguish sides by letter case. Tori, Chu and Tenjiku use
side prefixes for their multi-character piece codes. Game adapters own
piece and side identities and complete actions.

| Game | Uppercase | Lowercase | Cell format |
| --- | --- | --- | --- |
| Chess | White | Black | One piece letter or dot, separated by spaces. |
| Standard Shogi | Sente | Gote | Two-character right-aligned token, separated by spaces; leading `+` marks promotion. |
| Xiangqi | Red | Black | One piece letter or dot, separated by spaces. The river separates the halves. |

Shogi examples: `P`, `p`, `+P`, `+p`. Every Shogi diagram reserves the promotion
column even if no piece is currently promoted. Piece letters, empty dots and
file labels therefore stay aligned when a promotion occurs. Shogi ranks a–i,
files 9–1 and hands remain. Xiangqi retains ranks 9–0, files a–i,
intersections and the river; `B/b` means Elephant and `N/n` means Horse.

## Tori, Chu and Tenjiku

A lowercase `s` for Sente or `g` for Gote immediately precedes the piece
code (`sPh`, `gRQ`, `sFK`). The renderer right-aligns the token or an empty dot
within each cell.

| Game | Cell width | Piece code | Coordinates |
| --- | --- | --- | --- |
| [Tori](m4/tori/notation.md) | 3 | Current face, including `Ea` and `Go` after promotion. `LQ` and `RQ` retain their identities on capture. | Files 7–1, ranks a–g |
| [Chu](m4/chu/notation.md) | 4 | Original piece code with trailing `+` when promoted. | Files 12–1, ranks a–l |
| [Tenjiku](m4/tenjiku/notation.md) | 5 | Original piece code with trailing `+` when promoted. | Files 16–1, ranks a–p |

Standard Shogi and Tori show hands separately. Use the game-specific action
notation to submit commands and canonical records to preserve history.
