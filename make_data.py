"""Brings the tables here up to date and makes the data file for Trainer Toolkit's "Update data" button.

    python3 make_data.py RAIDS.json GAMEMASTER.json LATEST.json EVENTS.json GREAT.json ULTRA.json MASTER.json

Only adds and corrects, never removes; the PvP moves alone are replaced as a whole. Anything two sources do not agree on is left as it is and
reported, once, in new_remarks.txt. The file is written again only when something changed.
"""
import base64, datetime, io, json, os, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'TrainerToolkit-data.json')
FILES = ['species.tsv', 'moves.tsv', 'cpm.txt', 'capture.tsv', 'elite.tsv', 'rarity.tsv',
         'raids_year.txt', 'plus.tsv', 'max.tsv', 'pvp.tsv']
SPRITE = 'https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/home/%d.png'
TYPES = set('normal fire water electric grass ice fighting poison ground flying psychic bug rock ghost '
            'dragon dark steel fairy'.split())


def rows(name):
    with open(os.path.join(HERE, 'tables', name), encoding='utf-8') as f:
        return [l.split('\t') for l in f.read().split('\n') if l]


def lines(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as f:
        return set(f.read().split('\n')) - {''}


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def picture(number, have):
    """The app's two pictures of a Pokemon it has none of yet; '0' if there is none to get."""
    if str(number) in have:
        return str(number)
    try:
        from PIL import Image
        with urllib.request.urlopen(SPRITE % number, timeout=30) as r:
            full = Image.open(io.BytesIO(r.read())).convert('RGBA')
        full = full.resize((192, 192), Image.LANCZOS)
        full.save(os.path.join(HERE, 'pictures', 'img', f'{number}.webp'), quality=80)
        white = Image.new('LA', full.size, (255, 0))
        white.putalpha(full.getchannel('A'))
        white.save(os.path.join(HERE, 'pictures', 'sil', f'{number}.png'), optimize=True)
        have.add(str(number))
        return str(number)
    except Exception as e:
        print(f'no picture for {number}: {e}')
        return '0'


def english(n):
    """'Alolan Sandshrew' as our tables write it: 'Sandshrew (Alolan)'."""
    region = re.match(r'(Alolan|Galarian|Hisuian|Paldean) (.+)$', n)
    return f'{region[2]} ({region[1]})' if region else n


DRESS = set('hat cap beanie visor crown ribbon bow scarf bandana glasses sunglasses goggles mask headband hoodie '
            'jacket coat cape kimono outfit costume costumed'.split())


def undressed(n, mine):
    """'Party Top Hat Pikachu' battles as Pikachu. Only with a piece of clothing right before a name we
    know, so that a new form or region still gets a look."""
    words = n.split(' ')
    for i in range(1, len(words)):
        bare = english(' '.join(words[i:]))
        if bare in mine and words[i - 1].lower() in DRESS:
            return bare
    return n


def pvp(leagues, mine, moves):
    """What PvPoke recommends in each league, the fast move first. Shadow Pokemon only where theirs differ."""
    found, odd = {}, []
    for league, ranking in enumerate(leagues):
        for p in ranking:
            n, ids = p['speciesName'], (p.get('moveset') or [])[:3]
            r = mine.get(n.replace(' (Shadow)', ''))
            if not r:
                odd.append(f'PvP moves of {n}: not known by that name')
            elif len(ids) < 2 or ids[0] not in r[5].split(',') or ids[0] + '_FAST' not in moves or \
                    any(i not in moves or i not in r[6].split(',') + ['RETURN', 'FRUSTRATION'] for i in ids[1:]):
                odd.append(f'PvP moves of {n}: {ids}')
            else:
                found.setdefault(n, ['', '', ''])[league] = ','.join(ids)
    return [[n, *found[n]] for n in sorted(found)
            if '(Shadow)' not in n or found[n] != found.get(n.replace(' (Shadow)', ''))], list(dict.fromkeys(odd))


def main(raids, master, latest, events=None, *leagues):
    table = {f: rows(f) for f in FILES}
    news, odd = [], []
    have = lines('in_app.txt') | {f[:-4] for f in os.listdir(os.path.join(HERE, 'pictures', 'sil')) if f.endswith('.png')}

    # What the game itself says: moves by id, and the stats seen for each Pokedex number.
    game, stats = {}, {}
    for x in load(latest):
        data = x.get('data', {})
        m = data.get('moveSettings')
        if m and isinstance(m.get('movementId'), str) and 'pokemonType' in m and 'durationMs' in m:
            game[m['movementId']] = [m['pokemonType'].replace('POKEMON_TYPE_', '').lower(), str(m.get('power', 0)),
                                     str(m['durationMs']), str(abs(m.get('energyDelta', 0)))]
        p, number = data.get('pokemonSettings'), re.match(r'V(\d{4})_POKEMON_', x.get('templateId', ''))
        if p and number:
            for s in [p.get('stats')] + [e.get('stats') for e in p.get('tempEvoOverrides', [])]:
                if s and len(s) >= 3:
                    stats.setdefault(int(number[1]), set()).add(
                        (str(s.get('baseAttack')), str(s.get('baseDefense')), str(s.get('baseStamina'))))
    assert len(game) > 200 and len(stats) > 800, 'the game file looks incomplete'

    pv = load(master)
    assert len(pv['pokemon']) > 1000, 'the PvPoke file looks incomplete'
    names = {m['moveId']: m['name'] for m in pv['moves']}
    known = {r[0]: r for r in table['moves.tsv']}

    def sane(m):
        return m[0] in TYPES and 0 <= float(m[1]) <= 1000 and 100 <= int(m[2]) <= 20000 and 0 <= int(m[3]) <= 200

    for r in table['moves.tsv']:
        new = game.get(r[0])
        if new and [new[0]] + [float(v) for v in new[1:]] != [r[2]] + [float(v) for v in r[3:]]:
            if not sane(new):
                odd.append(f'move {r[1]}: {new}')
                continue
            news.append(f'move {r[1]}: {r[2:]} is now {new}')
            r[2:] = new

    def move(i):
        if i in known:
            return True
        if i not in game or not sane(game[i]):
            return False
        base = i[:-5] if i.endswith('_FAST') else i
        known[i] = [i, names.get(base, base.replace('_', ' ').title())] + game[i]
        table['moves.tsv'].append(known[i])
        news.append(f'new move: {known[i][1]}')
        return True

    # Some of our rows were put right by hand: moves are only added, numbers only changed when both agree.
    mine = {r[0]: r for r in table['species.tsv']}
    for p in pv['pokemon']:
        n = p['speciesName']
        if '(Shadow)' in n or not p.get('released'):
            continue
        b = p['baseStats']
        three = (str(b['atk']), str(b['def']), str(b['hp']))
        types = [t for t in p['types'] if t != 'none']
        agreed = three in stats.get(p['dex'], set()) and set(types) <= TYPES
        if n not in mine:
            if not agreed:
                odd.append(f'new Pokemon {n}: stats {three} are not in the game file')
                continue
            fast = [m for m in p.get('fastMoves', []) if move(m + '_FAST')]
            charged = [m for m in p.get('chargedMoves', []) if move(m)]
            family = p.get('family', {}).get('id', '').replace('FAMILY_', '') or n.split(' (')[0].upper()
            mega = '1' if re.search(r'\((Mega|Primal)', n) else '0'
            mine[n] = [n, *three, ','.join(types), ','.join(fast), ','.join(charged), family, mega, picture(p['dex'], have)]
            table['species.tsv'].append(mine[n])
            news.append(f'new Pokemon: {n}')
            continue
        r = mine[n]
        if tuple(r[1:4]) != three or set(r[4].split(',')) != set(types):
            if agreed:
                news.append(f'{n}: {r[1:5]} is now {three} {types}')
                r[1:5] = [*three, ','.join(types)]
            else:
                odd.append(f'{n}: ours {r[1:5]}, PvPoke {three} {types}, not in the game file')
        for col, ids in ((5, [m for m in p.get('fastMoves', []) if move(m + '_FAST')]),
                         (6, [m for m in p.get('chargedMoves', []) if move(m)])):
            extra = [i for i in ids if i not in r[col].split(',')]
            if extra:
                r[col] = ','.join([x for x in r[col].split(',') if x] + extra)
                news.append(f'{n} can learn {", ".join(extra)}')

    # Raid bosses in the game now that are not in the list yet.
    had = {(r[0], (r + [''])[2]) for r in table['raids_year.txt']}
    for b in load(raids):
        n = re.split(r' wearing ', b['name'], flags=re.I)[0].strip()
        shadow = 'S' if n.startswith('Shadow ') else ''
        n = n[7:] if shadow else n
        mega = re.match(r'(Mega|Primal) (.+?)( [XY])?$', n)
        if mega:
            n = f"{mega[2]} ({mega[1]}{mega[3] or ''})"
        n = english(n)
        if n not in mine and not mega:
            n = undressed(n, mine)
        tier = ('S' if 'super' in b['tier'].lower() else 'M') if mega else b['tier'][:1]
        if n not in mine or tier not in tuple('135MS'):
            odd.append(f"raid boss {b['name']} ({b['tier']}) is not known by that name")
        elif (n, shadow) not in had:
            had.add((n, shadow))
            table['raids_year.txt'].append([n, tier, shadow])
            news.append(f'new raid boss: {"Shadow " if shadow else ""}{n} ({b["tier"]})')

    # Max battles in the calendar: "Dynamax Magikarp during Max Monday", "Gigantamax X Max Battle Day".
    maxed = {(r[1], r[2]) for r in table['max.tsv'] if r[0] == 'boss'}
    legends = {n for r in table['rarity.tsv'] if r[0] == 'legendary' for n in r[1].split(',')}
    for e in load(events) if events else []:
        for kind, some in re.findall(r'(Dynamax|Gigantamax) (.+?)(?= during| Max | Special|$)', e.get('name', '')):
            for n in re.split(r',? and |, ', re.sub(r'(Dynamax|Gigantamax) ', '', some)):
                n = english(n.strip())
                if n not in mine:
                    odd.append(f"max boss {kind} {n} is not known by that name")
                elif (n, kind) not in maxed:
                    maxed.add((n, kind))
                    stars = '6' if kind == 'Gigantamax' else '5' if n.split(' (')[0] in legends else '0'
                    table['max.tsv'].append(['boss', n, kind, stars])
                    news.append(f'new max boss: {kind} {n}')

    # PvPoke works these out anew now and then, so here the newest list counts. A broken one does not.
    if len(leagues) == 3 and all(os.path.exists(l) for l in leagues):
        new, strange = pvp([load(l) for l in leagues], mine, known)
        odd += strange
        old = {r[0]: r for r in table['pvp.tsv']}
        if len(new) < 500 or len(new) < len(old) * 0.9:
            odd.append(f'PvP moves: only {len(new)} Pokemon, there were {len(old)}')
        else:
            changed = [r[0] for r in new if r != old.get(r[0])]
            if changed:
                news.append(f'PvP moves of {len(changed)} Pokemon: ' + ', '.join(changed[:20]) +
                            (' and more' if len(changed) > 20 else ''))
            table['pvp.tsv'] = new
    else:
        odd.append('PvP moves: PvPoke\'s lists were not there')

    text = {f: ''.join('\t'.join(r) + '\n' for r in t) for f, t in table.items()}
    pictures = {}
    for kind in ('img', 'sil'):
        folder = os.path.join(HERE, 'pictures', kind)
        for f in sorted(os.listdir(folder)):
            if not f.startswith('.'):
                with open(os.path.join(folder, f), 'rb') as h:
                    pictures[f'{kind}/{f}'] = base64.b64encode(h.read()).decode()
    for f, t in text.items():
        with open(os.path.join(HERE, 'tables', f), 'w', encoding='utf-8') as h:
            h.write(t)
    before = load(OUT) if os.path.exists(OUT) else {}
    if before.get('files') != text or before.get('pictures', {}) != pictures:
        made = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M')
        with open(OUT, 'w', encoding='utf-8') as h:
            json.dump({'type': 'trainer-toolkit-data', 'format': 1, 'made': made, 'files': text,
                       'pictures': pictures}, h, ensure_ascii=False)
        with open(os.path.join(HERE, 'news.txt'), 'w', encoding='utf-8') as h:
            h.write('\n'.join(news or ['Small corrections']) + '\n')
        print(f'made {made}, {os.path.getsize(OUT) // 1024} KB')
    print('\n'.join(news) or 'nothing new')

    fresh = [o for o in odd if o not in lines('seen.txt')]
    with open(os.path.join(HERE, 'seen.txt'), 'a', encoding='utf-8') as h:
        h.write(''.join(o + '\n' for o in fresh))
    with open(os.path.join(HERE, 'new_remarks.txt'), 'w', encoding='utf-8') as h:
        h.write(''.join(o + '\n' for o in fresh))


if __name__ == '__main__':
    main(*sys.argv[1:8])
