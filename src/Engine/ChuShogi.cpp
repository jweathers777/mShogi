////////////////////////////////////////////////////////////////////////////
// Name:         ChuShogi.cpp
// Description:  Interface for a class that represents the 
//               game of Chu Shogi
// Created:      02/04/2005 11:10:32 Eastern Standard Time
// Last Updated: $Date$
// Revision:     $Revision$
// Author:       John Weathers
// Email:        hotanguish@hotmail.com
// Copyright:    (c) 2005 John Weathers
////////////////////////////////////////////////////////////////////////////

// STL declaration
#include <algorithm>
#include <string>
#include <utility>
#include <vector>

// mShogi header files
#include "common.hpp"
#include "ChuShogi.hpp"
#include "Board.hpp"
#include "ChuBoard.hpp"
#include "MoveRec.hpp"
#include "MoveGenerator.hpp"
#include "Evaluator.hpp"
#include "Notator.hpp"

// Chu Shogi Pieces header files
#include "Pawn.hpp"
#include "GoBetween.hpp"
#include "CopperGeneral.hpp"
#include "SilverGeneral.hpp"
#include "FerociousLeopard.hpp"
#include "BlindTiger.hpp"
#include "DrunkElephant.hpp"
#include "GoldGeneral.hpp"
#include "Lance.hpp"
#include "ReverseChariot.hpp"
#include "Kylin.hpp"
#include "Phoenix.hpp"
#include "SideMover.hpp"
#include "VerticalMover.hpp"
#include "Bishop.hpp"
#include "Rook.hpp"
#include "DragonHorse.hpp"
#include "DragonKing.hpp"
#include "FreeKing.hpp"
#include "Lion.hpp"
#include "King.hpp"
#include "Jewel.hpp"
#include "Tokin.hpp"
#include "FlyingStag.hpp"
#include "CrownPrince.hpp"
#include "Whale.hpp"
#include "WhiteHorse.hpp"
#include "FreeBoar.hpp"
#include "FlyingOx.hpp"
#include "HornedFalcon.hpp"
#include "SoaringEagle.hpp"

// Define useful shorthand for describing initial board lay out
#define bK   ChuShogi::JEWEL + 1
#define bLn  ChuShogi::LION + 1
#define bFK  ChuShogi::FREE_KING + 1
#define bDK  ChuShogi::DRAGON_KING + 1
#define bDH  ChuShogi::DRAGON_HORSE + 1
#define bR   ChuShogi::ROOK + 1
#define bB   ChuShogi::BISHOP + 1
#define bVM  ChuShogi::VERTICAL_MOVER + 1
#define bSM  ChuShogi::SIDE_MOVER + 1
#define bPh  ChuShogi::PHOENIX + 1
#define bKy  ChuShogi::KYLIN + 1
#define bRC  ChuShogi::REVERSE_CHARIOT + 1
#define bL   ChuShogi::LANCE + 1
#define bG   ChuShogi::GOLD_GENERAL + 1
#define bDE  ChuShogi::DRUNK_ELEPHANT + 1
#define bBT  ChuShogi::BLIND_TIGER + 1
#define bFL  ChuShogi::FEROCIOUS_LEOPARD + 1
#define bS   ChuShogi::SILVER_GENERAL + 1
#define bC   ChuShogi::COPPER_GENERAL + 1
#define bGB  ChuShogi::GO_BETWEEN + 1
#define bP   ChuShogi::PAWN + 1

#define wK   ChuShogi::KING  + 23
#define wLn  ChuShogi::LION  + 23
#define wFK  ChuShogi::FREE_KING  + 23
#define wDK  ChuShogi::DRAGON_KING  + 23
#define wDH  ChuShogi::DRAGON_HORSE  + 23
#define wR   ChuShogi::ROOK  + 23
#define wB   ChuShogi::BISHOP  + 23
#define wVM  ChuShogi::VERTICAL_MOVER  + 23
#define wSM  ChuShogi::SIDE_MOVER  + 23
#define wPh  ChuShogi::PHOENIX  + 23
#define wKy  ChuShogi::KYLIN  + 23
#define wRC  ChuShogi::REVERSE_CHARIOT  + 23
#define wL   ChuShogi::LANCE  + 23
#define wG   ChuShogi::GOLD_GENERAL  + 23
#define wDE  ChuShogi::DRUNK_ELEPHANT  + 23
#define wBT  ChuShogi::BLIND_TIGER  + 23
#define wFL  ChuShogi::FEROCIOUS_LEOPARD  + 23
#define wS   ChuShogi::SILVER_GENERAL  + 23
#define wC   ChuShogi::COPPER_GENERAL  + 23
#define wGB  ChuShogi::GO_BETWEEN  + 23
#define wP   ChuShogi::PAWN  + 23

using std::vector;
using std::string;
using std::pair;

// Constants
const int ChuShogi::WIDTH;
const int ChuShogi::HEIGHT;
const int ChuShogi::SIZE;
const int ChuShogi::PIECE_COUNT;
const int ChuShogi::PIECE_TYPES;

// Array that defines the inital board lay out
const int ChuShogi::mStartingPattern[] = {
   wL,  wFL, wC,  wS,  wG,  wK,  wDE, wG,  wS,  wC,  wFL, wL,
   wRC, 0,   wB,  0,   wBT, wKy, wPh, wBT, 0,   wB,  0,   wRC,
   wSM, wVM, wR,  wDH, wDK, wLn, wFK, wDK, wDH, wR,  wVM, wSM,
   wP,  wP,  wP,  wP,  wP,  wP,  wP,  wP,  wP,  wP,  wP,  wP,
   0,   0,   0,   wGB, 0,   0,   0,   0,   wGB, 0,   0,   0,
   0,   0,   0,   0,   0,   0,   0,   0,   0,   0,   0,   0,
   0,   0,   0,   0,   0,   0,   0,   0,   0,   0,   0,   0,
   0,   0,   0,   bGB, 0,   0,   0,   0,   bGB, 0,   0,   0,
   bP,  bP,  bP,  bP,  bP,  bP,  bP,  bP,  bP,  bP,  bP,  bP,
   bSM, bVM, bR,  bDH, bDK, bFK, bLn, bDK, bDH, bR,  bVM, bSM,
   bRC, 0,   bB,  0,   bBT, bPh, bKy, bBT, 0,   bB,  0,   bRC,
   bL,  bFL, bC,  bS,  bG,  bDE, bK,  bG,  bS,  bC,  bFL, bL
};

// Array that defines promotions
const int ChuShogi::mPromotionMap[] = {
  // PAWN,  GO_BETWEEN,     
     TOKIN, DRUNK_ELEPHANT, 
  // COPPER_GENERAL, SILVER_GENERAL, FEROCIOUS_LEOPARD, BLIND_TIGER, 
     SIDE_MOVER,     VERTICAL_MOVER, BISHOP,            FLYING_STAG, 
  // DRUNK_ELEPHANT, GOLD_GENERAL, LANCE,       REVERSE_CHARIOT,
     CROWN_PRINCE,   ROOK,         WHITE_HORSE, WHALE,
  // KYLIN, PHOENIX,   SIDE_MOVER, VERTICAL_MOVER,
     LION,  FREE_KING, FREE_BOAR,  FLYING_OX,
  // BISHOP,       ROOK,        DRAGON_HORSE,  DRAGON_KING,
     DRAGON_HORSE, DRAGON_KING, HORNED_FALCON, SOARING_EAGLE,
  // FREE_KING,    LION,
     NO_PROMOTION, NO_PROMOTION,
  // KING,         JEWEL
     NO_PROMOTION, NO_PROMOTION
};

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  ChuShogi
// Description:  Create an instance of a chu shogi game
//--------------------------------------------------------------------------
ChuShogi::ChuShogi()
{
   // Create a 12x12 board with the rule state of the current profile
   mpChuBoard = new ChuBoard(WIDTH, HEIGHT, 4, PIECE_TYPES, LION, PAWN, LANCE,
                             UNPROMOTED_PIECE_TYPES);
   mpBoard = mpChuBoard;

   // Create the piece types that we need
   mPieceTypes.push_back( new Pawn(mpBoard, 1000, PAWN) );
   mPieceTypes.push_back( new GoBetween(mpBoard, 1200, GO_BETWEEN) );
   mPieceTypes.push_back( new CopperGeneral(mpBoard, 2534, COPPER_GENERAL) );
   mPieceTypes.push_back( new SilverGeneral(mpBoard, 3310, SILVER_GENERAL) );
   mPieceTypes.push_back( new FerociousLeopard(mpBoard, 3425, FEROCIOUS_LEOPARD) );
   mPieceTypes.push_back( new BlindTiger(mpBoard, 3580, BLIND_TIGER) );
   mPieceTypes.push_back( new DrunkElephant(mpBoard, 4230, DRUNK_ELEPHANT) );
   mPieceTypes.push_back( new GoldGeneral(mpBoard, 4355, GOLD_GENERAL) );
   mPieceTypes.push_back( new Lance(mpBoard, 4563, LANCE) );
   mPieceTypes.push_back( new ReverseChariot(mpBoard, 4721, REVERSE_CHARIOT) );
   mPieceTypes.push_back( new Kylin(mpBoard, 5211, KYLIN) );
   mPieceTypes.push_back( new Phoenix(mpBoard, 5291, PHOENIX) );
   mPieceTypes.push_back( new SideMover(mpBoard, 5371, SIDE_MOVER) );
   mPieceTypes.push_back( new VerticalMover(mpBoard, 5620, VERTICAL_MOVER) );
   mPieceTypes.push_back( new Bishop(mpBoard, 8644, BISHOP) );
   mPieceTypes.push_back( new Rook(mpBoard, 8776, ROOK) );
   mPieceTypes.push_back( new DragonHorse(mpBoard, 11456, DRAGON_HORSE) );
   mPieceTypes.push_back( new DragonKing(mpBoard, 11631, DRAGON_KING) );
   mPieceTypes.push_back( new FreeKing(mpBoard, 13800, FREE_KING) );
   mPieceTypes.push_back( new Lion(mpBoard, 14578, LION) );
   mPieceTypes.push_back( new King(mpBoard, 650000, KING) );
   mPieceTypes.push_back( new Jewel(mpBoard, 650000, JEWEL) );
  
   mPieceTypes.push_back( new Tokin(mpBoard, 1501, TOKIN) );
   mPieceTypes.push_back( new FlyingStag(mpBoard, 4810, FLYING_STAG) );
   mPieceTypes.push_back( new CrownPrince(mpBoard, 5135, CROWN_PRINCE) );
   mPieceTypes.push_back( new Whale(mpBoard, 5240, WHALE) );
   mPieceTypes.push_back( new WhiteHorse(mpBoard, 5276, WHITE_HORSE) );
   mPieceTypes.push_back( new FreeBoar(mpBoard, 9234, FREE_BOAR) );
   mPieceTypes.push_back( new FlyingOx(mpBoard, 9375, FLYING_OX) );
   mPieceTypes.push_back( new HornedFalcon(mpBoard, 12451, HORNED_FALCON) );
   mPieceTypes.push_back( new SoaringEagle(mpBoard, 12672, SOARING_EAGLE) );
   
   // Assign positional weights to the piece types
   SetWeights();
   
   // Create pieces and place them on the board
   Reset();
   
   // Create a new move generator
   mpMoveGenerator = new MoveGenerator(this, PIECE_COUNT);
   
   // Create a new evaluator
   mpEvaluator = new Evaluator(mPieces);
   
   // Create a new Notator
   mpNotator = new Notator(mpBoard);

   // Turn on the special lion capture rules for Chu Shogi
   Lion::sLionCaptureRules = true;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  ~ChuShogi
// Description:  Destroy this instance of a mini shogi game
//--------------------------------------------------------------------------
ChuShogi::~ChuShogi()
{
   for (unsigned int i = 0; i < mPieceTypes.size(); i++) {
      if (mPieceTypes[i]) {
         delete mPieceTypes[i];
      }
   }
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  IsLegal
// Description:  Returns true if the given move for the given side is legal
//--------------------------------------------------------------------------
bool ChuShogi::IsLegal(Move* move, int side)
{
   unsigned int i;
   Piece* mover = move->mpMover;
   
   // Is the right side that is moving?
   if (mover->mColor != side) {
      return false;
   }
   
   // Validate the captures
   for (i=0; i < move->mCaptures.size(); i++) {
      if (move->mCaptures[i]->mColor == side) {  
         return false; // Cannot capture own piece
      }
   }

   // Is this a forced promotion?
   if (ForcePromotion(*move)) {
       move->mPromote = true;
   }

   // Can this piece actually make this move?
   vector<Move> movelist;
   mover->mpType->GenerateCaptures(movelist, mover);   
   mover->mpType->GenerateNonCaptures(movelist, mover);
   mpMoveGenerator->CheckForPromotions(movelist, side);
   PostProcess(movelist, side);

   for (i=0; i < movelist.size(); i++) {
      if (movelist[i] == *move) {
         return true;
      }
   }

   // No matching legal move was found
   return false;   
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  IsValid
// Description:  Returns true if the given pseudo-legal move for the 
//               given side is truly legal
//--------------------------------------------------------------------------
bool ChuShogi::IsValid(Move* move, int side)
{
   // MSH-296: the Lion capture law of the current profile (C05)
   return LionLawAllows(*move);
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  CanPromote
// Description:  Returns true if the given move offers the 
//               opportunity for promotion 
//--------------------------------------------------------------------------
bool ChuShogi::CanPromote(Move* move)
{
   vector<Move> movelist;
   int side = move->mpMover->mColor;

   movelist.push_back(*move);
   mpMoveGenerator->CheckForPromotions(movelist, side);
   
   // MSH-296: promotion eligibility of the current profile (C04)
   return (movelist.size() > 1) && PromotionAllowed(movelist.back(), side);
}

//------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  CanMoveTwice
// Description:  Returns true if this move offers the opportunity to move
//               twice in one move
//------------------------------------------------------------------------
bool ChuShogi::CanMoveTwice(int start, int finish)
{
   int delta;
   int factor;
   bool result = false;
   
   if (mpBoard->mSquares[start]) {
      int factor = (mpBoard->mSquares[start]->mColor == BLACK) ? -1 : 1;
      switch (mpBoard->mSquares[start]->mpType->mTypeValue) {
      case LION:
         delta = (finish > start)? (finish - start):(start - finish);
         if ((delta == 1) || 
             (delta == WIDTH) ||
             (delta == (WIDTH+1)) || 
             (delta == (WIDTH-1)) ) 
         {
            result = true;
         }
         break;
      case SOARING_EAGLE:
         delta = factor*(finish - start);
         if ((delta == (WIDTH+1)) || 
             (delta == (WIDTH-1)) ) 
         {
            result = true;
         }
         break;
      case HORNED_FALCON:
         delta = factor*(finish - start);
         if (delta == WIDTH) {
            result = true;
         }
         break;
      }
   }

   return result;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  GameWon
// Description:  Returns true if the current game state is a winning state
//--------------------------------------------------------------------------
bool ChuShogi::GameWon(int side)
{
   // MSH-296: the game ends when a side has no King and no Prince (C06)
   // or by the narrow material award (C08). The search uses this test;
   // the finite mate test of C06 is in the game status only (Adjudicate).
   if (!HasRoyal(1 - side)) return true;
   if (!HasRoyal(side)) return false;
   return MaterialWinner(false) == side;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  GameDrawn
// Description:  Returns true if the current game state is drawn
//--------------------------------------------------------------------------
bool ChuShogi::GameDrawn()
{
   // MSH-296: the profile has no automatic draw. A repeated position is
   // handled by the must-vary rule (C07) and bare royals draw only by
   // agreement (C08).
   return false;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  ForcePromotion
// Description:  Returns true if this move forces a promotion
//--------------------------------------------------------------------------
bool ChuShogi::ForcePromotion(const Move& move) 
{
   //!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
   // Needs to be implemented
   //!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
   return false;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  SetWeights
// Description:  Assign positional weight matrices to the piece types
//--------------------------------------------------------------------------
void ChuShogi::SetWeights()
{
   for (unsigned int i=0; i < mPieceTypes.size(); i++) {
      mPieceTypes[i]->mWeights[0].resize(SIZE);
      mPieceTypes[i]->mWeights[1].resize(SIZE);
      for (int square = 0; square < SIZE; square++) {
         mPieceTypes[i]->mWeights[0][square] = 0;
         mPieceTypes[i]->mWeights[1][square] = 0;
      }
   }
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  Reset
// Description:  Resets the game to its initial state
//--------------------------------------------------------------------------
void ChuShogi::Reset() 
{
   unsigned int i;
   int piecetype, color, promoted;
   
   // Remove old pieces from the board and delete them
   for (color = 0; color < 2; color++) {
      mPieces[color].clear();
   }

   // Re-initialize pointers on board squares to the NULL pointer
   mpBoard->mSquares.assign(SIZE, (Piece*)0);

   // Re-initialize the board hash key to an empty board key
   mpBoard->mHashKey = (uint64)0;

   // Create a new set of pieces
   for (i = 0; i < SIZE; i++) {
      if (mStartingPattern[i] != 0) {
         piecetype = (mStartingPattern[i] - 1) % UNPROMOTED_PIECE_TYPES;
         color = (mStartingPattern[i] - 1) / UNPROMOTED_PIECE_TYPES;
         if (mPromotionMap[piecetype] != NO_PROMOTION) {
            promoted = mPromotionMap[piecetype];
            mPieces[color].push_back(
               Piece(mPieceTypes[piecetype], color, i, mPieceTypes[promoted])
               );
         }
         else {
            mPieces[color].push_back(Piece(mPieceTypes[piecetype], color, i));
         }
      }
   }

   int square;

   // At the start of the game there are no crown princes
   mpCrownPrinces[0] = mpCrownPrinces[1] = 0;

   // Place the new pieces on the board in their starting positions
   for (color = 0; color < 2; color++) {
      for (i = 0; i < mPieces[color].size(); i++) {
         square = mPieces[color][i].mSquare;
         piecetype = mPieces[color][i].mTypeValue;
         mpBoard->mSquares[square] =&(mPieces[color][i]);
         
         // Establish pointers to the kings for quick checks 
         // on whether a king has been captured
         if ((piecetype == KING) || (piecetype == JEWEL)) {
            mpKings[color] = mpBoard->mSquares[square];
         }
 
         // Update the hash key
         mpBoard->mHashKey ^= mpBoard->KeyComponents(color, piecetype, square);
      }
   }

   // Resync the boards bitboards
   mpBoard->ResyncBitboards();

   // Set the status to in progress
   mStatus = IN_PROGRESS;

   // MSH-296: rule state and history of the current profile
   mpChuBoard->ResetState(BLACK, -1, vector<int>());
   RestartHistory();
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  CreateMove
// Description:  Returns a pointer to a new move constructed 
//               from a move record
//--------------------------------------------------------------------------
Move* ChuShogi::CreateMove(const MoveRec& moverec)
{
   unsigned int i;
   Piece* mover = (Piece*)moverec.mPiecePtr;
   Move* movePtr = 0;

   // MSH-302: the record names the mover by its piece object, but the
   // position key identifies pieces only by side and type. In a position
   // with the same key, an equal piece can stand on the source square while
   // the recorded piece stands elsewhere or is captured (its square is then
   // stale). A move of that piece would corrupt the board: no hash move.
   if (mover->mCaptured || mpBoard->mSquares[moverec.mSource] != mover) {
      return 0;
   }
   
   // Generate the possible moves that this piece can make
   vector<Move> movelist;
   mover->mpType->GenerateCaptures(movelist, mover);   
   mover->mpType->GenerateNonCaptures(movelist, mover);
   mpMoveGenerator->CheckForPromotions(movelist, mover->mColor);
   PostProcess(movelist, mover->mColor);

   for (i=0; i < movelist.size(); i++) {
      if (movelist[i] == moverec) {
         movePtr = new Move( movelist[i] );
         break;
      }
   }

   return movePtr;   
}

//------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  GetSecondSquares
// Description:  Return a vector of integers representing possible
//               destination squares for the piece at the given 
//               board location when making a second part of a two
//               part move
//------------------------------------------------------------------------
void ChuShogi::GetSecondSquares(int start, int middle, vector<int>& squares)
{
   squares.clear();
   
   Piece* mover = mpBoard->mSquares[start];
   if (!mover) return;

   int type = mover->mpType->mTypeValue;
   if ((type != LION) && (type != SOARING_EAGLE) && 
       (type != HORNED_FALCON)) {
      return;
   }

   vector<int> final_squares;
   int factor = (mover->mColor == BLACK) ? 1 : -1;

   switch (type) {
   case LION:
      final_squares.push_back(middle-WIDTH-1);
      final_squares.push_back(middle-WIDTH);
      final_squares.push_back(middle-WIDTH+1);
      final_squares.push_back(middle-1);
      final_squares.push_back(middle+1);
      final_squares.push_back(middle+WIDTH-1);
      final_squares.push_back(middle+WIDTH);
      final_squares.push_back(middle+WIDTH+1);
      break;
   case SOARING_EAGLE:
      final_squares.push_back(middle - factor*(WIDTH+1));
      final_squares.push_back(middle - factor*(WIDTH-1));
      break;
   case HORNED_FALCON:
      final_squares.push_back(middle - factor*WIDTH);
      break;
   }

   vector<Move> movelist;
   mover->mpType->GenerateCaptures(movelist, mover);
   mover->mpType->GenerateNonCaptures(movelist, mover);
   
   // Allow any game specific processing
   int color = mover->mColor;
   PostProcess(movelist, color);

   Move* movePtr;
   unsigned j;
   squares.push_back(start);
   for (unsigned int i = 0; i < movelist.size(); i++) {
      movePtr = &(movelist[i]);
      if (!movePtr->mValidate || IsValid(movePtr, color)) {
         for (j = 0; j < final_squares.size(); j++) {
            if (final_squares[j] == movelist[i].mDestination) {
               squares.push_back(movelist[i].mDestination);
               break;
            }
         }
      }
   }   
}

// ==========================================================================
// Rules of the profile mshogi.chu.jcsa2019.v1 (MSH-296)
// ==========================================================================

namespace {
   // Must-vary responsibility categories (C07), as in the current rules.
   enum {
      FIRST_QUIET_RETURN_MOVER = 0,
      SOLE_CONTINUOUS_CHECKER,
      CONTINUOUS_CHECKERS,
      SOLE_ATTACKER,
      SIDE_TO_MOVE_FALLBACK
   };

   int KeySide(const string& key, int size)
   {
      return key[size] - 'a';
   }

   // Board edits for a hypothetical position; Put restores what Lift took.
   Piece* Lift(Board* board, int square)
   {
      Piece* piece = board->mSquares[square];
      if (piece) {
         board->mSquares[square] = 0;
         board->mColoredPieces[piece->mColor].set(square, false);
         board->mAllPieces.set(square, false);
         board->mNoPieces.set(square, true);
      }
      return piece;
   }

   void Put(Board* board, int square, Piece* piece)
   {
      if (!piece) return;
      board->mSquares[square] = piece;
      board->mColoredPieces[piece->mColor].set(square, true);
      board->mAllPieces.set(square, true);
      board->mNoPieces.set(square, false);
   }
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  Obligation::operator==
//--------------------------------------------------------------------------
bool ChuShogi::Obligation::operator==(const Obligation& o) const
{
   return occurrences[0] == o.occurrences[0] &&
          occurrences[1] == o.occurrences[1] &&
          occurrences[2] == o.occurrences[2] &&
          progress == o.progress && responsible == o.responsible &&
          category == o.category && closingMover == o.closingMover;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  BaseType
// Description:  Original (unpromoted) type of a piece; the Jewel is a King
//--------------------------------------------------------------------------
int ChuShogi::BaseType(const Piece* piece) const
{
   int type = piece->mPromoted ? piece->mpRelatedType->mTypeValue
                               : piece->mTypeValue;
   return type == JEWEL ? KING : type;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  IsRoyal
// Description:  King and Prince are royal (C01, C06)
//--------------------------------------------------------------------------
bool ChuShogi::IsRoyal(const Piece* piece) const
{
   int type = piece->mTypeValue;
   return type == KING || type == JEWEL || type == CROWN_PRINCE;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  HasRoyal
// Description:  True if the side has a King or a Prince on the board
//--------------------------------------------------------------------------
bool ChuShogi::HasRoyal(int side)
{
   for (size_t i = 0; i < mRoyalCandidates[side].size(); i++) {
      Piece* piece = mRoyalCandidates[side][i];
      if (!piece->mCaptured && IsRoyal(piece)) return true;
   }
   return false;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  WonBeforeMove
// Description:  True if the side to move has already won (C08)
//--------------------------------------------------------------------------
bool ChuShogi::WonBeforeMove(int side)
{
   return GameWon(side);
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  MaterialWinner
// Description:  Winner of the narrow material award (C08), or -1. One side
//               has only a royal; the other has exactly two pieces, at
//               least one royal, none an unpromoted Pawn or Go-between.
//               Dead last-rank Pawns and Lances do not count. If the bare
//               side is to move and can capture a counted piece (the last
//               royal, or to equalize), there is no award yet.
//--------------------------------------------------------------------------
int ChuShogi::MaterialWinner(bool history)
{
   if (mpChuBoard->Counted(BLACK) + mpChuBoard->Counted(WHITE) != 3) return -1;

   vector<Piece*> pieces[2];
   for (int color = 0; color < 2; color++) {
      for (size_t i = 0; i < mPieces[color].size(); i++) {
         Piece* piece = &(mPieces[color][i]);
         if (!piece->mCaptured && !mpChuBoard->IsDead(piece))
            pieces[color].push_back(piece);
      }
   }

   for (int bare = 0; bare < 2; bare++) {
      int strong = 1 - bare;
      if (pieces[bare].size() != 1 || !IsRoyal(pieces[bare][0]) ||
          pieces[strong].size() != 2) continue;
      bool royal = false, qualifying = true;
      for (int i = 0; i < 2; i++) {
         Piece* piece = pieces[strong][i];
         if (IsRoyal(piece)) royal = true;
         if (piece->mTypeValue == PAWN || piece->mTypeValue == GO_BETWEEN)
            qualifying = false;
      }
      if (!royal || !qualifying) continue;
      if (bare == mpChuBoard->SideToMove()) {
         vector<Move> replies;
         GenerateLocal(replies, bare, true);
         for (size_t i = 0; i < replies.size(); i++) {
            if (history && !HistoryPermits(replies[i], bare)) continue;
            for (size_t j = 0; j < replies[i].mCaptures.size(); j++) {
               if (!mpChuBoard->IsDead(replies[i].mCaptures[j])) return -1;
            }
         }
      }
      return strong;
   }
   return -1;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  Royals
// Description:  Squares of the King and Prince of the side
//--------------------------------------------------------------------------
vector<int> ChuShogi::Royals(int side)
{
   vector<int> squares;
   for (size_t i = 0; i < mRoyalCandidates[side].size(); i++) {
      Piece* piece = mRoyalCandidates[side][i];
      if (!piece->mCaptured && IsRoyal(piece)) squares.push_back(piece->mSquare);
   }
   return squares;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  CaptureAll
// Description:  True if one allowed opponent action captures every royal
//               of the victim; in the game position the must-vary rule
//               applies to the side to move (C06)
//--------------------------------------------------------------------------
bool ChuShogi::CaptureAll(int victim)
{
   vector<int> targets = Royals(victim);
   if (targets.empty()) return false;
   int attacker = 1 - victim;
   bool toMove = attacker == mpChuBoard->SideToMove();
   vector<Move> actions;
   GenerateLocal(actions, attacker, true);
   for (size_t i = 0; i < actions.size(); i++) {
      size_t hit = 0;
      for (size_t t = 0; t < targets.size(); t++) {
         for (size_t j = 0; j < actions[i].mCaptures.size(); j++) {
            if (actions[i].mCaptures[j]->mSquare == targets[t]) {
               hit++;
               break;
            }
         }
      }
      if (hit == targets.size() &&
          (!toMove || HistoryPermits(actions[i], attacker)))
         return true;
   }
   return false;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  Adjudicate
// Description:  Winner in the game position, or -1: last royal captured,
//               the finite immediate mate test (with mate), and the
//               material award (C06, C08). The search does not use the
//               mate test; it finds the actual royal capture one ply
//               later, as the search of the current engine does.
//--------------------------------------------------------------------------
int ChuShogi::Adjudicate(bool mate)
{
   int side = mpChuBoard->SideToMove();
   if (!HasRoyal(side)) return 1 - side;
   if (!HasRoyal(1 - side)) return side;
   if (mate && Royals(side).size() == 1 && CaptureAll(side)) {
      vector<Move> replies;
      GenerateLocal(replies, side, false);
      bool escaped = false;
      bool adjudicating = mAdjudicating;
      mAdjudicating = true;
      for (size_t i = 0; i < replies.size() && !escaped; i++) {
         if (!HistoryPermits(replies[i], side)) continue;
         Move reply(replies[i]);
         MakeMove(&reply);
         int other = Adjudicate(false);
         bool captured = other < 0 && CaptureAll(side);
         UnmakeMove(&reply);
         if (other >= 0 || !captured) escaped = true;
      }
      mAdjudicating = adjudicating;
      if (!escaped) return 1 - side;
   }
   return MaterialWinner(true);
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  UpdateStatus
// Description:  Status of the game position after the history is updated
//--------------------------------------------------------------------------
void ChuShogi::UpdateStatus()
{
   if (mAdjudicating) return;
   int winner = Adjudicate(true);
   mStatus = winner == BLACK ? BLACK_WIN
           : winner == WHITE ? WHITE_WIN : IN_PROGRESS;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  PromotionAllowed
// Description:  Promotion is optional and needs an entry into the zone,
//               or a capture in or from the zone; a Pawn may also promote
//               on its last rank (C04)
//--------------------------------------------------------------------------
bool ChuShogi::PromotionAllowed(const Move& move, int side)
{
   bool source = mpBoard->mPromotionZones[side].test(move.mSource);
   bool destination = mpBoard->mPromotionZones[side].test(move.mDestination);
   bool capture = !move.mCaptures.empty();
   int row = move.mDestination / WIDTH;
   bool lastRank = row == (side == BLACK ? 0 : HEIGHT - 1);
   return (!source && destination) || (capture && (source || destination)) ||
          (move.mpMover->mTypeValue == PAWN && lastRank);
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  DefendedAfter
// Description:  True if the victim side defends the square of the
//               captured Lion in the position with the mover lifted from
//               its origin (final is false), or in the position after the
//               move (final is true)
//--------------------------------------------------------------------------
bool ChuShogi::DefendedAfter(const Move& move, int square, int victimSide,
                             bool final)
{
   Piece* mover = Lift(mpBoard, move.mSource);
   vector<Piece*> victims;
   bool placed = false;
   if (final) {
      for (size_t i = 0; i < move.mCaptures.size(); i++) {
         victims.push_back(Lift(mpBoard, move.mCaptures[i]->mSquare));
      }
      if (!mpBoard->mSquares[move.mDestination]) {
         Put(mpBoard, move.mDestination, mover);
         placed = true;
      }
   }

   bool result = mpChuBoard->Defended(victimSide, square);

   if (placed) Lift(mpBoard, move.mDestination);
   for (size_t i = victims.size(); i > 0; i--) {
      Put(mpBoard, move.mCaptures[i - 1]->mSquare, victims[i - 1]);
   }
   Put(mpBoard, move.mSource, mover);
   return result;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  LionLawAllows
// Description:  Lion capture law (C05). A capture of a Lion follows an
//               earlier qualifying capture of the same action (not an
//               unpromoted Pawn or Go-between), or it is not protected
//               after a non-Lion took a Lion, and a Lion that captures it
//               from distance two finds it undefended both with the
//               attacker lifted from its origin and after the move.
//--------------------------------------------------------------------------
bool ChuShogi::LionLawAllows(const Move& move)
{
   const vector<Piece*>& captures = move.mCaptures;
   for (size_t i = 0; i < captures.size(); i++) {
      Piece* victim = captures[i];
      if (victim->mTypeValue != LION) continue;
      bool qualifying = false;
      for (size_t j = 0; j < i; j++) {
         int type = captures[j]->mTypeValue;
         if (type != PAWN && type != GO_BETWEEN) qualifying = true;
      }
      if (qualifying) continue;
      if (mpChuBoard->IsProtected(victim->mColor, victim->mSquare)) return false;
      if (move.mpMover->mTypeValue == LION &&
          mpBoard->Distance(move.mSource, victim->mSquare) > 1 &&
          (DefendedAfter(move, victim->mSquare, victim->mColor, false) ||
           DefendedAfter(move, victim->mSquare, victim->mColor, true)))
         return false;
   }
   return true;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  LocalFilter
// Description:  Keeps the moves that the position allows; with history,
//               also applies the must-vary rule of the game position
//--------------------------------------------------------------------------
void ChuShogi::LocalFilter(vector<Move>& movelist, int side, bool history)
{
   size_t kept = 0;
   for (size_t i = 0; i < movelist.size(); i++) {
      Move& move = movelist[i];
      if (move.mPromote && !PromotionAllowed(move, side)) continue;
      bool lion = false;
      for (size_t j = 0; j < move.mCaptures.size(); j++) {
         if (move.mCaptures[j]->mTypeValue == LION) lion = true;
      }
      if (lion && !LionLawAllows(move)) continue;
      if (history && !HistoryPermits(move, side)) continue;
      // The search need not validate this move again.
      move.mValidate = false;
      if (kept != i) movelist[kept] = move;
      kept++;
   }
   movelist.erase(movelist.begin() + kept, movelist.end());
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  PostProcess
// Description:  Removes the moves that the rules do not allow. The
//               must-vary rule applies only in the game position, as in
//               the current engine.
//--------------------------------------------------------------------------
void ChuShogi::PostProcess(vector<Move>& movelist, int side)
{
   bool root = mpChuBoard->Depth() == (int)mHashKeys.size() &&
               side == mpChuBoard->SideToMove();
   LocalFilter(movelist, side, root && !mObligations.back().empty());
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  GenerateLocal
// Description:  Moves (or captures only) that the position allows
//--------------------------------------------------------------------------
void ChuShogi::GenerateLocal(vector<Move>& movelist, int side, bool captures)
{
   for (size_t i = 0; i < mPieces[side].size(); i++) {
      Piece* piece = &(mPieces[side][i]);
      if (piece->mCaptured) continue;
      piece->GenerateCaptures(movelist);
      if (!captures) piece->GenerateNonCaptures(movelist);
   }
   mpMoveGenerator->CheckForPromotions(movelist, side);
   LocalFilter(movelist, side, false);
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  CaptureInfluence
// Description:  Sorted (origin, victim square) pairs of the allowed
//               captures of the side (C07 checks and attacks)
//--------------------------------------------------------------------------
void ChuShogi::CaptureInfluence(int side, vector<pair<int,int> >& pairs)
{
   vector<Move> moves;
   GenerateLocal(moves, side, true);
   pairs.clear();
   for (size_t i = 0; i < moves.size(); i++) {
      for (size_t j = 0; j < moves[i].mCaptures.size(); j++) {
         pairs.push_back(std::make_pair(moves[i].mSource,
                                        moves[i].mCaptures[j]->mSquare));
      }
   }
   std::sort(pairs.begin(), pairs.end());
   pairs.erase(std::unique(pairs.begin(), pairs.end()), pairs.end());
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  RepetitionKey
// Description:  Original identity, promotion and owner on each square,
//               side to move and Lion protection (C07)
//--------------------------------------------------------------------------
string ChuShogi::RepetitionKey()
{
   string key(SIZE + 2, '\0');
   for (int square = 0; square < SIZE; square++) {
      Piece* piece = mpBoard->mSquares[square];
      if (piece) {
         key[square] = (char)(1 + piece->mColor * 64 + BaseType(piece) * 2 +
                              (piece->mPromoted ? 1 : 0));
      }
   }
   key[SIZE] = (char)('a' + mpChuBoard->SideToMove());
   key[SIZE + 1] = (char)('a' + 1 + mpChuBoard->ProtectionOwner());
   const vector<int>& squares = mpChuBoard->ProtectedSquares();
   for (size_t i = 0; i < squares.size(); i++) {
      key += (char)(1 + squares[i]);
   }
   return key;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  RestartHistory
// Description:  The current position becomes the root of the history
//--------------------------------------------------------------------------
void ChuShogi::RestartHistory()
{
   for (int color = 0; color < 2; color++) {
      mRoyalCandidates[color].clear();
      for (size_t i = 0; i < mPieces[color].size(); i++) {
         Piece* piece = &(mPieces[color][i]);
         int base = BaseType(piece);
         if (!piece->mCaptured && (base == KING || base == DRUNK_ELEPHANT))
            mRoyalCandidates[color].push_back(piece);
      }
   }
   mAdjudicating = false;
   mHashKeys.clear();
   mKeys.clear();
   mKeys.push_back(RepetitionKey());
   mPlies.clear();
   mObligations.clear();
   mObligations.push_back(vector<Obligation>());
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  MakeMove
// Description:  Makes a game move and extends the history (C07)
//--------------------------------------------------------------------------
void ChuShogi::MakeMove(Move* move)
{
   int actor = move->mpMover->mColor;
   vector<pair<int,int> > before, after;
   CaptureInfluence(actor, before);

   Game::MakeMove(move);

   CaptureInfluence(actor, after);
   Ply ply;
   ply.actor = actor;
   ply.quietReturn = move->mDestination == move->mSource &&
                     move->mCaptures.empty();
   ply.attack = false;
   for (size_t i = 0; i < after.size(); i++) {
      if (after[i].first == move->mDestination ||
          !std::binary_search(before.begin(), before.end(), after[i]))
         ply.attack = true;
   }
   vector<int> royals = Royals(1 - actor);
   ply.check = false;
   if (royals.size() == 1) {
      for (size_t i = 0; i < after.size(); i++) {
         if (after[i].second == royals[0]) ply.check = true;
      }
   }
   mPlies.push_back(ply);
   mKeys.push_back(RepetitionKey());
   vector<Obligation> obligations = DeriveObligations();
   mObligations.push_back(obligations);
   UpdateStatus();
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  UnmakeMove
// Description:  Takes back the last game move
//--------------------------------------------------------------------------
void ChuShogi::UnmakeMove(Move* move)
{
   Game::UnmakeMove(move);
   mPlies.pop_back();
   mKeys.pop_back();
   mObligations.pop_back();
   UpdateStatus();
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  DeriveObligations
// Description:  Obligations after the last ply: continued witnesses and
//               new pairs of equal completed cycles that end in the
//               current position (C07)
//--------------------------------------------------------------------------
vector<ChuShogi::Obligation> ChuShogi::DeriveObligations()
{
   int n = (int)mPlies.size();
   vector<Obligation> out;
   const vector<Obligation>& previous = mObligations.back();
   for (size_t i = 0; i < previous.size(); i++) {
      const Obligation& o = previous[i];
      int b = o.occurrences[1], c = o.occurrences[2];
      if (o.progress + 1 < c - b && mKeys[n] == mKeys[b + o.progress + 1]) {
         Obligation next = o;
         next.progress++;
         out.push_back(next);
      }
   }
   vector<int> occurrences;
   for (int i = 0; i <= n; i++) {
      if (mKeys[i] == mKeys[n]) occurrences.push_back(i);
   }
   for (int k = (int)occurrences.size() - 2; k >= 0; k--) {
      int b = occurrences[k];
      int period = n - b;
      if (b < period) break;
      int a = b - period;
      if (period < 2) continue;
      bool equal = true;
      for (int i = 0; i <= period && equal; i++) {
         if (mKeys[a + i] != mKeys[b + i]) equal = false;
      }
      if (!equal) continue;
      Obligation o;
      o.occurrences[0] = a;
      o.occurrences[1] = b;
      o.occurrences[2] = n;
      o.progress = 0;
      CycleResponsibility(b, n, o);
      o.closingMover = mPlies[n - 1].actor;
      if (std::find(out.begin(), out.end(), o) == out.end()) out.push_back(o);
   }
   return out;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  CycleResponsibility
// Description:  Who must vary (C07): the first actor of a streak of quiet
//               returns; else continuous checkers of a sole royal; else a
//               sole attacker; else the side to move at the repetition
//--------------------------------------------------------------------------
void ChuShogi::CycleResponsibility(int b, int n, Obligation& o)
{
   bool bothPass = true;
   bool checks[2] = {true, true};
   bool attacks[2] = {true, true};
   for (int i = b; i < n; i++) {
      const Ply& ply = mPlies[i];
      if (!ply.quietReturn) bothPass = false;
      if (!ply.check) checks[ply.actor] = false;
      if (!ply.attack) attacks[ply.actor] = false;
   }
   o.responsible.clear();
   if (bothPass) {
      int start = 0;
      for (int i = 0; i < n; i++) {
         if (!mPlies[i].quietReturn) start = i + 1;
      }
      o.responsible.push_back(mPlies[start].actor);
      o.category = FIRST_QUIET_RETURN_MOVER;
   }
   else if (checks[BLACK] || checks[WHITE]) {
      for (int side = 0; side < 2; side++) {
         if (checks[side]) o.responsible.push_back(side);
      }
      o.category = checks[BLACK] && checks[WHITE] ? CONTINUOUS_CHECKERS
                                                  : SOLE_CONTINUOUS_CHECKER;
   }
   else if (attacks[BLACK] != attacks[WHITE]) {
      o.responsible.push_back(attacks[BLACK] ? BLACK : WHITE);
      o.category = SOLE_ATTACKER;
   }
   else {
      o.responsible.push_back(KeySide(mKeys[n], SIZE));
      o.category = SIDE_TO_MOVE_FALLBACK;
   }
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  PermitsNext
// Description:  False if the next position continues a cycle and the
//               actor is responsible and has its last move before the
//               prospective fourth occurrence (C07)
//--------------------------------------------------------------------------
bool ChuShogi::PermitsNext(const string& next, int actor)
{
   const vector<Obligation>& obligations = mObligations.back();
   for (size_t k = 0; k < obligations.size(); k++) {
      const Obligation& o = obligations[k];
      int b = o.occurrences[1], c = o.occurrences[2];
      int period = c - b;
      if (o.progress >= period || next != mKeys[b + o.progress + 1]) continue;
      int last = -1;
      for (int i = 0; i < period; i++) {
         if (KeySide(mKeys[b + i], SIZE) == actor) last = i;
      }
      bool responsible = std::find(o.responsible.begin(), o.responsible.end(),
                                   actor) != o.responsible.end();
      if (responsible && last == o.progress) return false;
   }
   return true;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  HistoryPermits
// Description:  Must-vary admission of a move in the game position
//--------------------------------------------------------------------------
bool ChuShogi::HistoryPermits(const Move& move, int side)
{
   if (mObligations.back().empty()) return true;
   Move copy(move);
   mpBoard->MakeMove(&copy);
   string next = RepetitionKey();
   mpBoard->UnmakeMove(&copy);
   return PermitsNext(next, side);
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  VerifyMove
// Description:  True if the side to move may make this move here (local
//               rules, without the must-vary rule); read-only check
//--------------------------------------------------------------------------
bool ChuShogi::VerifyMove(const Move& move)
{
   int side = move.mpMover->mColor;
   if (side != mpChuBoard->SideToMove()) return false;
   vector<Move> moves;
   GenerateLocal(moves, side, false);
   for (size_t i = 0; i < moves.size(); i++) {
      if (moves[i] == move && moves[i].mCaptures == move.mCaptures) return true;
   }
   return false;
}

//--------------------------------------------------------------------------
//       Class:  ChuShogi
//      Method:  Setup
// Description:  Replaces the position by the given pieces with an empty
//               history (for rule checks of the benchmark interface)
//--------------------------------------------------------------------------
bool ChuShogi::Setup(const vector<Placement>& pieces, int sideToMove)
{
   int counts[2] = {0, 0};
   vector<bool> used(SIZE, false);
   for (size_t i = 0; i < pieces.size(); i++) {
      const Placement& p = pieces[i];
      if (p.square < 0 || p.square >= SIZE || used[p.square] ||
          p.color < 0 || p.color > 1 || p.type < 0 ||
          p.type >= UNPROMOTED_PIECE_TYPES ||
          (p.promoted && mPromotionMap[p.type] == NO_PROMOTION) ||
          ++counts[p.color] > PIECE_COUNT)
         return false;
      used[p.square] = true;
   }

   for (int color = 0; color < 2; color++) mPieces[color].clear();
   mpBoard->mSquares.assign(SIZE, (Piece*)0);
   for (size_t i = 0; i < pieces.size(); i++) {
      const Placement& p = pieces[i];
      int promoted = mPromotionMap[p.type];
      if (promoted != NO_PROMOTION) {
         mPieces[p.color].push_back(Piece(mPieceTypes[p.type], p.color,
                                          p.square, mPieceTypes[promoted]));
      }
      else {
         mPieces[p.color].push_back(Piece(mPieceTypes[p.type], p.color,
                                          p.square));
      }
      if (p.promoted) {
         // As Board::MakeMove promotes: the value stays the original one.
         Piece& piece = mPieces[p.color].back();
         PieceType* type = piece.mpType;
         piece.mpType = piece.mpRelatedType;
         piece.mpRelatedType = type;
         piece.mPromoted = true;
         piece.mTypeValue = piece.mpType->mTypeValue;
      }
   }
   // The move generator visits PIECE_COUNT slots of each side.
   for (int color = 0; color < 2; color++) {
      while ((int)mPieces[color].size() < PIECE_COUNT) {
         mPieces[color].push_back(Piece(mPieceTypes[PAWN], color, 0));
         mPieces[color].back().mCaptured = true;
      }
   }
   mpKings[0] = mpKings[1] = 0;
   mpCrownPrinces[0] = mpCrownPrinces[1] = 0;
   for (int color = 0; color < 2; color++) {
      for (size_t i = 0; i < mPieces[color].size(); i++) {
         Piece* piece = &(mPieces[color][i]);
         if (piece->mCaptured) continue;
         mpBoard->mSquares[piece->mSquare] = piece;
         if (!mpKings[color] && BaseType(piece) == KING) mpKings[color] = piece;
      }
   }
   mpBoard->ResyncBitboards();
   mpChuBoard->ResetState(sideToMove, -1, vector<int>());
   RestartHistory();
   UpdateStatus();
   return true;
}
