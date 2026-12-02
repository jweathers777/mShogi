////////////////////////////////////////////////////////////////////////////
// Name:         TenjikuShogi.hpp
// Description:  Interface for a class that represents the 
//               game of Tenjiku Shogi
// Created:      08/27/2004 05:56:09 Eastern Standard Time
// Last Updated: $Date: 2004/09/18 22:17:46 $
// Revision:     $Revision: 1.1 $
// Author:       John Weathers
// Email:        hotanguish@hotmail.com
// Copyright:    (c) 2004 John Weathers
////////////////////////////////////////////////////////////////////////////

#ifndef __TenjikuShogi_HPP__
#define __TenjikuShogi_HPP__

// STL declaration
#include <map>
#include <string>
#include <vector>

// Local header files
#include "Game.hpp"
#include "TenjikuProfile.hpp"

class AreaMover;
class TenjikuBoard;

class TenjikuShogi : public Game
{
public:
   // ======================================================================
   // Construction and destruction
   // ======================================================================
   explicit TenjikuShogi(int profile = TENJIKU_ADAMS);
   virtual ~TenjikuShogi();

   // The rules profile, fixed for the life of the game (MSH-297)
   int GetProfile() const { return mProfile; }
   const char* ProfileId() const;

   // Outcome of the current position: IN_PROGRESS, BLACK_WIN, WHITE_WIN or
   // DRAW under the selected profile (MSH-297)
   int Outcome();

   // ======================================================================
   // Operations
   // ======================================================================
   bool IsLegal(Move* move, int side);
   bool IsValid(Move* move, int side);
   bool CanPromote(Move* move);
   bool CanMoveTwice(int start, int finish);
   bool GameWon(int side);
   bool GameDrawn();
   bool WonBeforeMove(int side);
   
   void PostProcess(std::vector<Move>& movelist, int side);
   
   int  GetPromotedType(int piecetype) 
   {
      if (piecetype >= UNPROMOTED_PIECE_TYPES)
         return -1;
      else if (mPromotionMap[piecetype] == NO_PROMOTION)
         return -1;
      else
         return mPromotionMap[piecetype];
   }

   bool ForcePromotion(const Move& move);

   void SetWeights();
   void Reset();
   void ResetPosition(int side);
   
   Move* CreateMove(const MoveRec& moverec);
   void GetSecondSquares(int start, int middle, std::vector<int>& squares);

   // ======================================================================
   // Verification support for the classic benchmark (MSH-297)
   // ======================================================================
   // One piece of a diagram: original type, owner and promotion
   struct Placement {
      int square, color, type;
      bool promoted;
      int right;     // TenjikuBoard::RIGHT_* of a piece that can promote
   };

   // Replace the position by a diagram with the given side to move.
   // Returns false with a message for an invalid diagram.
   bool SetPosition(const std::vector<Placement>& placements, int side,
                    std::string& error);

   // Original type value of a piece code ("FiD"), or -1
   static int TypeOfCode(const std::string& code);

   // The square as text: "." or the owner ("b"/"w"), the original
   // piece code, "+" for a promoted piece, and "!" or "~" for a piece that
   // declined its first promotion opportunity on its last move or that
   // has spent that restriction
   std::string Token(int square);

private:
   // ======================================================================
   // Constants
   // ======================================================================
   static const int WIDTH = 16;
   static const int HEIGHT = 16;
   static const int SIZE = 256;
   static const int PIECE_COUNT = 78;
   static const int PIECE_TYPES = 46;
   static const int UNPROMOTED_PIECE_TYPES = 37;
   
   enum {
      PAWN=0, DOG,
      KNIGHT, IRON_GENERAL, COPPER_GENERAL,
      SILVER_GENERAL, FEROCIOUS_LEOPARD, BLIND_TIGER, 
      DRUNK_ELEPHANT, GOLD_GENERAL,
      LANCE, REVERSE_CHARIOT,
      KYLIN, PHOENIX, SIDE_MOVER, SIDE_SOLDIER,
      VERTICAL_MOVER, VERTICAL_SOLDIER,
      BISHOP, ROOK,
      DRAGON_HORSE, DRAGON_KING,
      CHARIOT_SOLDIER, HORNED_FALCON, SOARING_EAGLE, FREE_KING, FREE_EAGLE,
      WATER_BUFFALO,
      LION, LION_HAWK,
      BISHOP_GENERAL, ROOK_GENERAL,
      VICE_GENERAL, GREAT_GENERAL,
      FIRE_DEMON,
      KING, JEWEL,
      TOKIN, MULTI_GENERAL, FLYING_STAG, 
      CROWN_PRINCE, WHALE, WHITE_HORSE,
      FREE_BOAR, FLYING_OX, HEAVENLY_TETRARCHS, NO_PROMOTION
   };
   
   static const int mStartingPattern[SIZE];
   static const int mPromotionMap[UNPROMOTED_PIECE_TYPES];
   
   // ======================================================================
   // Data
   // ======================================================================
   int mProfile;               // Rules profile (TenjikuProfile)
   std::map<int,int> mRankMap; // Mapping of piece type values to piece ranks
   TenjikuBoard* mpTenjikuBoard; // Pointer to the board as a tenjiku board

   AreaMover* mpAreaMover;   // The area mover object

   // ======================================================================
   // Rules of the profiles (MSH-297)
   // ======================================================================
   bool Hazard(const Move& move);
   bool Mandatory(const Move& move);
   bool PromotionAllowed(const Move& move);
   void AddZoneRoutes(const Move& move, std::vector<Move>& movelist);
   int  ZoneSquare(const Move& move, bool& other);
   void CountPieces(int royals[2], int others[2]);
   int  Result(int side_to_move, bool check_escape);
   bool CanEscape(int victim);
};

// The Muller profile as a game of its own, for the game factory
class TenjikuShogiMuller : public TenjikuShogi
{
public:
   TenjikuShogiMuller() : TenjikuShogi(TENJIKU_MULLER) {}
};

#endif // __TenjikuShogi_HPP__
