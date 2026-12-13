#!/usr/bin/env python3
"""Compile and execute explicit flavor glyphs and unchanged stock rendering."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
#include "src/engine/fox_message.c"
#include <stdio.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); return 1; } } while(0)
ORIGINAL_CHAR
int main(void) {
    Gfx current[64],original[64];
    for(int code=16;code<96;code++) {
        memset(current,0,sizeof(current)); memset(original,0,sizeof(original));
        Gfx* a=current;Gfx* b=original;
        Message_DisplayChar(&a,code,40,60);
        Original_DisplayChar(&b,code,40,60);
        CHECK(a-current==b-original);
        CHECK(!memcmp(current,original,(a-current)*sizeof(Gfx)));
    }
    for(int glyph=0;glyph<32;glyph++) {
        Gfx* a=current;
        memset(current,0,sizeof(current));
        Message_DisplayChar(&a,MARAIN_GLYPH_BASE+glyph,40,60);
        CHECK(a-current>0 && a-current<64);
        CHECK(current[0].words.w1==(uintptr_t)sMarainGlyphs[glyph>>2]);
    }
    puts("PASS: stock text glyph commands unchanged; 32 explicit flavor glyphs render through production C");
    return 0;
}
'''


def main():
    lines = subprocess.check_output(['ninja','-C',str(ROOT/'build-cmake'),'-t','commands',
        'CMakeFiles/Starship.dir/src/engine/fox_message.c.o'],text=True).splitlines()
    command = shlex.split(next(line for line in lines if '/usr/bin/cc ' in line and 'fox_message.c' in line))
    flags = [v for v in command[1:] if v.startswith(('-I','-D','-std='))]
    output = ROOT/'build/marain-check'; output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as name:
        work=Path(name); source=work/'marain.c'; binary=work/'marain'
        baseline=subprocess.check_output(['git','show','HEAD:src/engine/fox_message.c'],cwd=ROOT,text=True)
        char=baseline[baseline.index('void Message_DisplayChar('):baseline.index('bool Message_DisplayText(')]
        char=char.replace('Message_DisplayChar(', 'Original_DisplayChar(',1)
        source.write_text(HARNESS.replace('ORIGINAL_CHAR',char))
        result=subprocess.run([command[0],*flags,'-Wno-incompatible-pointer-types','-Wno-int-conversion',
            '-O0','-ffunction-sections','-fdata-sections',str(source),'-Wl,--gc-sections','-lm','-o',str(binary)],
            cwd=ROOT,env=dict(os.environ,TMPDIR=str(work)),capture_output=True,text=True)
        (output/'compile.log').write_text(result.stdout+result.stderr)
        if result.returncode: raise RuntimeError(result.stderr[-4000:])
        subprocess.run([str(binary)],check=True)


if __name__ == '__main__': main()
