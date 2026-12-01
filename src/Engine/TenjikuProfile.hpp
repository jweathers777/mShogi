////////////////////////////////////////////////////////////////////////////
// Name:         TenjikuProfile.hpp
// Description:  The ratified Tenjiku Shogi rules profiles of the current
//               mShogi rules (docs/m4/tenjiku/profile.md on main). A game
//               selects one profile when it is created; it never changes.
//               (classic benchmark, MSH-297)
////////////////////////////////////////////////////////////////////////////

#ifndef __TenjikuProfile_HPP__
#define __TenjikuProfile_HPP__

enum TenjikuProfile {
   TENJIKU_ADAMS = 0,   // mshogi.tenjiku.adams1999-modern.v1
   TENJIKU_MULLER = 1   // mshogi.tenjiku.muller-completed.v1
};

#endif // __TenjikuProfile_HPP__
