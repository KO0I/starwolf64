"""Observe real last-life damage and game-over dispatch."""

def run_last_life(session,snapshot,timeout):
    initial=session.state()
    prepared=session.act('Prepare a wounded player on the last life',[
        'set {short}&gLifeCount=0',
        'call (void)CVarSetInteger("gInvincible",0)',
        session.write('Player','shields',1,'int'),
        session.write('Player','mercyTimer',0,'int'),
        'set {int}&gHasShield=0',
    ],'fixture prerequisites; remaining extra lives are zero')
    assert prepared['lives']==0,prepared
    damage=session.act('Apply fatal incoming damage',[
        f'call (void)Player_ApplyDamage((void*){session.player()},0,8)',
    ],'helper-driven incoming damage; engine owns death and game-over')
    down=session.wait(lambda s:s['player'] in (session.layout['PLAYERSTATE_DOWN'],
        session.layout['PLAYERSTATE_NEXT']) or s['lives']<prepared['lives'],15)
    gameover=session.wait(lambda s:s['game']==session.layout['GSTATE_GAME_OVER'] or (
        s['game']==session.layout['GSTATE_MAP'] and s['lastGame']==session.layout['GSTATE_GAME_OVER'] and
        s['mapMode']==session.layout['MAP_GAME_OVER']),timeout)
    assert any(s['lives']<prepared['lives'] for s in session.samples[damage['sampleIndex']:]),gameover
    return dict(initial=initial,prepared=prepared,damage=damage,down=down,gameover=gameover,
        evidence='real incoming damage, last-life loss and engine-owned game-over dispatch')
