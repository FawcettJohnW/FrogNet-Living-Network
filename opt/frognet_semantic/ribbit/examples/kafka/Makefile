# Kafka on Ribbit. `make` builds the Role's RAM host and its client library into build/.
# For a Pi from x86: make CXX=aarch64-linux-gnu-g++ BUILD=build-aarch64
CXX      ?= g++
BUILD    ?= build
PLATFORM := ../../cpp
CXXFLAGS ?= -std=c++20 -O2 -pthread -fno-omit-frame-pointer -Wall -Wextra
INC      := -I$(PLATFORM)/include -Isrc
LIBS     := -llz4 -lcrypto
HOST_SRC   := $(PLATFORM)/src/ram_host.cpp $(PLATFORM)/src/frogram.cpp $(PLATFORM)/src/lf_ebr.cpp
CLIENT_SRC := $(PLATFORM)/src/ram_client.cpp $(PLATFORM)/src/frogram.cpp $(PLATFORM)/src/lf_ebr.cpp
obj = $(patsubst %.cpp,$(BUILD)/obj/%.o,$(notdir $(1)))

all: $(BUILD)/ribbit-kafka-host $(BUILD)/libkafka_ribbit.so

$(BUILD)/obj/%.o: src/%.cpp | $(BUILD)/obj
	$(CXX) $(CXXFLAGS) -fPIC $(INC) -c $< -o $@
$(BUILD)/obj/%.o: $(PLATFORM)/src/%.cpp | $(BUILD)/obj
	$(CXX) $(CXXFLAGS) -fPIC $(INC) -c $< -o $@
$(BUILD)/obj:
	mkdir -p $@

$(BUILD)/ribbit-kafka-host: $(BUILD)/obj/kafka_ram.o $(call obj,$(HOST_SRC))
	$(CXX) $(CXXFLAGS) $^ -o $@ $(LIBS)
$(BUILD)/libkafka_ribbit.so: $(BUILD)/obj/kafka_client.o $(call obj,$(CLIENT_SRC))
	$(CXX) $(CXXFLAGS) -shared $^ -o $@ $(LIBS)

clean:
	rm -rf $(BUILD)
.PHONY: all clean
