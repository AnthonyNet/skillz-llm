# Review output format (Czech markdown)

Single source for code-review results. Omit empty sections; numbering is global across tiers.

**Title:** every report — single, compact, merged and each partial (`-cr`/`-sp`/`-pt`/`-fe`/`-be`) — starts with the round number from the packet: `# <n>. kolo Code review — …`, first review `# 1. kolo …`. Never drop it, never write it only in the verdict line.

```markdown
# <n>. kolo Code review — !<iid> <MR title>

> **<✅ Lze mergovat / ❌ Zatím nemergovat>** — <N oprav do větve (autor)>, <N rozhodnutí (zadavatel)> · `<short SHA>` · pipeline <✅/❌/⏳> #<id> · <reported level> (vyžádáno <requested> — only when they differ)

| # | | Nález | Když se neopraví | Riziko opravy |
|---|---|---|---|---|
| 1 | 🟠 | <claim in a few words> | <effect in a few words> | 🟢 / 🟠 / 🔴 / — |
| 4–6 | ⚪ | <grouped cleanup> | nic | — |

_Ověření: 🧪 test / probe · 🔎 dohledáno v kódu · 💭 hypotéza_

## ✅ Ověřené opravy z předchozího review
| # | Tvrzení (kolo) | Stav |
|---|---|---|
| P1 | <author "opraveno" claim> (R2) | ✅ platí / ⚠️ napůl — viz <n> / ❌ neplatí — viz <n> |
| B1 | <reviewer finding the author didn't claim> (R1) | ✅ opraveno / ⏸ odloženo do follow-upu / ❌ stále platí — viz <n> |

## 🧭 Rozhodnuto / mimo rozsah (nehlášeno)
- **<téma>** — <kde rozhodnuto: MR komentář <datum> / #<n> Rozhodnuto / issue #<n>>; <reviewer narazil na: one line, or „—“>

## 🔴 Opravit před merge
### 🔴1 <one-sentence claim in plain words>
[`📍 <file name>:<line>`](https://git.f13cybertech.com/f13-apps/cyberscore/-/blob/<short SHA>/<path>#L<line>) · `<🧪 test | 🔎 ověřeno v kódu | 💭 hypotéza>` · `👥 <who is affected>`

**Oprava:** <1–2 short sentences in plain words: what to change and where>
```diff
- <removed line>
+ <added line>
```
**Proč:** <what goes wrong, plain words first; **Scénář:** steps → wrong result, max 3 sentences; say if it's pre-existing / not a regression>

**Když se neopraví:** **<🟢 Drobné / 🟠 Obtěžující / 🔴 Vážné> — <user's situation in a few words>.** <one sentence of production impact>

**Riziko opravy:** <only when the proposed fix itself carries a risk; omit otherwise>
- **🟢 Drobné — <user action, e.g. „stačí zapnout sloupec“ / „stačí refresh“>:** <who, how likely, guard>
- **🟠 Obtěžující — <manual workaround / support needed>:** <…>
- **🔴 Vážné — <data loss, broken feature, no workaround>:** <…>

**Hotovo, když:**
- [ ] test: <test name or the case it asserts>
- [ ] ručně: <one manual check a tester can do>

**Rozhodnout:** <only when the fix is a trade-off or scope call: the question, options (a)/(b)/(c) as bullets, and **Doporučuji …** with a one-line reason>

## 🟠 Doporučeno do této větve
(same shape as 🔴)

## ❓ K rozhodnutí
### ❓n <title>
<📍 metadata line>

**Proč:** <spec/requirement mismatch or open thread>
**Rozhodnout:** <question, options as bullets, **Doporučuji …**; a ready-to-paste MR reply as a `>` quote when the answer is a comment>

## 🟡 Follow-up issue (pre-existing, jen zviditelněné)
(same shape as 🔴; **Rozhodnout:** issue vs. this MR, with a recommendation)

## ⚪ Úklid (nebrání merge)
(📍 line + **Oprava** + **Proč**; Když se neopraví / Hotovo, když may be dropped)

<sub>Připomínky z code review pečlivě zvaž a provedené změny otestuj včetně dopadu na související funkce. Do komentáře stručně uveď, co a jak bylo ověřeno.</sub>

## ✅ Před merge
- [ ] **<emoji+n>** <action in a few words> — <autor / zadavatel>

## 🔍 Nepokryto
- <what was not checked: tests not run, browser, translations, files outside diff>

_Odpověz po číslech, např. „oprav 1–2, ❓3 b, 4–6 nechat“._
```

Rules:
- **Když se neopraví** grades the production impact of skipping the finding with the same 🟢/🟠/🔴 scale as Riziko opravy. If it comes out 🟢 for a 🔴/🟠 finding, reconsider the tier and say why it stays.
- **Hotovo, když** lists concrete checks as `- [ ]` (test name/case, one manual step); the checklists tick in GitLab.
- The 📍 link points at the reviewed **SHA**, never the branch, so it stays on the line the reviewer read.
- No time / effort estimates.
- Keep code lines in ```diff/```ts blocks under ~80 characters (break long expressions over lines) — terminal copy wraps and truncates long lines and corrupts the fences. When the user wants to paste a review, also save it to a `.md` file and give the absolute path.
- Every finding in every tier has **Oprava** first, then **Proč** under it; ❓ has **Rozhodnout** instead of **Oprava**.
- **Riziko opravy:** weigh every proposed fix for side effects — other readers of the changed value, stored data/migrations, behaviour users will notice, tests that only pass by accident. Write the line only when a real risk exists; never pad it with „žádné“. Each risk is graded 🟢 Drobné (cosmetic or one click/refresh by the user) · 🟠 Obtěžující (manual workaround, user must re-do something, support ticket likely) · 🔴 Vážné (data loss, feature broken, no workaround); the tag is bold and names the user's action in a few words, so the severity reads at a glance.
- **Human readable, always:** the reader must get each finding in one read without opening the code. Short sentences, one idea each; split a long point into separate sentences or a short bullet list; identifiers and `file:line` support the sentence, never replace it. No wall-of-text paragraphs, no chains of semicolons and arrows. A title line alone, or a table row with ✓/✗, is never enough.
- **Rozhodnout** always ends with an explicit **Doporučuji …**; with no recommendation, say what information would decide it.
- **Author note, every output:** the `<sub>Připomínky z code review…</sub>` line goes verbatim right under the last ⚪ Úklid finding, in every report (full, compact, Srovnání, each partial). No Úklid section → same spot: after the last findings tier, before ✅ Před merge (compact: before 🔍 Nepokryto). Never translate or shorten it.
- Zero findings → still header, P/B table and Nepokryto.
- `💭`/`[?]` findings are never posted as inline GitLab threads.
- A finding about a topic in the D/R ledger (mimo rozsah / rozhodnuto) never appears in a tier — one line in `🧭 Rozhodnuto / mimo rozsah` instead. Exception: the code contradicts an R decision → that is a finding, citing the decision.
- **Oprava** of a fix that changes a stored/computed value or a shared rule names every reader checked and the effect on it; with an unchecked or behaviour-changing effect elsewhere the finding is ❓, not 🔴/🟠.
- Domain reviewer output (superpowers template) keeps its own tiers (Critical/Important/Minor) but uses the same header, evidence tags, per-finding shape (Oprava / Proč / Rozhodnout) and Nepokryto/Declined section.

## Kompaktní (level `low`)

Everything `low` prints, a merged report included. 🔴/🟠 in the per-finding shape, kept short; every other tier as one title line.

```markdown
# <n>. kolo Code review (low) — !<iid> <MR title>

**Verdikt:** ✅/❌ merge · N 🔴 · N 🟠 · N ostatních · **Review @** <short SHA> · **pipeline** <state> #<id> · **úroveň** low
_Rychlé review: jeden průchod diffem, nálezy reviewera v kódu neověřené._

| # | Tvrzení (kolo) | Stav |
|---|---|---|
| P1 | <claim> (R2) | ✅ platí / ⚠️ napůl / ❌ neplatí — the P/B table, only when an earlier review exists |

### 🔴1 `file:line` — <claim> `[?]`
**Oprava:** <one line or a short snippet>
**Proč:** <1–2 sentences>
**Riziko opravy:** <one sentence, only when there is one>

**Ostatní:** ❓3 <title> · 🟡4 `file:line` <title> — detail na vyžádání

<sub>Připomínky z code review pečlivě zvaž a provedené změny otestuj včetně dopadu na související funkce. Do komentáře stručně uveď, co a jak bylo ověřeno.</sub>

## 🔍 Nepokryto
<always: findings not checked in code, no domain reviewer, only the description and the last review read; + the preflight's „MR CI nespouští“>
```

## Srovnání (more than one reviewer)

One merged, deduplicated report — the copy-paste artefact for GitLab. Same per-finding shape as above; findings renumbered globally across all reviews. One column and one header entry per reviewer that ran (`doménový`, or `FE` and `BE` at xhigh/max).

```markdown
# <n>. kolo Srovnání review — !<iid> <MR title>

**Verdikt:** ✅/❌ merge (shoda / rozpor) · N 🔴 · N 🟠 · N 🟡 · N ⚪ · N k rozhodnutí
**Review @** <short SHA> (origin/<branch>) · **pipeline** <state> #<id>
**code-review:** úroveň <reported level> (vyžádáno <requested> — only when they differ), <checks run or "nic nespouštělo"> · **doménový:** <checks + results, Node version>

## 🤝 Shoda
- <what both agree on: root cause fixed?, P/B status in one line, no 🔴/🟠>

## ⚖️ Kdo co našel
| # | Nález | code-review | doménový |
|---|---|---|---|
| 🟡1 | <short label> | ✅ | ✗ (declined) |
| — | <🔴 refuted at max> | ✅ | 🚫 vyvráceno: <reason> |

## 🧭 Rozhodnuto / mimo rozsah (nehlášeno)
- <téma — zdroj; which reviewer touched it>

## 🔴 / 🟠 / 🟡 / ⚪ / ❓ sections
(full per-finding shape from the review format; when one reviewer declined a finding, give its reason in **Proč**)

<sub>Připomínky z code review pečlivě zvaž a provedené změny otestuj včetně dopadu na související funkce. Do komentáře stručně uveď, co a jak bylo ověřeno.</sub>

## ✅ Před merge (pořadí podle doporučení)
1. **<emoji+n>** <action>

## 🔍 Nepokryto

_Odpověz po číslech, např. „opraveno 2–6, ❓7 a, 🟡1 issue“._
```
