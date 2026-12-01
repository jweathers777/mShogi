////////////////////////////////////////////////////////////////////////////////
// Name:         probe.cpp
// Description:  Read-only probe of the historical Engine class for the
//               classic-benchmark branch. It links the unchanged engine
//               library and reports facts that the console does not print:
//               destination squares per piece, and how a search behaves when
//               it is stopped from another thread. It changes no engine code.
//
// usage:
//   probe dests <game>
//   probe timed <game> <search> <depth> <stop-ms> <prefix-plies> <prefix-depth>
//           [again]
//
// "timed" plays <prefix-plies> engine moves at <prefix-depth>, then searches
// at <depth> while a watchdog thread calls Engine::StopSearch() after
// <stop-ms> milliseconds (0 means never). With "again" it then searches a
// second time without any reset, to show that the stop flag stays set.
////////////////////////////////////////////////////////////////////////////////

#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include "common.hpp"
#include "Engine.hpp"

using namespace std;
typedef chrono::steady_clock Clock;

static double ElapsedMs(Clock::time_point from, Clock::time_point to)
{
   return chrono::duration<double, milli>(to - from).count();
}

static string BoardOf(Engine& engine)
{
   ostringstream out;
   engine.PrintBoard(out);
   return out.str();
}

static int Dests(Engine& engine, int squares)
{
   for (int side = 0; side < 2; side++) {
      int total = 0;
      ostringstream list;
      for (int sq = 0; sq < squares; sq++) {
         if (!engine.IsPieceOnSquare(sq) || !engine.IsPieceColor(sq, side))
            continue;
         vector<int> dest;
         engine.GetDestinationSquares(sq, dest);
         int n = 0;
         for (size_t i = 0; i < dest.size(); i++) {
            if (dest[i] > 0 || (i == 0 && dest[i] == 0)) n++;
         }
         total += n;
         list << " " << sq << ":" << n;
      }
      cout << "side " << side << " destination entries " << total
           << "\n  square:count" << list.str() << endl;
   }
   return 0;
}

struct Watchdog
{
   Watchdog(Engine& engine, int ms)
      : mEngine(engine), mMs(ms), mDone(false), mFired(false)
   {
      if (mMs > 0) mThread = thread(&Watchdog::Run, this);
   }
   void Run()
   {
      unique_lock<mutex> lock(mMutex);
      if (!mCv.wait_for(lock, chrono::milliseconds(mMs),
                        [this] { return mDone; })) {
         mFired = true;
         mFiredAt = Clock::now();
         mEngine.StopSearch();
      }
   }
   void Finish()
   {
      { lock_guard<mutex> lock(mMutex); mDone = true; }
      mCv.notify_all();
      if (mThread.joinable()) mThread.join();
   }
   Engine& mEngine;
   int mMs;
   bool mDone, mFired;
   Clock::time_point mFiredAt;
   mutex mMutex;
   condition_variable mCv;
   thread mThread;
};

static void OneSearch(Engine& engine, int stopMs, const char* label)
{
   string before = BoardOf(engine);
   Watchdog dog(engine, stopMs);
   Clock::time_point t0 = Clock::now();
   string move;
   // SuggestMove searches without playing the move, so a changed board after
   // an interrupted search shows that the search left the board dirty.
   bool found = engine.SuggestMove(engine.GetSide(), move);
   Clock::time_point t1 = Clock::now();
   dog.Finish();

   string after = BoardOf(engine);
   cout << "[" << label << "] stop_ms=" << stopMs
        << " found=" << found << " move='" << move << "'"
        << " wall_ms=" << ElapsedMs(t0, t1);
   if (dog.mFired)
      cout << " stop_to_return_ms=" << ElapsedMs(dog.mFiredAt, t1);
   else
      cout << " stop_fired=0";
   cout << " board_changed=" << (before != after) << endl;
   engine.PrintSearchStatistics(cout);
}

static int Timed(Engine& engine, int argc, char** argv)
{
   string search = argv[3];
   int depth = atoi(argv[4]);
   int stopMs = atoi(argv[5]);
   int prefix = atoi(argv[6]);
   int prefixDepth = atoi(argv[7]);
   bool again = (argc > 8 && string(argv[8]) == "again");

   if (!engine.SetSearch(search)) {
      cerr << "unknown search " << search << endl;
      return 2;
   }
   engine.SetSearchDepth(prefixDepth);
   for (int i = 0; i < prefix; i++) {
      string move;
      engine.MakeBestMove(engine.GetSide(), move);
   }
   cout << "prefix plies " << prefix << " at depth " << prefixDepth << endl;
   engine.SetSearchDepth(depth);
   OneSearch(engine, stopMs, "first");
   if (again) {
      // Same engine, no reset: does the stop flag from the first search
      // still stop the second one?
      OneSearch(engine, 0, "second-no-stop");
   }
   return 0;
}

int main(int argc, char** argv)
{
   if (argc < 3) {
      cerr << "usage: probe dests|timed <game> ..." << endl;
      return 2;
   }
   string mode = argv[1];
   Engine engine;
   if (!engine.SetGame(argv[2])) {
      cerr << "unknown game " << argv[2] << endl;
      return 2;
   }
   engine.RestartGame();
   if (mode == "dests")
      return Dests(engine, string(argv[2]) == "chushogi" ? 144 : 256);
   if (mode == "timed" && argc >= 8)
      return Timed(engine, argc, argv);
   cerr << "bad arguments" << endl;
   return 2;
}
