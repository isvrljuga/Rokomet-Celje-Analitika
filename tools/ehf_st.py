"""Branje poročila "Match Team Statistics" (Swiss Timing), ki ga EHF objavi kot statisticsUrl tekme.

Za EHF EURO ima to poročilo več kot stara "Online Statistics": prekrške po igralkah (stop foul,
povzročene in pridobljene 7 m, izsiljene izključitve), izgubljene žoge in tehnične napake po igralkah,
igralni čas, napade (premoč, podštevilnost, protinapadi, trajanje napada) in izid vseh strelov.

parse_match(pdf) vrne (domači, gostje) v enaki obliki kot ehf_stat.parse_match, z dodatnimi ključi.
Potrebuje pdftotext (paket poppler-utils).
"""
import re

from ehf_stat import POS, frac, layout_pages, lines_of, num, words

# Stolpci pozicij v poročilu -> ključi benchmarka (FTO in EG sta dodatni poziciji, nista v POS).
ST_POS = {'7m': '7M', '6m': '6M', '9m': '9M', 'Wing': 'Wing', 'BT': 'BT', 'FB': 'FB', 'FTO': 'FTO', 'EG': 'EG'}
ATT_COLS = ['all', 'all_pct', 'maj', 'maj_pct', 'min', 'min_pct', 'pos', 'pos_pct', 'fb', 'fb_pct', 'ifb', 'ifb_pct',
            'tfb', 'tfb_pct', 'dur', 'to', 'to_pct', 'tofb', 'pp', 'pp_gs', 'pp_pct']


def center(w):
    return (w[1] + w[2]) / 2


def assign_near(cols, values, tol=14):
    """cols: [(sredina, ime)]; vsaki vrednosti dodeli najbližji stolpec, če je dovolj blizu."""
    res = {}
    for v in values:
        c = center(v)
        x, name = min(cols, key=lambda k: abs(k[0] - c))
        if abs(x - c) <= tol:
            res[name] = v[3]
    return res


def secs(t):
    m = re.fullmatch(r'(\d+):(\d\d)', t or '')
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def parse_team_page(ls):
    team = {}
    i_pl = next(i for i, l in enumerate(ls) if 'TO/TF' in [w[3] for w in l])
    for l in ls[:i_pl]:
        t = [w[3] for w in l]
        if len(t) >= 3 and t[1] == '-' and re.fullmatch(r'[A-Z]{3}', t[0]) and 'code' not in team:
            team['code'] = t[0]
        if 'outs:' in t:
            team['timeouts'] = num(t[t.index('outs:') + 1]) or 0
    head = ls[i_pl]
    tot = next(l for l in ls[i_pl + 1:] if l[0][3] == 'Totals')
    tof = next(w for w in head if w[3] == 'TO/TF')
    # TO/TF je zapisan kot "13 / 5", "/1" ali "2": vzamemo poševnico in števili tik ob njej.
    tofw, to, tf = [], '', ''
    sl = [w for w in tot if '/' in w[3] and not re.fullmatch(r'\d+/\d+', w[3]) and tof[1] - 8 <= center(w) <= tof[2] + 8]
    if sl:
        s0 = sl[0]
        tofw.append(s0)
        a, b = (s0[3].split('/') + [''])[:2]
        to, tf = a, b
        k = tot.index(s0)
        if not a and k > 0 and re.fullmatch(r'\d+', tot[k - 1][3]) and s0[1] - tot[k - 1][2] < 8:
            to = tot[k - 1][3]; tofw.append(tot[k - 1])
        if not b and k + 1 < len(tot) and re.fullmatch(r'\d+', tot[k + 1][3]) and tot[k + 1][1] - s0[2] < 8:
            tf = tot[k + 1][3]; tofw.append(tot[k + 1])
    else:
        near = [w for w in tot if re.fullmatch(r'\d+', w[3]) and abs(center(w) - center(tof)) < 12]
        if near:
            to = near[0][3]; tofw.append(near[0])
    cols = [(center(w), w[3]) for w in head if w[3] != 'TO/TF']
    v = assign_near(cols, [w for w in tot[1:] if w not in tofw])
    pos = {ST_POS[k]: frac(v.get(k)) for k in ST_POS}
    g, s_ = frac(v.get('G/S'))
    team.update(goals=g, shots=s_, g7_goals=pos['7M'][0], g7_shots=pos['7M'][1], fast_break_goals=pos['FB'][0],
                yellow=num(v.get('YC', '0')) or 0, red=num(v.get('RC', '0')) or 0, two_min=num(v.get('2M', '0')) or 0,
                technical_fouls=int(tf or 0), turnovers_only=int(to or 0),
                stop_fouls=num(v.get('SFO', '0')) or 0, fouls_7m=num(v.get('P7', '0')) or 0,
                received_7m=num(v.get('R7', '0')) or 0, provoked_2min=num(v.get('P2', '0')) or 0)
    team['players'] = {'goals': g, 'shots': s_, 'pos': {k: pos[k] for k in POS}, 'extra_pos': {k: pos[k] for k in ('FTO', 'EG')},
                       'assists': num(v.get('AS', '0')) or 0, 'steals': num(v.get('ST', '0')) or 0, 'blocks': num(v.get('BS', '0')) or 0}
    # Golmanke: glava je v dveh vrsticah (S/S ... 9m% in All All% 6m Wing BT).
    i_gk = next(i for i, l in enumerate(ls) if 'S/S' in [w[3] for w in l])
    gh = [w for w in ls[i_gk] + ls[i_gk + 1] if w[3] in ('S/S', '%', '7m', '7m%', 'All', 'All%', '6m', 'Wing', 'BT', 'FB', 'FTO', '9m', '9m%')]
    gt = next(l for l in ls[i_gk + 1:] if l[0][3] == 'Totals')
    gv = assign_near([(center(w), w[3]) for w in gh], gt[1:])
    sv, sh = frac(gv.get('S/S'))
    team['gk'] = {'saves': sv, 'shots': sh, 'pos': {ST_POS[k]: frac(gv.get(k)) for k in ('7m', '6m', '9m', 'Wing', 'BT', 'FB')}}
    # Napadi
    i_at = next(i for i, l in enumerate(ls) if '(min)' in [w[3] for w in l])
    ah = ls[i_at]
    if len(ah) == len(ATT_COLS):
        row = next(l for l in ls[i_at + 1:] if l[0][3] == team.get('code'))
        av = assign_near([(center(w), ATT_COLS[k]) for k, w in enumerate(ah)], row[1:])
        team.update(attacks=frac(av.get('all'))[1], powerplay_goals=frac(av.get('maj'))[0], powerplay_attacks=frac(av.get('maj'))[1],
                    shorthanded_goals=frac(av.get('min'))[0], shorthanded_attacks=frac(av.get('min'))[1],
                    turnovers=num(av.get('to', '0')) or 0, turnovers_fb=num(av.get('tofb', '0')) or 0,
                    passive_play=num(av.get('pp', '0')) or 0, attack_duration_s=secs(av.get('dur')))
    # Izid strelov (Team Shots)
    i_ts = next((i for i, l in enumerate(ls) if [w[3] for w in l][:3] == ['Goals', 'Saves', 'Missed']), None)
    if i_ts is not None:
        th = ls[i_ts]
        tr = next(l for l in ls[i_ts + 1:] if l[0][3] == 'Totals')
        tv = assign_near([(center(w), w[3]) for w in th], tr[1:], tol=30)
        out = {k: num(tv.get(lab, '0')) or 0 for k, lab in (('goals', 'Goals'), ('saves', 'Saves'), ('missed', 'Missed'), ('posts', 'Post'), ('blocked', 'Blocked'))}
        team['outcomes'] = out if sum(out.values()) == s_ else None
        team['saved_by_opp'] = out['saves']
    return team


def best_runs(text):
    """Najdaljša serija golov za domače in goste iz tekočega izida (npr. "5(10')4")."""
    seq = [(int(a), int(b)) for a, _, b in re.findall(r"(\d+)\s*\((\d+)'\)\s*(\d+)", text)]
    best, cur, last, prev = [0, 0], 0, None, (0, 0)
    for h, a in seq:
        side = 0 if h > prev[0] else 1 if a > prev[1] else None
        if side is None:
            continue
        cur = cur + 1 if side == last else 1
        last, prev = side, (h, a)
        best[side] = max(best[side], cur)
    return best


def parse_match(pdf):
    lp = layout_pages(pdf)
    pw = words(pdf)
    teams = []
    for p in sorted(pw):
        if p - 1 < len(lp) and 'Match Team Statistics' in lp[p - 1] and 'TO/TF' in lp[p - 1]:
            teams.append(parse_team_page(lines_of(pw[p])))
    if len(teams) != 2:
        raise ValueError(f'najdenih ekip: {len(teams)}')
    home, away = teams
    res = next((t for t in lp if 'RUNNING SCORE' in t), '')
    home['best_run'], away['best_run'] = best_runs(res)
    # Obrambe naših golmank = strelci nasprotnic, ki jih je ubranila naša golmanka; strel v okvir = gol + obramba.
    for me, opp in ((home, away), (away, home)):
        me['saves'] = opp.get('saved_by_opp', me['gk']['saves'])
        me['shots_on_goal'] = me['goals'] + me.get('saved_by_opp', 0)
    for t in teams:
        t.pop('code', None)
    return home, away
