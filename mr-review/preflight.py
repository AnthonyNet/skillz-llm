"""Deterministic pre-review checks for a CyberScore MR or branch: zero LLM tokens.

Usage, from anywhere inside the repo:
  python3 -I ~/.claude/skills/mr-review/preflight.py --mr <iid> [--since <head SHA of the previous round>]
  python3 -I ~/.claude/skills/mr-review/preflight.py <base> <head> [--pipeline <id>]

Prints facts for the review packet. Markers: ❌ defect of this change, ⚠️ candidate
the reviewer must judge, ℹ️ info. Reads git and GitLab only; changes nothing but
remote-tracking refs (a fetch when a SHA is missing). Exit 2 on bad input, 1 when git/glab fails.
"""
import argparse
import json
import os
import re
import subprocess
import sys

PROJECT = 681
LOCALES = ('cs', 'en', 'de', 'it', 'pl')
HARD_LOCALES = ('cs', 'en')  # CLAUDE.md: new keys in at least cs + en
# Mirrors ROLE_SUFFIX in scripts/affected-php-tests.sh (rule 4 stems); longer suffixes first.
ROLE_SUFFIX = re.compile(r'(PostProcessor|PutProcessor|PatchProcessor|DeleteProcessor|Processor|Provider'
                         r'|Remove|Save|Repository|Mapper|Request|Response|Guard|Resolver|Service)$')
FE_TEST = re.compile(r'\.test\.tsx?$')
LEFTOVERS = [  # (path predicate, pattern, label) checked on added lines only
    (lambda p: p.startswith('frontend/src/') and not FE_TEST.search(p),
     re.compile(r'console\.(log|debug|info)\(|\bdebugger;'), 'console/debugger'),
    (lambda p: p.startswith('frontend/src/'), re.compile(r'@ts-ignore|@ts-expect-error|eslint-disable'),
     'potlačení TS/eslint'),
    (lambda p: FE_TEST.search(p) or p.startswith('src/tests/'), re.compile(r'\b(it|test|describe)\.only\(|->only\('),
     '.only v testu'),
    (lambda p: p.startswith('src/src/'), re.compile(r'\b(dump|dd|var_dump|print_r)\('), 'dump/dd'),
    # !492 miss: a legacy localStorage entry was migrated on every read, never written back
    (lambda p: p.startswith('frontend/src/') and not FE_TEST.search(p)
     and not re.search(r'TestUtils\.tsx?$|^frontend/src/test/', p),
     re.compile(r'\b(localStorage|sessionStorage)\.(getItem|setItem|removeItem)\b'),
     'uložený stav (změní se formát? převedený záznam se zapíše hned, ne až při další akci uživatele?)'),
    (lambda p: not FE_TEST.search(p) and not p.startswith('src/tests/'),
     re.compile(r'shortcut:.*\b(once|until|gone|drop|remove)\b', re.I),
     'shortcut s podmínkou odstranění (nastane ta podmínka někdy?)'),
]
SIBLING_MIN = 5  # changed files of one kind before untouched siblings of that kind are listed
MAX_LIST = 6


def run(*cmd, check=True):
    """stdout of a command; stderr dropped (glab prints an SSH banner there)."""
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f'preflight: `{" ".join(cmd[:4])}` failed: {r.stderr.strip()[:200]}')
    return r.stdout


def glab(path):
    return json.loads(run('glab', 'api', path))


def show(rev, path):
    """File content at a revision, '' when it does not exist there."""
    return run('git', 'show', f'{rev}:{path}', check=False)


def has_commit(sha):
    return subprocess.run(['git', 'cat-file', '-e', f'{sha}^{{commit}}'], capture_output=True).returncode == 0


def is_ancestor(a, b):
    return subprocess.run(['git', 'merge-base', '--is-ancestor', a, b], capture_output=True).returncode == 0


def short_list(items):
    items = list(items)
    more = f' … +{len(items) - MAX_LIST}' if len(items) > MAX_LIST else ''
    return ', '.join(items[:MAX_LIST]) + more


def flatten(tree, prefix=''):
    if not isinstance(tree, dict):
        return {prefix}
    keys = set()
    for k, v in tree.items():
        keys |= flatten(v, f'{prefix}.{k}' if prefix else str(k))
    return keys


PLURAL = re.compile(r'_(zero|one|two|few|many|other)$')  # i18next plural forms differ per locale


def parse_keys(text, is_json):
    if not text.strip():
        return set()
    try:
        if is_json:
            keys = flatten(json.loads(text))
        else:
            import yaml  # PyYAML; imported lazily so JSON-only runs don't need it
            keys = flatten(yaml.safe_load(text) or {})
    except Exception:  # broken file → nothing to compare; CI's own checks will fail on it
        return set()
    return {PLURAL.sub('', k) for k in keys}


# `#n` / `!n` / GitLab URLs; CI ids ("**pipeline** #10354", "job #5") are cut out first
REF = re.compile(r'(?<![\w/&])([#!])(\d+)\b|/-/(work_items|issues|merge_requests)/(\d+)')
CI_REF = re.compile(r'\b(pipeline|job)\W{0,4}#\d+', re.I)


def refs(*texts):
    issues, mrs = set(), set()
    for text in texts:
        for m in REF.finditer(CI_REF.sub('', text or '')):
            if m.group(1):
                (issues if m.group(1) == '#' else mrs).add(int(m.group(2)))
            else:
                (mrs if m.group(3) == 'merge_requests' else issues).add(int(m.group(4)))
    return issues, mrs


def notes_text(kind, n):
    notes = glab(f'projects/{PROJECT}/{kind}/{n}/notes?per_page=100')
    return [x['body'] for x in notes if not x.get('system')]


def references(iid, mr):
    """Depth 1: issues/MRs named in the MR or in its main issues; the ledger must read them all."""
    main, mrs = refs(mr.get('description'), *notes_text('merge_requests', iid))
    if not main:  # no issue in the description or comments: the branch name (fix/1105-…)
        m = re.match(r'[\w-]+/(\d+)-', mr['source_branch'])
        main = {int(m.group(1))} if m else set()
    second, stray = set(), set()
    for n in sorted(main):
        raw = run('glab', 'api', f'projects/{PROJECT}/issues/{n}', check=False)
        issue = json.loads(raw) if raw.strip() else {}
        if 'iid' not in issue:  # not an issue (a stray number, glab prints the 404 JSON): skip
            stray.add(n)
            continue
        texts = [issue.get('description'), *notes_text('issues', n)]
        i, m = refs(*texts)
        second |= i
        mrs |= m
    main -= stray  # e.g. "**pipeline** success #10479" in a pasted review header
    second -= main
    mrs.discard(int(iid))
    fmt = lambda p, xs: ' '.join(f'{p}{x}' for x in sorted(xs)) or '—'
    print(f"Odkazy: issue {fmt('#', main)} · odkazovaná issues {fmt('#', second)} · MR {fmt('!', mrs)}"
          ' — ledger čte všechny (nadpis, popis, rozhodnutí), bez zkracování')


def mr_context(iid):
    mr = glab(f'projects/{PROJECT}/merge_requests/{iid}')
    base, head = mr['diff_refs']['base_sha'], mr['diff_refs']['head_sha']
    pipeline = (mr.get('head_pipeline') or {}).get('id')
    print(f"MR !{iid} „{mr['title']}“ · {mr['author']['username']} · {mr['source_branch']} → "
          f"{mr['target_branch']} · {base[:9]}..{head[:9]}")
    references(iid, mr)
    # Stacked MR: shares commits beyond base with another open MR into the same target.
    others = glab(f"projects/{PROJECT}/merge_requests?state=opened&per_page=100"
                  f"&target_branch={mr['target_branch']}")
    shared, built_on_us = [], []
    for other in others:
        if other['iid'] == int(iid) or not other.get('sha') or not has_commit(other['sha']):
            continue
        point = run('git', 'merge-base', other['sha'], head).strip()
        if not point or point == base or not is_ancestor(base, point):
            continue
        if point == head:  # the other MR contains all of this one: it is stacked on us
            built_on_us.append(f"!{other['iid']}")
        else:
            shared.append((other['iid'], point))
    if built_on_us:
        print(f"ℹ️ Na tomto MR staví {', '.join(built_on_us)}: změny se propíšou i tam.")
    if shared:
        # The latest shared point is the one no other shared point descends from.
        iid_top, point = next((i, p) for i, p in shared
                              if not any(q != p and is_ancestor(p, q) for _, q in shared))
        own = run('git', 'rev-list', '--count', f'{point}..{head}').strip()
        inherited = run('git', 'rev-list', '--count', f'{base}..{point}').strip()
        print(f'⚠️ Stacked na !{iid_top}: diff proti cíli obsahuje i jeho {inherited} commitů. '
              f'Vlastní delta {point[:9]}..{head[:9]} ({own} commitů); kontroly níže běží na ní, '
              f'review taky (base = {point[:9]}).')
        base = point
    return base, head, pipeline


def pipeline_report(pipeline, head, be_touched, fe_touched):
    manual = {}
    if not pipeline:
        print('❌ Pipeline: žádná, takže lint, typecheck ani testy nikdo neověřil.')
    else:
        p = glab(f'projects/{PROJECT}/pipelines/{pipeline}')
        jobs = glab(f'projects/{PROJECT}/pipelines/{pipeline}/jobs?per_page=100')
        on_head = p['sha'] == head
        mark = '✅' if p['status'] == 'success' and on_head else '❌' if p['status'] == 'failed' else '⚠️'
        print(f"{mark} Pipeline #{pipeline} {p['status']} @ {p['sha'][:9]} "
              f"({'na HEAD' if on_head else 'NE na HEAD, takže výsledek neplatí pro reviewovaný kód'})")
        by_status = {}
        for j in jobs:
            by_status.setdefault(j['status'], []).append(j)
            if j['name'] in ('php-tests-full', 'frontend-checks-full'):
                manual[j['name']] = j['status']
        icons = {'success': '✅', 'failed': '❌', 'manual': '⏸️', 'skipped': '⏭️', 'canceled': '🚫',
                 'running': '▶️', 'pending': '⏳', 'created': '⏳'}
        print('   ' + ' · '.join(f"{icons.get(s, s)} {', '.join(sorted(j['name'] for j in js))}"
                                  for s, js in sorted(by_status.items())))
        for j in by_status.get('failed', [])[:2]:
            trace = re.sub(r'\x1b\[[0-9;]*[A-Za-z]|\r', '', run('glab', 'api', f"projects/{PROJECT}/jobs/{j['id']}/trace", check=False))
            tail = [line for line in trace.splitlines() if line.strip()][-15:]
            print(f"   ❌ {j['name']} — konec logu:")
            for line in tail:
                print(f'      {line[:160]}')
    gaps = []
    if be_touched:
        gaps.append(f"integrační testy (`php-tests-full`: {manual.get('php-tests-full', 'není')})")
    if fe_touched:
        gaps.append(f"plnou Vitest suite (`frontend-checks-full`: {manual.get('frontend-checks-full', 'není')})")
    gaps.append('SAST, licence gate a audit (jen master/tag)')
    print('ℹ️ MR CI nespouští: ' + '; '.join(gaps))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('base', nargs='?')
    ap.add_argument('head', nargs='?')
    ap.add_argument('--mr', type=int)
    ap.add_argument('--pipeline', type=int)
    ap.add_argument('--since', help='head SHA of the previous review round: check only the commits after it')
    args = ap.parse_args()
    os.chdir(run('git', 'rev-parse', '--show-toplevel').strip())
    if args.mr:
        run('git', 'fetch', '-q', 'origin', check=False)
        base, head, pipeline = mr_context(args.mr)
    elif args.base and args.head:
        base, head, pipeline = args.base, args.head, args.pipeline
    else:
        ap.print_usage(sys.stderr)
        sys.exit(2)
    for sha in (base, head):
        if not has_commit(sha):
            run('git', 'fetch', '-q', 'origin', check=False)
            if not has_commit(sha):
                print(f'preflight: unknown commit {sha}', file=sys.stderr)
                sys.exit(2)
    base = run('git', 'rev-parse', base).strip()
    head = run('git', 'rev-parse', head).strip()
    if args.since:
        since = run('git', 'rev-parse', '--verify', '-q', f'{args.since}^{{commit}}', check=False).strip()
        if not since:
            print(f'ℹ️ Kolo 2+: commit {args.since[:9]} z minulého review neznám → review celé větve.')
        elif since == head:
            print(f'ℹ️ Kolo 2+: od {since[:9]} žádné nové commity.')
            return
        elif is_ancestor(since, head) and is_ancestor(base, since):
            n = run('git', 'rev-list', '--count', f'{since}..{head}').strip()
            print(f'ℹ️ Kolo 2+: jen nové commity {since[:9]}..{head[:9]} ({n}); kontroly i review běží na nich.')
            base = since
        else:
            why = ('rebase / force-push' if not is_ancestor(since, head)
                   else 'merge cíle nebo rodičovského MR')  # the review base moved past the old head
            print(f'ℹ️ Kolo 2+: od {since[:9]} {why} → review celé větve {base[:9]}..{head[:9]}.')

    changes = []  # (status letter, path at head)
    for line in run('git', 'diff', '--name-status', '-M', base, head).splitlines():
        parts = line.split('\t')
        changes.append((parts[0][0], parts[-1]))
    paths = [p for s, p in changes if s != 'D']

    # Areas
    def count(pred):
        return sum(1 for _, p in changes if pred(p))
    areas = [
        ('BE kód', count(lambda p: p.startswith('src/src/'))),
        ('BE testy', count(lambda p: p.startswith('src/tests/'))),
        ('migrace', count(lambda p: p.startswith('src/migrations/'))),
        ('překlady BE', count(lambda p: p.startswith('src/translations/'))),
        ('FE kód', count(lambda p: p.startswith('frontend/src/') and not FE_TEST.search(p)
                         and not p.startswith('frontend/src/api/generated/'))),
        ('FE testy', count(lambda p: p.startswith('frontend/') and FE_TEST.search(p))),
        ('generovaný klient', count(lambda p: p.startswith('frontend/src/api/generated/'))),
        ('locales', count(lambda p: p.startswith('frontend/public/locales/'))),
        ('i18n-additions', count(lambda p: p.startswith('frontend/scripts/i18n-additions/'))),
        ('závislosti', count(lambda p: p in ('src/composer.json', 'src/composer.lock',
                                             'frontend/package.json', 'frontend/package-lock.json'))),
        ('CI', count(lambda p: p == '.gitlab-ci.yml' or p.startswith('.gitlab/ci/'))),
        ('docs', count(lambda p: p.startswith('docs/') or p.endswith('README.md'))),
        ('infra', count(lambda p: p.startswith(('conf/', 'deploy/', 'make/', 'docker')) or p == 'Makefile')),
    ]
    stat = run('git', 'diff', '--shortstat', base, head).strip()
    stat_w = run('git', 'diff', '-w', '--shortstat', base, head).strip()
    print(f"Oblasti: {' · '.join(f'{n} {c}' for n, c in areas if c)} — {stat}")
    if stat_w != stat:
        print(f'ℹ️ Bez změn whitespace: {stat_w}; čti `git diff -w`.')
    be_touched = any(c for n, c in areas[:3] if c)
    fe_touched = any(c for n, c in areas[4:6] if c)

    # BE classes vs tests by name (rules 2 + 4 of scripts/affected-php-tests.sh)
    tests_head = run('git', 'ls-tree', '-r', '--name-only', head, '--', 'src/tests/').split()
    changed = set(paths)
    no_test, stale_test = [], []
    for p in paths:
        if not (p.startswith('src/src/') and p.endswith('.php')) or re.search(r'/(Dto|Exception|Enum)/|Interface\.php$|/Kernel\.php$', p):
            continue
        rel = p[len('src/src/'):-len('.php')]
        d, c = rel.rsplit('/', 1) if '/' in rel else ('', rel)
        module = rel.split('/', 1)[0]
        stem = ROLE_SUFFIX.sub('', c) or c
        hits = [t for t in tests_head
                if (t.rsplit('/', 1)[0] == f'src/tests/{d}' and t.rsplit('/', 1)[1].startswith(c))
                or (t.startswith(f'src/tests/Integration/{module}/') and t.rsplit('/', 1)[1].startswith(stem))]
        hits = [t for t in hits if t.endswith('Test.php')]
        if not hits:
            no_test.append(rel)
        elif not changed.intersection(hits):
            stale_test.append(rel)
    if no_test:
        print(f'⚠️ BE třídy bez testu podle jména ({len(no_test)}): {short_list(no_test)}')
    if stale_test:
        print(f'ℹ️ BE třídy, jejichž test se v MR nezměnil ({len(stale_test)}): {short_list(stale_test)}')

    # FE modules vs colocated tests
    fe_files_head = run('git', 'ls-tree', '-r', '--name-only', head, '--', 'frontend/src/').split()
    fe_no_test, fe_stale = [], []
    for p in paths:
        if not re.search(r'\.tsx?$', p) or FE_TEST.search(p) or p.endswith('.d.ts') \
                or not p.startswith('frontend/src/') or p.startswith(('frontend/src/api/generated/', 'frontend/src/test/')):
            continue
        prefix = p.rsplit('.', 1)[0] + '.'
        hits = [t for t in fe_files_head if t.startswith(prefix) and FE_TEST.search(t)]
        name = p[len('frontend/src/'):]
        if not hits:
            fe_no_test.append(name)
        elif not changed.intersection(hits):
            fe_stale.append(name)
    # react-frontend-developer: unit-test hooks, Zod schemas, mappers; components are tested via their page
    fe_logic = [n for n in fe_no_test if re.search(r'^(api|lib)/|/use[A-Z]\w*\.tsx?$|Schemas?\.ts$|[Mm]apper\.ts$', n)]
    fe_ui = [n for n in fe_no_test if n not in fe_logic]
    if fe_logic:
        print(f'⚠️ FE logika bez unit testu ({len(fe_logic)}): {short_list(fe_logic)}')
    if fe_ui:
        print(f'ℹ️ FE komponenty bez colocated testu, test může být na stránce ({len(fe_ui)}): {short_list(fe_ui)}')
    if fe_stale:
        print(f'ℹ️ FE moduly, jejichž colocated test se nezměnil ({len(fe_stale)}): {short_list(fe_stale)}')

    # PHPStan baseline: sum of `count:` over all ignored errors
    if 'src/phpstan-baseline.neon' in changed:
        def baseline_total(rev):
            return sum(int(n) for n in re.findall(r'count:\s*(\d+)', show(rev, 'src/phpstan-baseline.neon')))
        grow = baseline_total(head) - baseline_total(base)
        if grow > 0:
            print(f'❌ phpstan-baseline narostl o {grow} chyb (CLAUDE.md: baseline nikdy potichu nezvětšovat)')
        else:
            print(f'ℹ️ phpstan-baseline změněn ({grow:+d} chyb)')
    if 'CHANGELOG.md' in changed:
        print('❌ CHANGELOG.md ručně upraven (jen `make changelog` při release)')

    # Translation key parity: keys added by this change, per locale
    groups = {}
    for p in paths:
        m = re.match(r'(src/translations/.+)\.(cs|en|de|it|pl)\.ya?ml$', p) \
            or re.match(r'frontend/public/locales/(cs|en|de|it|pl)/(.+\.json)$', p)
        if not m:
            continue
        if p.startswith('src/'):
            ext = p.rsplit('.', 1)[1]
            groups[(m.group(1), ext)] = [f'{m.group(1)}.{lc}.{ext}' for lc in LOCALES]
        else:
            groups[(m.group(2), 'json')] = [f'frontend/public/locales/{lc}/{m.group(2)}' for lc in LOCALES]
    missing_hard, missing_soft, new_total = [], [], 0
    for (name, ext), files in sorted(groups.items()):
        is_json = ext == 'json'
        head_keys = {lc: parse_keys(show(head, f), is_json) for lc, f in zip(LOCALES, files)}
        base_keys = set().union(*(parse_keys(show(base, f), is_json) for f in files))
        new = set().union(*head_keys.values()) - base_keys
        new_total += len(new)
        short = name.rsplit('/', 1)[-1].replace('.json', '')
        for key in sorted(new):
            hard = [lc for lc in HARD_LOCALES if key not in head_keys[lc]]
            soft = [lc for lc in LOCALES if lc not in HARD_LOCALES and key not in head_keys[lc]]
            if hard:
                missing_hard.append(f"{short}:{key} ({'/'.join(hard)})")
            if soft:
                missing_soft.append(f"{short}:{key} ({'/'.join(soft)})")
    if groups:
        mark = '❌' if missing_hard else '✅'
        print(f'{mark} Překlady: {new_total} nových klíčů v {len(groups)} souborech'
              + (f'; chybí cs/en: {short_list(missing_hard)}' if missing_hard else '; cs + en kompletní'))
        if missing_soft:
            print(f'ℹ️ Chybí de/it/pl ({len(missing_soft)}): {short_list(missing_soft)}')

    # Migrations: down() keeps its rollback SQL, minus the stray CREATE SCHEMA public line
    for s, p in changes:
        if s == 'A' and re.match(r'src/migrations/Version\d+\.php$', p):
            body = show(head, p)
            down = body.split('function down(', 1)[1] if 'function down(' in body else ''
            down = down.split('public function', 1)[0]
            name = p.rsplit('/', 1)[1]
            if not down:
                print(f'⚠️ {name}: chybí down()')
            elif 'CREATE SCHEMA public' in down:
                print(f'❌ {name}: down() obsahuje `CREATE SCHEMA public` (smazat jen tento řádek)')
            elif 'addSql(' not in down and 'throw' not in down:
                print(f'⚠️ {name}: down() bez rollback SQL')

    # New dependencies (the licence gate runs only on master/tags)
    for path, prod, dev in (('src/composer.json', 'require', 'require-dev'),
                            ('frontend/package.json', 'dependencies', 'devDependencies')):
        if path not in changed:
            continue
        def section(rev, key):
            try:
                return set((json.loads(show(rev, path) or '{}').get(key) or {}).keys())
            except ValueError:
                return set()
        added_prod = sorted(section(head, prod) - section(base, prod))
        added_dev = sorted(section(head, dev) - section(base, dev))
        if added_prod:
            print(f'⚠️ Nová distribuovaná závislost ({path}): {short_list(added_prod)}. Licence gate běží až '
                  f'na masteru, ověř `conf/licenses/allowlist.json`.')
        if added_dev:
            print(f'ℹ️ Nová dev závislost ({path}): {short_list(added_dev)}')

    # Leftovers on added lines
    hits = {}
    current, line_no = None, 0
    for line in run('git', 'diff', '-U0', base, head, '--', 'frontend/src', 'src/src', 'src/tests').splitlines():
        if line.startswith('+++ '):
            current = line[6:] if line.startswith('+++ b/') else None
        elif line.startswith('@@'):
            line_no = int(re.search(r'\+(\d+)', line).group(1))
        elif line.startswith('+') and current:
            for pred, pattern, label in LEFTOVERS:
                if pred(current) and pattern.search(line):
                    hits.setdefault(label, []).append(f'{current}:{line_no}')
            line_no += 1
    for label, where in hits.items():
        print(f'⚠️ {label} v přidaných řádcích ({len(where)}): {short_list(where)}')

    # !492 miss: "every detail page" requirement, the one page the MR never touched went unreviewed.
    # A change that touches many files of one kind (…DetailPage.tsx, …Provider.php) lists the
    # siblings it left untouched: the reviewer checks each against the requirement.
    def kind(path):
        name = path.rsplit('/', 1)[-1]
        m = re.match(r'(?:[A-Z][a-z0-9]*)+?((?:[A-Z][a-z0-9]+){1,2})\.(tsx|php)$', name)
        if not m or FE_TEST.search(path) or not path.startswith(('frontend/src/pages/', 'src/src/')):
            return None
        word = m.group(1) if m.group(2) == 'tsx' else re.findall(r'[A-Z][a-z0-9]+', m.group(1))[-1]
        return (path.split('/', 1)[0], word, m.group(2))
    groups = {}
    for p in paths:
        if (k := kind(p)):
            groups.setdefault(k, set()).add(p)
    all_head = run('git', 'ls-tree', '-r', '--name-only', head, '--', 'frontend/src/pages/', 'src/src/').split()
    for k, touched in sorted(groups.items()):
        siblings = {f for f in all_head if kind(f) == k} - touched
        if len(touched) >= SIBLING_MIN and siblings and len(siblings) <= len(touched):
            names = sorted(f.rsplit('/', 1)[-1] for f in siblings)
            print(f'⚠️ Změněno {len(touched)} souborů *{k[1]}.{k[2]}, beze změny zůstalo {len(siblings)}: '
                  f'{", ".join(names) if len(names) <= 15 else short_list(names)} — týká se jich požadavek „všude“? (zobrazení jen za podmínkou se nepočítá)')

    gen = [p for _, p in changes if p.startswith('frontend/src/api/generated/')]
    if gen and not any(p.startswith('src/src/') for _, p in changes):
        print(f'⚠️ Generovaný klient změněn ({len(gen)} souborů) bez změny BE: přegenerováno proti jiné '
              f'spec, nebo ruční úprava? (CI `drift:orval`)')

    pipeline_report(pipeline, head, be_touched, fe_touched)


if __name__ == '__main__':
    main()
