---
name: mr-review
description: Use when the user gives a CyberScore GitLab merge request (URL, !iid) or a branch and asks to analyze the MR, its comments or issue, review it (code review, domain FE/BE review or both) or compare reviews. Invoked as /mr-review <MR|branch> [low|medium|high|xhigh|max] [cr|sp|both] [fe|be] [pt] [test] [mbt]; MR alone → asks for the options.
---

# mr-review

Read MR + comments + issue → run the level's reviewers in parallel → print one copyable Czech markdown report. The level drives the whole run: reviewers, ledger, verification, output length.

## Arguments

| Arg | Meaning |
|---|---|
| `<MR>` | `…/merge_requests/<iid>`, `!<iid>`, `<iid>`, or a branch (no MR → skip the MR/comment steps) |
| level | `low` / `medium` / `high` / `xhigh` / `max`, default `high` — the profile below |
| `cr` / `sp` / `both` | override the profile's reviewers: `code-review` / domain reviewer(s) / both; the rest stays per level |
| `fe` / `be` | review one half: diff `-- frontend/` or `-- src/`, that checklist and domain reviewer only; Nepokryto names the other half |
| `test` | append `## 🧪 Jak ručně otestovat` (numbered browser steps, URL, data to prepare). Every URL is a full SPA URL with the locale prefix (`https://react.php.local/cs/<segment>/<uuid>` — without `/cs/` the SPA bounces to the welcome page, which looks like a logout); records are real uuids from the local DB; a page with no local data says what to seed instead of a placeholder URL |
| `mbt` | implies `test`; after the report, invoke Skill `manual-browser-test` with that section as the scenario (prepares the browser and hands over one checkpoint) |
| `pt` | add a `ponytail-review` reviewer (partial file `-pt.md`): `general-purpose` Agent in the background, prompt = "Invoke Skill `ponytail:ponytail-review` on `<base>..<head>`, write in Czech, tag [test]/[kód]/[?], cite lines at HEAD" + the brief |

**Interactive mode.** Only `<MR>` given, nothing else → do a quick probe first, then ask one `AskUserQuestion` call (Czech labels, every option with a description), then run as if those args were typed.
- **Probe** (seconds, before step 1; a branch argument runs the step-1 epic check first): `glab mr view <iid> -F json 2>/dev/null | jq -r '"\(.title)|\(.source_branch)|\(.target_branch)"'`, `git fetch origin <source> <target> 2>/dev/null`, `git diff --name-only origin/<target>...origin/<source>` → file count and halves (`frontend/` = FE, `src/` = BE, the rest ignored); `cat ~/.claude/mr-reviews/<iid or branch>.md 2>/dev/null` → the last round and its head SHA, then `git rev-list --count <that SHA>..origin/<source>` (SHA gone after a rebase → „po rebase“). Every question text starts with the context line, e.g. „!512 Odkazy na hrozby v nové záložce (#1099), 9 souborů, jen FE —“, in round 2+ „!537 … (#1150), 54 souborů, FE — 2. kolo, od minula +12 commitů —“.
- **Recommended level** (from the probe, its reason in that option's description): round 2+ → `medium` („delta od minulého kola přes `--since`“); else a migration, `security.yaml`, `*Voter*` or a permission/grant file in the diff → `xhigh` („mění migrace / oprávnění“); else ≤ 3 files → `medium`; else `high`. The recommended option goes first.
- **Questions:**
  1. *Úroveň* (single), descriptions = depth and relative cost: `high` „code-review + doménový reviewer, ověření 🔴/🟠, Srovnání“ / `low` „1 průchod, max 4 nálezy, bez ověření — nejlevnější“ / `medium` „code-review, plný ledger, ověření 🔴/🟠“ / `xhigh` „doménový reviewer za FE i BE, padající testy k 🔴/🟠 — výrazně dražší; nejhlubší `max` zadej přes Jiné“; `max` via Other. Relative cost words only — once `python3 -I cost.py` reports ≥ 5 runs per level, add its median per level („~X USD“) to each description.
  2. *Rozsah* (single) — **only when both halves are touched**: celé MR (Recommended) / jen frontend (`fe`) / jen backend (`be`). One half only → no question, use that half's arg, say so in the header.
  3. *Revieweři* (single): „Výchozí pro úroveň (Recommended)“ with the default named in its description (e.g. „high → code-review + doménový“) / jen code-review (`cr`) / jen doménový reviewer (`sp`) / oba (`both`).
  4. *Doplňky* (multi, nothing ticked = none): ponytail-review (`pt`) / „Návod k ručnímu otestování“ (`test`; description „na konec očíslované kroky do prohlížeče: URL s /cs/, uuid z lokální DB, co má být vidět“) / „Po review připravit ruční test v prohlížeči“ (`mbt`; description „spustí manual-browser-test podle návodu“) — `test` and `mbt` only when FE is touched, `test` labelled „(Recommended)“; BE-only → `pt` alone, so ask it as a single yes/no or skip the question.
Any arg besides `<MR>` → no questions, defaults for the rest.

## Profiles

| Level | Reviewers | Ledger | Verification | Output |
|---|---|---|---|---|
| `low` | `code-review low` (1 pass, ≤4) | light | none: reviewer findings print as `[?]` | compact |
| `medium` | `code-review medium` (= high recipe) | full | spot-check 🔴/🟠 | full report |
| `high` | `code-review high` + one domain reviewer, checklists of all touched areas | full | spot-check 🔴/🟠 | Srovnání |
| `xhigh` | `code-review xhigh` + one domain reviewer per touched area (FE, BE) | full | spot-check + failing tests for 🔴/🟠 where feasible | Srovnání |
| `max` | as `xhigh` with `code-review max` + one refuter per 🔴 | full | as `xhigh` + refuters | Srovnání + offer the manual full-suite jobs |

`xhigh`/`max`: read `xhigh-max.md` (this directory) before step 2. `sp`/`both` at `low`/`medium` = one domain reviewer. One reviewer → print its report; more → partial reports go to files and only the merged Srovnání is printed. Formats: `review-format.md` (`low` → § Kompaktní, merged → § Srovnání).

## Steps

1. **Context.** Append `2>/dev/null` to every `glab` / `git fetch` (SSH banner on stderr). Shell vars don't survive between Bash calls — compute SHAs in the call that uses them.
   - **Branch argument → open MRs into it first:** `glab mr list --target-branch <branch> 2>/dev/null`. Any listed (an epic branch) → stop before any other step, list them (`!iid title ← source`) and ask which one to review; review the branch itself only when the user says so (its MR into master does not exist yet). A branch that is itself the source of an open MR → use that MR's iid instead.
   - **Round 2+ first:** `cat ~/.claude/mr-reviews/<iid or branch>.md 2>/dev/null` (branch: `/` → `-`, e.g. `feat-627-table-text-level.md`). A state file → read `rounds.md` (this directory) now, before the preflight, and follow it; an earlier review found later in the comments or the MR description → read it then.
   - **Round number** `<n>`, fixed here and used by every report title (`# <n>. kolo Code review …`, review-format.md) and the state file: the state's round + 1; no state → 1 + the earlier review rounds in the comments and the description (none → 1).
   - **Preflight:** `python3 -I ~/.claude/skills/mr-review/preflight.py --mr <iid>`, at `low`/`medium` in round 2+ with `--since <the state's head SHA>` (branch without MR: `… preflight.py $(git merge-base origin/master origin/<branch>) origin/<branch>`). Its base..head is the review range (stacked MR → its delta, say so in the header); its lines are facts reviewers don't re-derive.
   - `glab mr view <iid> -F json 2>/dev/null | jq -c '{state, labels, milestone: .milestone.title, reviewers: [.reviewers[]?.username]}'` (never the full JSON); `git log --format='%h %cI %s' <base>..<head>`.
   - **Light ledger (`low`):** the description (`glab mr view <iid>`) + the newest review thread: `glab api "projects/681/merge_requests/<iid>/discussions?per_page=100" 2>/dev/null | jq -r --arg a <MR author> '[.[] | select(.notes[0].system | not) | select(.notes[0].author.username != $a) | select((.notes[0].body | length) > 400)] | last | .notes[]? | "--- \(.author.username) \(.created_at)\n\(.body)"'`. Requirements = the description.
   - **Full ledger (`medium`+):** `glab mr view <iid> --comments`; the issue (`/work_items/<n>` or `#<n>` in the description, else from the branch name) via `glab issue view <n> --comments`, its child issues if it is an epic, then every issue and MR on the preflight `Odkazy:` line (depth 1: named in the MR, its comments or its main issues) via `glab issue view <n> --comments` / `glab mr view <n> --comments`, read whole — never cut with `head` — keeping only what decides scope (D/R items, requirements, overlaps); an unread ref goes to Nepokryto; memories naming the MR or issue. Requirements = *Očekávané chování* / acceptance criteria / the *Chci:* list + scope changes agreed in comments. Description still the empty template → the author's first substantial comment. Labels/milestone from the MR, else the issue (say which).
   - Build the lists, each item with its source (`MR komentář <datum>`, `popis MR`, `#<n> Rozhodnuto`, …):
     - **The MR description counts as a comment:** search it with the same phrases as the comments, at every level — a pasted review (a `# Code review` / `# Srovnání review` heading — optionally after `<n>. kolo ` — or numbered 🔴/🟠/❓/🟡/⚪ findings) is an earlier round (→ `rounds.md`), „opraveno“ / ✅ next to a finding is a P item, the D/R phrases below are D/R items.
     - **P/B** (earlier rounds only): per `rounds.md`.
     - **D — mimo rozsah:** „Mimo rozsah“, „follow-up“, „patří do #n“, „odloženo“, „vědomě přijato“, „nehlásí se“, an author reply „nech“ / „issue #n“ to a finding, topics of referenced issues labelled `Waiting for info`; each names its target issue or reason.
       MR target ≠ `master` and `~/.claude/mr-reviews/<target branch, / → ->.md` exists → each of its `Nálezy` is a D item „nahlášeno na epic větvi (<state file>)“: code in the target branch, not in this diff. A finding in this MR whose root cause is one of them names it („příčina: epic 🟠1“) instead of re-reporting it.
     - **R — rozhodnuto:** „Rozhodnuto …“, struck-through or „Zrušeno“ requirements (`~~…~~`, „není potřeba“), accepted answers to ❓. A withdrawn requirement is not a requirement; a B item matching D/R is ⏸ (with its target), never ❌.
   - **Checklists** (this directory) by the preflight `Oblasti` line: BE (BE kód, BE testy, migrace, překlady BE) → `checklist-be.md`; FE (FE kód, FE testy, generovaný klient, locales, i18n-additions) → `checklist-fe.md`.
   - **Packet + worktree:** write `~/.claude/mr-reviews/<iid or branch>/<short SHA>-packet.md` (round `<n>`, preflight output, commits, requirements amended by R, D/R and P/B with sources, checklist paths), then `cat ~/.claude/skills/mr-review/review-rules.md >> <packet>`. `git worktree add --detach <scratchpad>/review-<short SHA> <head> 2>/dev/null` (reuse an existing one).
2. **Launch every reviewer in one message**, in the background, each with this **brief:** "Read `<packet>` first — requirements, D/R, P/B, review rules, preflight and pipeline are there; don't call `glab`. Review `<base>..<head>` only, not against master. Code at HEAD is in `<worktree>`: Read and Grep there; `git` only for history and `git diff -w <base>..<head>`. Answer the questions of `<checklist paths>` for the changed files; a finding that matches an item names it. The pipeline is green on HEAD → don't rerun lint, typecheck, affected tests, build, phpstan, cs-fixer or unit tests; run a check only to make a finding `[test]`." Drop the pipeline sentence when it didn't run on HEAD or failed.
   - **`code-review`:** Skill `code-review` (the built-in one, not `code-review:code-review`; it forks in the background), args `<level> --max-findings default origin/<branch>` — level **first** and `--max-findings` on every run (both are sticky; after the target the level is swallowed) — then the brief and "Output format: ~/.claude/skills/mr-review/review-format.md (§ Kompaktní at `low`). Cite file lines at HEAD. Verify the P/B items from the packet."
   - **Domain reviewer:** `general-purpose` Agent, `run_in_background: true`, `effort: <level>`; prompt = the superpowers template (newest `~/.claude/plugins/cache/*/superpowers/*/skills/requesting-code-review/code-reviewer.md`) with `[DESCRIPTION]` = description + commits, `[PLAN_OR_REQUIREMENTS]` = "in the packet", `[BASE_SHA]`/`[HEAD_SHA]` = the range; then "You review as a senior CyberScore <Symfony / React / Symfony and React> engineer; the checklist is your rubric — project rules first, generic advice only where no item applies. Write in Czech, tag [test]/[kód]/[?], cite lines at HEAD, verify the P/B list." + the brief. Pipeline missing or red on HEAD → add "Run the FE checks in the worktree (`npm ci`, `npx eslint`, `npx tsc --noEmit`, `npx vitest run <touched dirs>`); for BE say tests weren't run."
3. **While waiting**, print `## Analýza MR !<iid>`: state/labels/milestone/reviewers, the preflight output verbatim, what the MR does, one bullet per comment thread, commits since the last review, the D/R ledger (one line per item with its source) — the user corrects it before the results arrive. `low`: preflight output and ledger only.
4. **Each result, as it arrives:**
   - A finding about a D/R topic → one line in `🧭 Rozhodnuto / mimo rozsah` with its source — unless the code contradicts an R decision.
   - `medium`+: spot-check every 🔴/🟠 at the reviewed SHA (`git show origin/<branch>:<path> | sed -n '<a>,<b>p'`, never the local working tree); fix or flag wrong lines; for a proposed fix grep the readers of the value it changes (`git grep -n <symbol> origin/<branch>`) — a missed side effect goes to **Oprava** or makes the finding ❓. `low`: no check, every reviewer finding is `[?]`.
   - Preflight ❌ lines (missing cs/en key, grown baseline, `CREATE SCHEMA public` in `down()`, leftovers) are numbered findings `[kód]`; ⚠️ ones only once a reviewer or you confirm them; „MR CI nespouští“ → Nepokryto.
   - `code-review` reports another level than requested → header `**úroveň** <reported> (vyžádáno <requested>)`.
   - One reviewer: print its report in one four-backtick fence (the user pastes it into GitLab) and save the same text to `~/.claude/mr-reviews/<iid or branch>/<short SHA>-report.md`. More: write each to `~/.claude/mr-reviews/<iid or branch>/<short SHA>-<cr|sp|fe|be>.md` (exists → `-2`, `-3`, …) and print only `<cr|sp|fe|be> hotovo: N 🔴 · N 🟠 · N ❓ · N 🟡 · N ⚪ → <path>`.
5. **More than one reviewer:** print the merged report in a four-backtick fence and save it as `<short SHA>-report.md` next to the partials: header + verdict, Shoda, `Kdo co našel`, every deduplicated finding with **Oprava / Proč / Rozhodnout** (check fix snippets against the reviewed SHA), `✅ Před merge` ordered by recommendation, Nepokryto.
6. **Finish:** `git worktree remove --force <worktree>`. Overwrite the state file `~/.claude/mr-reviews/<iid or branch>.md` — R<n> = the round number from step 1, every numbered finding as printed:
   ```markdown
   # !<iid> <title> — stav review
   R<n> · head <the head SHA: right side of the preflight's base..head> · <`date -u +%FT%TZ`> · <level> · issue #<n> · packet <path> · report <path>
   ## D/R
   - D1 <topic> — <source>
   ## P/B po R<n>
   - B1 <finding> (R<k>) — ✅ / ⚠️ / ❌ / ⏸
   ## Nálezy R<n>
   - 🟠1 `file:line` — <claim> → <fix in one line> `[kód]`
   ```
   Then one line `Stav: <state file>, report: <report file> — teď můžeš dát /clear.` and the usual practical tip. `mbt` → instead of the /clear line, check out the MR head in the user's dev worktree only with a clean tree (else ask), then invoke Skill `manual-browser-test` with the `🧪 Jak ručně otestovat` section as the scenario. Never post to GitLab unless the user says so (`glab mr note <iid> -m "$(cat file)"`).

## Common mistakes

- `code-review` level after the target (`origin/<branch> high`) — it silently reran at the previous level (!438, !440).
- Diffing against `git merge-base origin/master`: an MR into an epic branch, or stacked on another MR (!484 on !483), pulls in commits reviewed elsewhere.
- Reviewing the epic branch when the task is its child MRs (#627: `feat/627-table-text-level` reviewed instead of !483–!500) — the branch-argument check in step 1 lists them first.
- Subagent output with only a title, JSON or a table row — expand it to **Oprava** + **Proč** in readable sentences before printing.
- zsh: `"$R:path"` applies the `:p`/`:f` history modifier — write `"${R}:path"`.
- Re-reporting a topic moved to a follow-up, or a withdrawn requirement (!475: 17 findings in six rounds circled one withdrawn rule — now #1098).

## Misses

A bug the review missed and someone else found → one entry in `dev/misses.md` (MR, reviewed SHA, the bug, who found it, why we missed it, fix class). Prefer a deterministic `preflight.py` check over a new prompt rule; replay the entry's SHA after the change (`preflight.py <base> <sha>`, or `dev/fresh-run.sh`) and keep the change only if it now catches the bug. `dev/` is for developing the skill: a review never reads `dev/misses.md` (it holds the answers a replay is testing).

## Cost check

`python3 -I ~/.claude/skills/mr-review/cost.py ~/.claude/projects/<your CyberScore project dir, e.g. -home-<user>-www-cyberscore>` — tokens of every past run (main thread + subagents, input-token equivalents).
