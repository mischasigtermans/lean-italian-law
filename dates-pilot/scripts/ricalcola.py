"""Rebuild dates-pilot/ from results/state/findings.csv and Normattiva's pages.

Takes the rows of tier 'fault' whose target names an article (column d), picks a sample by a recorded seed, reads
each citing and cited article on Normattiva with its dates (resolve.py), and writes:
formalisation.json, results/faults.jsonl, results/references.jsonl, controls/seeded.jsonl, results/righe.csv and
results/letture.csv.

    python3 -I -B dates-pilot/scripts/ricalcola.py

Each row keys on its content (vlrs_key: citing act, article, comma, target act, article, comma, and an occurrence
number when the same reference stands twice in one comma), never on findings.csv's id or line, which move when a
finding is added. Both are kept beside the key so a reader can find the row.

VLRS_SAMPLE (60) and VLRS_SEED (20261213) choose the rows; VLRS_SAMPLE=all takes every one. VLRS_D (2026-12-10, the
last day findings.csv's text was downloaded) is the day of the check. VLRS_CACHE names the page cache (default
dates-pilot/.cache/), VLRS_OFFLINE=1 forbids every request, VLRS_GAP sets the seconds between two requests (2). A refusal
from Normattiva stops the run and writes nothing.
"""
import collections
import csv
import datetime as dt
import hashlib
import json
import os
import random
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
import fetch  # noqa: E402
import resolve  # noqa: E402

HERE = fetch.HERE
REPO = os.path.abspath(os.path.join(HERE, '..'))
FILE = 'results/state/findings.csv'
FINDINGS = os.path.join(REPO, FILE)
NEEDED = ('id', 'tier', 'result', 'citing', 'article', 'comma', 'target', 'd', 'target_comma', 'repeal_date', 'context')
STANDARD = '0.1.0-beta.1'
REGISTER = 'normattiva'
FOUND_BY = 'lean-italian-law, ' + FILE
RESULTS = ('act-repealed', 'article-repealed', 'article-missing', 'comma-repealed', 'comma-missing')
RANK = {2: 'bis', 3: 'ter', 4: 'quater', 5: 'quinquies', 6: 'sexies', 7: 'septies', 8: 'octies', 9: 'novies',
        10: 'decies', 11: 'undecies', 12: 'duodecies', 13: 'terdecies', 14: 'quaterdecies', 15: 'quinquiesdecies'}


def urn(act):
    return 'urn:nir:stato:' + act


def article_of(label):
    """'Art. 3-bis.' -> '3bis', 'Articolo unico' -> '1'."""
    if 'unico' in label.lower():
        return '1'
    m = re.match(r'^\s*Art(?:icolo|\.)?\s*(\d+)\s*-?\s*([a-z]*)', label, re.I)
    return (m.group(1) + m.group(2).lower()) if m else ''


def designation(d):
    """findings.csv's [number, rank, dot, slash] -> Normattiva's '42bis'; '' when it has a dot or a slash."""
    n, r, dot, slash = json.loads(d)
    if dot or slash or (r > 1 and r not in RANK):
        return ''
    return str(n) + (RANK[r] if r > 1 else '')


def comma_of(tc):
    if not tc:
        return ''
    n, r = json.loads(tc)
    return str(n) + ('-' + RANK[r] if r > 1 and r in RANK else '')


def words_of(context, number):
    """The cited words: the context from just before the target's number nearest character 160, whole words only.
    findings.csv cuts its context 160 characters before the reference and keeps 240 in all."""
    hits = [m.start() for m in re.finditer(r'(?<![0-9])' + re.escape(number) + r'(?![0-9])', context)]
    if not hits:
        return context
    at = min(hits, key=lambda i: abs(i - 160))
    start = context.rfind(' ', 0, max(0, at - 40)) + 1 if at > 40 else 0
    end = len(context) if len(context) < 240 else context.rfind(' ') + 1 or len(context)
    return context[start:end].strip()


def lines_of(path):
    """id -> the physical line findings.csv's record starts on."""
    out = {}
    with open(path, encoding='utf-8', newline='') as f:
        rd = csv.reader(f)
        head = next(rd)
        prev = rd.line_num
        for rec in rd:
            out[rec[head.index('id')]] = prev + 1
            prev = rd.line_num
    return out


def commit_of(path):
    try:
        return subprocess.run(['git', '-C', REPO, 'log', '-1', '--format=%H', '--', path], capture_output=True,
                              text=True, check=True).stdout.strip() or None
    except (OSError, subprocess.CalledProcessError):
        return None


def rows_in():
    with open(FINDINGS, encoding='utf-8', newline='') as f:
        lines = list(csv.DictReader(f))
    missing = [c for c in NEEDED if lines and c not in lines[0]]
    if missing:
        sys.exit(FILE + ' has no column ' + ', '.join(missing) + '. Nothing written.')
    line = lines_of(FINDINGS)
    seen, pool, left = collections.Counter(), [], collections.Counter()
    for x in lines:
        if x['tier'] != 'fault' or x['result'] not in RESULTS:
            continue
        key = '|'.join((x['citing'], x['article'], x['comma'], x['target'], x['d'], x['target_comma']))
        seen[key] += 1
        if not x['d']:
            left['the reference names a whole act, no article (' + x['result'] + ')'] += 1
            continue
        ta, ca = designation(x['d']), article_of(x['article'])
        if not ta or not ca:
            left['an article designation Normattiva has no URN form for'] += 1
            continue
        tc = comma_of(x['target_comma'])
        pool.append({
            'id': x['citing'] + '~art' + ca + '|' + x['comma'] + '|' + x['target'] + '~art' + ta + '|' + tc
                  + ('#' + str(seen[key]) if seen[key] > 1 else ''),
            'category': x['result'], 'their_class': '', 'grade': '', 'pilot': '',
            'citing_urn': urn(x['citing']), 'citing_article': ca,
            'citing_unit': 'art. ' + ca + (', comma ' + x['comma'].rstrip('.') if x['comma'] else ''),
            'target_urn': urn(x['target']), 'target_article': ta, 'target_comma_in_words': tc,
            'words': words_of(x['context'], str(json.loads(x['d'])[0])), '_x': x, '_line': line[x['id']],
            '_occurrence': seen[key],
        })
    dups = {p['id'] for p in pool if p['_occurrence'] > 1}
    for p in pool:
        if p['_occurrence'] == 1 and p['id'] + '#2' in dups:
            p['id'] += '#1'
    size, seed = os.environ.get('VLRS_SAMPLE', '60'), int(os.environ.get('VLRS_SEED', '20261213'))
    picked = pool if size == 'all' else sorted(random.Random(seed).sample(pool, min(int(size), len(pool))),
                                               key=lambda p: p['_line'])
    return picked, {'pool': len(pool), 'sample': size, 'seed': seed, 'left_out': dict(sorted(left.items()))}


def page(url):
    """The fingerprint of the page and the byte span of the article's text in it."""
    _, body, meta = fetch.get(url)
    start = body.find(b'<div class="bodyTesto">')
    end = body.find(b'<div class="d-flex justify-content-between', start)
    return meta['fingerprint'], {'start': start, 'end': end if end > start else len(body)}


def read(r, why):
    return next((x for x in r['reads'] if x['why'] == why), None)


def by_url(r, url):
    return next(x for x in r['reads'] if x['url'] == url)


def number(heading, fallback):
    return re.sub(r'^Art(?:icolo)?\.?\s*', '', heading or '').strip() or fallback


def label(p):
    """A Normattiva version is named by the first day of its 'Testo in vigore dal'."""
    return p['from'] or p['asked']


def target_versions(row, r):
    own = row['target_urn'] + '~art' + row['target_article']
    return sorted({x['from'] for x in r['reads'] if own in x['url'] and x['from']})


def caveats(known_on):
    return [{'kind': 'not_authentic', 'authentic_in': ['Gazzetta Ufficiale della Repubblica Italiana']},
            {'kind': 'found_in_words', 'by': FOUND_BY},
            {'kind': 'windows_as_stated_now', 'manifest_read_on': known_on,
             'note': "Normattiva publishes no list of an article's versions; the dates are the ones its pages state"},
            {'kind': 'publisher_hash_absent'}]


def explanation(row, r, D):
    x = row['_x']
    res = r['result']
    s = f"Il testo attuale dell'articolo che cita è in vigore dal {r['source_in_force_from']}."
    if res == 'dangling':
        return s + f" Nessuna versione dell'articolo citato, dal {r.get('coverage_from')} al {D}, stampa {r['target_unit']}."
    if res == 'resolved':
        return s + f" Il {D} Normattiva stampa {r['target_unit']}."
    if res == 'undetermined':
        return s + f" Il programma non decide: {r.get('because')}."
    last = r['target_last_printed']
    ended = 'lo segna come abrogato' if r.get('target_end_marker') else 'non lo stampa più, senza nota,'
    s += (f" Normattiva stampa {r['target_unit']} fino al {last['to']} e {ended} dal "
          f"{r['target_ended_on']}; repeal_date è {x['repeal_date'] or 'vuoto'}.")
    if r.get('case_at_words_day'):
        s += f" Il giorno in cui le parole entrano nell'articolo ({r['words_in_source_from']}): {r['case_at_words_day']}."
    return s


def their(row, commit):
    x = row['_x']
    return {'their_commit': commit, 'their_file': FILE, 'their_line': row['_line'], 'their_id': x['id'],
            'their_result': x['result'], 'their_timing': x.get('timing') or None,
            'their_repeal_date': x.get('repeal_date') or None, 'their_repealer': x.get('repealer') or None}


def extra(row, r):
    last = r.get('target_last_printed') or {}
    after = next((p for p in r['reads'] if p['from'] == r.get('target_ended_on') and p['why'] in
                  ('target on D', 'walk back')), None) if r.get('target_ended_on') else None
    return {
        'words_in_source_from': r.get('words_in_source_from'),
        'resolution_case_at_words_day': r.get('case_at_words_day'),
        'words_since_limit': r.get('words_since_limit'),
        'words_in_source_on_d': r['words_in_source_on_D'],
        'source_url': read(r, 'source on D')['url'],
        'target_last_url': last.get('url'),
        'target_last_fingerprint': by_url(r, last['url'])['fingerprint'] if last else None,
        'target_marker_url': after['url'] if after else None,
        'target_marker_fingerprint': after['fingerprint'] if after else None,
        'target_end_marker': r.get('target_end_marker'),
        'comma_not_located_in': r.get('comma_not_located_in'),
    }


def fault(row, r, known_on, D, commit):
    src = read(r, 'source on D')
    fp, span = page(src['url'])
    x = row['_x']
    out = {
        'id': r['id'], 'family': 'reference',
        'kind': 'danglingRef' if r['result'] == 'dangling' else 'refToInactive', 'basis': 'mechanical',
        'citation': row['citing_urn'] + '~art' + row['citing_article'] + ' (' + row['citing_unit'] + ')',
        'official_url': src['url'], 'words': row['words'],
        'target_citation': row['target_urn'] + '~art' + row['target_article'],
        'explanation': explanation(row, r, D),
        'as_of': D, 'as_known_on': known_on, 'register': REGISTER, 'jurisdiction': 'it',
        'source_regulation': x['citing'], 'source_rendition': label(src), 'source_unit': row['citing_unit'],
        'source_fingerprint': fp, 'source_span_start': span['start'], 'source_span_end': span['end'],
        'source_in_force_from': r['source_in_force_from'],
        'target_regulation': x['target'], 'target_unit': r['target_unit'],
        'resolution': r['result'], 'asserted': 'program',
        'tag_number_in_words': r['tag_check']['number_in_words'],
        'caveats': caveats(known_on), 'standard': STANDARD,
    }
    versions = target_versions(row, r)
    if r['result'] == 'dangling':
        out['coverage_from'] = r['coverage_from']
    else:
        last = by_url(r, r['target_last_printed']['url'])
        out.update({
            'coverage_from': versions[0], 'resolution_case': r['case'],
            'target_last_rendition': label(last), 'target_ended_on': r['target_ended_on'],
        })
        if r.get('target_end_marker'):
            out.update({'broken_by': [r['target_end_marker']], 'broken_by_basis': 'stated'})
    return {k: v for k, v in {**out, **their(row, commit), **extra(row, r)}.items() if v is not None}


def citation(p, unit, known_on, D, regulation):
    fp, span = page(p['url'])
    window = {'from': p['from']}
    if p['to']:
        window['until'] = p['to']
    return {'register': REGISTER, 'jurisdiction': 'it', 'regulation': regulation,
            'rendition': label(p), 'unit': unit, 'fingerprint': fp, 'span': span, 'in_force': window,
            'as_of': D, 'as_known_on': known_on, 'publisher_url': p['url'],
            'caveats': caveats(known_on), 'basis': 'mechanical'}


def reference(row, r, known_on, D, commit):
    x = row['_x']
    src, tgt = read(r, 'source on D'), read(r, 'target on D')
    unit = {'kind': 'articolo', 'number': number(src['heading'], row['citing_article']),
            'paragraph': row['citing_unit']}
    tunit = {'kind': 'articolo', 'number': number(tgt['heading'] if tgt['state'] == 'printed' else None,
                                                  row['target_article'])}
    if row['target_comma_in_words']:
        tunit['paragraph'] = 'comma ' + row['target_comma_in_words']
    versions = target_versions(row, r)
    res = {'result': r['result'], 'as_of': D, 'as_known_on': known_on,
           'source_in_force_from': r['source_in_force_from'],
           'coverage': {'from': versions[0], 'held': len(versions), 'named': len(versions)} if versions else
           {'held': 0, 'named': 0},
           'caveats': caveats(known_on), 'basis': 'mechanical'}
    if r['result'] == 'resolved':
        window = {'from': tgt['from']}
        if tgt['to']:
            window['until'] = tgt['to']
        res['printed'] = [window]
        res['target_citation'] = citation(tgt, tunit, known_on, D, x['target'])
    else:
        res['printed'] = []
        res['because'] = r['because']
        res['caveats'].append({'kind': 'renditions_unread', 'renditions': [
            "every version between the original text and D: Normattiva lists none for an article it doesn't show"]})
    return {'id': r['id'], 'source': citation(src, unit, known_on, D, x['citing']),
            'target': {'register': REGISTER, 'regulation': x['target'], 'unit': tunit},
            'asserted': 'program',
            'tag_check': {'number_in_words': r['tag_check']['number_in_words'], 'basis': 'mechanical',
                          'on': r['tag_check']['on']},
            'resolution': res}


RIGHE = ['id', 'their_id', 'their_line', 'their_result', 'their_timing', 'words', 'result', 'case', 'because',
         'source_in_force_from', 'words_in_source_from', 'case_at_words_day', 'words_since_limit', 'target_unit',
         'target_ended_on', 'their_repeal_date', 'target_end_marker', 'source_url', 'source_fingerprint',
         'target_last_url', 'target_last_fingerprint', 'comma_not_located', 'explanation']
LETTURE = ['id', 'why', 'url', 'asked', 'status', 'from', 'to', 'state', 'fingerprint', 'retrieved']


def main():
    rows, chosen = rows_in()
    resolve.D = dt.date.fromisoformat(os.environ.get('VLRS_D', '2026-12-10'))
    D = resolve.D.isoformat()
    commit = commit_of(FILE)
    done = []
    for n, row in enumerate(rows, 1):
        try:
            r = resolve.resolve_row(row)
        except fetch.Blocked as e:
            sys.exit(f'STOPPED at {row["id"]}: {e}. Nothing written.')
        if r.get('because') == 'read_failed':
            sys.exit(f'{row["id"]}: {r["error"]}. Nothing written.')
        done.append((row, r))
        print(n, r['id'], r['result'], r.get('case') or r.get('because') or '', r.get('case_at_words_day') or '',
              flush=True)

    known_on = max((x['retrieved'][:10] for _, r in done for x in r['reads']), default=None)
    faults, refs = [], []
    for row, r in done:
        if r.get('because') == 'source_unit_not_printed_on_D':
            # Normattiva serves another article at the citing article's URN: no page to cite as the source.
            continue
        if r['result'] in ('dangling', 'resolved_at_other_date'):
            faults.append(fault(row, r, known_on, D, commit))
        else:
            refs.append(reference(row, r, known_on, D, commit))

    os.makedirs(os.path.join(HERE, 'results'), exist_ok=True)
    os.makedirs(os.path.join(HERE, 'controls'), exist_ok=True)
    for name, items in (('results/faults.jsonl', faults), ('results/references.jsonl', refs),
                        ('controls/seeded.jsonl', [])):
        with open(os.path.join(HERE, name), 'w', encoding='utf-8') as f:
            f.writelines(json.dumps(i, ensure_ascii=False) + '\n' for i in items)

    with open(os.path.join(HERE, 'results', 'righe.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=RIGHE)
        w.writeheader()
        for row, r in done:
            t, src = their(row, commit), read(r, 'source on D')
            last = r.get('target_last_printed') or {}
            w.writerow({
                'id': r['id'], 'their_id': t['their_id'], 'their_line': t['their_line'],
                'their_result': t['their_result'], 'their_timing': t['their_timing'] or '', 'words': row['words'],
                'result': r['result'], 'case': r.get('case', ''), 'because': r.get('because', ''),
                'source_in_force_from': r['source_in_force_from'],
                'words_in_source_from': r.get('words_in_source_from', ''),
                'case_at_words_day': r.get('case_at_words_day', ''),
                'words_since_limit': 'yes' if r.get('words_since_limit') else '', 'target_unit': r['target_unit'],
                'target_ended_on': r.get('target_ended_on', ''), 'their_repeal_date': t['their_repeal_date'] or '',
                'target_end_marker': r.get('target_end_marker', ''), 'source_url': src['url'],
                'source_fingerprint': src['fingerprint'], 'target_last_url': last.get('url', ''),
                'target_last_fingerprint': by_url(r, last['url'])['fingerprint'] if last else '',
                'comma_not_located': 'yes' if r.get('comma_not_located_in') else '',
                'explanation': explanation(row, r, D),
            })
    with open(os.path.join(HERE, 'results', 'letture.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=LETTURE)
        w.writeheader()
        for _, r in done:
            for x in r['reads']:
                w.writerow({'id': r['id'], **{k: x.get(k) for k in LETTURE[1:]}})

    with open(FINDINGS, 'rb') as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    formalisation = {
        'jurisdiction': 'IT', 'scope': ['state law in force'], 'as_of': D, 'as_known_on': known_on,
        'sources': [
            {'name': ('lean-italian-law, ' + FILE + ": tier fault, results " + ', '.join(RESULTS)
                      + ', where the target names an article'),
             'url': 'https://github.com/ls-lorenzo97/lean-italian-law', 'file': FILE, 'commit': commit,
             'sha256': sha, 'rows': len(rows), **chosen,
             'citing_article_not_served': sum(r.get('because') == 'source_unit_not_printed_on_D' for _, r in done)},
            {'name': 'Normattiva, article pages by URN NIR with !vig', 'register': REGISTER,
             'url': 'https://www.normattiva.it', 'retrieved': known_on,
             'note': ('Each version is named by the first day of its Testo in vigore dal. Normattiva states no hash '
                      'and no list of versions; letture.csv names every page read with its sha256.')},
        ],
        'levels': ['references'], 'prover': 'none (Normattiva page lookups)', 'results': 'results/',
        'licence': {'code': 'MIT', 'data': 'CC-BY-4.0'},
    }
    with open(os.path.join(HERE, 'formalisation.json'), 'w', encoding='utf-8') as f:
        json.dump(formalisation, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print(len(faults), 'fault rows,', len(refs), 'references, as of', D, 'as known on', known_on, '|',
          json.dumps(chosen, ensure_ascii=False))


if __name__ == '__main__':
    main()
