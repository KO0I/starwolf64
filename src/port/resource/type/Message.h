#pragma once

#include <array>
#include <cstdint>
#include <Resource.h>
#include <libultraship/libultra/types.h>
#include "crew_pilots.h"

namespace SF64 {
typedef struct {
    s32 msgId;
    u16* msgPtr;
    const char* path;
} MsgLookup;

class Message : public Ship::Resource<void> {
  public:
    using Resource::Resource;

    void* GetPointer() override;
    size_t GetPointerSize() override;

    std::vector<uint16_t> mMessage;
    int mCrewSlot = -1;
    std::array<std::vector<uint16_t>, CREW_ROSTER_PILOTS> mCrewLines;

  private:
    std::vector<uint16_t>& SelectedLine();
};

class MessageLookup : public Ship::Resource<MsgLookup> {
  public:
    using Resource::Resource;

    MsgLookup* GetPointer() override;
    size_t GetPointerSize() override;

    std::vector<MsgLookup> mLookupTable;
};
}
