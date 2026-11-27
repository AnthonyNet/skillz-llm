# skillz-llm

Osobní skilly pro Claude Code, které se dají sdílet. Každý skill je samostatná složka a instaluje se do `~/.claude/skills/`. Nejsou součástí repa CyberScore.

| Skill | Co dělá |
|---|---|
| [`mr-review`](mr-review/) | Analýza a code review merge requestu CyberScore v GitLabu. Výstupem je jeden český markdown report, který jde rovnou zkopírovat do komentáře. |

---

## mr-review

Načte MR, jeho popis, komentáře a navázané issue a spustí deterministický preflight (`preflight.py`, nestojí žádné tokeny). Podle zvolené úrovně pak paralelně pustí reviewery a jejich nálezy sloučí do jednoho reportu. Nálezy jsou očíslované (🔴/🟠/❓/🟡/⚪), každý má návrh opravy a odkaz na řádek v HEAD.

### Instalace

```bash
cp -r mr-review ~/.claude/skills/
# nebo symlinkem, ať se dají stahovat aktualizace přes git pull:
ln -s "$PWD/mr-review" ~/.claude/skills/mr-review
```

Po instalaci restartuj Claude Code. Skill se pak zobrazí v nabídce `/`.

### Požadavky

| Co | Proč | Bez toho |
|---|---|---|
| `glab` přihlášený k `git.f13cybertech.com` | čtení MR, diskusí a pipeline | skill nefunguje |
| `git`, `jq`, `python3` | preflight a dotazy na GitLab | skill nefunguje |
| aktuální Claude Code s vestavěným skillem `code-review` | hlavní reviewer | skill nefunguje |
| plugin **superpowers** | šablona doménového revieweru (`requesting-code-review/code-reviewer.md`) | chybí doménový reviewer (`sp`, úroveň `high` a výš) |
| plugin **ponytail** | přepínač `pt` | `pt` nefunguje, zbytek ano |
| skill **manual-browser-test** v `~/.claude/skills/` | přepínač `mbt` | `mbt` nefunguje, `test` ano |
| skill **vercel-react-best-practices** v `~/.claude/skills/` | výkonnostní pravidla v bodu 14 FE checklistu | FE review proběhne, jen bez těchto pravidel |

Spouštěj ho z klonu repa CyberScore (`f13-apps/cyberscore`, projekt 681). Skill dělá `git fetch` a zakládá dočasný `git worktree` ve scratchpadu.

### Použití

```
/mr-review <MR|větev> [low|medium|high|xhigh|max] [cr|sp|both] [fe|be] [pt] [test] [mbt]
```

- `/mr-review !512`: když zadáš jen MR, skill se doptá na úroveň, oblast, reviewery a doplňky. Úroveň doporučí podle MR (další kolo → `medium`, migrace nebo oprávnění → `xhigh`, do 3 souborů → `medium`, jinak `high`).
- `/mr-review 512 high test`: plné review s návodem k ručnímu otestování na konci.
- `/mr-review feat/1150-entity-link-unify low`: review větve. Pokud do ní vedou otevřené MR (epic větev), skill se nejdřív zeptá, který z nich myslíš.

| Úroveň | Revieweři | Ověření nálezů | Cena |
|---|---|---|---|
| `low` | `code-review low` (1 průchod, max. 4 nálezy) | žádné | nejlevnější |
| `medium` | `code-review medium` | kontrola 🔴/🟠 | střední |
| `high` *(doporučeno)* | `code-review high` + doménový reviewer | kontrola 🔴/🟠, srovnání reviewerů | vyšší |
| `xhigh` | jako `high`, doménový reviewer zvlášť pro FE a BE | + padající testy k 🔴/🟠 | výrazně dražší |
| `max` | jako `xhigh` s `code-review max` + vyvracení každého 🔴 | jako `xhigh` | nejdražší |

Přepínače: `cr` / `sp` / `both` vybírají reviewery, `fe` / `be` omezí review na jednu polovinu, `pt` přidá `ponytail-review` a `test` přidá na konec očíslované kroky pro ruční test v prohlížeči (URL s jazykovým prefixem `/cs/`, uuid z lokální DB). `mbt` k tomu po review přepne na MR (jen s čistým pracovním stromem) a spustí skill `manual-browser-test`.

### Co vznikne

Pracovní soubory se ukládají do `~/.claude/mr-reviews/<iid>/`: packet pro reviewery, dílčí reporty a stavový soubor kola. Při dalším spuštění na stejném MR skill naváže dalším kolem. Projde jen commity od minulého review a už rozhodnuté body znovu nehlásí.

### Soubory

| Soubor | Obsah |
|---|---|
| `SKILL.md` | průběh skillu: argumenty, úrovně, kroky |
| `preflight.py` | deterministické kontroly diffu (migrace, překlady, generovaný klient, pipeline …) |
| `review-rules.md` | pravidla pro reviewery, přidávají se do packetu |
| `review-format.md` | formát reportu |
| `rounds.md` | navazující kola a stavový soubor |
| `xhigh-max.md` | doplňky pro úrovně `xhigh` a `max` |
| `checklist-fe.md`, `checklist-be.md` | otázky pro reviewery podle zasažené oblasti |
| `cost.py` | spotřeba tokenů minulých běhů: `python3 -I ~/.claude/skills/mr-review/cost.py ~/.claude/projects/<adresář projektu CyberScore>` |
