////////////////////////////////////////////////////////////////////////////////
// Name:         interface.cpp
// Description:  Machine interface of the historical engine for the
//               classic-benchmark branch (MSH-295). It links the unchanged
//               engine library. The harness on main talks to it through the
//               mshogi-classic adapter; see benchmark/README.md.
//
// One line in, one reply line out ("go" first writes one "info" line for each
// iteration). Moves use the input grammar of the engine: the source square,
// an optional visited square, the destination and an optional "+"
// ("7j-7h", "6g-6f-6g", "3c-3d+"). A square is a file number and a rank
// letter. The board signature has one character for each square in engine
// index order (file 1 rank a first): "." empty, "b"/"w" an unpromoted piece
// of the first/second player, "B"/"W" a promoted piece.
//
//   new <chu|tenjiku> <profile>  -> ready <game> <profile> rules <rules>
//                                   board <signature>
//                                   (rules: the rules that the engine plays
//                                   for this game and profile; see Rules;
//                                   Tenjiku plays the selected current
//                                   profile, MSH-297)
//   play <move>                  -> ok <signature> | error ...
//                                   (plays the legal move with this text)
//   go depth <d> [movetime <ms>] [nodes <n>] [verify 1]
//                                -> info ... (one line for each iteration)
//                                   bestmove <move> after <signature> depth <c>
//                                   score <s> nodes <n> qnodes <q> status <st>
//                                   elapsed_ms <t>
//                                 | nomove depth <c> nodes <n> status <st>
//                                   (Chu with verify 1: both replies end
//                                   with "verify_errors <e>", the number of
//                                   moves made in the search that the
//                                   position does not allow)
//   board                        -> board <side> <signature> <key> <status>
//   moves                        -> moves <count> <move>...
//   roundtrip                    -> roundtrip ok <count> | roundtrip fail ...
//                                   (moves with equal valid text are copies)
//   perft <depth>                -> perft <depth> nodes <n> errors <e>
//                                   (leaves over distinct move texts, with
//                                   board make/unmake; e counts states that
//                                   unmake does not restore exactly)
//   state                        -> state side <b|w> pieces <pieces>
//                                   protection <protection> status <status>
//                                   obligations <n>       (Chu only)
//   setup <b|w> <pieces>         -> the state reply       (Chu only)
//                                   (replaces the position; empty history,
//                                   no Lion protection; the transposition
//                                   tables of the process stay, so use a
//                                   fresh process for reproducible searches)
//
// Tenjiku verification commands (MSH-297). A token is "." for an empty
// square, else the owner ("b"/"w"), the original piece code ("FiD") and "+"
// for a promoted piece.
//   setup <b|w> <square>=<token>... -> ok <signature> | error ...
//                                   (Tenjiku; replaces the start position
//                                   by a diagram before the first play
//                                   or search)
//   state                        -> state <side> <status> <token>,...
//                                   (Tenjiku; all squares in signature
//                                   order)
//   effects                      -> effect <move> <status> <changes>
//                                   (one line for each legal move;
//                                   changes: <square>=<token>,... or "-";
//                                   status key-error when the keys after
//                                   the move differ from keys computed from
//                                   scratch, unmake-error when unmake does
//                                   not restore the position and its keys)
//                                   then effects <count>
//   quit, or end of input        -> exit 0
//
// Chu pieces: one entry for each square in engine index order, separated by
// ",": "." or the owner ("b"/"w"), the original piece code of the current
// rules (P GB Cu Si G FL BT DE K Ki Ph SM VM R B DH DK Ln FK L RC) and "+"
// for a promoted piece. Protection: "-" or the owner, ":" and the protected
// Lion squares separated by ",". Status: in_progress, black_win, white_win.
//
// Search: the historical "iter-deep" search (iterative deepening over
// AlphaBetaMemory) with its default settings. ObservedSearch derives from
// AlphaBetaMemory only to read the statistics of each iteration and to add
// the deadline and node-cap test at the existing check point (every 300
// interior nodes), through the same abort path as Engine::StopSearch(). It
// does not change move generation, ordering, evaluation, quiescence or the
// transposition tables. The deadline is tested only after the first
// completed iteration, so a timed search always has a move. "nodes" counts the interior nodes of the engine
// ("Nodes Searched") plus one root node for each iteration, over all
// iterations of the request; "qnodes" are the quiescence nodes.
////////////////////////////////////////////////////////////////////////////////

#include <cctype>
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <map>
#include <sstream>
#include <streambuf>
#include <string>
#include <vector>

#ifdef __linux__
#include <signal.h>
#include <sys/prctl.h>
#include <unistd.h>
#endif

#include "common.hpp"
#include "Engine.hpp"
#include "Game.hpp"
#include "Board.hpp"
#include "MoveGenerator.hpp"
#include "Move.hpp"
#include "Piece.hpp"
#include "Searches.hpp"
#include "TenjikuShogi.hpp"
#include "TenjikuBoard.hpp"
#include "ChuShogi.hpp"
#include "ChuBoard.hpp"

using namespace std;
typedef chrono::steady_clock Clock;

// Rules profile of the current engine that the harmonized Chu plays
// (MSH-296).
static const char* CHU_PROFILE = "mshogi.chu.jcsa2019.v1";

// Rules profiles of the current engine that the harmonized Tenjiku plays
// (MSH-297); the game "tenjikushogi" is Adams, "tenjikushogi-muller" Muller.
static const char* TENJIKU_ADAMS_ID = "mshogi.tenjiku.adams1999-modern.v1";
static const char* TENJIKU_MULLER_ID = "mshogi.tenjiku.muller-completed.v1";

// The rules that this engine plays for a game and profile, or "" if it does
// not play the profile.
static string Rules(const string& game, const string& profile)
{
   if (game == "chu") return profile == CHU_PROFILE ? CHU_PROFILE : "";
   if (profile == TENJIKU_ADAMS_ID || profile == TENJIKU_MULLER_ID) return profile;
   return "";
}

// Original piece codes of the current Chu rules for the unpromoted Chu
// types, in ChuShogi type order (PAWN .. JEWEL).
static const char* CHU_CODES[] = {
   "P", "GB", "Cu", "Si", "FL", "BT", "DE", "G", "L", "RC", "Ki", "Ph",
   "SM", "VM", "B", "R", "DH", "DK", "FK", "Ln", "K", "K"
};
static const int CHU_CODE_COUNT = 22;

// The engine writes search progress to std::cout. The protocol owns stdout.
class NullBuffer : public streambuf
{
protected:
   int overflow(int c) { return c; }
};

struct Iteration
{
   int depth;
   bool aborted;
   int score;
   long long nodes;
   long long qnodes;
};

class ObservedSearch : public AlphaBetaMemory
{
public:
   static ObservedSearch* sCurrent;

   ObservedSearch() : mpObservedGame(0), mCap(0), mHasDeadline(false),
                      mBefore(0)
   {
      sCurrent = this;
   }
   virtual ~ObservedSearch()
   {
      if (sCurrent == this) sCurrent = 0;
   }

   void SetGame(Game* game)
   {
      mpObservedGame = game;
      AlphaBetaMemory::SetGame(game);
   }

   // Prepare one request. A stop of the previous request must not stop
   // this one.
   void Begin(bool hasDeadline, Clock::time_point deadline, long long cap)
   {
      mHasDeadline = hasDeadline;
      mDeadline = deadline;
      mCap = cap;
      mBefore = 0;
      mIterations.clear();
      mAbort = false;
   }

   Move* GetBestMove(int side)
   {
      // Do not start an iteration that the node cap could not finish.
      if (CapReached(0)) {
         mAbort = true;
         return 0;
      }
      Move* move = AlphaBetaMemory::GetBestMove(side);
      Iteration it;
      it.depth = mSearchDepth;
      it.aborted = mAbort;
      it.score = mPVScore;
      it.nodes = 1 + (long long)mNodes;
      it.qnodes = mQuiescentNodes;
      mIterations.push_back(it);
      mBefore += it.nodes;
      return move;
   }

   Game* ObservedGame() { return mpObservedGame; }
   const vector<Iteration>& Iterations() const { return mIterations; }
   long long TotalNodes() const { return mBefore; }

protected:
   int DoSearch(int depth, int alpha, int beta, vector<Move>& pline)
   {
      // AlphaBetaMemory::DoSearch tests the stop flag when mNextCheck
      // counts down to zero. Test the deadline and the cap at that point and
      // abort the same way.
      if (mNextCheck <= 1 && Expired()) {
         mNextCheck = NODES_BETWEEN_TIME_CHECKS;
         mAbort = true;
         return 0;
      }
      return AlphaBetaMemory::DoSearch(depth, alpha, beta, pline);
   }

private:
   // Between two checks the interior node count grows by fewer than this
   // many nodes, so a stop at this margin keeps the count within the cap.
   enum { CAP_MARGIN = 1000 };

   bool CapReached(long long current)
   {
      return mCap > 0 && mBefore + 1 + current + CAP_MARGIN >= mCap;
   }
   bool Expired()
   {
      return CapReached(mNodes) ||
             (mHasDeadline && !mIterations.empty() &&
              Clock::now() >= mDeadline);
   }

   Game* mpObservedGame;
   long long mCap;
   bool mHasDeadline;
   Clock::time_point mDeadline;
   long long mBefore;
   vector<Iteration> mIterations;
};

ObservedSearch* ObservedSearch::sCurrent = 0;

class Interface
{
public:
   Interface(ostream& out)
      : mOut(out), mStarted(false), mSide(0), mPlayed(0) {}

   bool Handle(const string& line)
   {
      istringstream in(line);
      string command;
      in >> command;
      if (command == "quit") return false;
      if (command == "new") New(in);
      else if (!mStarted) Error("no game; send new first");
      else if (command == "play") Play(in);
      else if (command == "go") Go(in);
      else if (command == "board") Board_();
      else if (command == "moves") Moves();
      else if (command == "roundtrip") RoundTrip();
      else if (command == "perft") Perft(in);
      else if (command == "state") {
         if (Tenjiku()) TenjikuState(); else State();
      }
      else if (command == "setup") {
         if (Tenjiku()) TenjikuSetup(in); else Setup(in);
      }
      else if (command == "effects") Effects();
      else Error("unknown command");
      return true;
   }

private:
   void Error(const string& message) { mOut << "error " << message << endl; }

   Game* GamePtr() { return ObservedSearch::sCurrent->ObservedGame(); }
   Board* BoardPtr() { return GamePtr()->mpBoard; }

   string Square(int index)
   {
      int width = BoardPtr()->GetWidth();
      ostringstream label;
      label << (index % width + 1) << (char)('a' + index / width);
      return label.str();
   }

   string Encode(const Move& move)
   {
      string text = Square(move.mSource);
      if (move.mVisited != Board::OFF_BOARD)
         text += "-" + Square(move.mVisited);
      text += "-" + Square(move.mDestination);
      if (move.mPromote) text += "+";
      return text;
   }

   // Strict grammar check before the engine parser sees the text.
   bool ValidMove(const string& text)
   {
      int width = BoardPtr()->GetWidth();
      int height = BoardPtr()->GetHeight();
      size_t i = 0, squares = 0;
      while (true) {
         size_t start = i;
         int file = 0;
         while (i < text.size() && isdigit((unsigned char)text[i]))
            file = file * 10 + (text[i++] - '0');
         if (i == start || i - start > 2 || file < 1 || file > width)
            return false;
         if (i >= text.size() || text[i] < 'a' || text[i] >= 'a' + height)
            return false;
         i++;
         squares++;
         if (i == text.size()) break;
         if (text[i] == '+') { i++; break; }
         if (text[i] != '-') return false;
         i++;
      }
      return i == text.size() && squares >= 2 && squares <= 3;
   }

   string Signature()
   {
      Board* board = BoardPtr();
      string text(board->GetWidth() * board->GetHeight(), '.');
      for (size_t i = 0; i < text.size(); i++) {
         Piece* piece = board->mSquares[i];
         if (!piece) continue;
         text[i] = piece->mColor == 0 ? (piece->mPromoted ? 'B' : 'b')
                                      : (piece->mPromoted ? 'W' : 'w');
      }
      return text;
   }

   string SignatureAfter(Move move)
   {
      Board* board = BoardPtr();
      board->MakeMove(&move);
      string text = Signature();
      board->UnmakeMove(&move);
      return text;
   }

   static bool Same(const Move& a, const Move& b)
   {
      return a == b && a.mCaptures == b.mCaptures;
   }

   // The legal moves as the search root sees them.
   void LegalMoves(vector<Move>& moves)
   {
      vector<Move> generated;
      int side = mSide;
      GamePtr()->mpMoveGenerator->GenerateMoves(generated, side);
      for (size_t i = 0; i < generated.size(); i++) {
         if (!generated[i].mValidate ||
             GamePtr()->IsValid(&generated[i], side))
            moves.push_back(generated[i]);
      }
   }

   void New(istringstream& in)
   {
      string game, profile, extra;
      in >> game >> profile >> extra;
      string name = game == "chu" ? "chushogi"
                    : game == "tenjiku" ? "tenjikushogi" : "";
      if (name.empty() || profile.empty() || !extra.empty()) {
         Error("usage: new <chu|tenjiku> <profile>");
         return;
      }
      if (game == "tenjiku" && profile == TENJIKU_MULLER_ID)
         name = "tenjikushogi-muller";
      // The transposition tables are only empty in a fresh process.
      if (mStarted) {
         Error("a new game needs a fresh process");
         return;
      }
      if (!mEngine.SetSearch("iter-deep-observed") || !mEngine.SetGame(name)) {
         Error("engine setup failed");
         return;
      }
      string rules = Rules(game, profile);
      if (rules.empty()) {
         Error("unsupported profile " + profile);
         return;
      }
      mEngine.RestartGame();
      mStarted = true;
      mOut << "ready " << game << " " << profile << " rules " << rules
           << " board " << Signature() << endl;
   }

   ChuShogi* Chu() { return dynamic_cast<ChuShogi*>(GamePtr()); }

   // Leaves of a depth-limited tree over distinct move texts. Board
   // make/unmake as in the search; errors count positions that unmake does
   // not restore and Chu hash keys that differ from a fresh computation.
   long long PerftNodes(int depth, int side, long long& errors)
   {
      vector<Move> generated, moves;
      GamePtr()->mpMoveGenerator->GenerateMoves(generated, side);
      map<string, size_t> texts;
      for (size_t i = 0; i < generated.size(); i++) {
         if (generated[i].mValidate &&
             !GamePtr()->IsValid(&generated[i], side)) continue;
         if (texts.insert(make_pair(Encode(generated[i]), i)).second)
            moves.push_back(generated[i]);
      }
      if (depth <= 1) return (long long)moves.size();
      Board* board = BoardPtr();
      ChuShogi* chu = Chu();
      long long total = 0;
      for (size_t i = 0; i < moves.size(); i++) {
         uint64 key = board->mHashKey;
         string before = Signature();
         string state = chu ? StateText() : "";
         board->MakeMove(&moves[i]);
         if (chu && chu->GetChuBoard()->ComputeKey() != board->mHashKey)
            errors++;
         total += PerftNodes(depth - 1, 1 - side, errors);
         board->UnmakeMove(&moves[i]);
         if (board->mHashKey != key || Signature() != before ||
             (chu && StateText() != state))
            errors++;
      }
      return total;
   }

   void Perft(istringstream& in)
   {
      int depth = 0;
      string extra;
      if (!(in >> depth) || depth < 1 || depth > 6 || (in >> extra)) {
         Error("usage: perft <depth 1..6>");
         return;
      }
      long long errors = 0;
      long long nodes = PerftNodes(depth, mSide, errors);
      mOut << "perft " << depth << " nodes " << nodes << " errors " << errors
           << endl;
   }

   string Pieces()
   {
      ChuShogi* chu = Chu();
      ostringstream text;
      for (size_t i = 0; i < BoardPtr()->mSquares.size(); i++) {
         if (i) text << ",";
         Piece* piece = BoardPtr()->mSquares[i];
         if (!piece) {
            text << ".";
            continue;
         }
         text << (piece->mColor == 0 ? "b" : "w")
              << CHU_CODES[chu->BaseType(piece)]
              << (piece->mPromoted ? "+" : "");
      }
      return text.str();
   }

   string StateText()
   {
      static const char* status[] = {
         "in_progress", "black_win", "white_win", "draw"
      };
      ChuShogi* chu = Chu();
      ChuBoard* board = chu->GetChuBoard();
      ostringstream text;
      text << "state side " << (board->SideToMove() == 0 ? "b" : "w")
           << " pieces " << Pieces() << " protection ";
      if (board->ProtectionOwner() < 0) {
         text << "-";
      }
      else {
         text << (board->ProtectionOwner() == 0 ? "b" : "w") << ":";
         const vector<int>& squares = board->ProtectedSquares();
         for (size_t i = 0; i < squares.size(); i++)
            text << (i ? "," : "") << Square(squares[i]);
      }
      int code = chu->mStatus;
      text << " status " << (code >= 0 && code <= 3 ? status[code] : "unknown")
           << " obligations " << chu->Obligations();
      return text.str();
   }

   void State()
   {
      if (!Chu()) {
         Error("state is only available for chu");
         return;
      }
      mOut << StateText() << endl;
   }

   void Setup(istringstream& in)
   {
      ChuShogi* chu = Chu();
      if (!chu) {
         Error("setup is only available for chu");
         return;
      }
      string side, pieces, extra;
      in >> side >> pieces >> extra;
      if ((side != "b" && side != "w") || pieces.empty() || !extra.empty()) {
         Error("usage: setup <b|w> <pieces>");
         return;
      }
      vector<ChuShogi::Placement> placements;
      size_t square = 0, start = 0;
      while (start <= pieces.size()) {
         size_t end = pieces.find(',', start);
         if (end == string::npos) end = pieces.size();
         string entry = pieces.substr(start, end - start);
         start = end + 1;
         if (square >= BoardPtr()->mSquares.size()) {
            Error("setup has too many squares");
            return;
         }
         if (entry != ".") {
            ChuShogi::Placement p;
            p.square = (int)square;
            p.promoted = !entry.empty() && entry[entry.size() - 1] == '+';
            if (p.promoted) entry.erase(entry.size() - 1);
            if (entry.size() < 2 || (entry[0] != 'b' && entry[0] != 'w')) {
               Error("malformed setup piece " + entry);
               return;
            }
            p.color = entry[0] == 'b' ? 0 : 1;
            p.type = -1;
            for (int t = 0; t < CHU_CODE_COUNT - 1; t++)
               if (entry.substr(1) == CHU_CODES[t]) p.type = t;
            // The first player's King is the Jewel, as in the start position.
            if (p.type == ChuShogi::KING && p.color == 0) p.type = ChuShogi::JEWEL;
            if (p.type < 0) {
               Error("unknown setup piece " + entry);
               return;
            }
            placements.push_back(p);
         }
         square++;
      }
      if (square != BoardPtr()->mSquares.size()) {
         Error("setup needs one entry for each square");
         return;
      }
      if (!chu->Setup(placements, side == "b" ? 0 : 1)) {
         Error("setup refused");
         return;
      }
      mSide = side == "b" ? 0 : 1;
      mOut << StateText() << endl;
   }

   void Play(istringstream& in)
   {
      string text, extra;
      in >> text >> extra;
      if (!extra.empty() || !ValidMove(text)) {
         Error("malformed move");
         return;
      }
      // The engine parser loses the second victim of a Lion double capture
      // and skips the Lion-capture rules, so play the generated move itself,
      // as the engine plays its own moves.
      vector<Move> moves, found;
      LegalMoves(moves);
      // A move can be generated twice (Tenjiku); copies are the same move.
      for (size_t i = 0; i < moves.size(); i++)
         if (Encode(moves[i]) == text &&
             (found.empty() || !Same(found[0], moves[i])))
            found.push_back(moves[i]);
      if (found.size() != 1) {
         Error((found.empty() ? "illegal " : "ambiguous ") + text);
         return;
      }
      GamePtr()->MakeMove(&found[0]);
      mSide = 1 - mSide;
      mPlayed++;
      mOut << "ok " << Signature() << endl;
   }

   void Go(istringstream& in)
   {
      long long depth = 0, movetime = -1, nodes = 0, verify = 0;
      string key;
      while (in >> key) {
         long long value;
         if (!(in >> value) || value < 0) {
            Error("malformed go");
            return;
         }
         if (key == "depth") depth = value;
         else if (key == "movetime") movetime = value;
         else if (key == "nodes") nodes = value;
         else if (key == "verify" && Chu()) verify = value;
         else {
            Error("malformed go");
            return;
         }
      }
      if (depth < 1 || depth > 64) {
         Error("go needs depth 1..64");
         return;
      }
      // The transposition tables now refer to this position's pieces
      mPlayed++;
      ObservedSearch* search = ObservedSearch::sCurrent;
      Clock::time_point start = Clock::now();
      search->Begin(movetime >= 0, start + chrono::milliseconds(movetime),
                    nodes);
      mEngine.SetSearchDepth((int)depth);
      int side = mSide;
      if (verify) Chu()->GetChuBoard()->SetVerifier(Chu());
      Move* best = static_cast<Search*>(search)->GetBestMove(side);
      string verified;
      if (verify) {
         ostringstream text;
         text << " verify_errors " << Chu()->GetChuBoard()->VerifyErrors();
         verified = text.str();
         Chu()->GetChuBoard()->SetVerifier(0);
      }
      double elapsed =
         chrono::duration<double, milli>(Clock::now() - start).count();

      const vector<Iteration>& its = search->Iterations();
      int completed = 0;
      int score = 0;
      long long qnodes = 0;
      for (size_t i = 0; i < its.size(); i++) {
         mOut << "info depth " << its[i].depth;
         if (its[i].aborted) mOut << " aborted";
         else mOut << " score " << its[i].score;
         mOut << " nodes " << its[i].nodes << " qnodes " << its[i].qnodes
              << endl;
         qnodes += its[i].qnodes;
         if (!its[i].aborted) {
            completed = its[i].depth;
            score = its[i].score;
         }
      }
      bool stopped = completed < depth;
      if (!best) {
         mOut << "nomove depth " << completed << " nodes "
              << search->TotalNodes() << " status "
              << (stopped ? "stopped" : "complete") << verified << endl;
         return;
      }
      Move move(*best);
      delete best;
      mOut << "bestmove " << Encode(move) << " after " << SignatureAfter(move)
           << " depth " << completed << " score " << score << " nodes "
           << search->TotalNodes() << " qnodes " << qnodes << " status "
           << (stopped ? "stopped" : "complete") << " elapsed_ms "
           << (long long)elapsed << verified << endl;
   }

   void Board_()
   {
      mOut << "board " << mSide << " " << Signature() << " "
           << BoardPtr()->mHashKey << " " << Status(GamePtr()->mStatus)
           << endl;
   }

   void Moves()
   {
      vector<Move> moves;
      LegalMoves(moves);
      mOut << "moves " << moves.size();
      for (size_t i = 0; i < moves.size(); i++)
         mOut << " " << Encode(moves[i]);
      mOut << endl;
   }

   // Every legal move must have valid text that no other legal move has,
   // so that "play" finds exactly the move that the search chose.
   void RoundTrip()
   {
      vector<Move> moves;
      LegalMoves(moves);
      map<string, size_t> texts;
      for (size_t i = 0; i < moves.size(); i++) {
         string text = Encode(moves[i]);
         if (!ValidMove(text)) {
            mOut << "roundtrip fail " << text << " grammar" << endl;
            return;
         }
         map<string, size_t>::iterator seen = texts.find(text);
         if (seen == texts.end()) {
            texts[text] = i;
         }
         else if (!Same(moves[seen->second], moves[i])) {
            mOut << "roundtrip fail " << text << " ambiguous" << endl;
            return;
         }
      }
      mOut << "roundtrip ok " << moves.size() << endl;
   }

   TenjikuShogi* Tenjiku() { return dynamic_cast<TenjikuShogi*>(GamePtr()); }

   string SquareName(int index) { return Square(index); }

   int SquareIndex(const string& text)
   {
      int width = BoardPtr()->GetWidth();
      if (text.size() < 2) return -1;
      int file = atoi(text.substr(0, text.size() - 1).c_str());
      int rank = text[text.size() - 1] - 'a';
      if (file < 1 || file > width || rank < 0 ||
          rank >= BoardPtr()->GetHeight())
         return -1;
      return rank * width + file - 1;
   }

   static const char* Status(int code)
   {
      static const char* status[] = {
         "in_progress", "black_win", "white_win", "draw"
      };
      return code >= 0 && code <= 3 ? status[code] : "unknown";
   }

   void TenjikuSetup(istringstream& in)
   {
      TenjikuShogi* game = Tenjiku();
      if (!game) {
         Error("setup needs tenjiku");
         return;
      }
      if (mPlayed > 0) {
         Error("setup comes before the first play or search");
         return;
      }
      string side, item;
      in >> side;
      if (side != "b" && side != "w") {
         Error("usage: setup <b|w> <square>=<token>...");
         return;
      }
      vector<TenjikuShogi::Placement> placements;
      while (in >> item) {
         size_t eq = item.find('=');
         TenjikuShogi::Placement p;
         p.square = eq == string::npos ? -1 : SquareIndex(item.substr(0, eq));
         string token = eq == string::npos ? "" : item.substr(eq + 1);
         p.right = TenjikuBoard::RIGHT_UNSEEN;
         if (!token.empty() && token[token.size() - 1] == '!') {
            p.right = TenjikuBoard::RIGHT_DECLINED;
            token.erase(token.size() - 1);
         }
         else if (!token.empty() && token[token.size() - 1] == '~') {
            p.right = TenjikuBoard::RIGHT_CONSUMED;
            token.erase(token.size() - 1);
         }
         p.promoted = !token.empty() && token[token.size() - 1] == '+';
         if (p.promoted) token.erase(token.size() - 1);
         p.color = token.empty() ? -1 : token[0] == 'b' ? 0
                   : token[0] == 'w' ? 1 : -1;
         p.type = token.empty() ? -1
                  : TenjikuShogi::TypeOfCode(token.substr(1));
         if (p.square < 0 || p.color < 0 || p.type < 0) {
            Error("malformed placement " + item);
            return;
         }
         placements.push_back(p);
      }
      string error;
      int to_move = side == "b" ? 0 : 1;
      if (!game->SetPosition(placements, to_move, error)) {
         Error(error);
         return;
      }
      mSide = to_move;
      mOut << "ok " << Signature() << endl;
   }

   string Tokens()
   {
      TenjikuShogi* game = Tenjiku();
      string text;
      for (int i = 0; i < BoardPtr()->GetSize(); i++) {
         if (i) text += ",";
         text += game->Token(i);
      }
      return text;
   }

   void TenjikuState()
   {
      if (!Tenjiku()) {
         Error("state needs tenjiku");
         return;
      }
      mOut << "state " << mSide << " " << Status(GamePtr()->mStatus) << " "
           << Tokens() << endl;
   }

   void Effects()
   {
      TenjikuShogi* game = Tenjiku();
      if (!game) {
         Error("effects needs tenjiku");
         return;
      }
      int size = BoardPtr()->GetSize();
      vector<string> before(size);
      for (int i = 0; i < size; i++) before[i] = game->Token(i);
      vector<Move> moves, distinct;
      LegalMoves(moves);
      for (size_t i = 0; i < moves.size(); i++) {
         bool copy = false;
         for (size_t j = 0; j < distinct.size() && !copy; j++)
            copy = Same(distinct[j], moves[i]);
         if (!copy) distinct.push_back(moves[i]);
      }
      int status = GamePtr()->mStatus;
      TenjikuBoard* board = dynamic_cast<TenjikuBoard*>(BoardPtr());
      uint64 hash = board->mHashKey, position = board->mPositionKey;
      for (size_t i = 0; i < distinct.size(); i++) {
         Move move(distinct[i]);
         GamePtr()->MakeMove(&move);
         uint64 hash_after, position_after;
         board->ComputeKeys(hash_after, position_after);
         bool keys = hash_after == board->mHashKey &&
                     position_after == board->mPositionKey;
         string changes;
         for (int s = 0; s < size; s++) {
            string token = game->Token(s);
            if (token == before[s]) continue;
            if (!changes.empty()) changes += ",";
            changes += SquareName(s) + "=" + token;
         }
         int after = GamePtr()->mStatus;
         GamePtr()->UnmakeMove(&move);
         GamePtr()->mStatus = status;
         bool restored = board->mHashKey == hash &&
                         board->mPositionKey == position;
         for (int s = 0; s < size && restored; s++)
            restored = game->Token(s) == before[s];
         mOut << "effect " << Encode(move) << " "
              << (!keys ? "key-error" : !restored ? "unmake-error"
                                                  : Status(after))
              << " " << (changes.empty() ? "-" : changes) << endl;
      }
      mOut << "effects " << distinct.size() << endl;
   }

   ostream& mOut;
   Engine mEngine;
   bool mStarted;
   int mSide;    // Side to move; the engine record is not used
   int mPlayed;  // Moves played and searches since new
};

int main()
{
#ifdef __linux__
   // Stop with the adapter process, even in the middle of a search.
   pid_t parent = getppid();
   prctl(PR_SET_PDEATHSIG, SIGKILL);
   if (getppid() != parent) return 1;
#endif
   NullBuffer null;
   ostream out(cout.rdbuf());
   cout.rdbuf(&null);

   Interface interface(out);
   Engine::SearchFactory::GetInstance()->Register(
      "iter-deep-observed",
      new Creator<Search, IterDeepSearch<ObservedSearch> >);

   string line;
   while (getline(cin, line)) {
      if (!interface.Handle(line)) break;
   }
   cout.rdbuf(out.rdbuf());
   return 0;
}
