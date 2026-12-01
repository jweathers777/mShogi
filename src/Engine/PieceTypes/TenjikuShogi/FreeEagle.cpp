////////////////////////////////////////////////////////////////////////////
// Name:         FreeEagle.cpp
// Description:  Implementation for a class that represents a free eagle
// Created:      08/31/2004 09:47:55 Eastern Daylight Time
// Last Updated: $Date: 2004/09/18 22:23:06 $
// Revision:     $Revision: 1.1 $
// Author:       John Weathers
// Email:        hotanguish@hotmail.com
// Copyright:    (c) 2004 John Weathers
////////////////////////////////////////////////////////////////////////////

// mShogi header files
#include "FreeEagle.hpp"
#include "Piece.hpp"
#include "Move.hpp"
#include "Board.hpp"

using std::vector;
using std::string;

//--------------------------------------------------------------------------
//       Class:  FreeEagle
//      Method:  FreeEagle
// Description:  Constructs an instance of a free eagle
//--------------------------------------------------------------------------
FreeEagle::FreeEagle(Board* board, int value, int typevalue, int profile)
{
   mProfile = profile;
   mpBoard = board; 
   mValue = value;
   mTypeValue = typevalue;
   mSize = mpBoard->GetSize();
 
   mNotation = "FEg";
   mNames[0] = "Free Eagle"; mNames[1] = "Honju";
   mDescription =
      "Moves like a free king or may jump to the second square in any orthogonal direction";
  
   // Set the size of the directions vector
   mDirections.resize(DIRECTION_COUNT);

   // Set up the directional method pointers
   mDirections[NORTHWEST] = &Board::NorthWest;
   mDirections[NORTH] = &Board::North;
   mDirections[NORTHEAST] = &Board::NorthEast;
   mDirections[WEST] = &Board::West;
   mDirections[EAST] = &Board::East;
   mDirections[SOUTHWEST] = &Board::SouthWest;
   mDirections[SOUTH] = &Board::South;
   mDirections[SOUTHEAST] = &Board::SouthEast;
   
   // Initialize free eagle's static attack patterns
   mStaticAttackBitboards = new Bitboard [mSize];

   int square, nextsquare;
   for (square = 0; square < mSize; square++) {
      mStaticAttackBitboards[square].resize(mSize);
      // The Muller profile has no orthogonal jumps (MSH-297)
      if (mProfile == TENJIKU_MULLER) continue;
      
      // north jump
      nextsquare = mpBoard->North(0, square);
      if (nextsquare != Board::OFF_BOARD) {
         nextsquare = mpBoard->North(0, nextsquare);
         if (nextsquare != Board::OFF_BOARD) {
            mStaticAttackBitboards[square].set(nextsquare);
         }
      }
      // west jump
      nextsquare = mpBoard->West(0, square);
      if (nextsquare != Board::OFF_BOARD) {
         nextsquare = mpBoard->West(0, nextsquare);
         if (nextsquare != Board::OFF_BOARD) {
            mStaticAttackBitboards[square].set(nextsquare);
         }
      }
      // east jump
      nextsquare = mpBoard->East(0, square);
      if (nextsquare != Board::OFF_BOARD) {
         nextsquare = mpBoard->East(0, nextsquare);
         if (nextsquare != Board::OFF_BOARD) {
            mStaticAttackBitboards[square].set(nextsquare);
         }
      }
      // south jump
      nextsquare = mpBoard->South(0, square);
      if (nextsquare != Board::OFF_BOARD) {
         nextsquare = mpBoard->South(0, nextsquare);
         if (nextsquare != Board::OFF_BOARD) {
            mStaticAttackBitboards[square].set(nextsquare);
         }
      }
   }  
   
   // Initialize free eagle's dynamic attack patterns
   InitAttackPatterns();
}

//--------------------------------------------------------------------------
//       Class:  FreeEagle
//      Method:  GenerateCaptures
// Description:  Queen moves, and in the Adams profile orthogonal jumps to
//               the second square; in the Muller profile also one or two
//               diagonal steps with a capture at each landing (MSH-297)
//--------------------------------------------------------------------------
void FreeEagle::GenerateCaptures(std::vector<Move>& movelist, Piece* piece)
{
   SymStatDynPatternPiece::GenerateCaptures(movelist, piece);
   if (mProfile == TENJIKU_MULLER) {
      GenerateDiagonalSteps(movelist, piece, true);
   }
}

//--------------------------------------------------------------------------
//       Class:  FreeEagle
//      Method:  GenerateNonCaptures
// Description:  Non-capturing moves; see GenerateCaptures
//--------------------------------------------------------------------------
void FreeEagle::GenerateNonCaptures(std::vector<Move>& movelist,
                                    Piece* piece)
{
   SymStatDynPatternPiece::GenerateNonCaptures(movelist, piece);
   if (mProfile == TENJIKU_MULLER) {
      GenerateDiagonalSteps(movelist, piece, false);
   }
}

//--------------------------------------------------------------------------
//       Class:  FreeEagle
//      Method:  GenerateDiagonalSteps
// Description:  Muller profile: two diagonal steps, each landing may
//               capture, the second step may return to the start. Only
//               effects that the Queen rays do not already give are added.
//--------------------------------------------------------------------------
void FreeEagle::GenerateDiagonalSteps(std::vector<Move>& movelist,
                                      Piece* piece, bool captures)
{
   static const DirectionMethodPtr diagonals[4] = {
      &Board::NorthWest, &Board::NorthEast,
      &Board::SouthWest, &Board::SouthEast
   };
   int start = piece->mSquare;
   int color = piece->mColor;
   Bitboard quiet(mSize), taken(mSize);
   bool pass = false;
   vector<Piece*> victims;

   for (int i = 0; i < 4; i++) {
      int mid = (mpBoard->*diagonals[i])(0, start);
      if (mid == Board::OFF_BOARD) continue;
      Piece* first = mpBoard->mSquares[mid];
      if (first && first->mColor == color) continue;
      for (int j = 0; j < 4; j++) {
         int finish = (mpBoard->*diagonals[j])(0, mid);
         if (finish == Board::OFF_BOARD) continue;
         if (finish == start) {
            // Step and return: igui or a pass
            if (first && captures)
               movelist.push_back( Move(piece, start, mid, start, first) );
            else if (!first)
               pass = true;
            continue;
         }
         Piece* second = mpBoard->mSquares[finish];
         if (second && second->mColor == color) continue;
         if (first) {
            // Capture on the first landing; the move keeps its route
            if (captures) {
               victims.clear();
               victims.push_back(first);
               if (second) victims.push_back(second);
               movelist.push_back(
                  Move(piece, start, mid, finish, victims) );
            }
            continue;
         }
         // Through an empty square: the Queen rays already reach a square
         // two steps away on a line whose first square is empty
         if ((i == j) || !mpBoard->mSquares[(start + finish) / 2]) continue;
         if (second) taken.set(finish);
         else quiet.set(finish);
      }
   }

   for (int finish = 0; finish < mSize; finish++) {
      if (captures && taken.test(finish)) {
         movelist.push_back(
            Move(piece, start, finish, mpBoard->mSquares[finish]) );
      }
      if (!captures && quiet.test(finish)) {
         movelist.push_back( Move(piece, start, finish) );
      }
   }
   if (!captures && pass) {
      movelist.push_back( Move(piece, start, start) );
   }
}
