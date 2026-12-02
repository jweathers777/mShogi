////////////////////////////////////////////////////////////////////////////
// Name:         ChuBoard.cpp
// Description:  Chu Shogi board with the rule state of the current profile
//               mshogi.chu.jcsa2019.v1 (MSH-296)
// Author:       mShogi classic benchmark (MSH-296)
////////////////////////////////////////////////////////////////////////////

// STL header files
#include <algorithm>
#include <vector>

// mShogi header files
#include "ChuBoard.hpp"
#include "ChuShogi.hpp"
#include "Move.hpp"
#include "Piece.hpp"
#include "PieceType.hpp"
#include "RandomNumbers.hpp"

using std::vector;

namespace {
   // Keep the low 32 bits zero: the transposition tables (key % size, with
   // the default power-of-two size of at most 2^32) and the repetition
   // table ((unsigned)key & size) use only low bits for the slot, so a
   // position without the new state keeps its slot.
   uint64 HighRandom()
   {
      return Random64() & ((uint64)0xFFFFFFFFUL << 32);
   }
}

//--------------------------------------------------------------------------
//       Class:  ChuBoard
//      Method:  ChuBoard
// Description:  Constructs a Chu board. The base board draws its random
//               hash components first, so they are the historical ones.
//--------------------------------------------------------------------------
ChuBoard::ChuBoard(int width, int height, int zonerow, int piecetypes,
                   int lion, int pawn, int lance, int unpromotedTypes)
   : Board(width, height, zonerow, piecetypes),
     mLion(lion), mPawn(pawn), mLance(lance),
     mUnpromotedTypes(unpromotedTypes),
     mSideToMove(BLACK), mProtectionOwner(-1), mpVerifier(0), mVerifyErrors(0)
{
   int size = GetSize();
   mSideKey = HighRandom();
   for (int color = 0; color < 2; color++) {
      mProtectionKeys[color].resize(size);
      for (int i = 0; i < size; i++) mProtectionKeys[color][i] = HighRandom();
   }
   for (int color = 0; color < 2; color++) {
      mOriginKeys[color].resize(size * unpromotedTypes);
      for (int i = 0; i < size * unpromotedTypes; i++) {
         mOriginKeys[color][i] = HighRandom();
      }
   }
   mCounted[0] = mCounted[1] = 0;
}

//--------------------------------------------------------------------------
//       Class:  ChuBoard
//      Method:  OriginKey
// Description:  A promoted piece whose face is also an original type
//               (for example a promoted Gold moving as a Rook) has a
//               different identity from that original piece (C01, C07).
//               The base key uses the face only; this adds the origin.
//--------------------------------------------------------------------------
uint64 ChuBoard::OriginKey(const Piece* piece, int square)
{
   if (!piece->mPromoted || piece->mTypeValue >= mUnpromotedTypes) return 0;
   int base = piece->mpRelatedType->mTypeValue;
   return mOriginKeys[piece->mColor][base * GetSize() + square];
}

//--------------------------------------------------------------------------
//       Class:  ChuBoard
//      Method:  ProtectionKey
// Description:  Hash part of a Lion protection
//--------------------------------------------------------------------------
uint64 ChuBoard::ProtectionKey(int owner, const vector<int>& squares)
{
   uint64 key = 0;
   if (owner < 0) return key;
   for (size_t i = 0; i < squares.size(); i++) {
      key ^= mProtectionKeys[owner][squares[i]];
   }
   return key;
}

//--------------------------------------------------------------------------
//       Class:  ChuBoard
//      Method:  IsProtected
// Description:  True if the protection of the side covers the square
//--------------------------------------------------------------------------
bool ChuBoard::IsProtected(int side, int square) const
{
   return mProtectionOwner == side &&
          std::binary_search(mProtected.begin(), mProtected.end(), square);
}

//--------------------------------------------------------------------------
//       Class:  ChuBoard
//      Method:  IsDead
// Description:  An unpromoted Pawn or Lance on its last rank has no move
//               and does not count for the material rule (C08)
//--------------------------------------------------------------------------
bool ChuBoard::IsDead(const Piece* piece)
{
   if (piece->mPromoted) return false;
   if (piece->mTypeValue != mPawn && piece->mTypeValue != mLance) return false;
   int row = piece->mSquare / GetWidth();
   return row == (piece->mColor == BLACK ? 0 : GetHeight() - 1);
}

//--------------------------------------------------------------------------
//       Class:  ChuBoard
//      Method:  Defended
// Description:  True if a piece of the side can capture on the square.
//               ThreatensSquare answers for an occupied target; every
//               caller asks about an occupied square.
//--------------------------------------------------------------------------
bool ChuBoard::Defended(int side, int square)
{
   for (int from = 0; from < GetSize(); from++) {
      Piece* piece = mSquares[from];
      if (!piece || from == square || piece->mColor != side) continue;
      if (piece->mpType->ThreatensSquare(piece, square)) return true;
   }
   return false;
}

//--------------------------------------------------------------------------
//       Class:  ChuBoard
//      Method:  MakeMove
// Description:  Makes a move and updates the rule state
//--------------------------------------------------------------------------
uint64 ChuBoard::MakeMove(Move* move)
{
   if (mpVerifier && !mpVerifier->VerifyMove(*move)) mVerifyErrors++;

   Undo undo;
   undo.protectionOwner = mProtectionOwner;
   undo.protectedSquares = mProtected;
   undo.counted[0] = mCounted[0];
   undo.counted[1] = mCounted[1];

   Piece* mover = move->mpMover;
   int color = mover->mColor;
   bool moverWasLion = mover->mTypeValue == mLion;
   bool capturedLion = false;
   uint64 extra = mSideKey ^ OriginKey(mover, move->mSource);
   bool moverWasDead = IsDead(mover);
   for (size_t i = 0; i < move->mCaptures.size(); i++) {
      Piece* victim = move->mCaptures[i];
      extra ^= OriginKey(victim, victim->mSquare);
      if (victim->mTypeValue == mLion) capturedLion = true;
      if (!IsDead(victim)) mCounted[victim->mColor]--;
   }

   uint64 oldkey = Board::MakeMove(move);

   extra ^= OriginKey(mover, move->mDestination);
   if (!moverWasDead && IsDead(mover)) mCounted[color]--;

   // C05.4: after a non-Lion captures a Lion, the capturer's defended
   // Lions cannot be captured on the opponent's next turn.
   extra ^= ProtectionKey(mProtectionOwner, mProtected);
   mProtectionOwner = -1;
   mProtected.clear();
   if (!moverWasLion && capturedLion) {
      for (int square = 0; square < GetSize(); square++) {
         Piece* piece = mSquares[square];
         if (piece && piece->mColor == color && piece->mTypeValue == mLion &&
             Defended(color, square)) {
            mProtected.push_back(square);
         }
      }
      if (!mProtected.empty()) mProtectionOwner = color;
   }
   extra ^= ProtectionKey(mProtectionOwner, mProtected);

   mHashKey ^= extra;
   undo.extra = extra;
   mStack.push_back(undo);
   mSideToMove = 1 - mSideToMove;
   return oldkey;
}

//--------------------------------------------------------------------------
//       Class:  ChuBoard
//      Method:  UnmakeMove
// Description:  Unmakes a move and restores the rule state
//--------------------------------------------------------------------------
uint64 ChuBoard::UnmakeMove(Move* move)
{
   Undo& undo = mStack.back();
   mHashKey ^= undo.extra;
   mProtectionOwner = undo.protectionOwner;
   mProtected = undo.protectedSquares;
   mCounted[0] = undo.counted[0];
   mCounted[1] = undo.counted[1];
   mStack.pop_back();
   mSideToMove = 1 - mSideToMove;
   return Board::UnmakeMove(move);
}

//--------------------------------------------------------------------------
//       Class:  ChuBoard
//      Method:  ComputeKey
// Description:  Hash key of the board state, computed from scratch
//--------------------------------------------------------------------------
uint64 ChuBoard::ComputeKey()
{
   uint64 key = 0;
   for (int square = 0; square < GetSize(); square++) {
      Piece* piece = mSquares[square];
      if (!piece) continue;
      key ^= KeyComponents(piece->mColor, piece->mTypeValue, square);
      key ^= OriginKey(piece, square);
   }
   if (mSideToMove == WHITE) key ^= mSideKey;
   return key ^ ProtectionKey(mProtectionOwner, mProtected);
}

//--------------------------------------------------------------------------
//       Class:  ChuBoard
//      Method:  ResetState
// Description:  Sets the rule state for the pieces on the board
//--------------------------------------------------------------------------
void ChuBoard::ResetState(int sideToMove, int protectionOwner,
                          const vector<int>& protectedSquares)
{
   mStack.clear();
   mSideToMove = sideToMove;
   mProtected = protectedSquares;
   std::sort(mProtected.begin(), mProtected.end());
   mProtectionOwner = mProtected.empty() ? -1 : protectionOwner;
   mCounted[0] = mCounted[1] = 0;
   for (int square = 0; square < GetSize(); square++) {
      Piece* piece = mSquares[square];
      if (piece && !IsDead(piece)) mCounted[piece->mColor]++;
   }
   mHashKey = ComputeKey();
}
