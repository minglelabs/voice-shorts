"""LOOSE THREAD, the music itself. compose(J) returns a Score with everything placed in film time."""
from score import *  # noqa: F401,F403
from score import B, Score

E = B / 2; S16 = B / 4; BAR = B * 4; W3 = B * 3  # eighth, sixteenth, bar of four, bar of three


WIN = {'opening': (0, 97), 'bar': (89, 153.5), 'fight': (148, 221), 'undone': (213, 274), 'chase': (267, 326), 'midnight': (319, 386), 'coda': (378, 999)}


def compose(J, part):
    a, b = WIN[part]; s = Score(min(b, J['dur'] + .05), a); s.end = J['dur']; T = {q['id']: q['T0'] for q in J['shots']}; D = {q['id']: q['dur'] for q in J['shots']}; cue = lambda k, n=0: [c['T'] for c in J['cues'] if c['kind'] == k][n]; globals()[part](s, T, D, cue, J); return s


def opening(s, T, D, cue, J):
    # ---- overture: the loom wakes ---------------------------------------
    s.strings(.9, 2.4, 'D2', .32, .15, 1.2, .6); t = T['k2_shed']
    for i, (b, up) in enumerate((('D2', 'D4 A4 F4 A4'), ('D2', 'D4 A4 G4 A4'), ('Bb1', 'D4 Bb4 F4 Bb4'))): s.bass(t + i * B * 3, B * 2.9, b, .5, .35); s.ost(t + i * B * 3, t + (i + 1) * B * 3, S16, up, .16 + .05 * i, .4)
    t = T['k3_rows']; s.ost(t, T['k4_title'] + .28, S16, 'D4 A4 F4 A4 D5 A4 F4 A4', .28, .5, g1=.46); s.strings(t, 1.7, 'D3 A3 F4', .34, .4, .2, .2); s.strings(t + 1.66, 2.0, 'Bb2 F3 D4 G4', .42, .5, .15, .2); s.rise(t + 1.2, T['k4_title'] + .30, .40, 146.8, 587.3)
    t = cue('title'); s.dr(t, 'low', 1.0); s.dr(t, 'crash', .45); s.brass(t, 2.9, 'D2 A2 D3 A3', .50, .8); s.strings(t, 3.0, 'D4 E4 A4 F5', .38, .55, .02, 1.0); s.choir(t, 3.0, 'D4 A4 F4', .32, .1, 1.0)
    for i, n in enumerate(('A5', 'E6', 'D6', 'Bb5')): s.bell(t + .5 + i * B * 1.25, n, .20)
    t = T['k6_undone']
    for i, n in enumerate('D6 C6 A5 F5 E5 D5 C5 A4 F4 E4 D4 C4 A3 F3 E3 D3'.split()): s.plk(t + .15 + 2.0 * (1 - (1 - i / 16) ** 1.4), n, .42, 1.4, .6)

    # ---- the station: a pulse under a perfect, sewn morning --------------
    a = T['a1_boots']; b = T['b5_fall'] + .4
    for i, (n, up) in enumerate((('D2', 'A3 E4 D4'), ('D2', 'A3 F4 D4'), ('Bb1', 'Bb3 F4 D4'), ('G1', 'Bb3 G4 D4'))):
        t = a + 1.1 + i * 4.72; s.strings(t, 5.0, n + ' ' + up.split()[0], .20, .12, 1.0, 1.2); s.choir(t, 4.9, up.split()[2], .13, 1.2, 1.4)
    t = a + 1.2; k = 0
    while t < b - .3: s.plk(t, ('D3', 'D3', 'A3', 'D3', 'F3', 'D3', 'E3', 'C3')[k % 8], .26 if k % 4 == 0 else .15, .9, .3); k += 1; t += B * 1.0
    s.pat(a + 1.2, b - .2, E, {'spool': 'o...o..o', 'tick': '..o...o.'}, .16)
    for i, n in enumerate(('A4', 'E5', 'D5', 'Bb4')): s.bell(T['a3_wide'] + .4 + i * B * 2, n, .15)

    # ---- the fall, the tunnel, nobody moves ------------------------------
    t = cue('crash'); s.dr(t, 'low', .8); s.strings(t, 5.6, 'D3 Eb3 A3', .30, .3, .03, 1.0); s.strings(t + .1, T['b9_ravel'] - t, 'A5 Bb5', .10, .5, 1.6, .6)
    a = T['b6_scream']; b = T['c1_go']; s.ost(a, b, E, 'D3 D3 Eb3 D3 D3 F3 Eb3 D3', .20, .25, g1=.38); s.pat(a, b, E, {'taiko': 'x...o...', 'tick': 'oooooooo'}, .30)
    for i, n in enumerate(('D4', 'Eb4', 'F4', 'Ab4')): s.strings(T['b8_tunnel'] + i * 1.05, b - T['b8_tunnel'] - i * 1.05, n, .17, .35 + .1 * i, .9, .05)
    s.strings(T['b10_hand'], 2.4, 'A5', .12, .6, 1.2, .1); s.rise(b - 2.0, b, .32, 146.8, 440)

    # ---- he jumps --------------------------------------------------------
    a = T['c1_go']; b = T['c4_leap'] + .05; s.dr(a, 'low', .9); s.brass(a, .5, 'D2 D3', .5)
    drive = {'kick': 'x..x..x...x..x..', 'snare': '....x.......x..o', 'taiko': 'x.....o.x.....oo', 'hat': 'x.o.x.o.x.o.x.o.'}
    s.pat(a, b, S16, drive, .62); s.ost(a, b, S16, 'D4 A4 F4 A4 D5 A4 E4 A4', .34, .55); s.ost(a, b, E, 'D2 D2 D2 F2 G2 G2 A2 C2', .5, .5, 'bow')
    for i in range(int((b - a) / E)): s.bass(a + i * E, E * .8, ('D2', 'D2', 'D2', 'F2', 'G2', 'G2', 'A2', 'C3')[i % 8], .55)
    t = T['c4_leap']; s.dr(t, 'crash', .35); s.strings(t, 1.9, 'Bb2 F3 D4 A4', .42, .5, .05, .2); s.choir(t, 1.9, 'D4 F4 A4', .30, .15, .3); s.strings(t + .5, 1.35, 'E5', .24, .6, .5, .1)
    a = T['c5_land']; b = T['c11_step']; s.pat(a, b, S16, drive, .70); s.ost(a, b, S16, 'D4 A4 F4 A4 Eb4 Bb4 G4 Bb4', .36, .55, g1=.46)
    for i in range(int((b - a) / E)): s.bass(a + i * E, E * .8, ('D2', 'D2', 'Eb2', 'D2', 'D2', 'F2', 'Eb2', 'D2')[i % 8], .6)
    for i, n in enumerate(('D3 A3', 'Eb3 Bb3', 'F3 C4', 'G3 D4')): s.brass(a + i * BAR * .62, .85, n, .30 + .05 * i, .7)
    s.rise(b - 1.3, b, .4, 220, 880); t = T['c12_over']; s.dr(t, 'low', 1.0); s.dr(t, 'crash', .5)
    s.choir(t, 3.6, 'D4 Fs4 A4 D5', .46, .05, .8); s.strings(t, 3.6, 'D3 A3 Fs4 A5', .30, .5, .04, .9); s.bell(t + .45, 'A5', .28); s.bell(t + .45 + B * 1.5, 'E6', .24); s.bell(t + .45 + B * 3, 'D6', .24)

    # ---- breath, and applause -------------------------------------------
    t = T['d2_open']; prog = (('F2', 'C4 A4 E4', 'F3'), ('C2', 'G3 E4 G4', 'E3'), ('D2', 'F3 A3 D4', 'D3'), ('Bb1', 'F3 D4 A4', 'Bb2'))
    s.strings(T['d1_smoke'] + .5, 2.2, 'A4', .10, .3, 1.2, .5)
    for i, (r, up, m) in enumerate(prog):
        q = t + .2 + i * 2.95; s.strings(q, 3.2, r + ' ' + m, .22, .16, .7, .8); s.strings(q, 3.2, up, .17, .25, .8, .8)
        for j, n in enumerate(up.split() + [up.split()[1]]): s.plk(q + j * B * 1.4, n, .26, 2.2, .35)
    for i, n in enumerate('A4 C5 E5 D5 C5 A4 G4 A4'.split()): s.bell(t + .3 + i * B * 2.8, n, .17)
    s.choir(T['d5_all'], 4.4, 'F4 A4 C5', .22, .8, 1.2)
    t = T['d7_watch']; s.strings(t, 8.4, 'D2 A2', .22, .1, .8, 1.6); s.choir(t + .3, 5.0, 'E4', .14, 1.2, 1.5)
    for i, n in enumerate(('A3', 'E4', 'D4', 'Bb3')): s.plk(83.05 + i * B * 1.5, n, .42, 2.8, .5)
    s.ost(T['d9_cross'], T['d12_read'] + 1.0, B, 'D3 A3 E3 A3', .24, .3, 'plk')
    t = T['d12_read']; s.strings(t, 2.7, 'D3 A3 E4', .24, .2, .5, .5); s.rise(t + 1.4, T['f1_enter'], .22, 146.8, 440)



def bar(s, T, D, cue, J):
    # ---- the bar has its own band (see beds.py); under it, one string -----
    t = T['g1_pluck'] + .8; s.strings(t, T['g7_tear'] - t, 'D2 A2', .24, .12, 1.4, .2)
    s.ost(T['g2_ripple'], T['g7_tear'], S16, 'D4 A4 E5 A4 F4 A4 D5 A4', .055, .5, g1=.17); s.choir(T['g3_lives'], 5.0, 'D4 F4', .20, 1.2, 1.2); s.pat(T['g3_lives'], T['g7_tear'], B, {'spool': 'x.o.'}, .20)
    s.choir(T['g6_cloth'], 3.0, 'E4 Bb4', .24, 1.0, .1); s.rise(T['g6_cloth'] + 1.4, T['g7_tear'], .3, 220, 660)
    t = next(c['T'] for c in J['cues'] if c['kind'] == 'rip' and T['g7_tear'] - .5 < c['T'] < T['g8_quilt']); s.dr(t, 'low', .6)
    for i, (n, up) in enumerate((('D2', 'D3 A3 Fs4'), ('B1', 'D3 Fs3 B3'), ('G1', 'D3 B3 G4'))): s.strings(t + .25 + i * 1.75, 2.1, n + ' ' + up, .20, .26, .5, .6)
    for i, n in enumerate('A4 D5 Fs5 E5 D5 A4'.split()): s.bell(t + .4 + i * B * 2, n, .18)
    t = T['h1_snips']; s.strings(t, T['h7_glass'] - t, 'D2', .24, .1, 1.2, .4)
    for i, n in enumerate(('A3', 'E4', 'D4', 'Bb3', 'A3', 'E4', 'D4')): s.plk(t + .2 + i * B * 3.4, n, .30, 2.6, .4)
    s.strings(T['h5_does'], 4.0, 'A4 E5', .13, .4, 1.2, .4); s.strings(T['h7_glass'], 3.2, 'D3 Eb3 A5', .20, .5, 1.0, .05); s.rise(T['h8_eyes'], T['k1_doors'] + .14, .46, 110, 880)


def groove(s, a, b, root, g=.6, lvl=2, riff=None):
    """the action engine: riff is eight bass steps; lvl adds layers"""
    r = riff or ['D2', 'D2', 'F2', 'D2', 'G2', 'F2', 'C2', 'D2']; p = {'kick': 'x..x..x...x..x..', 'snare': '....x.......x...', 'hat': 'x.o.x.o.x.o.x.oo'}
    if lvl > 1: p.update(taiko='x.....x.o.x...oo', spool='..o..o....o..o..')
    if lvl > 2: p.update(snare='....x..o.o..x.oo', shk='oooooooooooooooo')
    s.pat(a, b, S16, p, g); i = 0
    while a + i * E < b - .02: s.bass(a + i * E, E * (.85 if i % 2 == 0 else .6), r[i % 8], g * .95, .55 + .15 * (i % 3 == 0)); i += 1


def fight(s, T, D, cue, J):
    t = T['k1_doors'] + .14; s.dr(t, 'low', 1.0); s.strings(t + .2, 1.4, 'A5 Bb5', .13, .7, .3, .1)
    a = T['k2_five']; b = T['s2_slide']; groove(s, a, b, 'D2', .66, 2); s.brass(a, 1.1, 'D2 D3 A3', .55); s.brass(a + BAR, .9, 'F2 F3 C4', .5)
    s.ost(a + BAR, b, S16, 'D4 F4 A4 F4 D4 G4 A4 C5', .22, .5, g1=.34)
    for i, (n, d) in enumerate((('D3 A3', 3), ('F3 C4', 3), ('G3 D4', 2), ('D3 A3', 3), ('Bb3 F4', 3), ('A3 E4', 2))): s.brass(a + BAR * 2 + sum((3, 3, 2, 3, 3, 2)[:i]) * E, d * E * .9, n, .34, .7)
    # the slide: half time, long lines over fast hands
    a = b; b = T['s3_top']; s.dr(a, 'crash', .4); s.pat(a, b, E, {'taiko': 'x...x...', 'kick': 'x.....x.'}, .7); s.strings(a, 2.8, 'D3 A3 F4 D5', .40, .5, .06, .3); s.choir(a, 2.8, 'D4 F4 A4', .30, .2, .4); s.ost(a, b, E, 'D2 D2 D3 D2 F2 F2 G2 A2', .46, .4)
    a = b; b = T['t1_burst']; groove(s, a, b, 'D2', .68, 3); s.ost(a, b, S16, 'D5 A4 F4 A4 D5 A4 G4 A4', .30, .55, g1=.38); s.brass(a, 1.5, 'Bb2 F3 Bb3', .42); s.brass(a + BAR, 1.5, 'C3 G3 C4', .46); s.rise(b - .9, b, .3, 293, 880)
    # hand to hand
    a = b; b = T['t3_hit'] + .14; groove(s, a, a + BAR, 'D2', .7, 3); s.rise(a + 1.0, b, .4, 220, 990); t = cue('gong'); s.dr(t, 'low', .9)
    a = T['t4_people']; b = T['c1_window'] + .16; groove(s, a, b, 'D2', .62, 3, ['D2', 'D2', 'Eb2', 'D2', 'F2', 'D2', 'Ab2', 'G2']); s.pat(a, b, S16, {'rim': 'x.xx.xx.x.xx.x.x'}, .45); s.brass(a + 1.0, .5, 'D3 Ab3', .36); s.brass(a + 2.4, .5, 'Eb3 A3', .40)
    # white out: the band disappears into the foam, only blows get through
    a = T['c3_white']; b = T['c4_grin']; s.strings(a, 6.2, 'D2 Eb2', .30, .10, .8, .3); s.strings(a + 1, 5.0, 'A4 Bb4', .10, .3, 1.5, .4); s.pat(a, b, B, {'low': 'x...o...'}, .42); s.ost(a, b, E, 'D3 - - D3 - Eb3 - -', .26, .2)
    for i in range(12): s.dr(a + i * B, 'tick', .20)
    s.choir(a + 3.0, 3.0, 'D4 Eb4', .18, 1.4, .2); s.rise(b - 1.4, b, .3, 110, 440); t = b; s.dr(t, 'low', .8); s.strings(t, 1.3, 'D3 A3', .3, .3, .02, .3)
    # she plays the bullets like strings
    a = T['u1_up']; s.strings(a, 5.3, 'D3 A3', .26, .25, .6, .4); s.choir(a, 5.3, 'D4 A4', .22, 1.0, .5);
    ln = 'D5 F5 A5 F5 D5 G5 Bb5 G5 E5 A5 C6 A5 F5 Bb5 D6 Bb5 G5 C6 E6 C6 A5 D6 F6 E6 D6 C6'.split(); t = T['u3_dance'] + .42
    for i, n in enumerate(ln): s.plk(t + i * S16 * 1.02, n, .22 + .008 * i, 1.0, .7)
    s.pat(T['u3_dance'], T['u5_swing'], E, {'taiko': 'x..x..x.', 'spool': 'oooooooo'}, .42); s.strings(T['u3_dance'], 3.8, 'Bb2 F3', .30, .3, .3, .2); s.strings(T['u4_gather'], 1.1, 'C3 G3 E4', .36, .4, .2, .1)
    r = cue('release'); s.rise(T['u5_swing'], r, .55, 146.8, 1174); s.pat(T['u5_swing'], r, S16, {'taiko': 'xoxoxoxo'}, .5); s.dr(r, 'low', 1.1); s.dr(r, 'crash', .6); s.dr(r, 'beater', .9)
    s.brass(r, 2.2, 'D2 A2 D3 F3 A3', .52, .85, .01); s.choir(r, 2.4, 'D4 F4 A4 D5', .44, .03, .6); s.strings(r, 2.4, 'D4 A4 F5', .36, .6, .02, .5); s.pat(r + B, T['v1_wall'], B, {'taiko': 'xoxo'}, .6)
    # the big one: half-time, one boot per bar
    a = T['v1_wall']; b = T['v3_run']; s.brass(a + .3, 1.5, 'D1 D2 Ab2', .62, .55, .02); s.dr(a + .33, 'low', 1.0); s.brass(a + 1.36, 1.0, 'Eb2 Bb2', .55, .6, .02); s.dr(a + 1.36, 'low', 1.0)
    groove(s, b, T['v5_go'], 'D2', .74, 3, ['D2', 'D2', 'D2', 'Eb2', 'D2', 'D2', 'F2', 'Eb2']); s.ost(b, T['v5_go'], S16, 'D4 Eb4 D4 A4 D4 Eb4 D4 Bb4', .34, .6, g1=.44); s.brass(b, .8, 'D3 Ab3', .4); s.brass(b + BAR, .8, 'Eb3 A3', .44)
    a = T['v5_go']; s.dr(a, 'crash', .4); s.strings(a, 1.9, 'Bb2 F3 D4 F4', .42, .5, .03, .1); s.pat(a, T['v7_over'], E, {'taiko': 'xoxoxxxx'}, .6); s.rise(a + .6, T['v7_over'], .4, 220, 880)
    a = T['v7_over']; s.dr(a, 'low', 1.0); s.choir(a, 3.9, 'G4 Bb4 D5', .44, .08, .3); s.strings(a, 3.9, 'G2 D3 Bb3 G4', .40, .5, .05, .3); s.strings(a + 1.2, 2.7, 'A5', .20, .7, 1.0, .1); s.ost(a, a + 3.8, E, 'G2 G2 D3 G2 Bb2 G2 D3 F3', .40, .4)
    r = cue('burst_soft'); s.dr(r, 'low', 1.1); s.dr(r, 'crash', .55); s.brass(r, 1.9, 'D2 A2 D3 Fs3', .46, .7, .01); s.choir(r, 2.4, 'D4 Fs4 A4', .34, .03, 1.0)
    # it snows stuffing
    t = T['w1_snow']
    for i, n in enumerate('A4 E5 D5 A4 Fs4 A4'.split()): s.bell(t + .2 + i * B * 1.5, n, .22); s.plk(t + .2 + i * B * 1.5, n[:-1] + '3', .2, 2.0, .3)
    s.strings(t, 3.5, 'D3 A3 Fs4', .20, .2, .6, .5); t = T['w3_rise']; s.strings(t, 1.2, 'D2 Eb3', .3, .3, .5, .05); t = T['w4_jump']; s.dr(t, 'low', .7); s.strings(t, 1.95, 'D3 Ab3 D4 Eb5', .40, .6, .02, .1); s.pat(T['w5_fire'], T['w6_down'], S16, {'taiko': 'x.xx.xxx', 'kick': 'x..x..x.'}, .75); s.brass(T['w5_fire'], .8, 'D2 D3 Ab3', .5)


# The Tailor's waltz: a tidy little tune with a crooked second bar
WALTZ = [('D5', 1), ('F5', .5), ('E5', .5), ('Cs5', 1), ('Bb4', 1.5), ('A4', .5), ('Ab4', 1), ('A4', 1), ('D5', .5), ('Cs5', .5), ('E5', 1), ('G5', 1.5), ('F5', .5), ('Cs5', 1)]
OOM = [('D3', 'F3 A3'), ('Bb2', 'D3 Ab3'), ('A2', 'Cs3 G3'), ('A2', 'Cs3 E3')]


def waltz(s, a, b, g=.34, sp=1., kind='harp', pulse=True, shift=0):
    t = a; i = 0; f = 2 ** (shift / 12)
    while t < b - .1: n, d = WALTZ[i % len(WALTZ)]; (s.harp if kind == 'harp' else s.bell)(t, hz(n) * f, g * (1 if kind == 'harp' else .6)); t += d * B / sp; i += 1
    t = a; i = 0
    while pulse and t < b - .1:
        lo, hi = OOM[i % 4]; s.plk(t, hz(lo) * f, g * 1.1, 1.2, .35)
        for k in (1, 2):
            if t + k * B / sp < b: [s.harp(t + k * B / sp, hz(n) * f, g * .42, .6) for n in hi.split()]
        t += 3 * B / sp; i += 1


def undone(s, T, D, cue, J):
    s.strings(T['n1_hit'], 4.2, 'D3 A3 F4', .24, .2, .5, 1.0); s.bell(T['n1_hit'] + .3, 'A4', .16); s.bell(T['n1_hit'] + 1.6, 'E5', .15); s.bell(T['n2_wound'] + .7, 'D5', .15)
    t = T['n3_noneed'] + 1.0; s.strings(t, T['n6_out'] - t, 'D2 Eb2', .26, .12, 1.6, .2); s.strings(t + 1, T['n6_out'] - t - 1, 'Ab4', .11, .5, 2.0, .1)
    t = T['n6_out']; s.dr(t, 'low', .9); s.brass(t, 3.2, 'D2 Ab2 D3', .40, .5, .6); s.choir(t, 3.2, 'D4 Ab4', .30, .8, .3); s.rise(t + 1.6, T['n7_fit'], .25, 110, 330)
    waltz(s, T['n7_fit'] + .1, T['n9_wear'] + 3.2, .30, .72); s.strings(T['n7_fit'], 10, 'D2', .20, .1, 1.0, .4); s.rise(T['n9_wear'] + 2.0, T['o1_shoot'], .4, 146.8, 880)
    # the waltz gone mad
    a = T['o1_shoot']; b = T['o2_snip']; s.pat(a, b, S16, {'kick': 'x..x..x..x..', 'snare': '......x.....', 'taiko': 'x.o.x.o.x.oo'}, .8); s.brass(a, .7, 'D2 D3 Ab3', .55)
    a = b; s.strings(a, 2.5, 'D3 Ab3 F4', .34, .4, .05, .3); waltz(s, a, a + 2.4, .30, .5, 'bell', False); s.pat(a, a + 2.4, E, {'low': 'x.....'}, .5); a = T['o3_rain']; s.ost(a, T['o4_cut'], S16, 'D5 Cs5 D5 F5 E5 Cs5', .28, .6, g1=.42, accent=3); s.rise(a, T['o4_cut'] + .4, .5, 146.8, 1174)
    t = cue('slash_big', 0); s.dr(T['o5_slide'] + .5, 'low', 1.0); s.brass(T['o5_slide'] + .5, 2.0, 'D1 D2 Ab2', .6, .5, .02)
    a = T['o6_balcony']; b = T['p1_clear'] - .3; three = {'kick': 'x.....x.x...', 'snare': '....x.....x.', 'taiko': 'x..x..x.x.x.', 'hat': 'x.o.x.o.x.o.', 'spool': '.o..o..o..o.'}
    s.pat(a, b, S16, three, .74); i = 0; rr = ['D2', 'D2', 'D2', 'Bb1', 'Bb1', 'Ab1', 'A1', 'A1', 'A1', 'A1', 'Cs2', 'E2']
    while a + i * E < b: s.bass(a + i * E, E * .8, rr[i % 12], .66, .6); i += 1
    waltz(s, a, b, .42, 1, 'harp', False); s.ost(a, b, S16, 'D4 A4 F4 A4 D5 A4 D4 Bb4 F4 Ab4 D5 Ab4', .26, .55, accent=6, g1=.36)
    for i, (n, q) in enumerate((('D3 A3', 0), ('Bb2 F3', 3), ('A2 E3', 6), ('A2 G3', 9), ('D3 A3', 12), ('Bb2 Ab3', 15))): s.brass(a + q * B, B * 1.4, n, .40, .7)
    s.dr(cue('explosion', 3), 'low', 1.0)
    # he can feel her holding back
    t = T['p2_seam']; s.strings(t - .4, 6.8, 'D2', .22, .1, 1.0, .8)
    for i, n in enumerate(('A4', 'E5', 'D5', 'Bb4', 'A4', 'D5')): s.bell(t + .4 + i * B * 1.9, n, .22)
    s.strings(t + .6, 5.4, 'F4 A4', .13, .25, 1.6, .7); waltz(s, T['p4_there'] + .1, T['p5_blade'], .26, .7, 'harp', False); s.strings(T['p4_there'], 2.35, 'Ab3 D4', .20, .4, 1.4, .05); s.rise(T['p4_there'] + 1.0, cue('stab'), .5, 220, 990)
    t = cue('stab'); s.dr(t, 'low', 1.2); s.brass(t, 1.7, 'D1 D2 Ab2 Eb3', .55, .8, .01); s.strings(t, 1.8, 'Eb5 A5', .20, .8, .01, .5); t = T['p6_out']; s.strings(t, 1.9, 'D3 F3 Bb3', .32, .4, .05, .2); s.rise(t, T['q1_out'], .3, 146.8, 587)


def chase(s, T, D, cue, J):
    t = T['q1_out']; s.dr(t + .4, 'low', .8); s.strings(t + .4, 4.6, 'D2 A2', .28, .15, .3, .5); s.strings(t + 1.6, 3.2, 'F4 E4', .12, .3, 1.2, .5)
    for i, n in enumerate(('A3', 'E4', 'D4', 'Bb3')): s.plk(T['q2_see'] + i * B * 1.6, n, .30, 2.2, .4)
    waltz(s, T['q4_darling'], T['q5_run'], .22, .72, 'harp', False); s.pat(T['q4_darling'], T['q5_run'], B, {'taiko': 'x.oo'}, .4); s.rise(T['q4_darling'] + 1.8, T['q5_run'], .42, 146.8, 587)
    run_ = ['D2', 'D2', 'A2', 'D2', 'C2', 'C2', 'G2', 'Bb1']; a = T['q5_run']; b = T['q8_snip']; groove(s, a, b, 'D2', .74, 3, run_); s.ost(a, b, S16, 'A4 D5 F5 D5 A4 E5 G5 E5', .30, .55, g1=.38); s.brass(a, 1.4, 'D3 A3', .36); s.brass(a + BAR, 1.3, 'C3 G3', .38)
    a = b; s.strings(a, 1.0, 'A3 E4 A5', .30, .5, .02, .05); a = T['q9_up']; b = T['q11_topple']; groove(s, a, b, 'D2', .76, 3, run_); s.ost(a, b, S16, 'D5 A4 F5 A4 E5 A4 G5 A4', .32, .6, g1=.42)
    for i, n in enumerate(('D3 F3 A3', 'E3 G3 C4', 'F3 A3 D4')): s.brass(a + i * B * 3.1, B * 2.4, n, .36 + .03 * i)
    a = T['q12_zip'] - .55; b = T['q15_land'] + .39; s.dr(a, 'low', .9); s.dr(a, 'crash', .5); s.pat(a, b, S16, {'kick': 'x.x.x.x.x.x.x.x.', 'taiko': 'x..x..x.x..x.xxx', 'snare': '....x.......x.oo', 'hat': 'xoxoxoxoxoxoxoxo'}, .78)
    for i, (n, up) in enumerate((('Bb1', 'Bb3 D4 F4'), ('C2', 'C4 E4 G4'), ('D2', 'D4 F4 A4'), ('F2', 'F4 A4 C5'))): q = a + i * (b - a) / 4; s.strings(q, (b - a) / 4 + .1, n + ' ' + up, .36, .5, .04, .1); s.choir(q, (b - a) / 4 + .2, up, .26, .1, .2); [s.bass(q + j * E, E * .8, n, .7, .6) for j in range(int((b - a) / 4 / E))]
    s.ost(a, b, S16, 'D5 A4 F5 A4 G5 A4 A5 A4', .30, .6, g1=.44); s.rise(b - 1.6, b, .4, 293, 1174); s.dr(b, 'low', 1.1); s.brass(b, .9, 'D2 D3 A3', .5, .7, .01)
    t = T['q16_sheet']; s.strings(t, 2.2, 'D2 Eb2', .26, .1, .6, .1); waltz(s, t + .2, t + 2.1, .20, .5, 'bell', False)
    t = T['q17_split']; s.dr(t + .1, 'low', .9); s.brass(t + .1, .9, 'D2 Ab2 D3', .5, .7, .01); t = T['q18_leap']; s.strings(t, 2.8, 'G2 D3 Bb3 F4', .40, .5, .05, .1); s.choir(t, 2.8, 'G4 Bb4 D5', .40, .1, .2); s.strings(t + .8, 2.0, 'A5', .18, .7, .8, .1); s.ost(t, t + 2.7, E, 'G2 D3 G2 Bb2 G2 D3 F3 D3', .38, .4); t = T['q19_hem']; s.dr(t, 'low', 1.0); s.pat(t, T['r1_air'], S16, {'taiko': 'x.x.xxxx', 'kick': 'x...x...'}, .7); s.rise(t, T['r1_air'], .35, 220, 660)

    # ---- on the roof of the train: her fours against his threes ---------
    a = T['r1_air']; b = T['r3_tape']; rail = {'spool': 'x.x...x.x...', 'taiko': 'x.....o.....'}; s.pat(a, b, S16, rail, .42); s.strings(a, 4.6, 'D2 A2 D3', .28, .2, .4, .3); s.brass(a, 1.8, 'D3 F3 A3', .36, .5, .2); waltz(s, a + 1.6, b, .24, .8, 'harp', False); s.rise(b - 1.4, b, .35, 146.8, 587)
    a = b; b = T['r7_cut']; groove(s, a, b, 'D2', .74, 3, ['D2', 'D2', 'F2', 'D2', 'Eb2', 'D2', 'G2', 'Ab2']); waltz(s, a, b, .38, 1, 'harp', False); s.ost(a, b, S16, 'D4 A4 F4 A4 D4 Ab4 F4 Ab4', .26, .55, g1=.40)
    for i, n in enumerate(('D3 A3', 'Eb3 Bb3', 'F3 C4', 'Ab3 D4', 'G3 D4', 'Bb3 F4')): s.brass(a + i * BAR * .98, B * 2.2, n, .36 + .02 * i)
    a = b; s.dr(a + .1, 'low', 1.1); s.brass(a + .1, 1.7, 'D1 D2 Ab2', .56, .5, .01); s.strings(a, 1.85, 'Ab4 D5 Eb5', .20, .7, .1, .1); a = T['r8_gap']; b = T['z1_slide']; s.pat(a, b, S16, {'kick': 'x.x.x.x.x.x.x.x.', 'taiko': 'x..x..x.x..x.xxx', 'snare': '....x.......x.oo'}, .72)
    for i, (n, up) in enumerate((('G1', 'G3 Bb3 D4'), ('A1', 'A3 Cs4 E4'), ('Bb1', 'Bb3 D4 F4'), ('A1', 'A3 Cs4 G4'))): q = a + i * (b - a) / 4; s.strings(q, (b - a) / 4 + .1, n + ' ' + up, .38, .55, .04, .1); [s.bass(q + j * E, E * .8, n, .7, .6) for j in range(int((b - a) / 4 / E))]
    s.choir(a + 2.0, b - a - 2.0, 'A4 E5', .34, .6, .1); s.rise(b - 1.7, b + .1, .5, 220, 1174)


def midnight(s, T, D, cue, J):
    t = T['z1_slide']; s.dr(t + .1, 'low', 1.2); s.dr(t + .1, 'crash', .4); s.brass(t + .1, 2.0, 'D2 A2', .4, .4, .01)
    a = T['z2_wide']; s.strings(a, 13.2, 'D2', .26, .10, 1.6, 1.0); s.strings(a + 3.0, 10, 'A4', .07, .4, 3.0, 1.0)
    for i, n in enumerate(('A3', 'E4', 'D4', 'Bb3')): s.plk(T['z4_one'] + .2 + i * B * 2, n, .34, 3.0, .45)
    waltz(s, T['z5_valet'] + .1, T['z6_aim'], .18, .6, 'bell', False)
    t = T['z6_aim']; s.strings(t, 2.6, 'D3 F3 A3', .20, .2, .7, .5); s.bell(t + 1.5, 'E5', .16); t = T['z7_cut']; s.strings(t, 4.6, 'D3 Eb3 Ab3', .26, .3, 1.2, .1); s.pat(t, T['z9_down'], B, {'taiko': 'o.o.o.oxoxoxxxxx'}, .42); s.rise(T['z8_raise'], T['z9_down'] + .22, .55, 110, 880)
    # Joon's hand: everything stops for his tune
    t = T['z10_hand']; s.strings(t, 7.5, 'D2 A2', .20, .12, .8, 1.0); s.choir(t + .4, 7.0, 'D4', .16, 1.6, 1.0)
    for i, (n, q) in enumerate((('A4', 0), ('E5', 2), ('D5', 4), ('Bb4', 5.5), ('A4', 8), ('F5', 10), ('E5', 12), ('D5', 14), ('E5', 15.5))): s.bell(t + .3 + q * B, n, .22); s.plk(t + .3 + q * B, n[:-1] + '3', .18, 2.4, .3)
    s.strings(T['z11_seam'], 5.0, 'F4 Bb3', .16, .25, 1.4, .3); s.strings(T['z12_tears'], 2.35, 'G4 D5 E5', .22, .4, .9, .03); s.rise(T['z12_tears'] + .5, T['z13_fire'] + .12, .32, 220, 660)
    # after the shot: only the ring. then a snag, and the waltz runs out like a spool
    a = T['z15_unspool']; s.dr(cue('unravel', 2), 'low', .8); t = a; i = 0; g = .40
    while t < T['z16_catch'] - .05: n, d = WALTZ[i % len(WALTZ)]; u_ = (t - a) / 3.5; s.harp(t, hz(n) * 2 ** (-u_ * .25), g); t += d * B / (1 + 3.4 * u_); i += 1
    s.ost(a, a + 3.45, S16, 'D5 Cs5 C5 B4 Bb4 A4 Ab4 G4', .16, .5, g1=.42); s.pat(a, a + 3.45, S16, {'taiko': 'x..x..x.x.x.xxxx', 'snare': '......o...o.o.oo'}, .6); s.rise(a, cue('porcelain'), .5, 146.8, 1318); t = cue('porcelain'); s.dr(t, 'low', 1.1); s.choir(t, 2.6, 'D4 A4', .22, .02, 1.6)
    # lament
    t = T['z17_tie']; L = (('D2', 'D3 A3', 'F4'), ('Bb1', 'D3 F3', 'D4'), ('F2', 'C3 A3', 'C5'), ('C2', 'E3 G3', 'E4'), ('G1', 'D3 Bb3', 'G4'), ('A1', 'E3 A3', 'E4'), ('D2', 'D3 A3', 'Fs4'))
    for i, (r, m, h) in enumerate(L): q = t + .3 + i * 2.92; k = (.18, .22, .28, .32, .34, .28, .20)[i]; s.strings(q, 3.3, r + ' ' + m, k, .16, .6, .8); s.strings(q, 3.2, h, k * .9, .35, .5, .7); (s.choir(q, 3.3, h, k * .8, .8, 1.0) if i > 1 else None)
    for i, (n, q) in enumerate((('A4', 0), ('E5', 2.4), ('D5', 4.8), ('Bb4', 6.4), ('A4', 14), ('C5', 16.4), ('E5', 18.8), ('G5', 21), ('F5', 23.4), ('E5', 25.8), ('D5', 28), ('Bb4', 31), ('A4', 35), ('E5', 38), ('D5', 41))): s.bell(t + .4 + q * B, n, .20); s.plk(t + .4 + q * B, n[:-1] + '3', .14, 2.8, .3)


def coda(s, T, D, cue, J):
    t = T['u1_unpick']; s.strings(t, 4.9, 'Bb1 F3 D4', .20, .15, 1.2, 1.2); s.ost(t, T['u2_go'] + 1.2, S16, 'D4 A4 F4 A4 D5 A4 E4 A4', .05, .4, g1=.20); s.strings(T['u2_go'], 3.8, 'C2 G3 E4 C5', .26, .35, 1.2, 1.4); s.choir(T['u2_go'], 3.8, 'E4 G4', .22, 1.2, 1.4)
    t = T['u3_fall']; s.strings(t, 5.6, 'D2', .20, .1, 1.4, 1.8); s.choir(t + .5, 4.6, 'A4', .10, 1.8, 1.6); s.plk(T['u4_one'] + .4, 'A3', .40, 3.2, .5); s.plk(T['u4_one'] + .4 + B * 2, 'E4', .38, 3.2, .5); s.plk(T['u4_one'] + .4 + B * 4, 'D4', .36, 3.2, .5)
    t = T['u5_catch'] + .5; s.strings(t, 3.9, 'D3 A3', .20, .18, 1.0, .8); s.strings(t, 3.9, 'Fs4', .16, .3, 1.2, .8); s.bell(t, 'Fs5', .16)
    a = T['u6_card'] - .15; P = (('D2', 'D3 A3 Fs4 D5'), ('G1', 'D3 B3 G4 D5'), ('B1', 'D3 Fs3 B3 E5'), ('A1', 'E3 A3 Cs4 E5')); end = s.end; q = a
    for i, (r, up) in enumerate(P): q = a + i * B * 4; s.strings(q, B * 4.4, r + ' ' + up, .30, .35, .25, .4); s.bass(q, B * 3.8, r, .34, .25); s.choir(q, B * 4.4, ' '.join(up.split()[1:3]), .22, .3, .5); s.dr(q, 'taiko', .35)
    s.ost(a, a + B * 16, S16, 'D4 A4 Fs4 A4 D5 A4 E4 A4', .16, .45); [(s.bell(a + k * B, n, .26), s.plk(a + k * B, n[:-1] + '4', .28, 2.4, .5)) for k, n in ((0, 'A4'), (2, 'E5'), (4, 'D5'), (6, 'B4'), (8, 'A4'), (10, 'E5'), (12, 'D5'), (14, 'Cs5'), (16, 'Fs5'))]
    q = a + B * 16; d = max(.8, end - q - .02); s.strings(q, d, 'D2 A2 D3 A3 D4 Fs4', .26, .28, .1, d * .85); s.choir(q, d, 'Fs4 A4', .18, .1, d * .85); s.dr(q, 'low', .4)
