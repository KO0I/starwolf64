#include "Message.h"

namespace SF64 {
std::vector<uint16_t>& Message::SelectedLine() {
    if (mCrewSlot >= 0) {
        auto& line = mCrewLines[CrewRoster_Pilot(mCrewSlot)];
        if (!line.empty()) {
            return line;
        }
    }
    return mMessage;
}

void* Message::GetPointer() {
    return SelectedLine().data();
}

size_t Message::GetPointerSize() {
    return SelectedLine().size() * sizeof(uint16_t);
}

MsgLookup* MessageLookup::GetPointer() {
    return mLookupTable.data();
}

size_t MessageLookup::GetPointerSize() {
    return mLookupTable.size() * sizeof(MsgLookup);
}
}
