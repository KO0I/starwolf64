#!/usr/bin/env python3
"""Preview explicit future-flavor glyphs in a private diagnostic session."""
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]


def main():
    output=ROOT/'build/marain-preview'; output.mkdir(parents=True,exist_ok=True)
    for name in ('sf64.o2r','starship.o2r','gamecontrollerdb.txt','mods'):
        target=output/name
        if not target.exists(): target.symlink_to(ROOT/'build-cmake'/name,target_is_directory=name=='mods')
    shutil.copyfile(ROOT/'build-cmake/default.sav',output/'default.sav')
    config=json.loads((ROOT/'build-cmake/starship.cfg.json').read_text())
    config.setdefault('CVars',{}).update(gLevelSelector=0,gInterpolationFPS=30,gOpenMenuBar=0,gNotifications=0)
    config['Window'].update(Width=1024,Height=768,PositionX=0,PositionY=0,Fullscreen={'Enabled':False})
    (output/'starship.cfg.json').write_text(json.dumps(config))
    xlog=(output/'xvfb.log').open('w')
    x=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','1024x768x24','-nolisten','tcp'],stdout=subprocess.PIPE,stderr=xlog,text=True)
    display=':'+x.stdout.readline().strip()
    env=dict(os.environ,DISPLAY=display,SHIP_HOME=str(output),LIBGL_ALWAYS_SOFTWARE='1',SDL_AUDIODRIVER='dummy')
    game=None
    def debug(commands):
        argv=['gdb','-nx','--batch','--quiet','-iex','set print thread-events off','-iex','set debuginfod enabled off','-p',str(game.pid),'-ex','thread 1']
        for command in commands: argv+=['-ex',command]
        argv+=['-ex','detach']
        result=subprocess.run(argv,capture_output=True,text=True,timeout=25)
        text=result.stdout+result.stderr
        with (output/'gdb.log').open('a') as log: log.write(text)
        if result.returncode or any(e in text for e in ('Cannot access memory','No symbol','Error in','not defined','Invalid memory')): raise RuntimeError(text[-3000:])
        return text
    try:
        with (output/'runtime.log').open('w') as log:
            game=subprocess.Popen([str(ROOT/'build-cmake/Starship')],cwd=output,env=env,stdout=log,stderr=log,
                preexec_fn=lambda:ctypes.CDLL(None).prctl(0x59616D61,ctypes.c_ulong(-1).value,0,0,0))
            time.sleep(4)
            debug(['set {unsigned char}&gGoToTitle=1','set {int}&gTitleState=1','set {unsigned short}&gNextGameState=2'])
            time.sleep(3)
            debug(['set {int}&sCutsceneState=1','set {int}&sSceneState=0'])
            time.sleep(1)
            debug(['set {int}&sSceneState=99','set {unsigned char}&D_menu_801B8348=1',
                   'set {int}&sTitleCardState=0','set {int}&gFillScreenAlpha=0',
                   'set {int}&gFillScreenAlphaTarget=0'])
            from marain_text import GLYPH_ORDER,GLYPH_BASE,encode_flavor_text
            codes=encode_flavor_text(GLYPH_ORDER[:16]+'\n'+GLYPH_ORDER[16:])
            commands=['set $message=(unsigned short*)malloc(128)']
            commands += [f'set {{unsigned short}}($message+{index})={code}' for index,code in enumerate(codes)]
            commands += ['set *(void**)&gRadioMsg=$message','set {float}&gRadioMsgRadioId=20',
                         'set {int}&gRadioState=4','set {int}&gRadioStateTimer=6000',
                         'set {int}&gRadioMsgCharIndex=60','set {float}&gRadioPortraitScaleY=1',
                         'set {float}&gRadioTextBoxScaleY=1.3','set {int}&gCurrentRadioPortrait=20']
            debug(commands)
            hit=debug([f'break Message_DisplayChar if $esi >= {GLYPH_BASE}','continue',
                       'printf "FLAVOR %d\\n", $esi','disable breakpoints'])
            match=re.search(r'FLAVOR (\d+)',hit)
            assert match and GLYPH_BASE<=int(match[1])<GLYPH_BASE+32,hit
            time.sleep(.35)
            shot=output/'explicit-flavor-glyphs.png'
            subprocess.run(['import','-display',display,'-window','root',str(shot)],env=env,check=True,timeout=5)
            image=Image.open(shot).convert('RGB').crop((272,563,720,688))
            white=sum(min(rgb)>225 for rgb in image.get_flattened_data())
            assert white>500,white
            (output/'result.json').write_text(json.dumps({'explicitGlyphs':32,'glyphBase':GLYPH_BASE,
                'diagnosticOnly':True,'whitePixels':white,'screenshot':str(shot)},indent=2)+'\n')
            print('PASS: 32 explicit flavor glyphs render in native diagnostic; no shipped dialogue added')

    finally:
        if game and game.poll() is None:
            game.terminate()
            try: game.wait(timeout=5)
            except subprocess.TimeoutExpired: game.kill();game.wait(timeout=5)
        x.terminate();x.wait(timeout=5);xlog.close()


if __name__=='__main__': main()
