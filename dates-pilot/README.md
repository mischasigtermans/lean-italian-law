# Dates for 60 state faults: the pilot

This folder holds the 60 rows of the pilot in issue #1, the script that made them and the Normattiva pages it read. A program computed every outcome here. No person reviewed the outcomes. Nothing outside `dates-pilot/` changes.

## The rows

The pool is the 16,059 rows of `results/state/findings.csv` with tier `fault` whose target names an article. The other 9,724 faults cite a whole act, and the script works by article. The sample is `random.Random(20261213).sample` over that pool, 60 rows, the same 60 you drew. The day of the check, D, is 2026-12-10, the last day your text was downloaded. The pages were read from 11 to 13 December 2026.

## Replay offline

```
VLRS_OFFLINE=1 python3 -I -B dates-pilot/scripts/ricalcola.py
```

Python 3, standard library only. It reads `results/state/findings.csv`, draws the 60 rows, reads every page from `dates-pilot/.cache/` and rewrites the files in `results/`, `controls/` and `formalisation.json`. `VLRS_OFFLINE=1` forbids every request, so a missing page stops the run. On this commit it gives the same files byte for byte.

Without `VLRS_OFFLINE`, the script asks Normattiva for any page not in the cache, at most one request every 2 seconds, and never asks for a page twice. Normattiva's pages carry session markup, so a page fetched on another day can hash differently, and the cache ships with the folder. `VLRS_SAMPLE=all` takes all 16,059 rows; the pilot didn't run it.

## What the 60 rows show

| Outcome | Rows |
|---|--:|
| Normattiva ends the cited provision: 44 with a repeal note, 1 no longer printed and with no note | 45 |
| No version of the cited article prints the comma | 1 |
| Undecided: Normattiva doesn't serve the citing article at its URN | 9 |
| Undecided: Normattiva shows the cited article neither on D nor in the original text | 5 |

So 46 rows are decided and 14 aren't. In all 46, Normattiva agrees that the cited text is dead on D. In the 9 'not served' rows, Normattiva returns another article at the citing article's URN, and 7 of the citing acts date from before 1940. 2 of the 5 'neither on D nor in the original' rows cite codes enacted as annexes (r.d. 262/1942, r.d. 1398/1930). Their URN needs the annex, and the script doesn't add it yet.

Two dates per row:

- **S** is the first day of the citing article's present version on Normattiva ('Testo in vigore dal'). On S, the cited provision had ended after S in 38 of the 45 ended rows, before S in 5 and on S in 2.
- **The words' day** is the first day the cited words stand in the citing article, found by walking back version by version, at most 10 steps. On that day it had ended after in 41, before in 2 and on the same day in 1; in 1 the words aren't found.

Normattiva dates a version per article, so S moves when any comma of the citing article changes. The words' day doesn't, and the headline counts use it. Your `timing` says the same as the words' day in 40 of the 42 rows that have both. The two that differ are S038089 (words from 2011-02-15, target ended 2011-01-29) and S031372 (both on 2004-02-24).

## The files

- `results/righe.csv`: all 60 rows, one line each.
- `results/faults.jsonl`: the 46 decided rows. `results/references.jsonl`: the 5 undecided rows whose citing article Normattiva serves. The 9 it doesn't serve are only in `righe.csv`, because the page Normattiva returns is another article and can't stand as the source.
- `results/letture.csv`: every page read, 282 reads of 268 pages: the row, why it was read, the address, the day asked, the window the page states (`from`, `to`), what the script found (`state`), the sha256 of the bytes and when it was fetched.
- `.cache/`: those 268 pages as Normattiva served them, with their headers in a `.json` beside each.
- `formalisation.json`: the source commit, the sha256 of `findings.csv`, the pool, the seed and what was left out. The files follow the layout of VLRS 0.1.0-beta.1, a draft format. This folder makes no claim about it.

The columns of `righe.csv`:

| Column | What it is |
|---|---|
| `id` | The row's key: citing act and article, citing comma, target act and article, target comma, and `#n` when the same reference stands twice in one comma. It doesn't move when a finding is added. |
| `their_id`, `their_line` | Your `id` and line in `findings.csv` at this commit. Both move when a finding is added, so neither is the key. |
| `their_result`, `their_timing`, `their_repeal_date` | Your columns, copied. |
| `words` | The words around the reference, cut from your `context` column. |
| `result` | `resolved_at_other_date` (the target stood once and has ended), `dangling` (no version prints it) or `undetermined`. |
| `because` | Why a row is undetermined: `source_unit_not_printed_on_D` or `renditions_unread`. |
| `source_in_force_from` | S. |
| `case` | On S: `ended_after_source`, `ended_before_source` or `ended_on_source_date`. |
| `words_in_source_from`, `case_at_words_day` | The words' day, and the case on it. |
| `words_since_limit` | `yes` when the walk back stopped at 10 steps with the words still there. |
| `target_unit`, `target_ended_on` | The cited article or comma, and the first day Normattiva no longer prints it. |
| `target_end_marker` | Normattiva's repeal note for it, as printed. |
| `source_url`, `source_fingerprint` | The citing article's page on D, and the sha256 of its bytes. |
| `target_last_url`, `target_last_fingerprint` | The last page that still prints the target. |
| `comma_not_located` | `yes` when no version of the target prints comma numbers, so the script decides on the article. |
| `explanation` | A short text in Italian with the dates the row rests on. |

## Not checked

- No person read the outcomes.
- Normattiva publishes no list of an article's versions, so the script finds them by walking back.
- Normattiva records express repeals only.
- Whether a reference is a fault stays your reading. A redirect clause doesn't change the outcome here.

## Licence

The scripts in `scripts/` are MIT, like your repository ([scripts/LICENSE](scripts/LICENSE)). They come from `runs/it/src` of checkablelaw/vlrs. The columns `their_*` and `words` come from your `findings.csv` (MIT, copyright Lorenzo Schiavone).

The pages in `.cache/` and the dates in the rows come from Normattiva (https://www.normattiva.it), Istituto Poligrafico e Zecca dello Stato, under CC BY 4.0. The texts are free of charge and not authentic: the authentic text is the one in the Gazzetta Ufficiale. The rows are under CC BY 4.0.
