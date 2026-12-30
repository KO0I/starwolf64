.DEFAULT_GOAL := help

.PHONY: localsite help rom rom-standard rom-6dof roms check-rom check-rom-6dof check-roms test-rom-6dof test-rom-6dof-allrange test-rom-multilock test-rom-flight-bounds

PYTHON ?= python3
NODE ?= node
ROM_OUT ?= build/rom
REVERSE_ESCAPE ?= city
BOLSE_INPUT ?= $(ROM_OUT)/6dof/starwolf64-flight.z64
ROM_ORIGINAL_INPUT ?= browser/wolfen.z64
N64_TOOLCHAIN ?= /opt/libdragon/bin
SITE_PORT ?= 8667
SITE_HTTPS_PORT ?= $(SITE_PORT)
WASM_CACHE ?=

help:
	@printf '%s\n' \
	'worktree-status   - report all registered worktree projects' \
	'status-sargasso   - report browser co-op project status' \
	'status-voline     - report selectable browser campaign status' \
	'status-kropotkin  - report reverse ROM project status' \
	'status-malatesta  - report planned couch co-op ROM status' \
	'status-dev        - report shared integration status' \
	'rom-kropotkin     - alias for rom-reverse' \
	'rom-reverse       - build the reverse N64 campaign with 6DOF on' \
	'rom-bolse         - build the imported Bolse cartridge (8 MiB RAM)' \
	'test-rom-bolse    - check the imported Bolse cartridge in an emulator' \
	'play-rom-bolse    - serve the imported Bolse cartridge locally' \
	'check-reverse-routes - verify every vanilla route is reversed' \
	'rom-original      - build original story and 2–4-player co-op ROM' \
	'test-rom-original - check solo and four-player original campaign in emulator' \
	'localsite         - build WASM and play over Tailscale HTTPS' \
	'rom               - build standard ROM' \
	'rom-6dof          - build experimental 6DOF ROM (builds standard first)' \
	'roms              - build both ROMs in $(ROM_OUT)/' \
	'check-rom         - verify standard ROM' \
	'check-rom-6dof    - verify 6DOF ROM' \
	'check-roms        - verify all ROMs' \
	'test-rom-6dof     - run 6DOF ROM tests' \
	'test-rom-6dof-allrange - run extended 6DOF ROM tests' \
	'test-rom-multilock - check multi-shot in both ROM variants' \
	'test-rom-flight-bounds - check expanded 6DOF limits and return cues'

rom: rom-standard

rom-standard:
	"$(PYTHON)" -B tools/rom_targets.py standard --output-dir "$(ROM_OUT)" --toolchain "$(N64_TOOLCHAIN)"

.PHONY: rom-original rom-original-coop test-rom-original
rom-original:
	"$(PYTHON)" -B tools/build_original_coop_rom.py --input-rom "$(ROM_ORIGINAL_INPUT)" --output "$(ROM_OUT)/starwolf64-original-coop.z64" --build-dir "$(ROM_OUT)/original-coop" --toolchain "$(N64_TOOLCHAIN)"

rom-original-coop: rom-original

test-rom-original: rom-original
	"$(NODE)" tools/check_original_coop_rom.mjs --rom "$(ROM_OUT)/starwolf64-original-coop.z64" --output "$(ROM_OUT)/original-coop-proof/solo" --solo
	"$(NODE)" tools/check_original_coop_rom.mjs --rom "$(ROM_OUT)/starwolf64-original-coop.z64" --output "$(ROM_OUT)/original-coop-proof/four-player" --players 4

rom-6dof: rom-standard
	"$(PYTHON)" -B tools/rom_targets.py 6dof --output-dir "$(ROM_OUT)" --toolchain "$(N64_TOOLCHAIN)"

roms: rom-standard rom-6dof

check-rom: rom-standard
	"$(PYTHON)" -B tools/check_ed64plus.py --rom "$(ROM_OUT)/starwolf64.z64"

check-rom-6dof: rom-6dof
	"$(PYTHON)" -B tools/check_ed64plus.py --rom "$(ROM_OUT)/starwolf64-6dof.z64"

check-roms: check-rom check-rom-6dof

test-rom-6dof: rom-6dof
	"$(NODE)" tools/check_6dof_rom.mjs --rom "$(ROM_OUT)/starwolf64-6dof.z64" --output "$(ROM_OUT)/proof/onrails"

test-rom-6dof-allrange: rom-6dof
	"$(NODE)" tools/check_6dof_rom.mjs --rom "$(ROM_OUT)/starwolf64-6dof.z64" --all-range --output "$(ROM_OUT)/proof/allrange"

localsite:
	"$(PYTHON)" -B tools/wasm/localsite.py --port "$(SITE_PORT)" --https-port "$(SITE_HTTPS_PORT)" --cache "$(WASM_CACHE)"

test-rom-multilock: rom-6dof
	"$(PYTHON)" -B tools/test_multilock_rom.py
	"$(NODE)" tools/check_multilock_rom.mjs --rom "$(ROM_OUT)/starwolf64.z64" --output "$(ROM_OUT)/standard-multilock-proof"
	"$(NODE)" tools/check_multilock_rom.mjs --rom "$(ROM_OUT)/starwolf64-6dof.z64" --output "$(ROM_OUT)/multilock-proof"

test-rom-flight-bounds: rom-6dof
	"$(PYTHON)" -B tools/test_flight_bounds_rom.py
	"$(NODE)" tools/check_6dof_rom.mjs --rom "$(ROM_OUT)/starwolf64-6dof.z64" --bounds --output "$(ROM_OUT)/proof/rail-bounds"
	"$(NODE)" tools/check_6dof_rom.mjs --rom "$(ROM_OUT)/starwolf64-6dof.z64" --all-range --bounds --output "$(ROM_OUT)/proof/allrange-bounds"

.PHONY: worktree-status status-sargasso status-voline status-kropotkin status-malatesta status-dev rom-kropotkin rom-reverse

worktree-status:
	"$(PYTHON)" -B tools/worktree_status.py

status-sargasso status-voline status-kropotkin status-malatesta status-dev:
	"$(PYTHON)" -B tools/worktree_status.py --target "$(@:status-%=%)"

rom-kropotkin: rom-reverse

.PHONY: test-rom-reverse-coop rom-reverse test-rom-reverse play-rom-reverse record-rom-reverse rom-bolse test-rom-bolse play-rom-bolse check-reverse-routes

# Bolse's audited input precedes the separate Multilock patch.
$(ROM_OUT)/6dof/starwolf64-flight.z64:
	@echo "Set BOLSE_INPUT to the audited 6DOF input described in docs/reverse-story-rom.md" >&2
	@exit 1

rom-reverse: $(BOLSE_INPUT)
	"$(PYTHON)" -B tools/build_reverse_rom.py --escape "$(REVERSE_ESCAPE)" --input-rom "$(BOLSE_INPUT)" --output "$(ROM_OUT)/starwolf64-reverse.z64" --build-dir "$(ROM_OUT)/reverse" --toolchain "$(N64_TOOLCHAIN)"

test-rom-reverse: rom-reverse
	"$(PYTHON)" -B tools/check_reverse_course.py --rom "$(ROM_OUT)/starwolf64-reverse.z64"
	"$(NODE)" tools/check_reverse_radio_rom.mjs --rom "$(ROM_OUT)/starwolf64-reverse.z64"
	"$(NODE)" tools/check_reverse_visuals_rom.mjs --rom "$(ROM_OUT)/starwolf64-reverse.z64" --expect-cloud-canopy
	"$(NODE)" tools/check_reverse_controls_rom.mjs --rom "$(ROM_OUT)/starwolf64-reverse.z64" --skip-intro --hold-entry
	"$(NODE)" tools/check_reverse_rom.mjs --rom "$(ROM_OUT)/starwolf64-reverse.z64"
	"$(NODE)" tools/check_reverse_venom_rom.mjs --rom "$(ROM_OUT)/starwolf64-reverse.z64"
	"$(NODE)" tools/check_reverse_titania_rom.mjs --rom "$(ROM_OUT)/starwolf64-reverse.z64"
	"$(NODE)" tools/check_reverse_endings_rom.mjs --rom "$(ROM_OUT)/starwolf64-reverse.z64"

test-rom-reverse-coop: rom-reverse
	"$(NODE)" tools/check_reverse_coop_rom.mjs --rom "$(ROM_OUT)/starwolf64-reverse.z64" --players 4 --deep --course

record-rom-reverse: rom-reverse
	"$(NODE)" tools/record_reverse_rom.mjs --rom "$(ROM_OUT)/starwolf64-reverse.z64" --gif

play-rom-reverse: rom-reverse
	"$(NODE)" tools/serve_bolse_rom.mjs --rom "$(ROM_OUT)/starwolf64-reverse.z64" --campaign reverse

rom-bolse: $(BOLSE_INPUT)
	"$(PYTHON)" -B tools/build_bolse_rom.py --input-rom "$(BOLSE_INPUT)" --toolchain "$(N64_TOOLCHAIN)"

test-rom-bolse: rom-bolse
	"$(NODE)" tools/check_bolse_rom.mjs

play-rom-bolse: rom-bolse
	"$(NODE)" tools/serve_bolse_rom.mjs

check-reverse-routes:
	"$(PYTHON)" -B tools/check_reverse_routes.py --escape "$(REVERSE_ESCAPE)" --output build/reverse-story/routes.json
