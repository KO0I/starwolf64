.DEFAULT_GOAL := help

.PHONY: localsite help rom rom-standard rom-6dof roms check-rom check-rom-6dof check-roms test-rom-6dof test-rom-6dof-allrange test-rom-multilock

PYTHON ?= python3
NODE ?= node
ROM_OUT ?= build/rom
N64_TOOLCHAIN ?= /opt/libdragon/bin
BOLSE_INPUT ?= $(ROM_OUT)/6dof/starwolf64-flight.z64
SITE_PORT ?= 8667
SITE_HTTPS_PORT ?= $(SITE_PORT)
WASM_CACHE ?=

help:
	@printf '%s\n' \
	'localsite         - build WASM and play over Tailscale HTTPS' \
	'rom               - build standard ROM' \
	'rom-6dof          - build experimental 6DOF ROM (builds standard first)' \
	'rom-reverse       - build the reverse N64 campaign with 6DOF on' \
	'rom-bolse         - build the imported Bolse cartridge (8 MiB RAM)' \
	'test-rom-bolse    - check the imported Bolse cartridge in an emulator' \
	'play-rom-bolse    - serve the imported Bolse cartridge locally' \
	'check-reverse-routes - verify every vanilla route is reversed' \
	'roms              - build both ROMs in $(ROM_OUT)/' \
	'check-rom         - verify standard ROM' \
	'check-rom-6dof    - verify 6DOF ROM' \
	'check-roms        - verify all ROMs' \
	'test-rom-multilock - run cartridge Multilock tests' \
	'test-rom-6dof     - run 6DOF ROM tests' \
	'test-rom-6dof-allrange - run extended 6DOF ROM tests'

rom: rom-standard

rom-standard:
	"$(PYTHON)" -B tools/rom_targets.py standard --output-dir "$(ROM_OUT)" --toolchain "$(N64_TOOLCHAIN)"

rom-6dof: rom-standard
	"$(PYTHON)" -B tools/rom_targets.py 6dof --output-dir "$(ROM_OUT)" --toolchain "$(N64_TOOLCHAIN)"

roms: rom-standard rom-6dof

check-rom: rom-standard
	"$(PYTHON)" -B tools/check_ed64plus.py --rom "$(ROM_OUT)/starwolf64.z64"

check-rom-6dof: rom-6dof
	"$(PYTHON)" -B tools/check_ed64plus.py --rom "$(ROM_OUT)/starwolf64-6dof.z64"

check-roms: check-rom check-rom-6dof

test-rom-multilock: rom-standard
	"$(NODE)" tools/check_multilock_rom.mjs --rom "$(ROM_OUT)/starwolf64.z64" --output "$(ROM_OUT)/proof/multilock"

test-rom-6dof: rom-6dof
	"$(NODE)" tools/check_6dof_rom.mjs --rom "$(ROM_OUT)/starwolf64-6dof.z64" --output "$(ROM_OUT)/proof/onrails"

test-rom-6dof-allrange: rom-6dof
	"$(NODE)" tools/check_6dof_rom.mjs --rom "$(ROM_OUT)/starwolf64-6dof.z64" --all-range --output "$(ROM_OUT)/proof/allrange"

localsite:
	"$(PYTHON)" -B tools/wasm/localsite.py --port "$(SITE_PORT)" --https-port "$(SITE_HTTPS_PORT)" --cache "$(WASM_CACHE)"

.PHONY: test-rom-reverse-coop rom-reverse test-rom-reverse play-rom-reverse record-rom-reverse rom-bolse test-rom-bolse play-rom-bolse check-reverse-routes

# Bolse's audited input precedes the separate Multilock patch.
$(ROM_OUT)/6dof/starwolf64-flight.z64:
	$(MAKE) rom-6dof

rom-reverse: $(BOLSE_INPUT)
	"$(PYTHON)" -B tools/build_reverse_rom.py --input-rom "$(BOLSE_INPUT)" --output "$(ROM_OUT)/starwolf64-reverse.z64" --build-dir "$(ROM_OUT)/reverse" --toolchain "$(N64_TOOLCHAIN)"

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
	"$(PYTHON)" -B tools/check_reverse_routes.py --output build/reverse-story/routes.json
