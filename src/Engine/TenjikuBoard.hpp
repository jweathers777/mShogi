////////////////////////////////////////////////////////////////////////////
// Name:         TenjikuBoard.hpp
// Description:  Interface for a class that represents a tenjiku shogi board
// Created:      09/10/2004 07:14:52 Eastern Daylight Time
// Last Updated: $Date: 2004/09/18 22:17:32 $
// Revision:     $Revision: 1.1 $
// Author:       John Weathers
// Email:        hotanguish@hotmail.com
// Copyright:    (c) 2004 John Weathers
////////////////////////////////////////////////////////////////////////////

#ifndef __TenjikuBoard_HPP__
#define __TenjikuBoard_HPP__

// STL header files
#include <map>
#include <vector>

// Boost header files
#include <boost/dynamic_bitset.hpp>

// mShogi header files
#include "common.hpp"
#include "PieceInfo.hpp"
#include "Board.hpp"

// Forward declarations
class Piece;
class Move;

class TenjikuBoard : public Board
{
public:
   // ==========================================================================
	// Constructors and Destructors
	// ==========================================================================
	TenjikuBoard(int width, int height, int zonerow, int piecetypes);
   
   // ==========================================================================
	// Operations
	// ==========================================================================
   uint64 MakeMove(Move* move);
   uint64 UnmakeMove(Move* move);

   void UpdateBurnZones();

   // ==========================================================================
   // Rules state of the ratified Tenjiku profiles (MSH-297)
   // ==========================================================================
   // Promotion right of a piece that can still promote: the first eligible
   // opportunity is unused, or the piece declined it and its next own move
   // may promote only with a capture, or the restriction is spent
   enum { RIGHT_UNSEEN = 0, RIGHT_DECLINED, RIGHT_CONSUMED };

   void SetPieces(std::vector<Piece>* pieces);
   void ClearRights();
   void ResetState(int side);
   void ComputeKeys(uint64& hash, uint64& position) const;

   int  Original(const Piece* piece) const;
   int  Right(const Piece* piece) const;
   void SetRight(const Piece* piece, int right);
   bool CanPromote(const Piece* piece) const;
   bool InZone(int color, int square) const;
   bool Eligible(const Move& move) const;
   bool Repeats(const Move& move) const;

   // ==========================================================================
	// Data
	// ==========================================================================
   std::vector<Piece*> mpFireDemons[2]; // Pointers to the fire demons
   int                 mFireDemonValue; // Type value of a fire demon
   Bitboard*           mpBurnBitboards; // Pointer to the burn bitboard patterns
   Bitboard            mBurnZones[2];   // Bitboards that reflect all squares
                                        // adjacent to an enemy fire demon

   int    mSideToMove;   // Side to move in the current position
   uint64 mPositionKey;  // Repetition identity: each piece's owner, original
                         // type and promotion, and the side to move.
                         // mHashKey adds the promotion rights.

private:
   uint64 IdentityKey(const Piece* piece, int square) const;
   uint64 RightKey(const Piece* piece, int square) const;

   struct Undo {
      uint64 mHash;
      uint64 mPosition;
      int    mRight;
   };

   int mTypes;                          // Number of piece types
   int mCells;                          // Number of squares
   std::vector<uint64> mIdentityKeys;   // [color][original][promoted][square]
   std::vector<uint64> mRightKeys;      // [color][right][square]
   uint64 mSideKey;                     // Gote to move
   std::vector<Piece>* mpPieces;        // The game's pieces of each color
   std::vector<int> mRights[2];         // Promotion right of each piece
   std::map<uint64, int> mKnown;        // Position keys from the root to here
   std::vector<Undo> mUndo;             // One entry for each move made
};

#endif

