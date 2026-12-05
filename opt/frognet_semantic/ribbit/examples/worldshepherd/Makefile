# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# Makefile -- WorldShepherd on the memory: its RAM host (the platform's, with WorldShepherd's rules about its own cells:
# worldshepherd_ram.cpp) and the session library Python loads (worldshepherd.cpp -> libworldshepherd.so, with ribbit.py
# over it). Both are WorldShepherd's own, vendored here, named for the Role; nothing reaches into another example. The
# RAM is a FrogNet app service: fdf-app serves bin/worldshepherd-ram on the machine the network elects (README.md).
#   make            bin/worldshepherd-ram, lib/libworldshepherd.so, lib/ribbit.py
#   make clean
# Incremental: the platform's sources are compiled once into build/ and again only when they change.
# Needs g++ (C++20), liblz4-dev, libssl-dev. This directory is opt/frognet_semantic/ribbit/examples/worldshepherd.
SHELL := /bin/bash
PL   := ../../cpp
CXX  ?= g++
# [EVERYTHING_IS_RECORDED_V1] every compile and every link carries the flight record ($(PL)/src/flight.cpp); the flags
# are in one place, $(PL)/tools/flight_flags.sh. The library Python loads keeps a record of its own (<program>-worldshepherd).
FLIGHT_CXX := $(shell . $(PL)/tools/flight_flags.sh; echo $$FLIGHT_CXX)
FLIGHT_LD  := $(shell . $(PL)/tools/flight_flags.sh; echo $$FLIGHT_LD)
CXXFLAGS = -std=c++20 -O2 -pthread -D_GNU_SOURCE -I$(PL)/include $(FLIGHT_CXX) $(FLIGHT_DEF)
build/pic_flight.o build/a64pic/flight.o build/x64pic/flight.o: FLIGHT_DEF := -DFLIGHT_IN_A_LIBRARY=\"worldshepherd\"
WARN := -Wall -Wextra -Werror -Wno-free-nonheap-object
LIBS := -llz4 -lcrypto

all: bin/worldshepherd-ram lib/libworldshepherd.so lib/ribbit.py
	@echo "BUILD OK: $$(cat VERSION)"

build bin lib:
	mkdir -p $@

# the platform, for the host (not position-independent) and for the library (position-independent)
build/%.o: $(PL)/src/%.cpp $(wildcard $(PL)/include/*.hpp) $(PL)/include/flight.h | build
	$(CXX) $(CXXFLAGS) -c $< -o $@
build/pic_%.o: $(PL)/src/%.cpp $(wildcard $(PL)/include/*.hpp) $(PL)/include/flight.h | build
	$(CXX) $(CXXFLAGS) -fPIC -c $< -o $@

build/worldshepherd_ram.o: worldshepherd_ram.cpp $(wildcard $(PL)/include/*.hpp) $(PL)/include/flight.h | build
	$(CXX) $(CXXFLAGS) $(WARN) -c $< -o $@
build/pic_worldshepherd.o: worldshepherd.cpp $(wildcard $(PL)/include/*.hpp) $(PL)/include/flight.h | build
	$(CXX) $(CXXFLAGS) -fPIC -c $< -o $@

bin/worldshepherd-ram: build/worldshepherd_ram.o build/ram_host.o build/frogram.o build/lf_ebr.o build/flight.o build/role_channel.o build/sealed_stream.o build/channel_frame.o | bin
	$(CXX) -pthread $^ $(FLIGHT_LD) $(LIBS) -o $@
lib/libworldshepherd.so: build/pic_worldshepherd.o build/pic_frogram.o build/pic_lf_ebr.o build/pic_flight.o build/pic_role_channel.o build/pic_sealed_stream.o build/pic_channel_frame.o | lib
	$(CXX) -shared -pthread $^ $(FLIGHT_LD) $(LIBS) -lresolv -o $@
lib/ribbit.py: node/ribbit.py | lib
	cp $< $@

# ---- for the nodes: static binaries, one directory per machine type, aarch64 FIRST (John, 2026-11-25: "Do aarch64
# before x86 all the time"). [NODE_BINARIES_V1] A node has no compiler and needs none: `make node` builds both here.
#   make node       node/aarch64/{worldshepherd-ram,libworldshepherd.so}, then node/x86_64/{worldshepherd-ram,libworldshepherd.so}
#   make tarballs   dist/worldshepherd-node-<build>-aarch64.tgz, then -x86_64.tgz (fdf-app pack, from role.json; one a machine type)
# aarch64 needs g++-aarch64-linux-gnu, and lz4 and OpenSSL cross-built once by rinab/tools/build_arm64.sh ($(ARM)).
# x86_64 needs liblz4-dev, libssl-dev and libjemalloc-dev for their .a files. The host is fully static on both. The
# library Python loads cannot be: it has libstdc++, lz4 (and on aarch64 OpenSSL) inside and needs the node's glibc
# 2.34 or later (and on x86_64 its libcrypto.so.3).
RINAB := ../../../../fdf/src/fdf-source/rinab
ARM   ?= $(RINAB)/build/arm-deps
ACXX  := aarch64-linux-gnu-g++
AFLAGS = -std=c++20 -O2 -pthread -D_GNU_SOURCE -I$(PL)/include -I$(ARM)/lz4/lib -I$(ARM)/openssl/include $(FLIGHT_CXX) $(FLIGHT_DEF)
ALIBS := $(ARM)/lz4/lib/liblz4.a $(ARM)/openssl/libcrypto.a
XL    := /usr/lib/x86_64-linux-gnu
SOFLAGS := -shared -pthread -fvisibility=hidden -static-libstdc++ -static-libgcc -Wl,--exclude-libs,ALL -Wl,--version-script=worldshepherd.map -Wl,--no-undefined
HDRS  := $(wildcard $(PL)/include/*.hpp) $(PL)/include/flight.h

node: node/aarch64/worldshepherd-ram node/aarch64/libworldshepherd.so node/x86_64/worldshepherd-ram node/x86_64/libworldshepherd.so
	@file node/aarch64/worldshepherd-ram node/x86_64/worldshepherd-ram | sed 's/, BuildID.*//'
	@for a in aarch64 x86_64; do echo "node/$$a/libworldshepherd.so needs glibc $$(objdump -T node/$$a/libworldshepherd.so 2>/dev/null | grep -o 'GLIBC_[0-9.]*' | sort -V | tail -1 || aarch64-linux-gnu-objdump -T node/$$a/libworldshepherd.so | grep -o 'GLIBC_[0-9.]*' | sort -V | tail -1) or later"; done
	@echo "NODE BUILD OK: $$(cat VERSION | cut -d' ' -f1-2), aarch64 and x86_64"

# ---- the session library checked on each machine type without Python: build/<type>/session_check drives
# node/<type>/libworldshepherd.so against node/<type>/worldshepherd-ram; aarch64 runs under qemu-aarch64-static, first.
#   make session-check [SC_TICKETS=1000] [SC_CLAIMANTS=7]
SC_TICKETS ?= 1000
SC_CLAIMANTS ?= 7
SC_API := /FawcettInnovations.RINA.ram_interface.php
build/a64/session_check: harness/session_check.cpp node/aarch64/libworldshepherd.so | build/a64
	$(ACXX) -std=c++20 -O2 -pthread -o $@ $< node/aarch64/libworldshepherd.so -Wl,-rpath,'$$ORIGIN/../../node/aarch64'
build/x64/session_check: harness/session_check.cpp node/x86_64/libworldshepherd.so | build/x64
	$(CXX) -std=c++20 -O2 -pthread -o $@ $< node/x86_64/libworldshepherd.so -Wl,-rpath,'$$ORIGIN/../../node/x86_64'
session-check: build/a64/session_check build/x64/session_check node/aarch64/worldshepherd-ram node/x86_64/worldshepherd-ram
	@for t in "aarch64 a64 qemu-aarch64-static -L /usr/aarch64-linux-gnu" "x86_64 x64"; do set -- $$t; a=$$1; b=$$2; shift 2; \
	  port=$$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])'); \
	  $$@ node/$$a/worldshepherd-ram --listen 127.0.0.1:$$port --api $(SC_API) >/dev/null 2>&1 & ram=$$!; sleep 3; \
	  echo "== $$a: $(SC_TICKETS) tickets, $(SC_CLAIMANTS) claimant sessions"; \
	  $$@ build/$$b/session_check 127.0.0.1 $$port $(SC_API) $(SC_TICKETS) $(SC_CLAIMANTS); r=$$?; kill $$ram; wait $$ram 2>/dev/null; \
	  [ $$r = 0 ] || exit $$r; done
.PHONY: session-check

build/a64 build/a64pic build/x64 build/x64pic node/aarch64 node/x86_64 dist:
	mkdir -p $@

$(ARM)/openssl/libcrypto.a $(ARM)/lz4/lib/liblz4.a:
	@echo "$@ is not there: run $(RINAB)/tools/build_arm64.sh once (it cross-builds lz4 and OpenSSL for aarch64)"; false

# aarch64
build/a64/%.o: $(PL)/src/%.cpp $(HDRS) $(ALIBS) | build/a64
	$(ACXX) $(AFLAGS) -c $< -o $@
build/a64/worldshepherd_ram.o: worldshepherd_ram.cpp $(HDRS) $(ALIBS) | build/a64
	$(ACXX) $(AFLAGS) $(WARN) -c $< -o $@
build/a64pic/%.o: $(PL)/src/%.cpp $(HDRS) $(ALIBS) | build/a64pic
	$(ACXX) $(AFLAGS) -fPIC -fvisibility=hidden -c $< -o $@
build/a64pic/worldshepherd.o: worldshepherd.cpp $(HDRS) $(ALIBS) | build/a64pic
	$(ACXX) $(AFLAGS) -fPIC -fvisibility=hidden -c $< -o $@
build/a64pic/worldshepherd_glibc.o: worldshepherd_glibc.cpp $(HDRS) $(ALIBS) | build/a64pic
	$(ACXX) $(AFLAGS) -fPIC -fvisibility=hidden -c $< -o $@
build/a64pic/glibc_shim.o: node/glibc_shim.cpp | build/a64pic
	$(ACXX) $(AFLAGS) -fPIC -c $< -o $@
node/aarch64/worldshepherd-ram: build/a64/worldshepherd_ram.o build/a64/ram_host.o build/a64/frogram.o build/a64/lf_ebr.o build/a64/flight.o build/a64/role_channel.o build/a64/sealed_stream.o build/a64/channel_frame.o | node/aarch64
	$(ACXX) -static -pthread $^ $(FLIGHT_LD) $(ALIBS) -lresolv -ldl -o $@
node/aarch64/libworldshepherd.so: build/a64pic/worldshepherd.o build/a64pic/worldshepherd_glibc.o build/a64pic/glibc_shim.o build/a64pic/frogram.o build/a64pic/lf_ebr.o build/a64pic/flight.o build/a64pic/role_channel.o build/a64pic/sealed_stream.o build/a64pic/channel_frame.o | node/aarch64
	$(ACXX) $(SOFLAGS) $^ $(FLIGHT_LD) $(ALIBS) -lresolv -o $@

# x86_64
build/x64/%.o: $(PL)/src/%.cpp $(HDRS) | build/x64
	$(CXX) $(CXXFLAGS) -c $< -o $@
build/x64/worldshepherd_ram.o: worldshepherd_ram.cpp $(HDRS) | build/x64
	$(CXX) $(CXXFLAGS) $(WARN) -c $< -o $@
build/x64pic/%.o: $(PL)/src/%.cpp $(HDRS) | build/x64pic
	$(CXX) $(CXXFLAGS) -fPIC -fvisibility=hidden -c $< -o $@
build/x64pic/worldshepherd.o: worldshepherd.cpp $(HDRS) | build/x64pic
	$(CXX) $(CXXFLAGS) -fPIC -fvisibility=hidden -c $< -o $@
build/x64pic/worldshepherd_glibc.o: worldshepherd_glibc.cpp $(HDRS) | build/x64pic
	$(CXX) $(CXXFLAGS) -fPIC -fvisibility=hidden -c $< -o $@
build/x64pic/glibc_shim.o: node/glibc_shim.cpp | build/x64pic
	$(CXX) $(CXXFLAGS) -fPIC -c $< -o $@
node/x86_64/worldshepherd-ram: build/x64/worldshepherd_ram.o build/x64/ram_host.o build/x64/frogram.o build/x64/lf_ebr.o build/x64/flight.o build/x64/role_channel.o build/x64/sealed_stream.o build/x64/channel_frame.o | node/x86_64
	$(CXX) -static -pthread $^ $(FLIGHT_LD) $(XL)/libjemalloc.a $(XL)/liblz4.a $(XL)/libcrypto.a -lresolv -ldl -o $@
node/x86_64/libworldshepherd.so: build/x64pic/worldshepherd.o build/x64pic/worldshepherd_glibc.o build/x64pic/glibc_shim.o build/x64pic/frogram.o build/x64pic/lf_ebr.o build/x64pic/flight.o build/x64pic/role_channel.o build/x64pic/sealed_stream.o build/x64pic/channel_frame.o | node/x86_64
	$(CXX) $(SOFLAGS) $^ $(FLIGHT_LD) $(XL)/liblz4.a -lcrypto -lresolv -o $@

tarballs: node | dist
	python3 ../../../../fdf/src/fdf-source/fdf/bin/fdf-app pack . aarch64
	python3 ../../../../fdf/src/fdf-source/fdf/bin/fdf-app pack . x86_64

clean:
	rm -rf build lib bin/worldshepherd-ram node/aarch64 node/x86_64 dist

.PHONY: all clean node tarballs
