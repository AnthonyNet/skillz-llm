"""Measure token usage of past /mr-review runs from Claude Code transcripts.

Usage: python3 -I mr_review_cost.py <project transcript dir>
Window of one run = from the mr-review invocation to the next real user prompt
(task-notifications and tool results stay inside the window).
Cost unit = input-token equivalents: in*1 + cache_write_5m*1.25 + cache_write_1h*2
+ cache_read*0.1 + out*5 (relative Opus pricing).
"""
import glob
import json
import os
import re
import sys

root = sys.argv[1]


def usage_cost(u):
    cc = u.get('cache_creation') or {}
    c5 = cc.get('ephemeral_5m_input_tokens')
    c1 = cc.get('ephemeral_1h_input_tokens')
    cw = u.get('cache_creation_input_tokens', 0) or 0
    if c5 is None and c1 is None:
        c5, c1 = cw, 0
    c5 = c5 or 0
    c1 = c1 or 0
    return (u.get('input_tokens', 0) or 0) * 1 + c5 * 1.25 + c1 * 2 \
        + (u.get('cache_read_input_tokens', 0) or 0) * 0.1 + (u.get('output_tokens', 0) or 0) * 5


def load(path):
    rows = []
    with open(path, errors='replace') as fh:
        for line in fh:
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    return rows


def assistant_usage(rows, t0=None, t1=None):
    """Deduped per message.id: (calls, output tokens, cost units, max context)."""
    seen = {}
    for o in rows:
        if o.get('type') != 'assistant':
            continue
        ts = o.get('timestamp', '')
        if t0 and ts < t0:
            continue
        if t1 and ts >= t1:
            continue
        m = o.get('message') or {}
        u = m.get('usage')
        if not u:
            continue
        mid = m.get('id') or o.get('uuid')
        prev = seen.get(mid)
        if prev is None or (u.get('output_tokens', 0) or 0) >= (prev.get('output_tokens', 0) or 0):
            seen[mid] = u
    out = sum((u.get('output_tokens', 0) or 0) for u in seen.values())
    cost = sum(usage_cost(u) for u in seen.values())
    ctx = max([(u.get('input_tokens', 0) or 0) + (u.get('cache_read_input_tokens', 0) or 0)
               + (u.get('cache_creation_input_tokens', 0) or 0) for u in seen.values()] or [0])
    return len(seen), out, cost, ctx


def user_text(o):
    c = (o.get('message') or {}).get('content')
    if isinstance(c, list):
        return ' '.join(b.get('text', '') for b in c if isinstance(b, dict))
    return c or ''


def is_real_prompt(o):
    if o.get('type') != 'user' or o.get('isMeta') or o.get('isSidechain'):
        return False
    c = (o.get('message') or {}).get('content')
    if isinstance(c, list) and any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in c):
        return False
    t = user_text(o).lstrip()
    if t.startswith('<task-notification') or t.startswith('<local-command') \
            or t.startswith('<system-reminder') or t.startswith('Base directory for this skill'):
        return False
    if '<command-name>/mr-review' in t:
        return True
    if t.startswith('<command-'):
        return False
    return bool(t)


runs = []
for path in sorted(glob.glob(os.path.join(root, '*.jsonl'))):
    rows = load(path)
    starts = []
    for o in rows:
        if o.get('isSidechain'):
            continue
        if o.get('type') == 'assistant':
            for c in (o.get('message') or {}).get('content', []) or []:
                if isinstance(c, dict) and c.get('type') == 'tool_use' and c.get('name') == 'Skill' \
                        and (c.get('input') or {}).get('skill') == 'mr-review':
                    starts.append((o['timestamp'], (c['input'].get('args') or '')))
        elif is_real_prompt(o) and '<command-name>/mr-review</command-name>' in user_text(o):
            # a typed /mr-review expands in place, without a Skill tool call
            m = re.search(r'<command-args>(.*?)</command-args>', user_text(o), re.S)
            starts.append((o['timestamp'], m.group(1).strip() if m else ''))
    if not starts:
        continue
    prompts = sorted(o['timestamp'] for o in rows if is_real_prompt(o))
    kept = []
    for t0, args in sorted(starts):
        # same user turn as the previous start (typed command + a Skill call) → one run
        if kept and not any(kept[-1][0] < p <= t0 for p in prompts):
            continue
        kept.append((t0, args))
    starts = kept
    sess = os.path.basename(path)[:-6]
    sub_dir = os.path.join(root, sess, 'subagents')
    subs = []
    for sp in glob.glob(os.path.join(sub_dir, 'agent-*.jsonl')):
        srows = load(sp)
        ts = [o.get('timestamp') for o in srows if o.get('timestamp')]
        if not ts:
            continue
        meta = {}
        mp = sp[:-6] + '.meta.json'
        if os.path.exists(mp):
            try:
                meta = json.load(open(mp))
            except ValueError:
                pass
        subs.append((min(ts), meta, srows))
    for i, (t0, args) in enumerate(starts):
        later = [p for p in prompts if p > t0]
        t1 = later[0] if later else '9999'
        if i + 1 < len(starts) and starts[i + 1][0] < t1:
            t1 = starts[i + 1][0]
        calls, out, cost, ctx = assistant_usage(rows, t0, t1)
        # code-review args + agent launches inside the window
        cr_args, agents = [], []
        for o in rows:
            if o.get('type') != 'assistant' or not (t0 <= o.get('timestamp', '') < t1):
                continue
            for c in (o.get('message') or {}).get('content', []) or []:
                if isinstance(c, dict) and c.get('type') == 'tool_use':
                    if c.get('name') == 'Skill' and (c.get('input') or {}).get('skill') == 'code-review':
                        cr_args.append((c['input'].get('args') or '')[:60])
                    if c.get('name') == 'Agent':
                        agents.append(((c.get('input') or {}).get('description') or '')[:50])
        sub_stats = []
        for st, meta, srows in subs:
            if t0 <= st < t1:
                sc, so, scost, sctx = assistant_usage(srows)
                sub_stats.append((meta.get('description') or meta.get('agentType') or '?', sc, so, scost, sctx))
        runs.append((sess[:8], t0[:16], args[:70], calls, out, cost, ctx, cr_args, sub_stats))

grand = 0
for sess, t0, args, calls, out, cost, ctx, cr_args, sub_stats in runs:
    sub_cost = sum(s[3] for s in sub_stats)
    sub_out = sum(s[2] for s in sub_stats)
    total = cost + sub_cost
    grand += total
    print(f'\n## {t0} {sess} args="{args}"')
    print(f'   main: {calls} calls, out {out:,} tok, cost {cost/1e3:,.0f}k, max ctx {ctx/1e3:,.0f}k')
    for a in cr_args:
        print(f'   code-review args: "{a}"')
    for d, sc, so, scost, sctx in sorted(sub_stats, key=lambda s: -s[3]):
        print(f'   sub: {d[:45]:45s} {sc:3d} calls, out {so:7,}, cost {scost/1e3:7,.0f}k, max ctx {sctx/1e3:5,.0f}k')
    print(f'   TOTAL cost {total/1e3:,.0f}k  (main {cost/max(total,1):.0%}, subagents {sub_cost/max(total,1):.0%}; out main {out:,} / sub {sub_out:,})')
print(f'\nruns: {len(runs)}, grand total cost {grand/1e6:,.2f}M input-token equivalents')
