#!/usr/bin/env python3
"""Synchronize only Medusa's render-state commands while preserving other mod patches."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import struct
import zipfile

from build_wolfen import Builder, ROOT, ROM_NAME, ROM_SHA1, TABLE, cartridge_crc, crc64
from medusa import STEM, install_medusa

PREFIX=struct.pack('<4I',0xE7000000,0,0xBA001402,0)

def archive_patch(path,builder,targets):
    before=path.read_bytes()
    with zipfile.ZipFile(BytesIO(before)) as archive:
        for name,data in builder.resources.items():
            if name not in targets and archive.read(name)!=data:
                raise ValueError('Medusa source differs outside material commands: '+name)
        changes={}
        for name in targets:
            old,new=archive.read(name),builder.resources[name]
            if old==new:
                continue
            if new[88:104]!=PREFIX or old!=new[:88]+new[104:]:
                raise ValueError('Unexpected installed Medusa display list: '+name)
            changes[name]=new
        if not changes:
            return before,before,[]
        buffer=BytesIO()
        with zipfile.ZipFile(buffer,'w') as output:
            output.comment=archive.comment
            for info in archive.infolist():
                output.writestr(info,changes.get(info.filename,archive.read(info.filename)))
    return before,buffer.getvalue(),sorted(changes)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--output',type=Path,default=ROOT/'build/medusa-material-sync')
    args=parser.parse_args()
    original=(ROOT/ROM_NAME).read_bytes()
    if hashlib.sha1(original).hexdigest()!=ROM_SHA1:
        raise ValueError('Expected the original US 1.1 source ROM')
    with zipfile.ZipFile(ROOT/'sf64.o2r') as archive:
        builder=Builder(original,archive)
        install_medusa(builder,crc64)
    targets=[STEM+'/'+builder.assets[STEM,offset][0] for offset in (0,0x3AB0)]
    proposals=[]
    resource_changes={}
    for path in (ROOT/'build-cmake/mods/wolfen.o2r',ROOT/'mods/wolfen.o2r'):
        before,after,changed=archive_patch(path,builder,targets)
        proposals.append((path,before,after))
        resource_changes[str(path.relative_to(ROOT))]=changed

    segment=bytes(builder.segments[STEM])
    legacy=bytearray(segment)
    offset,payload,_=next(row for row in builder.medusa.allocations if row[2]=='medusa/hull')
    prefix=struct.pack('>4I',0xE7000000,0,0xBA001402,0)
    if payload[:16]!=prefix:
        raise ValueError('Generated Medusa does not declare one-cycle state before drawing')
    legacy[offset:offset+len(payload)-16]=payload[16:]
    legacy[offset+len(payload)-16:offset+len(payload)]=builder.medusa.original[offset+len(payload)-16:offset+len(payload)]
    rom_path=ROOT/'browser/wolfen.z64'
    before=rom_path.read_bytes()
    _,start,end,compressed=struct.unpack_from('>4I',before,TABLE+16*builder.table_indices[STEM])
    hull_start=start+offset
    hull_end=hull_start+len(payload)
    if compressed or end-start!=len(segment):
        raise ValueError('Unexpected installed carrier DMA layout')
    if any(before[start+alias:start+alias+8]!=segment[alias:alias+8] for alias in (0,0x3AB0)):
        raise ValueError('Unexpected installed carrier display-list references')
    if before[hull_start:hull_end] not in (payload,bytes(legacy[offset:offset+len(payload)])):
        raise ValueError('Installed carrier display list differs outside the material-state insertion')
    after=bytearray(before)
    after[hull_start:hull_end]=payload
    struct.pack_into('>II',after,0x10,*cartridge_crc(after))
    proposals.append((rom_path,before,bytes(after)))

    page_path=ROOT/'browser/index.html'
    page=page_path.read_bytes()
    version=hashlib.sha256(after).hexdigest()[:16]
    def update(match):
        url,count=re.subn(r'([?&]v=)[0-9a-f]+',lambda value:value[1]+version,match[1])
        if count!=1:
            raise ValueError('Expected one existing browser ROM version parameter')
        return "window.EJS_gameUrl='"+url+"';"
    updated,count=re.subn(r"window\.EJS_gameUrl='([^']*)';",update,page.decode())
    if count!=1:
        raise ValueError('Expected one browser ROM URL')
    proposals.append((page_path,page,updated.encode()))

    args.output.mkdir(parents=True,exist_ok=True)
    changed=[str(path.relative_to(ROOT)) for path,old,new in proposals if old!=new]
    report=dict(status='fail' if args.check and changed else 'pass',check=args.check,
        changedFiles=changed,resources=resource_changes,
        sha256={str(path.relative_to(ROOT)):dict(before=hashlib.sha256(old).hexdigest(),
            after=hashlib.sha256(new).hexdigest()) for path,old,new in proposals})
    (args.output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    if args.check and changed:
        raise ValueError('Medusa material state is stale: '+', '.join(changed))
    if not args.check:
        for index,(path,old,new) in enumerate(proposals):
            if old!=new and not (args.output/f'before-{index}.bin').exists():
                (args.output/f'before-{index}.bin').write_bytes(old)
        if any(path.read_bytes()!=old for path,old,_ in proposals):
            raise ValueError('Installed assets changed while preparing the material update')
        for path,old,new in proposals:
            if old!=new:
                temporary=path.with_name(path.name+'.medusa-material.tmp')
                temporary.write_bytes(new)
                temporary.replace(path)
    print(('Verified' if args.check else 'Synchronized')+' Medusa one-cycle materials; '+str(len(changed))+' files; two display-list aliases')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
