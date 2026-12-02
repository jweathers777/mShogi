////////////////////////////////////////////////////////////////////////////
// Name:         ChuBoard.hpp
// Description:  Chu Shogi board with the rule state of the current profile
//               mshogi.chu.jcsa2019.v1 (MSH-296): side to move, the
//               next-turn Lion protection (C05.4) and the count of pieces
//               for the material rule (C08)
// Author:       mShogi classic benchmark (MSH-296)
////////////////////////////////////////////////////////////////////////////

#ifndef __ChuBoard_HPP__
#define __ChuBoard_HPP__

// STL header files
#include <vector>

// mShogi header files
#include "common.hpp"
#include "Board.hpp"

// Forward declarations
class Piece;
class Move;
class ChuShogi;

class ChuBoard : public Board
{
public:
   // ======================================================================
   // Construction
   // ======================================================================
   // lion, pawn and lance are the Chu type values; unpromotedTypes is the
   // number of unpromoted Chu types.
   ChuBoard(int width, int height, int zonerow, int piecetypes,
            int lion, int pawn, int lance, int unpromotedTypes);

   // ======================================================================
   // Operations
   // ======================================================================
   uint64 MakeMove(Move* move);
   uint64 UnmakeMove(Move* move);

   // Set the rule state for the pieces on the board and recompute the hash
   // key from them. The move stack becomes empty.
   void ResetState(int sideToMove, int protectionOwner,
                   const std::vector<int>& protectedSquares);

   // Hash key of the board state, computed from scratch.
   uint64 ComputeKey();

   // True if a piece of the given side on the board can capture on the
   // occupied square (geometric defense, C05).
   bool Defended(int side, int square);

   // True if the piece is an unpromoted Pawn or Lance on its last rank.
   bool IsDead(const Piece* piece);

   // ======================================================================
   // Accessors
   // ======================================================================
   int SideToMove() const { return mSideToMove; }
   int Depth() const { return (int)mStack.size(); }
   int ProtectionOwner() const { return mProtectionOwner; }
   const std::vector<int>& ProtectedSquares() const { return mProtected; }
   bool IsProtected(int side, int square) const;
   int Counted(int side) const { return mCounted[side]; }

   // Read-only check of the benchmark interface: with a verifier, every
   // move made on the board (game, search and quiescence) is checked
   // against the moves that the position allows; VerifyErrors counts
   // the moves that it does not allow.
   void SetVerifier(ChuShogi* game) { mpVerifier = game; mVerifyErrors = 0; }
   long VerifyErrors() const { return mVerifyErrors; }

private:
   struct Undo
   {
      uint64 extra;              // Rule-state part of the hash change
      int protectionOwner;       // Protection before the move
      std::vector<int> protectedSquares;
      int counted[2];            // Counted pieces before the move
   };

   // Hash components that the base board does not have. Their low 32 bits
   // are zero, so transposition and repetition table slots do not change.
   uint64 OriginKey(const Piece* piece, int square);
   uint64 ProtectionKey(int owner, const std::vector<int>& squares);

   int mLion, mPawn, mLance, mUnpromotedTypes;

   uint64 mSideKey;                   // Second player to move
   std::vector<uint64> mProtectionKeys[2];
   std::vector<uint64> mOriginKeys[2];

   int mSideToMove;
   int mProtectionOwner;              // -1 if no protection
   std::vector<int> mProtected;       // Sorted protected Lion squares
   int mCounted[2];                   // Live pieces for the material rule

   std::vector<Undo> mStack;

   ChuShogi* mpVerifier;
   long mVerifyErrors;
};

#endif // __ChuBoard_HPP__
