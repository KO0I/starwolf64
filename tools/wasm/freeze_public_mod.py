#!/usr/bin/env python3
"""Freeze the reviewed mod as source-bound local reconstruction instructions."""
import argparse
import copy
import hashlib
import json
import re
import struct
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"tools"), str(ROOT/"tools/wasm")]
import mod_recipe as codec
import build_wolfen as bw
from extract_team_bodies import dependencies
from package_site_characters import DEFAULT
from site_character_gfx import GLB, Compiler
from site_characters import SiteCharacters
from site_character_bodies import focus_kami_face
import crew_portraits

sha1 = lambda b: hashlib.sha1(b).hexdigest()
sha256 = lambda b: hashlib.sha256(b).hexdigest()

class Freeze:
    def __init__(self, base, target, private):
        self.base, self.target, self.private = base, target, private
        self.bindings = {}
        self.all = base | target
        self.hashnames = {bw.crc64(p):p for p in self.all}
        self.model = (ROOT/"assets/medusa/battleship.f3d").read_bytes()
        assert sha256(self.model) == "9874b8d4b440c676fffb1eab0bff6a552a21b17dbcb63f2e54b82bf4dd719734"
        self.pack = zipfile.ZipFile(DEFAULT)
        self.pack_hash = sha256(DEFAULT.read_bytes())

    def source(self, path, kind="base", offset=0, length=None, destination=None):
        data = self.base[path] if kind == "base" else self.model
        if kind == "project":
            assert path == "restoration-model.bin"
        length = len(data)-offset if length is None else length
        assert 0 <= offset <= len(data) and 0 <= length <= len(data)-offset
        record = dict(kind=kind, path=path, sha1=sha1(data), offset=offset, length=length)
        if destination is not None:
            record["destination"] = destination
        return record

    def put(self, path, sources, witness, replace=False):
        if path not in self.target:
            return
        sources = [self.source(s) if isinstance(s,str) else s for s in sources]
        old = None if replace else self.bindings.get(path)
        record = dict(sources=list(old["sources"]) if old else [],
                      witnesses=list(old["witnesses"]) if old else [])
        for source in sources:
            if source not in record["sources"]:
                record["sources"].append(source)
        if witness not in record["witnesses"]:
            record["witnesses"].append(witness)
        record["kind"] = "derived" if record["sources"] else "authored"
        self.bindings[path] = record

    def refs(self, files, path):
        raw = files[path]
        if raw.startswith(b"<"):
            return [x.decode() for x in re.findall(rb'Path="([^"]+)"',raw)]
        if raw[4:8][::-1] == b"OMTX":
            return []
        return [self.hashnames[h] for h in dependencies(raw)]

    def walk(self, files, roots):
        done, todo = set(), list(roots)
        while todo:
            path = todo.pop()
            if path in done:
                continue
            done.add(path)
            todo.extend(self.refs(files,path))
        return done

    def limb_sources(self, stem, original, variant, ordinal):
        name = "a"+original+"Skel" if variant == "title" else "aVsOnFoot"+original+"Skel"
        raw = self.base[stem+"/"+name]
        count = struct.unpack_from("<I",raw,64)[0]
        assert ordinal < count
        limb = self.hashnames[struct.unpack_from("<Q",raw,68+ordinal*8)[0]]
        gfx = struct.unpack_from("<Q",self.base[limb],64)[0]
        return {limb} | self.walk(self.base,[self.hashnames[gfx]] if gfx else [])

    def material_source(self, stem, material):
        name = material.get("name","")
        if name.startswith("D_TITLE_"):
            return "ast_title/"+name
        if name.startswith("D_versus_"):
            return "ast_versus/"+name
        match = re.fullmatch(r"(ast_title|ast_versus)_([0-9A-F]+)_(.+)",name)
        if match:
            stem, offset = match[1], int(match[2],16)
            return next((stem+"/"+n for n,f in bw.manifest(stem)[1].items()
                         if "offset" in f and int(f["offset"],16)&0xffffff == offset),None)
        return None

    def original_vertex(self, obj, stem, pointer, count):
        offset = pointer & 0xffffff
        bank = obj.original_arwing if stem == "ast_arwing" else obj.segments[stem]
        expected = bytes(bank[offset:offset + count * 16])
        prefix = f"{stem}/{stem}_seg"
        for path, raw in self.base.items():
            if not path.startswith(prefix) or "_vtx_" not in path:
                continue
            try:
                first = int(path.rsplit("_vtx_", 1)[1], 16)
            except ValueError:
                continue
            relative = offset - first
            if relative < 0 or relative % 16 or 68 + relative + count * 16 > len(raw):
                continue
            vertices = struct.iter_unpack("<hhhHhhBBBB", raw[68 + relative:68 + relative + count * 16])
            big = b"".join(struct.pack(">hhhHhhBBBB", *vertex) for vertex in vertices)
            if big == expected:
                return path
        raise ValueError(f"Cannot identify original vertices for {stem} at {offset:x}")

    def witness(self, member, **extra):
        if member.startswith("assets/"):
            source = ROOT / member
            if not source.is_file():
                raise ValueError("Missing authored character source: " + member)
            return dict(source=member, sourceSha256=sha256(source.read_bytes()), **extra)
        return dict(packSha256=self.pack_hash,packMember=member,
                    packMemberSha256=sha256(self.pack.read(member)),**extra)

    def build_characters(self, rom, base_path):
        emit, texture = Compiler.emit, Compiler.texture
        self.active, self.texture_proofs = None, {}
        def captured_emit(comp,glb,meshes,path,*args,**kwargs):
            frame = sys._getframe(1)
            ctx, caller = frame.f_locals, frame.f_code.co_name
            if caller == "rig":
                member = f"characters/{ctx['character']}/{ctx['variant']}/body.glb"
                sources = self.limb_sources(ctx["stem"],ctx["source"],ctx["variant"],ctx["ordinal"])
                origin = dict(originalRig=ctx["source"],limb=ctx["ordinal"])
            elif caller == "build_heads":
                member, name = ctx["source"], ctx["name"]
                assert name in ("wolf","krystal","kami","panther","vitzy")
                sources = self.walk(self.base,["ast_title/ast_title_seg6_gfx_20070"]) if name in ("wolf","krystal","kami") else set()
                origin = dict(head=name,source="Fox-derived" if sources else "authored head")
            elif caller == "install_cockpit":
                member, sources = "cockpits/vitzy/bill.glb", set()
                origin = dict(node="Bill_Wolfen_cockpit_module",generator="Vitzy reference head builder")
            else:
                raise ValueError(("Unknown compiler caller",caller,path))
            witness = self.witness(member,generator="tools/site_character_gfx.py:Compiler.emit",caller=caller,origin=origin)
            previous, self.active = self.active, witness
            before = set(comp.builder.resources)
            try:
                result = emit(comp,glb,meshes,path,*args,**kwargs)
            finally:
                self.active = previous
            for output in (set(comp.builder.resources)-before) | {path}:
                self.put(output,sorted(sources),dict(witness,regeneratedSha1=sha1(comp.builder.resources[output])))
            return result
        def captured_texture(comp,glb,material):
            result = texture(comp,glb,material)
            pbr = material.get("pbrMetallicRoughness",{})
            image_hash = image_name = None
            if "baseColorTexture" in pbr:
                t = glb.doc["textures"][pbr["baseColorTexture"]["index"]]
                image = glb.doc["images"][t["source"]]
                view = glb.doc["bufferViews"][image["bufferView"]]
                offset = view.get("byteOffset",0)
                image_hash = sha256(glb.binary[offset:offset+view["byteLength"]])
                image_name = image.get("name")
            source = self.material_source(comp.stem,material)
            sources = [source] if source in self.base else []
            witness = dict(self.active or {},generator="tools/site_character_gfx.py:Compiler.texture",
                           material=copy.deepcopy(material),imageSha256=image_hash,imageName=image_name)
            paths = [result[1]] + ([result[6][1]] if result[6] else [])
            for path in paths:
                self.texture_proofs[path] = sources, dict(witness,regeneratedSha1=sha1(comp.builder.resources[path]))
            return result
        Compiler.emit, Compiler.texture = captured_emit, captured_texture
        try:
            crew_portraits.PACK = self.private/"assets/crew_portraits"
            with zipfile.ZipFile(base_path) as archive:
                b = bw.Builder(rom,archive)
                b.build()
                c = SiteCharacters(b)
                c.build()
                self.generated = dict(b.resources)
                for member in self.pack.namelist():
                    if not member.endswith(".glb"):
                        continue
                    if member.startswith("characters/"):
                        _,name,variant,_ = member.split("/")
                        stem = "ast_title" if variant == "title" else "ast_versus"
                        prefix = f"characters/{name}/{variant}"
                    elif member.startswith("heads/"):
                        stem, prefix = "ast_arwing", "characters/pilots"
                    elif member.startswith("cockpits/"):
                        stem, prefix = "ast_arwing", "characters/vitzy/cockpit"
                    else:
                        continue
                    glb = GLB(self.pack.read(member))
                    fake = SimpleNamespace(base=archive,resources={},segments={stem:bytearray()})
                    comp = Compiler(fake,stem,prefix)
                    self.active = self.witness(member,historicalVariant="unmodified pack materials")
                    for material in glb.doc.get("materials",[]):
                        captured_texture(comp,glb,material)
                for stem,prefix in (("ast_title","characters/kami/title"),("ast_versus","characters/kami/on_foot"),("ast_arwing","characters/pilots")):
                    member = "characters/kami/title/body.glb"
                    glb = GLB(self.pack.read(member))
                    for material in glb.doc["materials"]:
                        if material.get("name") == "Kami_eight_view_head":
                            material.setdefault("extras",{})["runtime_texture_region"] = [0,0,.125,1]
                    focus_kami_face(glb)
                    fake = SimpleNamespace(base=archive,resources={},segments={stem:bytearray()})
                    comp = Compiler(fake,stem,prefix)
                    self.active = self.witness(member,historicalVariant="before style_face_texture")
                    for material in glb.doc["materials"]:
                        if material.get("name") in ("Kami_eight_view_head","Kami_face_detail"):
                            captured_texture(comp,glb,material)
            for path,(sources,witness) in self.texture_proofs.items():
                if path in self.target:
                    assert witness["regeneratedSha1"] == sha1(self.target[path]), path
                    self.put(path,sources,witness,replace=True)
            for comp in [c.head_compiler,c.cockpit_compiler,*c.bodies.compilers]:
                for _,wrapper in comp.precision_matrices.values():
                    for path in (wrapper,wrapper.removesuffix("_push")):
                        self.put(path,[],dict(generator="tools/site_character_gfx.py:Compiler.precision_matrix"),replace=True)
            for path,raw in self.target.items():
                if path in self.bindings or not path.startswith(("characters/panther/","characters/pilots/")):
                    continue
                if raw[4:8] == b"XETO" and struct.unpack_from("<4I",raw,64) == (2,8,8,128):
                    pixel = raw[80:82]
                    if raw[80:] == pixel*64:
                        self.put(path,[],dict(generator="site_character_panther.parts + Compiler.texture",procedural="solid RGBA16 8x8",pixelHex=pixel.hex()))
            return b,c
        finally:
            Compiler.emit, Compiler.texture = emit, texture
            self.active = None

    def bind_native(self,b,c):
        vertex_sources = set()
        for obj in (b,b.vitzy_fighter):
            for (stem,pointer,count,matrix),(_,path) in obj.vertices.items():
                source = self.original_vertex(obj,stem,pointer,count)
                if obj is b:
                    vertex_sources.add(source)
                self.put(path,[source],dict(generator="Builder.vertex + Fighter.vertex",sourcePointer=pointer,count=count,matrix=list(matrix)),replace=True)
        fighter_sources = set()
        for (stem,offset),(_,path) in b.vitzy_fighter.textures.items():
            source = stem+"/"+b.vitzy_fighter.assets[stem,offset][0]
            if (stem,offset) == ("ast_arwing",0x10448):
                source = "ast_star_wolf/"+b.assets["ast_star_wolf",0x11F00][0]
            fighter_sources.add(source)
            self.put(path,[source],dict(generator="tools/vitzy_fighter.py:Fighter.texture",stem=stem,offset=offset),replace=True)
        fighter_sources |= {s["path"] for _,path in b.vitzy_fighter.vertices.values()
                            for s in self.bindings.get(path,{}).get("sources",[]) if s["kind"] == "base"}
        for path in b.vitzy_fighter.resources:
            if path not in self.bindings:
                self.put(path,sorted(fighter_sources),dict(generator="tools/vitzy_fighter.py:Fighter.build"))
        for path in ("ships/vitzy_fighter/HeadDL","ships/vitzy_fighter/CanopyDL"):
            self.put(path,[],self.witness("heads/vitzy/head.glb",generator="SiteCharacters.build_heads"),replace=True)
        from site_character_bodies import CREW
        for character,occupied,original in CREW:
            for variant,stem in (("title","ast_title"),("on_foot","ast_versus")):
                symbol = lambda name: stem+("/a"+name+"Skel" if variant=="title" else "/aVsOnFoot"+name+"Skel")
                source_skel, target_skel = symbol(original), symbol(occupied)
                before, after = self.base[source_skel], self.all[target_skel]
                count = struct.unpack_from("<I",before,64)[0]
                assert count == struct.unpack_from("<I",after,64)[0]
                member = f"characters/{character}/{variant}/body.glb"
                glb = GLB(self.pack.read(member))
                bones = sorted((n for n in glb.doc["nodes"] if n.get("name","").startswith("limb_")),
                               key=lambda n:int(n["name"].split("_")[1]))
                assert len(bones)==count
                assert [n["name"] for n in bones]==[f"limb_{i:02d}" for i in range(count)]
                old = struct.unpack_from("<"+str(count)+"Q",before,68)
                new = struct.unpack_from("<"+str(count)+"Q",after,68)
                for ordinal,(source_hash,target_hash) in enumerate(zip(old,new)):
                    source_path, target_path = self.hashnames[source_hash], self.hashnames[target_hash]
                    if target_path not in self.target:
                        continue
                    assert target_path == f"characters/{character}/{variant}/limbs/{ordinal}"
                    assert self.generated[target_path] == self.target[target_path], target_path
                    self.put(target_path,[source_path],
                        self.witness(member,generator="tools/site_character_bodies.py:Bodies.rig",
                            sourceSkeleton=source_skel,sourceLimb=source_path,limb=ordinal,
                            packBone=bones[ordinal]["name"],
                            packBoneSha256=sha256(json.dumps(bones[ordinal],sort_keys=True,separators=(",",":")).encode()),
                            regeneratedSha1=sha1(self.generated[target_path])))
        # The reused fairing is tiled Wolfen metal, not its base-named Arwing texture.
        name = "ast_arwing/"+b.assets["ast_arwing",0x10448][0]
        source = "ast_star_wolf/"+b.assets["ast_star_wolf",0x11F00][0]
        self.put(name,[source],dict(generator="tools/build_wolfen.py:Builder.texture",operation="tile Wolfen metal"),replace=True)
        for path in self.target:
            if re.fullmatch(r"wolfen_player/cockpit_cap_\d+", path) and path in self.generated:
                self.put(path, ["ast_star_wolf/ast_star_wolf_seg15_vtx_F590"],
                         dict(generator="tools/build_wolfen.py:Builder.rear_cockpit_cap",
                              regeneratedSha1=sha1(self.generated[path])), replace=True)
        for path in self.target:
            if path.startswith("wolfen_player/detail/"):
                original = path.removeprefix("wolfen_player/detail/").removeprefix("map/")
                parent = self.bindings.get(original)
                sources = parent["sources"] if parent else [original] if original in self.base else None
                if sources is None:
                    raise ValueError(("Unbound detail parent",path,original))
                self.put(path,sources,dict(generator="tools/wolfen_lod.py:detailed_native",sourceResource=original),replace=True)
            elif re.fullmatch(r"wolfen_player/(map_)?lod_vtx_\d+",path) and path in self.generated:
                self.put(path,sorted(vertex_sources),dict(generator="tools/wolfen_lod.py:build_lod"))
        for (stem,pointer,role),(_,path,_) in b.character.materials.items():
            if role == "head_strap":
                self.put(path,[],dict(generator="wolf_head_strap.atlas_pixels",file="assets/wolfen/wolf-eyepatch-strap.png",
                         sha256=sha256((ROOT/"assets/wolfen/wolf-eyepatch-strap.png").read_bytes())),replace=True)
            else:
                source = stem+"/"+b.assets[stem,pointer][0]
                self.put(path,[source],dict(generator="wolf_character.Character.material",role=role),replace=True)
        for (stem,pointer,count,limb,material),(_,path) in b.character.vertex_paths.items():
            segment = 6 if stem == "ast_title" else 3
            source = f"{stem}/{stem}_seg{segment}_vtx_{pointer:X}"
            assert source in self.base
            self.put(path,[source],dict(generator="wolf_character.Character.vertices",sourcePointer=pointer,count=count,limb=limb),replace=True)
        for path in self.generated:
            if not path.startswith("wolf_character/") or path in self.bindings:
                continue
            stem = "ast_versus" if "ast_versus" in path else "ast_title"
            variant = "on_foot" if stem == "ast_versus" else "title"
            sources = self.limb_sources(stem,"Fox",variant,16 if variant == "on_foot" else 19)
            self.put(path,sorted(sources),dict(generator="wolf_head_strap.rebuild_textured_head + wolf_cockpit.build_cockpit_head"))
        for (pointer,count),(_,path) in b.medusa.vertices.items():
            self.put(path,[self.source("restoration-model.bin","project",pointer&0xffffff,count*16,68)],
                     dict(generator="medusa.Medusa.vertex",pointer=pointer,count=count),replace=True)
        for (pointer,count),(_,path) in b.medusa.textures.items():
            self.put(path,[self.source("restoration-model.bin","project",pointer&0xffffff,count*2,80)],
                     dict(generator="medusa.Medusa.texture",pointer=pointer,count=count),replace=True)
        great_root = "ast_great_fox/"+b.assets["ast_great_fox",0][0]
        great_sources = self.walk(self.base,[great_root])
        for path in self.generated:
            if not path.startswith("medusa/") or path in self.bindings:
                continue
            if path.startswith(("medusa/vtx_engine_","medusa/tex_engine_")):
                self.put(path,sorted(great_sources),dict(generator="medusa.Medusa.add_engines"))
            else:
                self.put(path,[self.source("restoration-model.bin","project")],
                         dict(generator="medusa.Medusa.build",proceduralAddition=True))
        self.put("crew_hud/aWolfMarkDL",["ast_common/aFalcoMarkDL"],dict(generator="crew_hud.install"))
        self.put("crew_hud/aWolfMarkTLUT",["ast_common/aFalcoMarkTLUT"],dict(generator="crew_hud.palette"))
        self.put("crew_hud/aWolfMarkTex",[],dict(generator="crew_hud.wolf_pixels",procedural="literal glyph rows"))
        for path in ("characters/CREDITS.md","characters/README_TheRegressor.txt","characters/Vitzy_README.md"):
            member = path.split("/",1)[1]
            assert self.pack.read(member) == self.target[path]
            self.put(path,[],self.witness(member,generator="SiteCharacters.build"))

    def bind_verified_snapshot(self, snapshot, snapshot_target):
        snapshot = snapshot.resolve()
        root = snapshot.parents[2]
        if snapshot != root / "assets/wasm/mod":
            return
        try:
            codec.verify_publication(root)
            audit_bytes = (snapshot / "provenance.json").read_bytes()
        except (FileNotFoundError, ValueError):
            return
        audit = json.loads(audit_bytes)
        projects = {"restoration-model.bin": self.model}
        for path, record in audit["bindings"].items():
            if (path in self.bindings or path not in self.target or
                    record["kind"] != "derived" or not record["sources"] or
                    self.target[path] != snapshot_target[path] or
                    record["targetSha1"] != sha1(self.target[path])):
                continue
            # Preserve the prior receipt only when every original source still
            # matches the audited resource, and its generator reproduced the output.
            if not any(w.get("regeneratedSha1") == record["targetSha1"]
                       for w in record["witnesses"]):
                continue
            for source in record["sources"]:
                inputs = self.base if source["kind"] == "base" else projects
                if source["path"] not in inputs or sha1(inputs[source["path"]]) != source["sha1"]:
                    break
            else:
                self.bindings[path] = copy.deepcopy(record)
                self.bindings[path]["witnesses"].append(dict(
                    generator="verified prior snapshot",
                    provenanceSha256=sha256(audit_bytes),
                    originalTargetSha1=record["targetSha1"],
                ))

    def bind_solid_roster_textures(self):
        header = self.base["ast_common/D_101AF98"][:64]
        for path, data in self.target.items():
            if path in self.bindings or not path.startswith("roster/") or "/textures/" not in path:
                continue
            if len(data) != 208 or struct.unpack_from("<4I", data, 64) != (2, 8, 8, 128):
                continue
            pixel = data[80:82]
            if data != header + struct.pack("<4I", 2, 8, 8, 128) + pixel * 64:
                continue
            digest = sha256(pixel * 64)[:20]
            if not path.endswith(f"/{digest}_8x8"):
                continue
            self.put(path, [self.source("ast_common/D_101AF98", offset=0, length=64, destination=0)],
                     dict(generator="tools/site_character_gfx.py:Compiler.texture",
                          procedural="uniform RGBA16", pixelHex=pixel.hex(),
                          regeneratedSha1=sha1(data)))

    def bind_precision_matrices(self, base_path):
        pairs = set()
        for path in self.target:
            match = re.fullmatch(r"((?:characters|roster)/.+)/matrices/precision_(\d+)(?:_push)?", path)
            if match and path not in self.bindings:
                pairs.add((match.group(1), int(match.group(2))))
        with zipfile.ZipFile(base_path) as archive:
            for prefix, precision in sorted(pairs):
                builder = SimpleNamespace(base=archive, resources={}, segments={"ast_versus": bytearray()})
                compiler = Compiler(builder, "ast_versus", prefix)
                compiler.precision_matrix(precision)
                matrix = f"{prefix}/matrices/precision_{precision}"
                for path in (matrix, matrix + "_push"):
                    if path not in self.target or path in self.bindings:
                        continue
                    generated = builder.resources[path]
                    if generated != self.target[path]:
                        raise ValueError(("Precision matrix differs from regenerated output", path))
                    sources = [self.source("ast_common/D_101AF98", offset=0, length=64, destination=0)] if path == matrix else []
                    self.put(path, sources, dict(
                        generator="tools/site_character_gfx.py:Compiler.precision_matrix",
                        precision=precision, regeneratedSha1=sha1(generated),
                    ))

    def bind_station_portraits(self):
        from wolf_portraits import station_portrait_payloads

        portraits = (
            ("rucker", "rucker_bill", "ast_katina", ("D_KA_6009CB0", "D_KA_600ABD0")),
            ("pinkton", "pinkton", "ast_star_wolf",
             ("D_STAR_WOLF_F005AC0", "D_STAR_WOLF_F0069E0")),
        )
        for character, prefix, stem, names in portraits:
            frames = station_portrait_payloads(character)
            for frame, name in zip(("closed", "talking"), names):
                path = f"bolse/{prefix}_{frame}"
                source = f"{stem}/{name}"
                if path not in self.target:
                    continue
                regenerated = self.base[source][:80] + frames[frame]
                if regenerated != self.target[path]:
                    raise ValueError(("Station portrait does not match regenerated output", path))
                image = f"assets/bolse/{character}/{character}-{frame}.png"
                self.put(path, [source], self.witness(
                    image, generator="tools/wolf_portraits.py:station_portrait_payloads",
                    sourceResource=source, regeneratedSha1=sha1(regenerated),
                ))

    def bind_original_roster_portraits(self, base_path):
        from roster_portraits import RADIO, STAR_WOLF_PORTRAITS, portrait_resources

        with zipfile.ZipFile(base_path) as archive:
            regenerated = portrait_resources(archive)
        frames = {name: ("ast_star_wolf/" + closed, "ast_star_wolf/" + talking)
                  for name, (closed, talking) in STAR_WOLF_PORTRAITS.items()}
        frames.update({name: ("ast_allies/" + closed, "ast_allies/" + talking)
                       for name, (closed, talking) in RADIO.items()})
        surfaces = {
            "portrait": (0, ()), "portrait-open": (1, ()),
            "status": (0, ()), "invoice": (0, ()),
            "briefing": (0, ("ast_map/D_MAP_6044820",)),
            "briefing-mouth": (1, ("ast_map/D_MAP_6044820",)),
            "prologue": (0, ("ast_map/aMapPrologue7Tex",)),
            "expert": (0, ("ast_ending_expert/ending_expert_reward",)),
        }
        for pilot, source_frames in frames.items():
            for hue in range(4):
                for surface, (frame, backdrop) in surfaces.items():
                    if pilot == "wolf" and hue == 0 and surface in ("briefing", "briefing-mouth"):
                        continue
                    path = f"roster/{pilot}/v{hue}/{surface}"
                    if path not in self.target or path in self.bindings:
                        continue
                    data = regenerated[path]
                    if data != self.target[path]:
                        raise ValueError(("Roster portrait does not match regenerated output", path))
                    sources = ["ast_common/aPeppyPortraitTex", source_frames[frame], *backdrop]
                    if surface == "briefing-mouth":
                        sources.append(source_frames[0])
                    self.put(path, sources, dict(
                        generator="tools/roster_portraits.py:portrait_resources",
                        pilot=pilot, hue=hue, surface=surface,
                        regeneratedSha1=sha1(data),
                    ))

    def bind_current_displays(self, builder):
        roots = {"wolfen_player/left_attached_wing": ("ast_star_wolf", 0xF200),
                 "wolfen_player/right_attached_wing": ("ast_star_wolf", 0xF200),
                 "ships/vitzy_fighter/CanopyFullDL": ("ast_arwing", 0x194E0),
                 "ships/vitzy_fighter/ReflectionDL": ("ast_arwing", 0x183D0)}
        for path, (stem, offset) in roots.items():
            if path not in self.target:
                continue
            if self.generated[path] != self.target[path]:
                raise ValueError(("Display differs from regenerated output", path))
            root = stem + "/" + builder.assets[stem, offset][0]
            self.put(path, sorted(self.walk(self.base, [root])), dict(
                generator="Builder.build + SiteCharacters.build", sourceDisplay=root,
                regeneratedSha1=sha1(self.generated[path])))
        for path, data in self.target.items():
            if path not in self.bindings and path in self.base:
                self.put(path, [path], dict(generator="frozen same-symbol resource modification",
                         sourceSha1=sha1(self.base[path]), snapshotSha1=sha1(data)))

    def bind_roster_bundles(self, base_path):
        from roster_assets import build, model_sources, BODY, HEAD
        from roster_portraits import PILOTS, STAR_WOLF_PORTRAITS, RADIO, SURFACES
        from export_team_bodies import TITLE_ANIMS

        # These donors follow Bodies.CREW, assemble_chameleon_pilot, Andrew's
        # builder, the Pigma source rig and allied_roster.flight_suit/vitzy_body.
        donors = {"wolf": ("Fox",), "panther": ("Falco",), "krystal": ("Fox",),
                  "kami": ("Fox",), "leon": ("Falco", "Fox"), "andrew": ("Fox",),
                  "pigma": ("Slippy",), "bill": ("Fox",), "katt": ("Fox",), "vitzy": ("Fox",)}
        emitted_sources = {}
        emit = Compiler.emit
        def captured_emit(compiler, glb, meshes, path, *args, **kwargs):
            pilot = path.split('/')[1]
            frame = sys._getframe(1)
            origin = set()
            if frame.f_code.co_name == "compile_body":
                bone = glb.doc["nodes"][frame.f_locals["i"]].get("name", "")
                match = re.fullmatch(r"limb_(\d+)", bone)
                for donor in donors[pilot]:
                    skel = self.base[f"ast_title/a{donor}Skel"]
                    count = struct.unpack_from("<I", skel, 64)[0]
                    if match and int(match[1]) < count and donor == donors[pilot][0]:
                        origin |= self.limb_sources("ast_title", donor, "title", int(match[1]))
                    else:
                        origin |= self.walk(self.base, [f"ast_title/a{donor}Skel"])
            else:
                for donor in donors[pilot]:
                    origin |= self.walk(self.base, [f"ast_title/a{donor}Skel"])
            before = set(compiler.builder.resources)
            result = emit(compiler, glb, meshes, path, *args, **kwargs)
            for output in (set(compiler.builder.resources) - before) | {path}:
                emitted_sources.setdefault(output, set()).update(origin)
            return result
        Compiler.emit = captured_emit
        try:
            with zipfile.ZipFile(base_path) as archive:
                regenerated, report = build(archive)
        finally:
            Compiler.emit = emit
        for pilot in PILOTS:
            body, head = model_sources(pilot, regenerated)
            sources = set()
            for donor in donors[pilot]:
                roots = [f"ast_title/a{donor}Skel"]
                roots += [f"ast_title/{name}" for name in TITLE_ANIMS[donor][:2]]
                sources |= self.walk(self.base, roots)
            portraits = (['ast_star_wolf/' + n for n in STAR_WOLF_PORTRAITS[pilot]]
                         if pilot in STAR_WOLF_PORTRAITS else
                         ['ast_allies/' + n for n in RADIO[pilot]] if pilot in RADIO else [])
            witness = dict(generator="tools/roster_assets.py:build", pilot=pilot,
                           originalRigs=list(donors[pilot]), bodySha256=sha256(body),
                           headSha256=sha256(head),
                           bodySource=BODY.get(pilot, "tools/allied_roster.py:models"),
                           headSource=HEAD.get(pilot, "tools/allied_roster.py:models"))
            for path, data in regenerated.items():
                if not path.startswith(f"roster/{pilot}/") or path in self.bindings or path not in self.target:
                    continue
                if data != self.target[path]:
                    raise ValueError(("Roster bundle differs from regenerated output", path))
                surface = path.rsplit('/', 1)[-1]
                if surface in SURFACES:
                    original = {"ast_common/aPeppyPortraitTex", *portraits}
                    if surface in ("briefing", "briefing-mouth"):
                        original.add("ast_map/D_MAP_6044820")
                    elif surface == "prologue":
                        original.add("ast_map/aMapPrologue7Tex")
                    elif surface == "expert":
                        original.add("ast_ending_expert/ending_expert_reward")
                elif surface in ("idle", "run"):
                    original = {f"ast_title/{TITLE_ANIMS[donor][0 if surface == 'run' else 1]}"
                                for donor in donors[pilot]}
                    original.add("ast_title/aFoxAnim")
                elif surface == "skeleton" or "/limbs/" in path:
                    original = {"ast_title/aFoxSkel"}
                    if "/limbs/" in path:
                        header = "ast_title/ast_title_seg6_limb_00000"
                        if header not in self.base:
                            first = struct.unpack_from("<Q", self.base["ast_title/aFoxSkel"], 68)[0]
                            header = self.hashnames[first]
                        original.add(header)
                    for donor in donors[pilot]:
                        root = f"ast_title/a{donor}Skel"
                        original.add(root)
                        raw = self.base[root]
                        count = struct.unpack_from("<I", raw, 64)[0]
                        original.update(self.hashnames[value] for value in struct.unpack_from(f"<{count}Q", raw, 68))
                else:
                    original = emitted_sources.get(path, sources) | set(portraits)
                inputs = sorted(original)
                header = {b"TLDO": "ast_arwing/aAwBodyDL",
                          b"XETO": "ast_common/D_101AF98",
                          b"XTVO": "ast_star_wolf/ast_star_wolf_seg15_vtx_F590"}.get(data[4:8])
                if header:
                    inputs.append(self.source(header, offset=0, length=64, destination=0))
                self.put(path, inputs, dict(witness, regeneratedSha1=sha1(data)))
        path = "roster/manifest.json"
        if path in self.target:
            if regenerated[path] != self.target[path]:
                raise ValueError("Roster manifest differs from regenerated output")
            self.put(path, [], dict(generator="tools/roster_assets.py:build", pilots=report,
                                    regeneratedSha1=sha1(regenerated[path])))

    def bind_vehicle_accents(self, builder, base_path):
        from vehicle_accents import install

        with zipfile.ZipFile(base_path) as archive:
            builder.base = archive
            install(builder)
        for path, data in builder.resources.items():
            if not re.match(r"vehicles/v[123]/", path) or path not in self.target:
                continue
            if data != self.target[path]:
                raise ValueError(("Vehicle accent does not match regenerated output", path))
            original = path.split("/", 2)[2]
            inherited = self.bindings.get(original)
            if inherited:
                sources = inherited["sources"]
            elif original in self.base and self.generated.get(original, self.base[original]) == self.base[original]:
                sources = [self.source(original)]
            else:
                continue
            # Every referenced draw list, texture and vertex buffer retains its own
            # provenance. Defer this binding when any source has not been established.
            for dependency in self.refs(self.all, path):
                if dependency == path:
                    continue
                if dependency in self.bindings:
                    sources = sources + self.bindings[dependency]["sources"]
                elif dependency in self.base and self.all[dependency] == self.base[dependency]:
                    sources = sources + [self.source(dependency)]
                else:
                    break
            else:
                self.put(path, sources, dict(
                    generator="tools/vehicle_accents.py:install",
                    originalResource=original,
                    regeneratedSha1=sha1(data),
                ))

    def bind_audio(self):
        exported = json.loads((self.private/"audio_data/manifest.json").read_text())
        metadata = json.loads((self.private/"audio_data/metadata.json").read_text())
        chatter = json.loads((ROOT/"assets/audio/chatter/bank.json").read_text())
        releases = []
        for report_path in (self.private/"build/dialogue-blips/starwolf64").glob("*/report.json"):
            archives = list(report_path.parent.glob("*.o2r"))
            if not archives:
                continue
            data = codec.archive_files(archives[0])
            matches = sum(self.target.get(p) == v for p,v in data.items())
            if all(self.target.get(p) == v for p,v in data.items() if p != "ast_radio/message_table"):
                releases.append((matches,str(report_path),data))
        assert releases, "No snapshot-matching voice release"
        _,report_path,_ = max(releases)
        report = json.loads(Path(report_path).read_text())
        rows = {s["resource"]:s for s in exported["samples"]}
        banks = {v["encoded_sha256"]:k for k,v in report["coverage"]["banks"].items()}
        def approved(name):
            source = chatter["sources"][name]
            roots = ([source["resource"]] if "resource" in source else [])+[s["resource"] for s in source.get("segments",[])]
            return roots,source
        def closure(roots):
            return list(dict.fromkeys(p for r in roots for p in (r,rows[r]["predictor_book"],rows[r]["loop_resource"]) if p))
        def instrument_samples(fid,slot):
            raw = self.target[f"ast_audio/ast_audio_v1_instrument_blips_{fid:02d}_{slot:03d}"]
            return {self.hashnames[h] for off in (76,88,100) if (h:=struct.unpack_from("<Q",raw,off)[0])}
        expert, narrator = instrument_samples(3,123), instrument_samples(1,0)
        for path,raw in self.target.items():
            if "_sample_blips_" not in path:
                continue
            digest = sha256(raw[87:])
            bank = banks.get(digest)
            if path in expert:
                roots,proof = approved("vitzy")
            elif path in narrator:
                roots,proof = approved("narrator")
            elif bank and bank.startswith("approved:"):
                roots,proof = approved(bank.split(":",1)[1])
            else:
                assert bank and bank.startswith("source:"),path
                proof = report["coverage"]["banks"][bank]["provenance"]
                for item in proof:
                    assert rows[item["resource"]]["sha256"] == item["source_sha256"]
                roots = list(dict.fromkeys(item["resource"] for item in proof))
            loop,book = struct.unpack_from("<QQ",raw,71)
            witness = dict(generator="voice_blips_bank + voice_blips_codec.encode + voice_blips_native",
                           encodedSha256=digest,provenance=proof,releaseReportSha256=sha256(Path(report_path).read_bytes()))
            for output in (path,self.hashnames[loop],self.hashnames[book]):
                self.put(output,closure(roots),witness,replace=True)
        for path in self.target:
            match = re.fullmatch(r"ast_audio/ast_audio_v1_instrument_blips_(\d+)_(\d+)",path)
            if match:
                fid,slot = map(int,match.groups())
                original = 5 if (fid,slot) == (3,123) else slot
                source = metadata["soundfonts"][fid]["instruments"][original]
                self.put(path,[source],dict(generator="voice_blips_native.native_resources",font=fid,slot=slot,sourceSlot=original),replace=True)
        roots = []
        for name in ("wolf","panther","narrator"):
            roots += approved(name)[0]
        self.put("audio/crew_chatter",closure(roots),dict(generator="build_crew_chatter",sources=chatter["sources"]),replace=True)
        self.put("audio/voice_blips",[],dict(generator="voice_blips_native.native_resources",procedural="BLP1 mapping marker"),replace=True)

    def finish(self, output, archive_digests):
        by_hash = {sha1(data):path for path,data in sorted(self.base.items(),reverse=True)}
        for path,data in self.target.items():
            original = by_hash.get(sha1(data))
            if original is not None:
                self.put(path,[original],dict(generator="exact resource identity",sourceSha1=sha1(data)),replace=True)
            elif path not in self.bindings and path in self.base:
                self.put(path,[path],dict(generator="frozen same-symbol resource modification",
                                         sourceSha1=sha1(self.base[path]),snapshotSha1=sha1(data)))
        unresolved = sorted(set(self.target)-self.bindings.keys())
        if unresolved:
            raise ValueError("Unbound snapshot resources: "+json.dumps(unresolved))
        payloads = {kind:{} for kind in (b"XETO",b"XTVO")}
        for path,data in self.base.items():
            kind = data[4:8]
            if kind in payloads:
                offset = 80 if kind == b"XETO" else 68
                payloads[kind].setdefault(data[offset:],path)
        unchanged = []
        for path,data in self.target.items():
            if path in self.base or sha1(data) in by_hash:
                continue
            kind = data[4:8]
            if kind in payloads:
                offset = 80 if kind == b"XETO" else 68
                original = payloads[kind].get(data[offset:])
                if original:
                    self.put(path,[self.source(original,offset=offset,length=len(data)-offset,destination=offset)],
                             dict(generator="exact payload identity",sourceResource=original),replace=True)
                    unchanged.append(path)
        for path,binding in self.bindings.items():
            binding["targetSha1"] = sha1(self.target[path])
        projects = {"restoration-model.bin":self.model}
        recipe,literals = codec.create(self.base,self.target,self.bindings,project_sources=projects)
        assert codec.apply(recipe,literals,self.base,project_sources=projects) == self.target
        from refresh_mod import source_hashes
        inputs = codec.publication_inputs(ROOT)
        recipe_bytes = (json.dumps(recipe,separators=(",",":"))+"\n").encode()
        archives_bytes = (json.dumps(archive_digests,indent=2)+"\n").encode()
        audit = dict(format="starwolf64-mod-provenance-v1",status="pass",
            assetSetSha256=codec.asset_digest(self.target),resources=len(self.target),
            recipeSha256=sha256(recipe_bytes),literalsSha256=sha256(literals),
            archivesSha256=sha256(archives_bytes),inputs=inputs,bindings=self.bindings,
            checks=dict(reconstructsSnapshot=True,unresolved=0,unchangedBasePayloadCopies=0,
                        additionalExactPayloadReferences=len(unchanged)))
        output.mkdir(parents=True,exist_ok=True)
        for name,data in (("recipe.json",recipe_bytes),("literals.dat",literals),("archives.json",archives_bytes),
                          ("provenance.json",(json.dumps(audit,separators=(",",":"))+"\n").encode())):
            (output/name).write_bytes(data)
        (output/"sources.json").write_text(json.dumps(source_hashes(ROOT),indent=2)+"\n")
        print(json.dumps(dict(resources=len(self.target),residualBytes=len(literals),
                             assetSetSha256=audit["assetSetSha256"],status="pass")))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base","rom","overlay"):
        parser.add_argument("--"+name,required=True,type=Path)
    parser.add_argument("--port",type=Path)
    parser.add_argument("--snapshot",type=Path,default=ROOT/"assets/wasm/mod")
    parser.add_argument("--output",type=Path,default=ROOT/"assets/wasm/mod")
    parser.add_argument("--private-project",type=Path,default=ROOT)
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    assert sha1(rom) == bw.ROM_SHA1
    base = codec.archive_files(args.base)
    old = json.loads((args.snapshot/"recipe.json").read_text())
    projects = {"restoration-model.bin":(ROOT/"assets/medusa/battleship.f3d").read_bytes()}
    chatter = (args.snapshot/"chatter.dat").read_bytes() if old["format"] == codec.FORMAT else None
    target = codec.apply(old,(args.snapshot/"literals.dat").read_bytes(),base,chatter,project_sources=projects)
    snapshot_target = dict(target)
    overlay = codec.archive_files(args.overlay)
    # Geometry comes from the complete current build. Keep the independently
    # reviewed voice release until its replacement is ready.
    target = {path: data for path, data in target.items()
              if path.startswith(("ast_audio/", "audio/"))}
    target.update(overlay)
    names = {bw.crc64(path): path for path in base | snapshot_target | target}
    for path, data in target.items():
        if data.startswith(b"<"):
            refs = [name.decode() for name in re.findall(rb'Path="([^"]+)"', data)]
        elif data[4:8][::-1] in (b"SKEL", b"LIMB", b"ODLT"):
            refs = [names[value] for value in dependencies(data)]
        else:
            continue
        missing = set(refs) - (base.keys() | target.keys())
        if missing:
            raise ValueError(("Current overlay references retired resources", path, sorted(missing)))
    f = Freeze(base,target,args.private_project)
    b,c = f.build_characters(rom,args.base)
    f.bind_native(b,c)
    f.bind_original_roster_portraits(args.base)
    f.bind_station_portraits()
    f.bind_precision_matrices(args.base)
    f.bind_solid_roster_textures()
    f.bind_roster_bundles(args.base)
    f.bind_current_displays(b)
    f.bind_vehicle_accents(b,args.base)
    f.bind_audio()
    f.bind_verified_snapshot(args.snapshot,snapshot_target)
    port = codec.archive_files(args.port or args.base.parent/"starship.o2r")
    f.finish(args.output,{"sf64.o2r":codec.asset_digest(base),"starship.o2r":codec.asset_digest(port),"wolfen.o2r":codec.asset_digest(target)})

if __name__ == "__main__":
    main()
