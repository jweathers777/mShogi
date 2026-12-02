////////////////////////////////////////////////////////////////////////////
// Name:         ChuShogi.hpp
// Description:  Interface for a class that represents the 
//               game of Chu Shogi
// Created:      02/04/2005 11:10:31 Eastern Standard Time
// Last Updated: $Date$
// Revision:     $Revision$
// Author:       John Weathers
// Email:        hotanguish@hotmail.com
// Copyright:    (c) 2005 John Weathers
////////////////////////////////////////////////////////////////////////////

#ifndef __ChuShogi_HPP__
#define __ChuShogi_HPP__

// STL header files
#include <string>
#include <utility>
#include <vector>

// Local header files
#include "Game.hpp"

class ChuBoard;

class ChuShogi : public Game
{
public:
   // ======================================================================
   // Construction and destruction
   // ======================================================================
   ChuShogi();
   virtual ~ChuShogi();

   // ======================================================================
   // Operations
   // ======================================================================
   bool IsLegal(Move* move, int side);
   bool IsValid(Move* move, int side);
   bool CanPromote(Move* move);
   bool CanMoveTwice(int start, int finish);
   bool GameWon(int side);
   bool GameDrawn();
   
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
   
   Move* CreateMove(const MoveRec& moverec);
   void GetSecondSquares(int start, int middle, std::vector<int>& squares);

   // ======================================================================
   // Rules of the profile mshogi.chu.jcsa2019.v1 (MSH-296)
   // ======================================================================
   // Game moves keep the history for the must-vary rule (C07).
   void MakeMove(Move* move);
   void UnmakeMove(Move* move);

   // Removes the moves that the rules do not allow: promotions (C04), Lion
   // captures (C05) and, in the game position, moves that the must-vary
   // rule forbids (C07).
   void PostProcess(std::vector<Move>& movelist, int side);

   // True if the side to move has won before it moves (C08 material award
   // after the opponent's move).
   bool WonBeforeMove(int side);

   // One placed piece for Setup.
   struct Placement
   {
      int square;
      int color;
      int type;       // Unpromoted type value
      bool promoted;
   };
   // Replaces the position by the given pieces with an empty history.
   // Returns false if the pieces do not fit the piece slots.
   bool Setup(const std::vector<Placement>& pieces, int sideToMove);

   // Unpromoted type of a piece (King for the Jewel).
   int BaseType(const Piece* piece) const;
   bool IsRoyal(const Piece* piece) const;

   ChuBoard* GetChuBoard() { return mpChuBoard; }

   // Exact repetition identity of the current position (C07).
   std::string RepetitionKey();

   // Number of active must-vary obligations.
   int Obligations() const { return (int)mObligations.back().size(); }

   // True if the side to move may make this move in the position, without
   // the must-vary rule (read-only check for the benchmark interface).
   bool VerifyMove(const Move& move);

   // ======================================================================
   // Constants
   // ======================================================================
   enum {
      PAWN=0, GO_BETWEEN,
      COPPER_GENERAL, SILVER_GENERAL, 
      FEROCIOUS_LEOPARD, BLIND_TIGER, 
      DRUNK_ELEPHANT, GOLD_GENERAL,
      LANCE, REVERSE_CHARIOT,
      KYLIN, PHOENIX, 
      SIDE_MOVER, VERTICAL_MOVER,
      BISHOP, ROOK,
      DRAGON_HORSE, DRAGON_KING,
      FREE_KING, LION,
      KING, JEWEL,
      TOKIN, FLYING_STAG, 
      CROWN_PRINCE, WHALE, WHITE_HORSE,
      FREE_BOAR, FLYING_OX, 
      HORNED_FALCON, SOARING_EAGLE, NO_PROMOTION
   };

private:
   // ======================================================================
   // Constants
   // ======================================================================
   static const int WIDTH = 12;
   static const int HEIGHT = 12;
   static const int SIZE = 144;
   static const int PIECE_COUNT = 46;
   static const int PIECE_TYPES = 31;
   static const int UNPROMOTED_PIECE_TYPES = 22;


   static const int mStartingPattern[SIZE];
   static const int mPromotionMap[UNPROMOTED_PIECE_TYPES];
   
   // ======================================================================
   // Data
   // ======================================================================
   Piece* mpKings[2];        // Pointers to the kings
   Piece* mpCrownPrinces[2]; // Pointer to the crown princes

   // ======================================================================
   // Rules of the profile mshogi.chu.jcsa2019.v1 (MSH-296)
   // ======================================================================
   // One complete board action of the game history (C07).
   struct Ply
   {
      int actor;
      bool quietReturn;
      bool check;
      bool attack;
   };
   // Two matching completed cycles and a prohibited third (C07).
   struct Obligation
   {
      int occurrences[3];
      int progress;
      std::vector<int> responsible;
      int category;
      int closingMover;
      bool operator==(const Obligation& o) const;
   };

   void RestartHistory();
   void GenerateLocal(std::vector<Move>& movelist, int side, bool captures);
   void LocalFilter(std::vector<Move>& movelist, int side, bool history);
   bool PromotionAllowed(const Move& move, int side);
   bool LionLawAllows(const Move& move);
   bool DefendedAfter(const Move& move, int square, int victimSide,
                      bool final);
   bool HistoryPermits(const Move& move, int side);
   bool PermitsNext(const std::string& next, int actor);
   std::vector<Obligation> DeriveObligations();
   void CycleResponsibility(int b, int n, Obligation& o);
   void CaptureInfluence(int side, std::vector<std::pair<int,int> >& pairs);
   bool HasRoyal(int side);
   std::vector<int> Royals(int side);
   bool CaptureAll(int victim);
   int Adjudicate(bool mate);
   int MaterialWinner(bool history);
   void UpdateStatus();

   ChuBoard* mpChuBoard;                      // Same object as mpBoard
   bool mAdjudicating;                        // In the mate test
   std::vector<Piece*> mRoyalCandidates[2];   // Kings and original Elephants
   std::vector<std::string> mKeys;            // Repetition keys, root first
   std::vector<Ply> mPlies;                   // Board actions of the history
   std::vector<std::vector<Obligation> > mObligations; // After each position
};

#endif // __ChuShogi_HPP__

