# ConnectX tooling. The agent itself is pure Python (no build needed);
# the C++ solver is only used for verification and for the arena.
CXX ?= g++
CXXFLAGS ?= -O3 -march=native -std=c++11

.PHONY: all test solver clean submit-token-check

all: solver

solver: solver.cpp
	$(CXX) $(CXXFLAGS) -o solver_bin solver.cpp

# unit tests for the agent (needs kaggle-environments for the full suite)
test:
	python3 test_agent.py

# build the file that is uploaded to Kaggle
submission:
	python3 make_submission.py

# local matches against the reference agent
arena: submission
	python3 arena.py vs negamax --games 10 --swap

clean:
	rm -f solver_bin solver_bin.exe
	rm -rf __pycache__
