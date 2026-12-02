////////////////////////////////////////////////////////////////////////////
// Name:         TenjikuShogi.cpp
// Description:  Interface for a class that represents the 
//               game of Tenjiku Shogi
// Created:      08/27/2004 06:15:34 Eastern Standard Time
// Last Updated: $Date: 2004/09/18 22:17:46 $
// Revision:     $Revision: 1.1 $
// Author:       John Weathers
// Email:        hotanguish@hotmail.com
// Copyright:    (c) 2004 John Weathers
////////////////////////////////////////////////////////////////////////////

// STL declaration
#include <string>
#include <vector>

// mShogi header files
#include "common.hpp"
#include "TenjikuShogi.hpp"
#include "TenjikuBoard.hpp"
#include "MoveRec.hpp"
#include "MoveGenerator.hpp"
#include "Evaluator.hpp"
#include "Notator.hpp"

// Tenjiku Shogi Pieces header files
#include "Pawn.hpp"
#include "Dog.hpp"
#include "Knight.hpp"
#include "IronGeneral.hpp"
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
#include "SideSoldier.hpp"
#include "VerticalMover.hpp"
#include "VerticalSoldier.hpp"
#include "Bishop.hpp"
#include "Rook.hpp"
#include "DragonHorse.hpp"
#include "DragonKing.hpp"
#include "ChariotSoldier.hpp"
#include "HornedFalcon.hpp"
#include "SoaringEagle.hpp"
#include "FreeKing.hpp"
#include "FreeEagle.hpp"
#include "WaterBuffalo.hpp"
#include "Lion.hpp"
#include "LionHawk.hpp"
#include "BishopGeneral.hpp"
#include "RookGeneral.hpp"
#include "ViceGeneral.hpp"
#include "GreatGeneral.hpp"
#include "FireDemon.hpp"
#include "King.hpp"
#include "Jewel.hpp"
#include "Tokin.hpp"
#include "MultiGeneral.hpp"
#include "FlyingStag.hpp"
#include "CrownPrince.hpp"
#include "Whale.hpp"
#include "WhiteHorse.hpp"
#include "FreeBoar.hpp"
#include "FlyingOx.hpp"
#include "HeavenlyTetrarchs.hpp"

// Define useful shorthand for describing initial board lay out
#define bK   TenjikuShogi::JEWEL + 1
#define bFiD TenjikuShogi::FIRE_DEMON + 1
#define bGGn TenjikuShogi::GREAT_GENERAL + 1
#define bVGn TenjikuShogi::VICE_GENERAL + 1
#define bRGn TenjikuShogi::ROOK_GENERAL + 1
#define bBGn TenjikuShogi::BISHOP_GENERAL + 1
#define bLHk TenjikuShogi::LION_HAWK + 1
#define bLn  TenjikuShogi::LION + 1
#define bWBf TenjikuShogi::WATER_BUFFALO + 1
#define bFEg TenjikuShogi::FREE_EAGLE + 1
#define bFK  TenjikuShogi::FREE_KING + 1
#define bSE  TenjikuShogi::SOARING_EAGLE + 1
#define bHF  TenjikuShogi::HORNED_FALCON + 1
#define bChS TenjikuShogi::CHARIOT_SOLDIER + 1
#define bDK  TenjikuShogi::DRAGON_KING + 1
#define bDH  TenjikuShogi::DRAGON_HORSE + 1
#define bR   TenjikuShogi::ROOK + 1
#define bB   TenjikuShogi::BISHOP + 1
#define bVSo TenjikuShogi::VERTICAL_SOLDIER + 1
#define bVM  TenjikuShogi::VERTICAL_MOVER + 1
#define bSSo TenjikuShogi::SIDE_SOLDIER + 1
#define bSM  TenjikuShogi::SIDE_MOVER + 1
#define bPh  TenjikuShogi::PHOENIX + 1
#define bKy  TenjikuShogi::KYLIN + 1
#define bRC  TenjikuShogi::REVERSE_CHARIOT + 1
#define bL   TenjikuShogi::LANCE + 1
#define bG   TenjikuShogi::GOLD_GENERAL + 1
#define bDE  TenjikuShogi::DRUNK_ELEPHANT + 1
#define bBT  TenjikuShogi::BLIND_TIGER + 1
#define bFL  TenjikuShogi::FEROCIOUS_LEOPARD + 1
#define bS   TenjikuShogi::SILVER_GENERAL + 1
#define bC   TenjikuShogi::COPPER_GENERAL + 1
#define bI   TenjikuShogi::IRON_GENERAL + 1
#define bN   TenjikuShogi::KNIGHT + 1
#define bDg  TenjikuShogi::DOG + 1
#define bP   TenjikuShogi::PAWN + 1

#define wK   TenjikuShogi::KING  + 38
#define wFiD TenjikuShogi::FIRE_DEMON  + 38
#define wGGn TenjikuShogi::GREAT_GENERAL  + 38
#define wVGn TenjikuShogi::VICE_GENERAL  + 38
#define wRGn TenjikuShogi::ROOK_GENERAL  + 38
#define wBGn TenjikuShogi::BISHOP_GENERAL  + 38
#define wLHk TenjikuShogi::LION_HAWK  + 38
#define wLn  TenjikuShogi::LION  + 38
#define wWBf TenjikuShogi::WATER_BUFFALO  + 38
#define wFEg TenjikuShogi::FREE_EAGLE  + 38
#define wFK  TenjikuShogi::FREE_KING  + 38
#define wSE  TenjikuShogi::SOARING_EAGLE  + 38
#define wHF  TenjikuShogi::HORNED_FALCON  + 38
#define wChS TenjikuShogi::CHARIOT_SOLDIER  + 38
#define wDK  TenjikuShogi::DRAGON_KING  + 38
#define wDH  TenjikuShogi::DRAGON_HORSE  + 38
#define wR   TenjikuShogi::ROOK  + 38
#define wB   TenjikuShogi::BISHOP  + 38
#define wVSo TenjikuShogi::VERTICAL_SOLDIER  + 38
#define wVM  TenjikuShogi::VERTICAL_MOVER  + 38
#define wSSo TenjikuShogi::SIDE_SOLDIER  + 38
#define wSM  TenjikuShogi::SIDE_MOVER  + 38
#define wPh  TenjikuShogi::PHOENIX  + 38
#define wKy  TenjikuShogi::KYLIN  + 38
#define wRC  TenjikuShogi::REVERSE_CHARIOT  + 38
#define wL   TenjikuShogi::LANCE  + 38
#define wG   TenjikuShogi::GOLD_GENERAL  + 38
#define wDE  TenjikuShogi::DRUNK_ELEPHANT  + 38
#define wBT  TenjikuShogi::BLIND_TIGER  + 38
#define wFL  TenjikuShogi::FEROCIOUS_LEOPARD  + 38
#define wS   TenjikuShogi::SILVER_GENERAL  + 38
#define wC   TenjikuShogi::COPPER_GENERAL  + 38
#define wI   TenjikuShogi::IRON_GENERAL  + 38
#define wN   TenjikuShogi::KNIGHT  + 38
#define wDg  TenjikuShogi::DOG  + 38
#define wP   TenjikuShogi::PAWN  + 38

using std::vector;
using std::map;
using std::make_pair;

// Constants
const int TenjikuShogi::WIDTH;
const int TenjikuShogi::HEIGHT;
const int TenjikuShogi::SIZE;
const int TenjikuShogi::PIECE_COUNT;
const int TenjikuShogi::PIECE_TYPES;

// Array that defines the inital board lay out
const int TenjikuShogi::mStartingPattern[] = {
   wL,   wN,   wFL,  wI,   wC,   wS,   wG,   wK,   
   wDE,  wG,   wS,   wC,   wI,   wFL,  wN,   wL,
   wRC,  0,    wChS, wChS, 0,    wBT,  wKy,  wLn,
   wFK,  wPh,  wBT,  0,    wChS, wChS, 0,    wRC,
   wSSo, wVSo, wB,   wDH,  wDK,  wWBf, wFiD, wLHk,
   wFEg, wFiD, wWBf, wDK,  wDH,  wB,   wVSo, wSSo,
   wSM,  wVM,  wR,   wHF,  wSE,  wBGn, wRGn, wGGn,
   wVGn, wRGn, wBGn, wSE,  wHF,  wR,   wVM,  wSM,
   wP,   wP  , wP,   wP,   wP,   wP,   wP,   wP,   
   wP,   wP  , wP,   wP,   wP,   wP,   wP,   wP,   
   0,    0,    0,    0,    wDg,  0,    0,    0,
   0,    0,    0,    wDg,  0,    0,    0,    0,
   0,    0,    0,    0,    0,    0,    0,    0,
   0,    0,    0,    0,    0,    0,    0,    0,
   0,    0,    0,    0,    0,    0,    0,    0,
   0,    0,    0,    0,    0,    0,    0,    0,
   0,    0,    0,    0,    0,    0,    0,    0,
   0,    0,    0,    0,    0,    0,    0,    0,
   0,    0,    0,    0,    0,    0,    0,    0,
   0,    0,    0,    0,    0,    0,    0,    0,
   0,    0,    0,    0,    bDg,  0,    0,    0,
   0,    0,    0,    bDg,  0,    0,    0,    0,
   bP,   bP  , bP,   bP,   bP,   bP,   bP,   bP,   
   bP,   bP  , bP,   bP,   bP,   bP,   bP,   bP,   
   bSM,  bVM,  bR,   bHF,  bSE,  bBGn, bRGn, bVGn,
   bGGn, bRGn, bBGn, bSE,  bHF,  bR,   bVM,  bSM,
   bSSo, bVSo, bB,   bDH,  bDK,  bWBf, bFiD, bFEg,
   bLHk, bFiD, bWBf, bDK,  bDH,  bB,   bVSo, bSSo,
   bRC,  0,    bChS, bChS, 0,    bBT,  bPh,  bFK,
   bLn,  bKy,  bBT,  0,    bChS, bChS, 0,    bRC,
   bL,   bN,   bFL,  bI,   bC,   bS,   bG,   bDE,   
   bK,   bG,   bS,   bC,   bI,   bFL,  bN,   bL
};

// Array that defines promotions
const int TenjikuShogi::mPromotionMap[] = {
  // PAWN,  DOG,           KNIGHT,       IRON_GENERAL,     COPPER_GENERAL,
     TOKIN, MULTI_GENERAL, SIDE_SOLDIER, VERTICAL_SOLDIER, SIDE_MOVER,
  // SILVER_GENERAL, FEROCIOUS_LEOPARD, BLIND_TIGER, 
     VERTICAL_MOVER, BISHOP,            FLYING_STAG, 
  // DRUNK_ELEPHANT, GOLD_GENERAL, LANCE,       REVERSE_CHARIOT,
     CROWN_PRINCE,   ROOK,         WHITE_HORSE, WHALE,
  // KYLIN, PHOENIX,   SIDE_MOVER, SIDE_SOLDIER,
     LION,  FREE_KING, FREE_BOAR,  WATER_BUFFALO,
  // VERTICAL_MOVER, VERTICAL_SOLDIER,
     FLYING_OX,      CHARIOT_SOLDIER,
  // BISHOP,       ROOK,        DRAGON_HORSE,  DRAGON_KING,
     DRAGON_HORSE, DRAGON_KING, HORNED_FALCON, SOARING_EAGLE,
  // CHARIOT_SOLDIER,    HORNED_FALCON,  SOARING_EAGLE, 
     HEAVENLY_TETRARCHS, BISHOP_GENERAL, ROOK_GENERAL, 
  // FREE_KING,  FREE_EAGLE,   WATER_BUFFALO,
     FREE_EAGLE, NO_PROMOTION, FIRE_DEMON,
  // LION,      LION_HAWK,    BISHOP_GENERAL, ROOK_GENERAL, 
     LION_HAWK, NO_PROMOTION, VICE_GENERAL,   GREAT_GENERAL, 
  // VICE_GENERAL, GREAT_GENERAL, FIRE_DEMON,   KING,         JEWEL
     NO_PROMOTION, NO_PROMOTION,  NO_PROMOTION, NO_PROMOTION, NO_PROMOTION
};

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  TenjikuShogi
// Description:  Create an instance of a tenjiku shogi game
//--------------------------------------------------------------------------
TenjikuShogi::TenjikuShogi(int profile)
{
   mProfile = profile;

   // Create a 16x16 board
   mpBoard = new TenjikuBoard(WIDTH, HEIGHT, 5, PIECE_TYPES);
   mpTenjikuBoard = (TenjikuBoard*)mpBoard;

   // Create the piece types that we need
   mPieceTypes.push_back( new Pawn(mpBoard, 1000, PAWN) );
   mPieceTypes.push_back( new Dog(mpBoard, 1200, DOG) );
   mPieceTypes.push_back( new Knight(mpBoard, 1371, KNIGHT) );
   mPieceTypes.push_back( new IronGeneral(mpBoard, 1892, IRON_GENERAL) );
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
   mPieceTypes.push_back( new SideSoldier(mpBoard, 5453, SIDE_SOLDIER) );
   mPieceTypes.push_back( new VerticalMover(mpBoard, 5620, VERTICAL_MOVER) );
   mPieceTypes.push_back( new VerticalSoldier(mpBoard, 5535, VERTICAL_SOLDIER) );
   mPieceTypes.push_back( new Bishop(mpBoard, 8644, BISHOP) );
   mPieceTypes.push_back( new Rook(mpBoard, 8776, ROOK) );
   mPieceTypes.push_back( new DragonHorse(mpBoard, 11456, DRAGON_HORSE) );
   mPieceTypes.push_back( new DragonKing(mpBoard, 11631, DRAGON_KING) );
   mPieceTypes.push_back( new ChariotSoldier(mpBoard, 12233, CHARIOT_SOLDIER) );
   mPieceTypes.push_back( new HornedFalcon(mpBoard, 12451, HORNED_FALCON) );
   mPieceTypes.push_back( new SoaringEagle(mpBoard, 12672, SOARING_EAGLE) );
   mPieceTypes.push_back( new FreeKing(mpBoard, 13800, FREE_KING) );
   mPieceTypes.push_back( new FreeEagle(mpBoard, 14027, FREE_EAGLE,
                                        mProfile) );
   mPieceTypes.push_back( new WaterBuffalo(mpBoard, 14300, WATER_BUFFALO) );
   mPieceTypes.push_back( new Lion(mpBoard, 14578, LION) );
   mPieceTypes.push_back( new LionHawk(mpBoard, 14817, LION_HAWK) );
   // Ranks of the jumping generals: Bishop and Rook General 1, Vice
   // General 2, Great General 3; King and Crown Prince 4 (MSH-297)
   mPieceTypes.push_back( new BishopGeneral(mpBoard, 15182, BISHOP_GENERAL,
                                            1, &mRankMap, mProfile) );
   mPieceTypes.push_back( new RookGeneral(mpBoard, 15415, ROOK_GENERAL,
                                          1, &mRankMap, mProfile) );
   mPieceTypes.push_back( new ViceGeneral(mpBoard, 18120, VICE_GENERAL,
                                          2, &mRankMap, mProfile) );
   mPieceTypes.push_back( new GreatGeneral(mpBoard, 18398, GREAT_GENERAL,
                                           3, &mRankMap, mProfile) );
   PieceType* typePtr = new FireDemon(mpBoard, 55194, FIRE_DEMON);
   mPieceTypes.push_back( typePtr );
   mPieceTypes.push_back( new King(mpBoard, 650000, KING) );
   mPieceTypes.push_back( new Jewel(mpBoard, 650000, JEWEL) );
  
   mRankMap.insert(make_pair((int)KING, 4));
   mRankMap.insert(make_pair((int)JEWEL, 4));
   mRankMap.insert(make_pair((int)CROWN_PRINCE, 4));
   
   mPieceTypes.push_back( new Tokin(mpBoard, 1501, TOKIN) );
   mPieceTypes.push_back( new MultiGeneral(mpBoard, 5494, MULTI_GENERAL) );
   mPieceTypes.push_back( new FlyingStag(mpBoard, 4810, FLYING_STAG) );
   mPieceTypes.push_back( new CrownPrince(mpBoard, 5135, CROWN_PRINCE) );
   mPieceTypes.push_back( new Whale(mpBoard, 5240, WHALE) );
   mPieceTypes.push_back( new WhiteHorse(mpBoard, 5276, WHITE_HORSE) );
   mPieceTypes.push_back( new FreeBoar(mpBoard, 9234, FREE_BOAR) );
   mPieceTypes.push_back( new FlyingOx(mpBoard, 9375, FLYING_OX) );
   mPieceTypes.push_back( new HeavenlyTetrarchs(mpBoard, 13236, HEAVENLY_TETRARCHS,
                                                mProfile) );
   
   // Assign positional weights to the piece types
   SetWeights();

   // The board keeps the promotion right of every piece
   mpTenjikuBoard->SetPieces(mPieces);
   
   // Create pieces and place them on the board
   Reset();

   // Dis-allow drops in chu shogi
   mAllowDrops = false;

   // Initialize pointer to the fire demon burn bitboards
   mpTenjikuBoard->mpBurnBitboards = ((FireDemon*)(typePtr))->mBurnBitboards;

   // Initialize board's record of Fire Demon piece type value
   mpTenjikuBoard->mFireDemonValue = FIRE_DEMON;

   // Initialize the burn zones
   mpTenjikuBoard->mBurnZones[0].resize(SIZE);
   mpTenjikuBoard->mBurnZones[1].resize(SIZE);
   mpTenjikuBoard->UpdateBurnZones();
   
   // Create a new move generator
   mpMoveGenerator = new MoveGenerator(this, PIECE_COUNT);
   
   // Create a new evaluator
   mpEvaluator = new Evaluator(mPieces);
   
   // Create a new Notator
   mpNotator = new Notator(mpBoard);

   // Grab a pointer to the instance of the area mover object
   mpAreaMover = AreaMover::GetInstance(mpBoard);
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  ~TenjikuShogi
// Description:  Destroy this instance of a mini shogi game
//--------------------------------------------------------------------------
TenjikuShogi::~TenjikuShogi()
{
   for (unsigned int i = 0; i < mPieceTypes.size(); i++) {
      if (mPieceTypes[i]) {
         delete mPieceTypes[i];
      }
   }
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  IsLegal
// Description:  Returns true if the given move for the given side is legal
//--------------------------------------------------------------------------
bool TenjikuShogi::IsLegal(Move* move, int side)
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

   // Can this piece actually make this move? The generated move knows
   // whether its mover dies (MSH-297)
   vector<Move> movelist;
   mover->mpType->GenerateCaptures(movelist, mover);
   mover->mpType->GenerateNonCaptures(movelist, mover);
   mpMoveGenerator->CheckForPromotions(movelist, side);
   PostProcess(movelist, side);

   for (i=0; i < movelist.size(); i++) {
      move->mSuicide = movelist[i].mSuicide;
      if (movelist[i] == *move) {
         if (!movelist[i].mValidate || IsValid(&(movelist[i]), side)) {
            move->mCaptures = movelist[i].mCaptures;
            return true;
         }
         else
            return false;
      }
   }

   // No matching legal move was found
   return false;   
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  IsValid
// Description:  Returns true if the given pseudo-legal move for the 
//               given side is truly legal
//--------------------------------------------------------------------------
bool TenjikuShogi::IsValid(Move* move, int side)
{
   // Only an area move needs a check: an empty path (MSH-297). A Lion
   // capture of a Lion carries the flag only when a Chu game has set
   // Lion::sLionCaptureRules; Tenjiku has no such rule.
   int type = move->mpMover->mTypeValue;
   if ((type != FIRE_DEMON) && (type != VICE_GENERAL)) return true;
   return mpAreaMover->HasLegalPath(move->mSource, move->mDestination);
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  CanPromote
// Description:  Returns true if the given move offers the 
//               opportunity for promotion 
//--------------------------------------------------------------------------
bool TenjikuShogi::CanPromote(Move* move)
{
   vector<Move> movelist;
   int side = move->mpMover->mColor;

   movelist.push_back(*move);
   mpMoveGenerator->CheckForPromotions(movelist, side);
   PostProcess(movelist, side);

   // A promoting copy that the rules allow (MSH-297)
   for (unsigned int i = 0; i < movelist.size(); i++) {
      if (movelist[i].mPromote) return true;
   }
   return false;
}

//------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  CanMoveTwice
// Description:  Returns true if this move offers the opportunity to move
//               twice in one move
//------------------------------------------------------------------------
bool TenjikuShogi::CanMoveTwice(int start, int finish)
{
   int delta;
   int factor;
   bool result = false;
   
   if (mpBoard->mSquares[start]) {
      int factor = (mpBoard->mSquares[start]->mColor == BLACK) ? -1 : 1;
      switch (mpBoard->mSquares[start]->mpType->mTypeValue) {
      case LION:
      case LION_HAWK:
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
//       Class:  TenjikuShogi
//      Method:  ProfileId
// Description:  Identity of the selected rules profile on main
//--------------------------------------------------------------------------
const char* TenjikuShogi::ProfileId() const
{
   return (mProfile == TENJIKU_MULLER) ? "mshogi.tenjiku.muller-completed.v1"
                                       : "mshogi.tenjiku.adams1999-modern.v1";
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  GameWon
// Description:  Returns true if the current game state is a winning state
//--------------------------------------------------------------------------
bool TenjikuShogi::GameWon(int side)
{
   return Outcome() == ((side == BLACK) ? BLACK_WIN : WHITE_WIN);
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  WonBeforeMove
// Description:  Returns true if the side to move has already won: the
//               opponent's last move lost its own royals, or left the
//               opponent bare (MSH-297). The search asks this at each node
//               (Game::WonBeforeMove, MSH-296); otherwise it would see the
//               loss only after another move.
//--------------------------------------------------------------------------
bool TenjikuShogi::WonBeforeMove(int side)
{
   return GameWon(side);
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  GameDrawn
// Description:  Returns true if the current game state is drawn: both
//               sides lost their royals in one move, or each side has
//               only one royal. A repetition is not a draw: no move may
//               recreate a known position.
//--------------------------------------------------------------------------
bool TenjikuShogi::GameDrawn()
{
   return Outcome() == DRAW;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  Outcome
// Description:  Outcome of the current position under the profile
//               (profile.md T08): a side without royals loses, both
//               without royals draw; a side with one royal and no other
//               piece is bare: two bare sides draw, a bare side that is
//               not to move loses, a bare side to move loses unless one
//               of its moves escapes
//--------------------------------------------------------------------------
int TenjikuShogi::Outcome()
{
   return Result(mpTenjikuBoard->mSideToMove, true);
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  CountPieces
// Description:  Royals (King, Crown Prince) and other pieces of each side
//--------------------------------------------------------------------------
void TenjikuShogi::CountPieces(int royals[2], int others[2])
{
   for (int color = 0; color < 2; color++) {
      royals[color] = others[color] = 0;
      for (unsigned int i = 0; i < mPieces[color].size(); i++) {
         const Piece& piece = mPieces[color][i];
         if (piece.mCaptured) continue;
         int type = piece.mTypeValue;
         if ((type == KING) || (type == JEWEL) || (type == CROWN_PRINCE))
            royals[color]++;
         else
            others[color]++;
      }
   }
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  Result
// Description:  Outcome of the position with the given side to move;
//               without the escape check a bare side to move is not lost
//--------------------------------------------------------------------------
int TenjikuShogi::Result(int side_to_move, bool check_escape)
{
   int royals[2], others[2];
   CountPieces(royals, others);

   if (!royals[BLACK] && !royals[WHITE]) return DRAW;
   if (!royals[BLACK]) return WHITE_WIN;
   if (!royals[WHITE]) return BLACK_WIN;

   bool bare[2];
   bare[BLACK] = (royals[BLACK] == 1) && (others[BLACK] == 0);
   bare[WHITE] = (royals[WHITE] == 1) && (others[WHITE] == 0);
   if (bare[BLACK] && bare[WHITE]) return DRAW;
   if (!bare[BLACK] && !bare[WHITE]) return IN_PROGRESS;

   int victim = bare[BLACK] ? BLACK : WHITE;
   int lost = (victim == BLACK) ? WHITE_WIN : BLACK_WIN;
   if (victim != side_to_move) return lost;
   if (!check_escape) return IN_PROGRESS;
   return CanEscape(victim) ? IN_PROGRESS : lost;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  CanEscape
// Description:  True if the bare side to move has a legal move after which
//               it has not lost: it wins by royal capture, both sides lose
//               their royals, or both sides are bare
//--------------------------------------------------------------------------
bool TenjikuShogi::CanEscape(int victim)
{
   int win = (victim == BLACK) ? BLACK_WIN : WHITE_WIN;
   vector<Move> movelist;
   mpMoveGenerator->GenerateMoves(movelist, victim);
   for (unsigned int i = 0; i < movelist.size(); i++) {
      Move* move = &(movelist[i]);
      if (move->mValidate && !IsValid(move, victim)) continue;
      mpBoard->MakeMove(move);
      int result = Result(1 - victim, false);
      mpBoard->UnmakeMove(move);
      if ((result == DRAW) || (result == win)) return true;
   }
   return false;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  PostProcess
// Description:  Applies the rules of the profile to generated moves
//               (MSH-297): area paths, the hazard of enemy Fire Demons
//               after the move's captures, the Muller rule for a dying
//               Fire Demon, promotion rights and mandatory promotion,
//               routes whose only zone landing is an empty square, and the
//               prohibition of a move that recreates a known position
//--------------------------------------------------------------------------
void TenjikuShogi::PostProcess(vector<Move>& movelist, int side)
{
   vector<Move>::size_type index;
   vector<Move> routes;
   for (index = 0; index < movelist.size(); index++) {
      AddZoneRoutes(movelist[index], routes);
   }

   movelist.clear();
   for (index = 0; index < routes.size(); index++) {
      Move& move = routes[index];

      // Only legal moves leave the generator: an area move needs an empty
      // path. The search would otherwise meet unvalidated area moves (in
      // quiescence, and as the initial best move of the root).
      if (move.mValidate) {
         if (!IsValid(&move, side)) continue;
         move.mValidate = false;
      }

      // The mover dies next to an enemy Fire Demon that survives the
      // move's captures
      move.mSuicide = Hazard(move);

      // Muller profile: a moving Fire Demon that dies burns nothing
      if ((mProfile == TENJIKU_MULLER) && move.mSuicide &&
          (move.mpMover->mTypeValue == FIRE_DEMON)) {
         vector<Piece*> direct;
         for (unsigned int i = 0; i < move.mCaptures.size(); i++) {
            if (move.mCaptures[i]->mSquare == move.mDestination)
               direct.push_back(move.mCaptures[i]);
         }
         move.mCaptures = direct;
      }

      if (!PromotionAllowed(move)) continue;
      if (mpTenjikuBoard->Repeats(move)) continue;
      movelist.push_back(move);
   }
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  Hazard
// Description:  True if the move ends next to an enemy Fire Demon that the
//               move does not capture
//--------------------------------------------------------------------------
bool TenjikuShogi::Hazard(const Move& move)
{
   int enemy = 1 - move.mpMover->mColor;
   vector<Piece*>& demons = mpTenjikuBoard->mpFireDemons[enemy];
   for (unsigned int i = 0; i < demons.size(); i++) {
      Piece* demon = demons[i];
      if (demon->mCaptured) continue;
      if (mpBoard->Distance(demon->mSquare, move.mDestination) != 1) continue;
      bool captured = false;
      for (unsigned int j = 0; j < move.mCaptures.size(); j++) {
         if (move.mCaptures[j] == demon) captured = true;
      }
      if (!captured) return true;
   }
   return false;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  Mandatory
// Description:  True if the move ends where the unpromoted mover could
//               never move again: a Pawn, Lance or Iron General on the
//               farthest rank, a Knight on the farthest two ranks
//--------------------------------------------------------------------------
bool TenjikuShogi::Mandatory(const Move& move)
{
   const Piece* mover = move.mpMover;
   if (mover->mPromoted) return false;
   int row = move.mDestination / WIDTH;
   int far = (mover->mColor == BLACK) ? row : (HEIGHT - 1 - row);
   switch (mover->mTypeValue) {
   case PAWN:
   case LANCE:
   case IRON_GENERAL:
      return far == 0;
   case KNIGHT:
      return far <= 1;
   }
   return false;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  PromotionAllowed
// Description:  A promoting move needs an eligible route; after a declined
//               first opportunity, the piece's next move promotes only
//               with a capture (or when promotion is mandatory); a
//               surviving mover must take a mandatory promotion
//--------------------------------------------------------------------------
bool TenjikuShogi::PromotionAllowed(const Move& move)
{
   bool must = !move.mSuicide && Mandatory(move);
   if (!move.mPromote) return !must;
   if (!mpTenjikuBoard->Eligible(move)) return false;
   return (mpTenjikuBoard->Right(move.mpMover) !=
           TenjikuBoard::RIGHT_DECLINED) ||
          !move.mCaptures.empty() || must;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  AddZoneRoutes
// Description:  Adds a move with its route variants. A Lion route through
//               an empty square, and the step-and-return of a Lion, Horned
//               Falcon or Soaring Eagle, can land in the promotion zone
//               when the start and the end are outside it. Such a route is
//               a separate move: it offers promotion, and declining
//               promotion on it uses the piece's first opportunity. Its
//               visited square is the zone square of lowest index; it
//               captures nothing.
//--------------------------------------------------------------------------
void TenjikuShogi::AddZoneRoutes(const Move& move, vector<Move>& movelist)
{
   Piece* mover = move.mpMover;
   int color = mover->mColor;
   bool lion = mover->mTypeValue == LION;
   bool pass = move.mSource == move.mDestination;
   bool forward = (mover->mTypeValue == HORNED_FALCON) ||
                  (mover->mTypeValue == SOARING_EAGLE);
   if (!mpTenjikuBoard->CanPromote(mover) || !(lion || (forward && pass)) ||
       (move.mVisited != Board::OFF_BOARD) || move.mPromote ||
       mpTenjikuBoard->InZone(color, move.mSource) ||
       mpTenjikuBoard->InZone(color, move.mDestination)) {
      movelist.push_back(move);
      return;
   }

   bool other = false;
   int zone = ZoneSquare(move, other);

   // A Lion can always take the direct route
   if (other || (lion && !pass)) {
      movelist.push_back(move);
   }
   if (zone != Board::OFF_BOARD) {
      Move route(move);
      route.mVisited = zone;
      movelist.push_back(route);
      route.mPromote = true;
      movelist.push_back(route);
   }
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  ZoneSquare
// Description:  The empty intermediate landing of lowest index in the
//               promotion zone, or OFF_BOARD; other is set when an empty
//               intermediate landing outside the zone exists
//--------------------------------------------------------------------------
int TenjikuShogi::ZoneSquare(const Move& move, bool& other)
{
   Piece* mover = move.mpMover;
   int color = mover->mColor;
   int start = move.mSource;
   int zone = Board::OFF_BOARD;
   vector<int> landings;

   if (mover->mTypeValue == LION) {
      int next[8] = {
         mpBoard->North(color, start), mpBoard->South(color, start),
         mpBoard->East(color, start), mpBoard->West(color, start),
         mpBoard->NorthEast(color, start), mpBoard->NorthWest(color, start),
         mpBoard->SouthEast(color, start), mpBoard->SouthWest(color, start)
      };
      for (int i = 0; i < 8; i++) {
         if ((next[i] != Board::OFF_BOARD) &&
             (next[i] != move.mDestination) &&
             (mpBoard->Distance(next[i], move.mDestination) == 1)) {
            landings.push_back(next[i]);
         }
      }
   }
   else if (mover->mTypeValue == HORNED_FALCON) {
      landings.push_back(mpBoard->North(color, start));
   }
   else {
      landings.push_back(mpBoard->NorthWest(color, start));
      landings.push_back(mpBoard->NorthEast(color, start));
   }

   for (unsigned int i = 0; i < landings.size(); i++) {
      int square = landings[i];
      if ((square == Board::OFF_BOARD) || mpBoard->mSquares[square]) continue;
      if (!mpTenjikuBoard->InZone(color, square)) {
         other = true;
      }
      else if ((zone == Board::OFF_BOARD) || (square < zone)) {
         zone = square;
      }
   }
   return zone;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  ForcePromotion
// Description:  Returns true if this move forces a promotion
//--------------------------------------------------------------------------
bool TenjikuShogi::ForcePromotion(const Move& move) 
{
   // PostProcess removes the moves that decline a mandatory promotion,
   // because a mover that dies may decline it (MSH-297)
   return false;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  SetWeights
// Description:  Assign positional weight matrices to the piece types
//--------------------------------------------------------------------------
void TenjikuShogi::SetWeights()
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
//       Class:  TenjikuShogi
//      Method:  Reset
// Description:  Resets the game to its initial state
//--------------------------------------------------------------------------
void TenjikuShogi::Reset() 
{
   unsigned int i;
   int piecetype, color, promoted;
   
   // Remove old pieces from the board and delete them
   for (color = 0; color < 2; color++) {
      mPieces[color].clear();
   }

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

   // Every piece starts with its first promotion opportunity unused
   mpTenjikuBoard->ClearRights();

   ResetPosition(BLACK);
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  ResetPosition
// Description:  Places the pieces that are not captured on the board and
//               starts the history at this position
//--------------------------------------------------------------------------
void TenjikuShogi::ResetPosition(int side)
{
   unsigned int i;
   int piecetype, color, square;

   // Re-initialize pointers on board squares to the NULL pointer
   mpBoard->mSquares.assign(SIZE, (Piece*)0);

   // Clear the list of fire demons for each side
   mpTenjikuBoard->mpFireDemons[0].clear();
   mpTenjikuBoard->mpFireDemons[1].clear();

   // Place the pieces on the board in their positions
   for (color = 0; color < 2; color++) {
      for (i = 0; i < mPieces[color].size(); i++) {
         if (mPieces[color][i].mCaptured) continue;
         square = mPieces[color][i].mSquare;
         piecetype = mPieces[color][i].mTypeValue;
         mpBoard->mSquares[square] =&(mPieces[color][i]);
         
         // Establish pointers to the fire demons for 
         // quick checks for suicide moves
         if (piecetype == FIRE_DEMON) {
            mpTenjikuBoard->mpFireDemons[color].push_back(
               mpBoard->mSquares[square]);
         }
      }
   }

   // Resync the boards bitboards
   mpBoard->ResyncBitboards();

   // Update the burn zones once the board knows the burn patterns
   if (mpTenjikuBoard->mpBurnBitboards) {
      mpTenjikuBoard->UpdateBurnZones();
   }

   // Keys, side to move and known positions of the new root (MSH-297)
   mpTenjikuBoard->ResetState(side);

   // Set the status of the root
   mStatus = IN_PROGRESS;
   if (mpTenjikuBoard->mpBurnBitboards) {
      mStatus = Outcome();
   }

   // Clear the hashkeys history
   mHashKeys.clear();
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  CreateMove
// Description:  Returns a pointer to a new move constructed 
//               from a move record
//--------------------------------------------------------------------------
Move* TenjikuShogi::CreateMove(const MoveRec& moverec)
{
   unsigned int i;
   Piece* mover = (Piece*)moverec.mPiecePtr;
   Move* movePtr = 0;
   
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
//       Class:  TenjikuShogi
//      Method:  GetSecondSquares
// Description:  Return a vector of integers representing possible
//               destination squares for the piece at the given 
//               board location when making a second part of a two
//               part move
//------------------------------------------------------------------------
void TenjikuShogi::GetSecondSquares(int start, int middle, vector<int>& squares)
{
   squares.clear();
   
   Piece* mover = mpBoard->mSquares[start];
   if (!mover) return;

   int type = mover->mpType->mTypeValue;
   if ((type != LION) && (type != LION_HAWK) &&
       (type != SOARING_EAGLE) && (type != HORNED_FALCON)) {
      return;
   }

   vector<int> final_squares;
   int factor = (mover->mColor == BLACK) ? 1 : -1;

   switch (type) {
   case LION:
   case LION_HAWK:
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


//--------------------------------------------------------------------------
// Verification support for the classic benchmark (MSH-297)
//--------------------------------------------------------------------------

// Piece codes of the original types, in type value order
static const char* const sOriginalCodes[] = {
   "P", "Dg", "N", "I", "C", "S", "FL", "BT", "DE", "G", "L", "RC",
   "Ky", "Ph", "SM", "SSo", "VM", "VSo", "B", "R", "DH", "DK", "ChS",
   "HF", "SE", "FK", "FEg", "WBf", "Ln", "LHk", "BGn", "RGn", "VGn",
   "GGn", "FiD", "K", "K"
};

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  TypeOfCode
// Description:  Returns the original type value of a piece code, or -1
//--------------------------------------------------------------------------
int TenjikuShogi::TypeOfCode(const std::string& code)
{
   for (int type = 0; type < UNPROMOTED_PIECE_TYPES; type++) {
      if (code == sOriginalCodes[type]) return type;
   }
   return -1;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  Token
// Description:  Returns the owner, original code and promotion of the
//               piece on a square, or "." for an empty square
//--------------------------------------------------------------------------
std::string TenjikuShogi::Token(int square)
{
   Piece* piece = mpBoard->mSquares[square];
   if (!piece) return ".";

   int original = piece->mPromoted ? piece->mpRelatedType->mTypeValue
                                   : piece->mTypeValue;
   std::string text = (piece->mColor == BLACK) ? "b" : "w";
   text += sOriginalCodes[original];
   if (piece->mPromoted) text += "+";
   if (mpTenjikuBoard->CanPromote(piece)) {
      int right = mpTenjikuBoard->Right(piece);
      if (right == TenjikuBoard::RIGHT_DECLINED) text += "!";
      if (right == TenjikuBoard::RIGHT_CONSUMED) text += "~";
   }
   return text;
}

//--------------------------------------------------------------------------
//       Class:  TenjikuShogi
//      Method:  SetPosition
// Description:  Replaces the position by a diagram. Unused pieces stay
//               off the board as captured pieces.
//--------------------------------------------------------------------------
bool TenjikuShogi::SetPosition(const vector<Placement>& placements, int side,
                               std::string& error)
{
   unsigned int i;
   int color, count[2] = {0, 0};
   vector<bool> used(SIZE, false);

   for (i = 0; i < placements.size(); i++) {
      const Placement& p = placements[i];
      if (p.square < 0 || p.square >= SIZE || used[p.square] ||
          p.color < 0 || p.color > 1 ||
          p.type < 0 || p.type >= UNPROMOTED_PIECE_TYPES ||
          (p.promoted && mPromotionMap[p.type] == NO_PROMOTION) ||
          p.right < TenjikuBoard::RIGHT_UNSEEN ||
          p.right > TenjikuBoard::RIGHT_CONSUMED ||
          ++count[p.color] > PIECE_COUNT) {
         error = "invalid placement";
         return false;
      }
      used[p.square] = true;
   }

   // Start from the standard pieces, then replace every piece
   Reset();
   for (color = 0; color < 2; color++) {
      for (i = 0; i < mPieces[color].size(); i++) {
         mPieces[color][i].mCaptured = true;
      }
      count[color] = 0;
   }
   for (i = 0; i < placements.size(); i++) {
      const Placement& p = placements[i];
      PieceType* promoted = (mPromotionMap[p.type] == NO_PROMOTION) ? 0
                            : mPieceTypes[mPromotionMap[p.type]];
      Piece piece(mPieceTypes[p.type], p.color, p.square, promoted);
      if (p.promoted) {
         // Promote as Board::MakeMove does
         piece.mpType = promoted;
         piece.mpRelatedType = mPieceTypes[p.type];
         piece.mPromoted = true;
         piece.mTypeValue = promoted->mTypeValue;
      }
      mPieces[p.color][count[p.color]++] = piece;
   }

   // Rights belong to the pieces placed above
   count[0] = count[1] = 0;
   for (i = 0; i < placements.size(); i++) {
      const Placement& p = placements[i];
      Piece* piece = &mPieces[p.color][count[p.color]++];
      mpTenjikuBoard->SetRight(piece,
         mpTenjikuBoard->CanPromote(piece) ? p.right
                                           : (int)TenjikuBoard::RIGHT_UNSEEN);
   }

   ResetPosition(side);
   return true;
}
