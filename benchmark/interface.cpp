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
//   new <chu|tenjiku> <profile>  -> ready <game> <profile> rules historical
//                                   board <signature>
//   play <move>                  -> ok <signature> | error ...
//                                   (plays the legal move with this text)
//   go depth <d> [movetime <ms>] [nodes <n>]
//                                -> info ... (one line for each iteration)
//                                   bestmove <move> after <signature> depth <c>
//                                   score <s> nodes <n> qnodes <q> status <st>
//                                   elapsed_ms <t>
//                                 | nomove depth <c> nodes <n> status <st>
//   board                        -> board <side> <signature> <key> <status>
//   moves                        -> moves <count> <move>...
//   roundtrip                    -> roundtrip ok <count> | roundtrip fail ...
//                                   (moves with equal valid text are copies)
//   quit, or end of input        -> exit 0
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

using namespace std;
typedef chrono::steady_clock Clock;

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
   Interface(ostream& out) : mOut(out), mStarted(false), mSide(0) {}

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
      // The transposition tables are only empty in a fresh process.
      if (mStarted) {
         Error("a new game needs a fresh process");
         return;
      }
      if (!mEngine.SetSearch("iter-deep-observed") || !mEngine.SetGame(name)) {
         Error("engine setup failed");
         return;
      }
      mEngine.RestartGame();
      mStarted = true;
      mOut << "ready " << game << " " << profile << " rules historical board "
           << Signature() << endl;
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
      mOut << "ok " << Signature() << endl;
   }

   void Go(istringstream& in)
   {
      long long depth = 0, movetime = -1, nodes = 0;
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
         else {
            Error("malformed go");
            return;
         }
      }
      if (depth < 1 || depth > 64) {
         Error("go needs depth 1..64");
         return;
      }
      ObservedSearch* search = ObservedSearch::sCurrent;
      Clock::time_point start = Clock::now();
      search->Begin(movetime >= 0, start + chrono::milliseconds(movetime),
                    nodes);
      mEngine.SetSearchDepth((int)depth);
      int side = mSide;
      Move* best = static_cast<Search*>(search)->GetBestMove(side);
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
              << (stopped ? "stopped" : "complete") << endl;
         return;
      }
      Move move(*best);
      delete best;
      mOut << "bestmove " << Encode(move) << " after " << SignatureAfter(move)
           << " depth " << completed << " score " << score << " nodes "
           << search->TotalNodes() << " qnodes " << qnodes << " status "
           << (stopped ? "stopped" : "complete") << " elapsed_ms "
           << (long long)elapsed << endl;
   }

   void Board_()
   {
      static const char* status[] = {
         "in_progress", "black_win", "white_win", "draw"
      };
      int code = GamePtr()->mStatus;
      mOut << "board " << mSide << " " << Signature() << " "
           << BoardPtr()->mHashKey << " "
           << (code >= 0 && code <= 3 ? status[code] : "unknown") << endl;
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

   ostream& mOut;
   Engine mEngine;
   bool mStarted;
   int mSide;  // Side to move; the engine record is not used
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
