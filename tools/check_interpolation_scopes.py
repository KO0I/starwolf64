#!/usr/bin/env python3
"""Exercise nested recording suppression through the real interpolation API."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-build',type=Path,default=ROOT/'build-cmake')
    parser.add_argument('--output',type=Path,default=ROOT/'build/interpolation-scopes')
    args=parser.parse_args()
    output=args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    entries=json.loads(subprocess.check_output(['ninja','-C',str(args.native_build.resolve()),'-t','compdb'],text=True))
    entry=next(row for row in entries if row['file'].endswith('/src/port/interpolation/FrameInterpolation.cpp'))
    arguments=iter(shlex.split(entry['command']))
    flags=[]
    for argument in arguments:
        if argument in ('-o','-MF','-MT','-MQ'):
            next(arguments)
        elif argument not in ('-c','-MD','-MMD','-MP',entry['file']):
            flags.append(argument)
    source=output/'nested-recording.cpp'
    source.write_text('''#include "port/Engine.h"
#include "port/interpolation/FrameInterpolation.h"
#include <cstdio>
uint32_t GameEngine::GetInterpolationFPS() { return 60; }
int main() {
    for (int frame=0;frame<100;frame++) {
        FrameInterpolation_StartRecord();
        FrameInterpolation_ShouldInterpolateFrame(false);
        FrameInterpolation_RecordOpenChild("skipped scenery",0);
        FrameInterpolation_ShouldInterpolateFrame(false);
        FrameInterpolation_ShouldInterpolateFrame(true);
        FrameInterpolation_RecordCloseChild();
        FrameInterpolation_ShouldInterpolateFrame(true);
        FrameInterpolation_RecordOpenChild("next scenery",0);
        FrameInterpolation_RecordCloseChild();
        FrameInterpolation_StopRecord();
    }
    std::puts("PASS: nested camera/object suppression preserves recording scopes");
}
''')
    with (output/'build.log').open('w') as log:
        subprocess.run([*flags,'-O0','-g','-ffunction-sections','-fdata-sections',
                        '-fsanitize=address,undefined',entry['file'],str(source),
                        '-Wl,--gc-sections','-o',str(output/'check')],cwd=ROOT,
                       stdout=log,stderr=subprocess.STDOUT,check=True)
    result=subprocess.run([str(output/'check')],capture_output=True,text=True)
    (output/'run.log').write_text(result.stdout+result.stderr)
    (output/'result.json').write_text(json.dumps(dict(status='pass' if result.returncode==0 else 'fail',
        exitCode=result.returncode,stdout=result.stdout,stderr=result.stderr),indent=2)+'\n')
    print(result.stdout+result.stderr)
    return int(result.returncode!=0)

if __name__=='__main__':
    raise SystemExit(main())
