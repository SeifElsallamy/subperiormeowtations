# subperiormeowtations is a superior recon tool 🐱✨

> A **superior recon tool** for structural subdomain permutation.

Structural **subdomain permutation** that learns a target's naming patterns and generates new, ranked candidate subdomains — the most probable first.

Given a list of subdomains, it discovers the underlying *templates* (e.g. `$sub$-$sub$.example.com`) and fills each `$sub$` slot with the words actually observed in **that slot of that template**. Every candidate is scored by likelihood, and the tool emits them in **exact descending score order** without ever building the (potentially billions-large) Cartesian product.

```
log_score = log(template_count) + Σᵢ log(freqᵢ / totalᵢ)
```

---

## Why it's useful

- **Ranked output** — the first million are the *most plausible* guesses, so you can feed them to a DNS brute-forcer and stop early, spending your queries on the best guesses first.
- **Target-aware** — it doesn't use a generic wordlist; it mines the target's own naming conventions (e.g. `www.example.com`, `api.example.com`).
- **Memory-safe** — a best-first heap (Lawler's algorithm) streams the top-K, so it can handle targets whose full combination space is billions.
- **Base-aware** — `--base` pins the target's trailing labels, so the target's own domain stays fixed and only the subdomain prefix permutes.

---

## Requirements

- Python 3.8+ (standard library only — no `pip install`).

## Usage

```bash
python3 subperiormeowtations.py --help   # or read the docstring
```

```bash
# top 1,000,000 (default), or all possible if fewer
cat subdomains.txt | python3 subperiormeowtations.py

# first 2000
cat subdomains.txt | python3 subperiormeowtations.py 2000

# the 3rd million (skip the first 2M, print the next 1M)
cat subdomains.txt | python3 subperiormeowtations.py 2000000-3000000

# save a slice to a file
cat subdomains.txt | python3 subperiormeowtations.py 2000000-3000000 > 3rd_million.txt

# pin the base domain (fixes the trailing labels; only the prefix permutes)
cat subdomains.txt | python3 subperiormeowtations.py 1000000 --base example.com
```

> If a range runs past the end of the candidate space, it simply prints nothing more (it never wraps around or repeats).

---

## Arguments

| Argument | Meaning |
|---|---|
| *(none)* | top `1,000,000` (or all if fewer) |
| `N` | the first `N` candidates |
| `START-END` | the half-open range `[START, END)` — skip `START`, print `END - START` |
| `--base DOMAIN` | pin `DOMAIN` as the fixed suffix (e.g. `example.com`, `sub.example.com`) |

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `MAX_WORDS_PER_SLOT` | `200` | per-slot vocabulary cap (the only approximation — it drops each slot's long-tail words). Raise for smaller corpora, lower for huge ones. |

---

## How it works

1. **Normalize** each input line into a bare hostname (strip scheme/path/port/userinfo).
2. **Extract a template** per domain: every run of ASCII letters becomes `$sub$`; digits and dashes are kept verbatim. With `--base`, the base's trailing labels are pinned instead of slot-ified.
3. **Group + count** — templates are counted, and each slot tracks the frequency of every word seen there.
4. **Score** — a candidate's score is the sum of its per-slot log-frequencies plus the log template count.
5. **Emit top-K** — a best-first heap over "advance one slot by one rank" edges yields the combinations in exact descending order, so it can stop after `K` without enumerating everything.

## License

Share it. If it helps you find something cool, that's the point. 🐱
