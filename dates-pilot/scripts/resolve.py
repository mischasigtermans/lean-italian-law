"""Recheck state-law-in-force reference rows against Normattiva article pages, with dates.

ricalcola.py sets D, the day of the check, and calls resolve_row() once per row. Every page comes through fetch.get
(a cache on disk, 1 request every 2 seconds). Taken from checkablelaw/vlrs, runs/it/src/resolve.py.
"""
import datetime as dt
import html
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import fetch  # noqa: E402

BASE = 'https://www.normattiva.it/uri-res/N2Ls?'
D = None
MAX_STEPS = 10
reads = []
unlocated = []
PRINTED = ('printed', 'unlocated')


def day(s):
    """A date from Normattiva's d-m-yyyy or from ISO yyyy-mm-dd."""
    if re.match(r'\d{4}-', s):
        return dt.date.fromisoformat(s)
    d, m, y = (int(p) for p in s.split('-'))
    return dt.date(y, m, d)


def norm_words(s):
    s = html.unescape(s).lower().replace('\u2019', "'").replace('\u00a0', ' ')
    for a, b in (('à', "a'"), ('è', "e'"), ('é', "e'"), ('ì', "i'"), ('ò', "o'"), ('ù', "u'")):
        s = s.replace(a, b)
    return re.sub(r'\s+', '', s)


def alnum(s):
    return re.sub(r'[^0-9a-z]', '', s.lower())


def read(urn, article, when, why):
    """Read one article page. when is a date or 'originale'."""
    suffix = '@originale' if when == 'originale' else '!vig=' + when.isoformat()
    url = BASE + urn + '~art' + article + suffix
    status, body, meta = fetch.get(url)
    t = body.decode('utf-8', 'replace')
    page = {'url': url, 'asked': 'originale' if when == 'originale' else when.isoformat(),
            'status': status, 'fingerprint': meta['fingerprint'], 'retrieved': meta['retrieved'], 'why': why}
    j = t.find('<div class="bodyTesto">')
    k = t.find('<div class="d-flex justify-content-between', j)
    seg = t[j:k] if j >= 0 else ''
    # Notes quote other texts, with their own comma numbers and repeal markers: l. 349/1989 art. 2.
    n = seg.find('class="note-akn"')
    seg = seg[:seg.rfind('<', 0, n)] if n > 0 else seg
    head = re.search(r'<h2 class="article-num-akn" id="([^"]*)">([^<]*)</h2>', seg)
    text = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', seg))).strip()
    fr = re.search(r'id="artInizio"[^>]*>\s*(?:&nbsp;)?\s*([0-9]{1,2}-[0-9]{1,2}-[0-9]{4})', t)
    to = re.search(r'id="artFine"[^>]*>\s*(?:&nbsp;)?\s*([0-9]{1,2}-[0-9]{1,2}-[0-9]{4})', t)
    page['from'] = day(fr.group(1)).isoformat() if fr else None
    page['to'] = day(to.group(1)).isoformat() if to else None
    page['heading'] = head.group(2).strip() if head else None
    if status != 200 or j < 0:
        page['state'] = 'no_page'
    elif not head or alnum(head.group(1).replace('art_', '')) != alnum(article):
        page['state'] = 'other_article'
    elif 'NON ANCORA ESISTENTE O VIGENTE' in text:
        page['state'] = 'not_yet'
    elif re.search(r'art_abrogato-akn', seg) or re.match(
            r'^Art\S*\s*\S+\s*\W*(ARTICOLO|PROVVEDIMENTO)\s+(ABROGATO|SOPPRESSO)',
            # Art. 1's page opens with the act's preamble, so read from the article's own heading.
            re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', seg[seg.find('<h2 class="article-num-akn"'):]))).strip()):
        page['state'] = 'marker'
    else:
        page['state'] = 'printed'
    m = re.search(r'\(\(\s*(?:ARTICOLO|PROVVEDIMENTO)\s+(?:ABROGATO|SOPPRESSO)\s+(.*?)\)\)', text) or \
        re.search(r'(?:ARTICOLO|PROVVEDIMENTO)\s+(?:ABROGATO|SOPPRESSO)\s+[^.]*(?:\.\s*\d+)?', text)
    page['marker_text'] = m.group(0) if page['state'] == 'marker' and m else None
    if page['state'] == 'printed':
        # An article whose every comma is marked repealed keeps no text: d.P.R. 616/1977 art. 82 on 2026-12-08.
        body = seg.split('article-heading-akn', 1)[1].split('</div>', 1)[-1] if 'article-heading-akn' in seg \
            else seg.split('</h2>')[-1]
        body = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', body)))
        comma_markers = re.findall(r'\(\(\s*COMMA\s+(?:ABROGATO|SOPPRESSO)[^)]*\)\)', body)
        if comma_markers and not re.search(r'[A-Za-z0-9]', re.sub(r'\(\([^)]*\)\)', '', body)):
            page['state'] = 'marker'
            page['marker_text'] = ' '.join(dict.fromkeys(re.sub(r'\s+', ' ', x) for x in comma_markers))
    page['_text'] = text
    page['_html'] = seg
    reads.append({k2: v for k2, v in page.items() if not k2.startswith('_')})
    return page


def comma_state(page, comma):
    """printed, marker or absent for comma `comma` inside a printed article page."""
    if not comma:
        return page['state']
    if page['state'] != 'printed':
        return page['state']
    num = comma.split('-')[0]
    suf = comma.split('-')[1] if '-' in comma else ''
    numpat = num + (r'\s*-?\s*' + suf if suf else '') + r'\s*\.'
    marker = r'^\W*COMMA\s+(ABROGATO|SOPPRESSO)'
    h = page['_html']
    if 'comma-num-akn' in h:
        parts = re.split(r'<span class="comma-num-akn">', h)[1:]
        for part in parts:
            m = re.match(r'\s*' + numpat + r'\s*</span>', part)
            if m:
                rest = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', part[m.end():]))).strip()
                if re.match(marker, rest):
                    page['comma_marker'] = rest[:rest.find('))') + 2] if '))' in rest else rest[:160]
                    return 'marker'
                return 'printed'
    # The markup can miss a comma: an inserted '((1. ...))', or plain text after the last span.
    m = re.search(r'(?:^|[\s(])' + numpat + r'\s', page['_text'])
    if not m:
        if 'comma-num-akn' in h:
            return 'absent'
        # Older texts carry no comma markup and no comma numbers, so the comma can't be told apart from the article.
        unlocated.append(page['url'])
        return 'unlocated'
    return 'marker' if re.match(marker, page['_text'][m.end():m.end() + 60]) else 'printed'


def walk_back(urn, article, start_page, holds, limit=MAX_STEPS):
    """From start_page go back version by version while holds(page) is False.
    Return (first page going back where holds is True, list of pages read), or (None, pages)."""
    pages = [start_page]
    p = start_page
    for _ in range(limit):
        if holds(p):
            return p, pages
        if not p['from']:
            return None, pages
        prev = day(p['from']) - dt.timedelta(days=1)
        p = read(urn, article, prev, 'walk back')
        pages.append(p)
        if p['state'] in ('not_yet', 'other_article', 'no_page'):
            return None, pages
    return (p if holds(p) else None), pages


def tokens(words):
    return re.findall(r'[A-Za-z0-9.:]+', words)


def number_in_words(words, number):
    n = number.lower()
    for tok in tokens(words):
        t = tok.lower()
        if t == n or (t.endswith('.') and t[:-1] == n):
            return True
    return False


def register_link(page, target_urn, target_article):
    """The href of an anchor in the citing page whose target is the same act and article."""
    act = target_urn.split(':')[-1]
    num = act.split(';')[-1]
    year = act.split(';')[0][:4]
    for href in re.findall(r'<a href="(/uri-res/N2Ls\?[^"]+)"', page['_html']):
        if re.search(r'~art' + re.escape(target_article) + r'(?:$|[!@])', href) and ';' + num in href and year in href:
            return href
    return None


def classify(S, E, last_printed_from, printed_on_S):
    if S is None:
        return None
    if last_printed_from and day(last_printed_from) <= S < E:
        return 'ended_after_source'
    if S >= E:
        return 'ended_on_source_date' if S == E else 'ended_before_source'
    return 'ended_after_source' if printed_on_S else 'printed_after_source'


def words_since(cu, ca, c, wn, r):
    """The first day the cited words stand in the source article: walk back while each version still holds them."""
    w_from, p = c['from'], c
    for _ in range(MAX_STEPS):
        if not p['from']:
            break
        prev = read(cu, ca, day(p['from']) - dt.timedelta(days=1), 'source walk back for the words')
        if prev['state'] != 'printed' or wn not in norm_words(prev['_text']):
            break
        w_from, p = prev['from'], prev
    else:
        r['words_since_limit'] = True
    r['words_in_source_from'] = w_from


def resolve(row):
    r = {'id': row['id'], 'category': row['category'], 'their_class': row['their_class'], 'grade': row['grade'],
         'pilot': row['pilot'],
         'words': row['words'], 'as_of': D.isoformat(), 'caveats': ['not_authentic', 'found_in_words',
                                                                    'windows_as_stated_now', 'publisher_hash_absent']}
    tu, ta, tc = row['target_urn'], row['target_article'], row['target_comma_in_words']
    cu, ca = row['citing_urn'], row['citing_article']
    unit = 'art. ' + ta + (', comma ' + tc if tc else '')
    r['target_unit'] = unit

    # Source on D.
    c = read(cu, ca, D, 'source on D')
    r['source_state_on_D'] = c['state']
    r['source_in_force_from'] = c['from']
    wn = norm_words(row['words'])
    r['words_in_source_on_D'] = c['state'] == 'printed' and wn in norm_words(c['_text'])
    r['register_link'] = register_link(c, tu, ta) if c['state'] == 'printed' else None
    S = day(c['from']) if c['from'] and c['state'] == 'printed' else None
    if S and r['words_in_source_on_D']:
        words_since(cu, ca, c, wn, r)

    # Target on D.
    t = read(tu, ta, D, 'target on D')
    r['target_heading'] = t['heading']
    num = ta
    if t['state'] in ('printed', 'marker') and t['heading']:
        num = re.sub(r'^Art(?:icolo)?\.?\s*', '', t['heading']).strip() or ta
    r['tag_check'] = {'number': num, 'number_in_words': number_in_words(row['words'], num),
                      'basis': 'mechanical', 'on': t['retrieved'][:10]}
    if tc:
        r['tag_check_comma'] = {'number': tc, 'number_in_words': number_in_words(row['words'], tc)}
    st = comma_state(t, tc)
    r['target_state_on_D'] = st
    r['target_marker_on_D'] = t['marker_text']

    if c['state'] != 'printed':
        r['result'] = 'undetermined'
        r['because'] = 'source_unit_not_printed_on_D'
        return r
    if not r['words_in_source_on_D']:
        r['explanation'] = 'The words are not found in the source article on D (mechanical, whitespace removed).'

    if st in PRINTED:
        r['result'] = 'resolved'
        r['target_printed_on_D_from'] = t['from']
        if row['category'] == 'rinvio_che_si_rompera_il_2027':
            f = read(tu, ta, dt.date(2027, 1, 1), 'target on 2027-01-01, a future day')
            r['target_state_on_2027_01_01'] = comma_state(f, tc)
            r['target_marker_on_2027_01_01'] = f['marker_text']
        return r

    if t['state'] in ('other_article', 'no_page', 'not_yet'):
        # No such article on D. Read its first text to know whether it ever existed.
        o = read(tu, ta, 'originale', 'target original text')
        r['target_original_state'] = comma_state(o, tc)
        r['coverage_from'] = o['from']
        if o['state'] == 'printed' and comma_state(o, tc) in PRINTED:
            r['result'] = 'undetermined'
            r['because'] = 'renditions_unread'
            r['explanation'] = 'The original text prints the unit; on D Normattiva shows neither text nor marker.'
            return r
        r['result'] = 'undetermined'
        r['because'] = 'renditions_unread'
        r['explanation'] = ('Normattiva shows neither text nor marker for the article on D or in the original text '
                            '(reading of two pages). It lists no versions for an article it does not hold, so the '
                            'versions in between were not read.')
        return r

    # The target unit is marked as ended, or the comma is absent, on D: find the last version that printed it.
    holds = lambda p: comma_state(p, tc) in PRINTED  # noqa: E731
    found, pages = walk_back(tu, ta, t, holds)
    if found is None:
        if pages[-1]['state'] in ('not_yet', 'other_article'):
            held = [p for p in pages if p['state'] in ('printed', 'marker')]
            r['coverage_from'] = held[-1]['from']
            r['versions_read'] = len(held)
            r['explanation'] = ('Every version of the article from %s to D was read, back to the day before '
                                'it existed; none prints the unit.' % held[-1]['from'])
            markers = [p for p in held if comma_state(p, tc) == 'marker']
            if markers:
                r['result'] = 'resolved_at_other_date'
                r['case'] = 'ended_before_coverage'
                r['target_marker_rendition'] = markers[-1]['url']
                r['target_ended_on'] = markers[-1]['from']
            else:
                r['result'] = 'dangling'
        else:
            r['result'] = 'undetermined'
            r['because'] = 'renditions_unread'
            r['explanation'] = 'The walk back stopped after %d versions without one that prints the unit.' % MAX_STEPS
        return r
    idx = pages.index(found)
    after = pages[idx - 1]
    E = day(after['from'])
    r['target_ended_on'] = E.isoformat()
    r['target_last_printed'] = {'from': found['from'], 'to': found['to'], 'url': found['url']}
    if tc:
        comma_state(after, tc)
    r['target_end_marker'] = after.get('comma_marker') or after['marker_text']
    if not r['target_end_marker']:
        d_marker = t.get('comma_marker') or t['marker_text']
        if d_marker:
            r['target_end_marker'] = d_marker
            r['marker_on_d_from'] = t['from']
            r['explanation'] = ('The first version without the unit (from %s) prints neither its text nor a marker; '
                                'the marker appears in the version from %s.' % (after['from'], t['from']))
    r['broken_by_basis'] = 'stated' if r['target_end_marker'] else None
    printed_on_S = None
    if S < day(found['from']):
        ps = read(tu, ta, S, 'target on S')
        printed_on_S = comma_state(ps, tc) in PRINTED
    r['result'] = 'resolved_at_other_date'
    r['case'] = classify(S, E, found['from'], printed_on_S)

    if not r.get('words_in_source_from') or r.get('words_since_limit'):
        return r
    W = day(r['words_in_source_from'])
    printed_on_W = None
    if W < day(found['from']):
        pw = read(tu, ta, W, 'target on the words day')
        printed_on_W = comma_state(pw, tc) in PRINTED
    r['case_at_words_day'] = classify(W, E, found['from'], printed_on_W)
    return r


def resolve_row(row):
    """resolve() with every page read, as one row. fetch.Blocked propagates: the run stops."""
    try:
        try:
            res = resolve(row)
        except fetch.Blocked:
            raise
        except Exception as e:  # a failed read is a row we cannot decide
            res = {'id': row['id'], 'category': row['category'], 'their_class': row['their_class'],
                   'grade': row['grade'], 'pilot': row['pilot'], 'words': row['words'],
                   'result': 'undetermined', 'because': 'read_failed', 'error': repr(e)}
        own = [x['from'] for x in reads
               if x['from'] and (row['target_urn'] + '~art' + row['target_article']) in x['url']]
        if own:
            res['earliest_target_version_read_from'] = min(own)
        if unlocated and 'caveats' in res:
            res['caveats'].append('comma_not_located')
            res['comma_not_located_in'] = sorted(set(unlocated))
        res['reads'] = [x for x in reads]
        return res
    finally:
        reads.clear()
        unlocated.clear()
