////////////////////////////////////////////////////////////////////////////
// Name:         TenjikuBoard.cpp
// Description:  Implementation for a class that represents a 
//               tenjiku shogi board
// Created:      09/10/2004 07:14:53 Eastern Daylight Time
// Last Updated: $Date: 2004/09/18 22:17:32 $
// Revision:     $Revision: 1.1 $
// Author:       John Weathers
// Email:        hotanguish@hotmail.com
// Copyright:    (c) 2004 John Weathers
////////////////////////////////////////////////////////////////////////////

// mShogi header files
#include "TenjikuBoard.hpp"
#include "Piece.hpp"
#include "PieceType.hpp"
#include "Move.hpp"
#include "RandomNumbers.hpp"

using std::vector;

// Keys of the Tenjiku identities come from a generator of their own, so that
// the shared random number sequence (and so the keys of other games) does
// not change. SplitMix64.
static uint64 NextKey(uint64& state)
{
   state += (uint64)0x9E3779B97F4A7C15ULL;
   uint64 z = state;
   z = (z ^ (z >> 30)) * (uint64)0xBF58476D1CE4E5B9ULL;
   z = (z ^ (z >> 27)) * (uint64)0x94D049BB133111EBULL;
   return z ^ (z >> 31);
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  TenjikuBoard
// Description:  Construct an instance of a TenjikuBoard object
//--------------------------------------------------------------------------
TenjikuBoard::TenjikuBoard(int width, int height, int zonerow, int piecetypes)
: Board(width, height, zonerow, height)
{
   mpBurnBitboards = 0;
   mpPieces = 0;
   mSideToMove = BLACK;
   mPositionKey = 0;
   mTypes = piecetypes;

   // The base board draws its keys from the shared sequence; the Tenjiku
   // identities (original type and promotion, rights, side to move) use
   // keys of their own
   int size = GetSize();
   mCells = size;
   uint64 state = (uint64)0x7E57A1C0FFEEULL;
   mIdentityKeys.resize(2 * mTypes * 2 * size);
   for (unsigned int i = 0; i < mIdentityKeys.size(); i++)
      mIdentityKeys[i] = NextKey(state);
   mRightKeys.resize(2 * 3 * size);
   for (unsigned int i = 0; i < mRightKeys.size(); i++)
      mRightKeys[i] = NextKey(state);
   mSideKey = NextKey(state);
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  SetPieces
// Description:  Attach the game's pieces, which own the promotion rights
//--------------------------------------------------------------------------
void TenjikuBoard::SetPieces(vector<Piece>* pieces)
{
   mpPieces = pieces;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  ClearRights
// Description:  Give every piece its unused first promotion opportunity
//--------------------------------------------------------------------------
void TenjikuBoard::ClearRights()
{
   mRights[0].assign(mpPieces[0].size(), (int)RIGHT_UNSEEN);
   mRights[1].assign(mpPieces[1].size(), (int)RIGHT_UNSEEN);
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  Original
// Description:  Original type value of a piece, also after promotion
//--------------------------------------------------------------------------
int TenjikuBoard::Original(const Piece* piece) const
{
   return piece->mPromoted ? piece->mpRelatedType->mTypeValue
                           : piece->mTypeValue;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  CanPromote
// Description:  True for an unpromoted piece whose original type promotes
//--------------------------------------------------------------------------
bool TenjikuBoard::CanPromote(const Piece* piece) const
{
   return !piece->mPromoted && piece->mpRelatedType;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  Right / SetRight
// Description:  Promotion right of a piece
//--------------------------------------------------------------------------
int TenjikuBoard::Right(const Piece* piece) const
{
   int color = piece->mColor;
   return mRights[color][piece - &(mpPieces[color][0])];
}

void TenjikuBoard::SetRight(const Piece* piece, int right)
{
   int color = piece->mColor;
   mRights[color][piece - &(mpPieces[color][0])] = right;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  InZone
// Description:  True if the square is in the promotion zone of the color
//--------------------------------------------------------------------------
bool TenjikuBoard::InZone(int color, int square) const
{
   return mPromotionZones[color].test(square);
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  Eligible
// Description:  True if the move offers its mover a promotion: the mover
//               can promote and the move starts, lands or ends in the zone
//--------------------------------------------------------------------------
bool TenjikuBoard::Eligible(const Move& move) const
{
   const Piece* mover = move.mpMover;
   int color = mover->mColor;
   return CanPromote(mover) &&
          (InZone(color, move.mSource) || InZone(color, move.mDestination) ||
           ((move.mVisited != OFF_BOARD) && InZone(color, move.mVisited)));
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  Repeats
// Description:  True if the move recreates a position of the history:
//               only a move without captures, promotion or suicide can
//--------------------------------------------------------------------------
bool TenjikuBoard::Repeats(const Move& move) const
{
   if (!move.mCaptures.empty() || move.mPromote || move.mSuicide)
      return false;
   uint64 key = mPositionKey ^ mSideKey ^
                IdentityKey(move.mpMover, move.mSource) ^
                IdentityKey(move.mpMover, move.mDestination);
   return mKnown.find(key) != mKnown.end();
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  IdentityKey / RightKey
// Description:  Key components of a piece on a square
//--------------------------------------------------------------------------
uint64 TenjikuBoard::IdentityKey(const Piece* piece, int square) const
{
   int index = (piece->mColor * mTypes + Original(piece)) * 2 +
               (piece->mPromoted ? 1 : 0);
   return mIdentityKeys[index * mCells + square];
}

uint64 TenjikuBoard::RightKey(const Piece* piece, int square) const
{
   if (!CanPromote(piece)) return 0;
   return mRightKeys[(piece->mColor * 3 + Right(piece)) * mCells + square];
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  ComputeKeys
// Description:  Keys of the current position computed from scratch; make
//               and unmake keep them incrementally
//--------------------------------------------------------------------------
void TenjikuBoard::ComputeKeys(uint64& hash, uint64& position) const
{
   hash = position = 0;
   for (int square = 0; square < mCells; square++) {
      Piece* piece = mSquares[square];
      if (piece) {
         position ^= IdentityKey(piece, square);
         hash ^= IdentityKey(piece, square) ^ RightKey(piece, square);
      }
   }
   if (mSideToMove == WHITE) {
      position ^= mSideKey;
      hash ^= mSideKey;
   }
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  ResetState
// Description:  Compute the keys of the current position and start its
//               history with the given side to move. Rights must be set.
//--------------------------------------------------------------------------
void TenjikuBoard::ResetState(int side)
{
   mSideToMove = side;
   ComputeKeys(mHashKey, mPositionKey);
   mKnown.clear();
   mKnown[mPositionKey] = 1;
   mUndo.clear();
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  MakeMove
// Description:  Make a move on the board. Captures are removed, a
//               suicidal mover is removed, a surviving mover may promote,
//               and the mover's promotion right is updated.
//--------------------------------------------------------------------------
uint64 TenjikuBoard::MakeMove(Move* move)
{
   int color, square;
   Piece* mover = move->mpMover;
   Undo undo = { mHashKey, mPositionKey, Right(mover) };
   mUndo.push_back(undo);
   bool eligible = Eligible(*move);
   color = 1 - mover->mColor;

   // Remove captured pieces from the board
   for (unsigned int i = 0; i < move->mCaptures.size(); i++) {
      Piece* captured = move->mCaptures[i];
      square = captured->mSquare;

      // Update hash keys
      mPositionKey ^= IdentityKey(captured, square);
      mHashKey ^= IdentityKey(captured, square) ^ RightKey(captured, square);

      // Set captured flag to true
      captured->mCaptured = true;

      // Remove piece from board
      mSquares[square] = 0;

      // Update bitboards
      mColoredPieces[color].set(square, false);
      mAllPieces.set(square, false);
      mNoPieces.set(square, true);
   }

   // Switch back to our moving piece's color
   color = 1 - color;

   // Remove piece from former position
   mSquares[move->mSource] = 0;
   mPositionKey ^= IdentityKey(mover, move->mSource);
   mHashKey ^= IdentityKey(mover, move->mSource) ^
               RightKey(mover, move->mSource);

   mColoredPieces[color].set(move->mSource, false);
   mAllPieces.set(move->mSource, false);
   mNoPieces.set(move->mSource, true);

   // Check whether this is a suicide move
   if (move->mSuicide) {
      // Set captured flag to true
      mover->mCaptured = true;
   }
   else {
      // Promote the moving piece if necessary
      if (move->mPromote) {
         PieceType* typePtr = mover->mpType;
         mover->mpType = mover->mpRelatedType;
         mover->mpRelatedType = typePtr;
         mover->mPromoted = true;
         mover->mTypeValue = mover->mpType->mTypeValue;

         // Check whether the moving piece has promoted to a Fire Demon
         if (mover->mTypeValue == mFireDemonValue) {
            // Add this fire demon to our list
            mpFireDemons[color].push_back(mover);
         }
      }
      // A declined first opportunity restricts the next own move only
      else if (undo.mRight == RIGHT_DECLINED) {
         SetRight(mover, RIGHT_CONSUMED);
      }
      else if (eligible && undo.mRight == RIGHT_UNSEEN) {
         SetRight(mover, RIGHT_DECLINED);
      }

      // Place the moved piece in its new position
      mSquares[move->mDestination] = mover;
      mover->mSquare = move->mDestination;
      mPositionKey ^= IdentityKey(mover, move->mDestination);
      mHashKey ^= IdentityKey(mover, move->mDestination) ^
                  RightKey(mover, move->mDestination);

      mColoredPieces[color].set(move->mDestination, true);
      mAllPieces.set(move->mDestination, true);
      mNoPieces.set(move->mDestination, false);
   }

   // The other side moves next
   mSideToMove = 1 - mSideToMove;
   mPositionKey ^= mSideKey;
   mHashKey ^= mSideKey;
   mKnown[mPositionKey]++;

   // Update the burn zones
   UpdateBurnZones();

   return undo.mHash;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  UnmakeMove
// Description:  Take back the last move made
//--------------------------------------------------------------------------
uint64 TenjikuBoard::UnmakeMove(Move* move)
{
   int color, square;
   Piece* mover = move->mpMover;
   color = mover->mColor;

   std::map<uint64, int>::iterator known = mKnown.find(mPositionKey);
   if (--(known->second) == 0) mKnown.erase(known);

   // Uncapture a piece if this was a suicide move
   if (move->mSuicide) {
      mover->mCaptured = false;
   }
   else {
      // Remove the piece from its move destination square
      mSquares[move->mDestination] = 0;

      mColoredPieces[mover->mColor].set(move->mDestination, false);
      mAllPieces.set(move->mDestination, false);
      mNoPieces.set(move->mDestination, true);

      // Unpromote the moving piece if necessary
      if (move->mPromote) {
         // Check whether the moving piece was promoted to a Fire Demon
         if (mover->mTypeValue == mFireDemonValue) {
            // Remove this piece from our fire demon list
            mpFireDemons[color].pop_back();
         }

         PieceType* typePtr = mover->mpType;
         mover->mpType = mover->mpRelatedType;
         mover->mpRelatedType = typePtr;
         mover->mPromoted = false;
         mover->mTypeValue = mover->mpType->mTypeValue;
      }
   }

   // Place the moving piece back in its move source square
   mSquares[move->mSource] = mover;
   mover->mSquare = move->mSource;

   mColoredPieces[mover->mColor].set(move->mSource, true);
   mAllPieces.set(move->mSource, true);
   mNoPieces.set(move->mSource, false);

   // Add captured pieces back to the board
   color = 1 - color;
   for (unsigned int i = 0; i < move->mCaptures.size(); i++) {
      square = move->mCaptures[i]->mSquare;

      // Unset captured flag
      move->mCaptures[i]->mCaptured = false;

      // Readd piece to board
      mSquares[square] = move->mCaptures[i];

      // Update bitboards
      mColoredPieces[color].set(square, true);
      mAllPieces.set(square, true);
      mNoPieces.set(square, false);
   }

   // Restore the keys, the right and the side to move
   Undo undo = mUndo.back();
   mUndo.pop_back();
   SetRight(mover, undo.mRight);
   mHashKey = undo.mHash;
   mPositionKey = undo.mPosition;
   mSideToMove = 1 - mSideToMove;

   // Update the burn zones
   UpdateBurnZones();

   return mHashKey;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuBoard
//      Method:  UpdateBurnZones
// Description:  Updates the bitboard patterns that represent the current
//               squares that are adjacent to enemy fire demons
//--------------------------------------------------------------------------
void TenjikuBoard::UpdateBurnZones() 
{
   vector<Piece*>::size_type index, size;
   Piece* piecePtr;
   int enemy;
   for (int color = 0; color < 2; color++) {
      enemy = 1 - color;
      size = mpFireDemons[enemy].size();
      mBurnZones[color].reset();
      for (index = 0; index < size; index++) {
         piecePtr = mpFireDemons[enemy][index];
         if (!piecePtr->mCaptured) {
            mBurnZones[color] |= mpBurnBitboards[piecePtr->mSquare];
         }
      }
   }
}


