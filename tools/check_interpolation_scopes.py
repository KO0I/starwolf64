#!/usr/bin/env python3
"""Check recording suppression and cadence transitions through the interpolation API."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

ROOT=Path(__file__).resolve().parents[1]

def compile_flags(entries, relative):
    entry=next(row for row in entries if row['file'].endswith('/'+relative))
    arguments=iter(shlex.split(entry['command']))
    flags=[]
    for argument in arguments:
        if argument in ('-o','-MF','-MT','-MQ'):
            next(arguments)
        elif argument not in ('-c','-MD','-MMD','-MP',entry['file']):
            flags.append(argument)
    return [*flags,'-O0','-g','-ffunction-sections','-fdata-sections','-fsanitize=address,undefined']

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-build',type=Path,default=ROOT/'build-cmake')
    parser.add_argument('--output',type=Path,default=ROOT/'build/interpolation-scopes')
    args=parser.parse_args()
    output=args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    entries=json.loads(subprocess.check_output(['ninja','-C',str(args.native_build.resolve()),'-t','compdb'],text=True))
    source=output/'nested-recording.cpp'
    source.write_text('''#include "port/Engine.h"
#include "port/interpolation/FrameInterpolation.h"
#include <cstdio>
static uint32_t framesPerUpdate=2;
uint32_t GameEngine::GetInterpolationFrameCount() { return framesPerUpdate; }
static Mtx destination;
static void record(float value) {
    MtxF matrix{};
    matrix.mf[0][0]=value;
    FrameInterpolation_StartRecord();
    FrameInterpolation_RecordOpenChild("model",0);
    FrameInterpolation_RecordMatrixMtxFToMtx(&matrix,&destination);
    FrameInterpolation_RecordCloseChild();
    FrameInterpolation_StopRecord();
}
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
    record(2);
    record(6);
    if (FrameInterpolation_Interpolate(0.5f).at(&destination).mf[0][0]!=4) return 1;
    framesPerUpdate=1;
    record(10);
    if (!FrameInterpolation_Interpolate(0.5f).empty()) return 1;
    framesPerUpdate=2;
    record(100);
    if (FrameInterpolation_Interpolate(0.5f).at(&destination).mf[0][0]!=100) return 1;
    record(104);
    if (FrameInterpolation_Interpolate(0.5f).at(&destination).mf[0][0]!=102) return 1;
    std::puts("PASS: original frames skip recording and interpolation resumes with fresh matrices");
}
''')
    with (output/'build.log').open('w') as log:
        matrix='src/sys/sys_matrix.c'
        recorder='src/port/interpolation/FrameInterpolation.cpp'
        subprocess.run([*compile_flags(entries,matrix),'-D__sinf=sinf','-D__cosf=cosf',
                        '-c',matrix,'-o',str(output/'matrix.o')],cwd=ROOT,
                       stdout=log,stderr=subprocess.STDOUT,check=True)
        subprocess.run([*compile_flags(entries,recorder),recorder,str(source),str(output/'matrix.o'),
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
