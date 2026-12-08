#include "MessageFactory.h"
#include "../type/Message.h"
#include <cstring>
#include "spdlog/spdlog.h"

namespace SF64 {
std::shared_ptr<Ship::IResource> ResourceFactoryBinaryMessageV0::ReadResource(std::shared_ptr<Ship::File> file,
                                                                              std::shared_ptr<Ship::ResourceInitData> initData) {
    if (!FileHasValidFormatAndReader(file, initData)) {
        return nullptr;
    }

    auto msg = std::make_shared<Message>(initData);
    auto reader = std::get<std::shared_ptr<Ship::BinaryReader>>(file->Reader);

    const size_t bytes = file->Buffer->size();
    if (bytes < sizeof(uint32_t)) {
        return nullptr;
    }
    auto size = reader->ReadUInt32();
    if (size > (bytes - sizeof(uint32_t)) / sizeof(uint16_t)) {
        return nullptr;
    }

    for (uint32_t i = 0; i < size; i++) {
        msg->mMessage.push_back(reader->ReadUInt16());
    }

    // An optional CRW1 trailer contains the selected slot's alternate dialogue.
    const size_t offset = reader->GetBaseAddress();
    if (bytes - offset < 4 || memcmp(file->Buffer->data() + offset, "CRW1", 4) != 0) {
        return msg;
    }
    if (bytes - offset < 6) {
        return nullptr;
    }
    reader->Read(4);
    msg->mCrewSlot = reader->ReadUInt16();
    if (msg->mCrewSlot >= CREW_ROSTER_SLOTS) {
        return nullptr;
    }
    for (auto& line : msg->mCrewLines) {
        if (bytes - reader->GetBaseAddress() < sizeof(uint16_t)) {
            return nullptr;
        }
        const auto count = reader->ReadUInt16();
        if (count > (bytes - reader->GetBaseAddress()) / sizeof(uint16_t)) {
            return nullptr;
        }
        for (unsigned i = 0; i < count; i++) {
            line.push_back(reader->ReadUInt16());
        }
        if (!line.empty() && line.back() != 0) {
            return nullptr;
        }
    }
    if (reader->GetBaseAddress() != bytes) {
        return nullptr;
    }
    return msg;
}
} // namespace LUS
