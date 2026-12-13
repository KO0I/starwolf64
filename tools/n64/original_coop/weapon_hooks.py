"""US 1.1 entry words for the shared co-op weapon runtime."""
HOOKS = ((0xAF0BC, 0), (0xAFC90, 1), (0xB6898, 2), (0xB6FD0, 3))
FLIGHT_LOADER = bytes.fromhex(
    "3c08801335087e908d0900003c0a3644354a4f46112a000c00000000"
    "3c09b0e93529f490250a0ee08d2b0000ad0b0000bd190000bd100000"
    "25080004150afffa252900040000000f0804dfa80000000027bdffe8"
    "afa80000afa90004afaa0008afab000cafb90010afbf00143c08800b"
    "350826a403e8c8260019c82b0805e81027390004"
)
HOOKS = (
    ("Actor_Initialize", 0x800613C4, "00801025 00001825"),
    ("Item_Initialize", 0x80061444, "00801025 2404006c"),
    ("PlayerShot_Initialize", 0x80035E48, "00801025 24040070"),
    ("func_enmy_800660F0", 0x800660F0, "27bdffd8 afbf0024"),
    ("ItemPickup_Update", 0x80067BEC, "27bdffd8 afb00020"),
    ("ItemBomb_Draw", 0x8005CB44, "27bdffe8 afbf0014"),
    ("Player_CanLockOn", 0x800AD118, "3c038016 24633fe0"),
    ("Player_UpdateLockOn", 0x800AD1F4, "27bdffc0 afb00020"),
    ("PlayerShot_FindLockTarget", 0x8003BB4C, "27bdffd8 afb1001c"),
    ("PlayerShot_UpdateLockOnShot", 0x8003CF90, "27bdff88 afb00020"),
    ("PlayerShot_Impact", 0x80036318, "27bdffd8 afbf0024"),
    ("PlayerShot_ApplyDamageToActor", 0x80037CF4, "27bdffb0 afb10020"),
    ("Display_LockOnIndicator", 0x80057504, "27bdff88 afbf0074"),
    ("Actor_DrawOnRails", 0x8005D954, "27bdffc0 afb00020"),
    ("Actor_DrawAllRange", 0x8005DBC0, "27bdffa0 afb0001c"),
    ("Player_Down", 0x800B41EC, "27bdffe0 afb00018"),
    ("Player_Update", 0x800B48BC, "27bdfe30 afb00028"),
    ("Play_Setup", 0x800A5844, "3c038017 3c048018"),
    ("Play_ClearObjectData", 0x800A6148, "27bdffe0 afbf001c"),
    ("Player_Initialize", 0x800AB304, "00801025 240404e0"),
)
