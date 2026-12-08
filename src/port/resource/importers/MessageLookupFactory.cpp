#include "MessageLookupFactory.h"
#include "../type/Message.h"
#include "spdlog/spdlog.h"
#include "resourcebridge.h"
#include "ResourceUtil.h"

namespace SF64 {
std::shared_ptr<Ship::IResource> ResourceFactoryBinaryMessageLookupV0::ReadResource(std::shared_ptr<Ship::File> file,
                                                                                    std::shared_ptr<Ship::ResourceInitData> initData) {
    if (!FileHasValidFormatAndReader(file, initData)) {
        return nullptr;
    }

    auto table = std::make_shared<MessageLookup>(initData);
    auto reader = std::get<std::shared_ptr<Ship::BinaryReader>>(file->Reader);
    auto count = reader->ReadUInt32();

    for (uint32_t i = 0; i < count - 1; i++) {
        auto id = reader->ReadInt32();
        auto crc = reader->ReadUInt64();

        const char* name = ResourceGetNameByCrc(crc);
        if (!name) {
            return nullptr;
        }
        auto resource = Ship::Context::GetInstance()->GetResourceManager()->LoadResourceProcess(name);
        auto message = std::dynamic_pointer_cast<Message>(resource);
        if (!message) {
            return nullptr;
        }
        const char* path = strdup(name);
        table->mLookupTable.push_back({ id, message->mMessage.data(), path });
        // Keep reverse voice-ID lookup valid after a crew change on the title screen.
        for (auto& line : message->mCrewLines) {
            if (!line.empty()) {
                table->mLookupTable.push_back({ id, line.data(), path });
            }
        }
    }
    table->mLookupTable.push_back({ -1, nullptr, nullptr });
    return table;
}
} // namespace LUS
