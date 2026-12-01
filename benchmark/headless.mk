# Headless build of the historical mShogi console for the classic-benchmark
# branch. Builds the engine static library and mShogiConsole without wxWidgets
# or premake. The excluded engine directories match premake4.lua.
#
# Run from the repository root:  make -f benchmark/headless.mk
CXX ?= g++
CXXFLAGS ?= -O2 -DNDEBUG
AR ?= ar

ENGINE_INCLUDES := \
	-Isrc/Engine \
	-Isrc/Engine/PieceTypes \
	-Isrc/Engine/PieceTypes/Common \
	-Isrc/Engine/PieceTypes/Shogi \
	-Isrc/Engine/PieceTypes/ChuShogi \
	-Isrc/Engine/PieceTypes/DaiShogi \
	-Isrc/Engine/PieceTypes/TenjikuShogi

CONSOLE_INCLUDES := -Isrc/Console $(ENGINE_INCLUDES)

ENGINE_SRCS := $(shell find src/Engine -name '*.cpp' \
	-not -path 'src/Engine/PieceTypes/DaiDaiShogi/*' \
	-not -path 'src/Engine/PieceTypes/ToriShogi/*' | sort)
CONSOLE_SRCS := $(shell find src/Console -name '*.cpp' | sort)

BUILD_DIR ?= build
ENGINE_OBJS := $(patsubst src/%.cpp,$(BUILD_DIR)/%.o,$(ENGINE_SRCS))
CONSOLE_OBJS := $(patsubst src/%.cpp,$(BUILD_DIR)/%.o,$(CONSOLE_SRCS))

ENGINE_LIB := $(BUILD_DIR)/libmShogiEngine.a
CONSOLE_BIN := $(BUILD_DIR)/mShogiConsole

all: $(CONSOLE_BIN)

$(BUILD_DIR)/Engine/%.o: src/Engine/%.cpp
	@mkdir -p $(dir $@)
	$(CXX) $(CXXFLAGS) $(ENGINE_INCLUDES) -c $< -o $@

$(BUILD_DIR)/Console/%.o: src/Console/%.cpp
	@mkdir -p $(dir $@)
	$(CXX) $(CXXFLAGS) $(CONSOLE_INCLUDES) -c $< -o $@

$(ENGINE_LIB): $(ENGINE_OBJS)
	$(AR) rcs $@ $^

$(CONSOLE_BIN): $(CONSOLE_OBJS) $(ENGINE_LIB)
	$(CXX) $(CXXFLAGS) $^ -o $@

# Read-only probe program (benchmark/probe.cpp). Needs C++11 threads.
PROBE_BIN := $(BUILD_DIR)/probe
probe: $(PROBE_BIN)

$(PROBE_BIN): benchmark/probe.cpp $(ENGINE_LIB)
	$(CXX) $(CXXFLAGS) -std=c++11 -pthread $(ENGINE_INCLUDES) $^ -o $@

# Machine interface for the harness on main (benchmark/interface.cpp, MSH-295).
INTERFACE_BIN := $(BUILD_DIR)/mshogi-classic-engine
interface: $(INTERFACE_BIN)

$(INTERFACE_BIN): benchmark/interface.cpp $(ENGINE_LIB)
	$(CXX) $(CXXFLAGS) -std=c++11 $(ENGINE_INCLUDES) $^ -o $@

clean:
	rm -rf $(BUILD_DIR)

.PHONY: all probe interface clean
