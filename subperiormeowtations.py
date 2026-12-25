#!/usr/bin/env python3
"""
subperiormeowtations — structural subdomain permutation (ranked, exact top-K).

Given a list of subdomains on stdin, it learns the naming *templates*
(e.g. `$sub$-$sub$.example.com`) and fills each slot with the words
actually observed in that slot, ranked by likelihood:

    log_score = log(template_count) + sum_i log(freq_i / total_i)

Candidates are emitted in EXACT descending score order using a best-first heap
(Lawler's algorithm) — no full Cartesian-product enumeration, so it stays
memory-bounded even when the total combination space is in the billions.

Usage:
    cat subdomains.txt | subperiormeowtations.py [N | START-END] [--base DOMAIN]

    (no arg)                -> top 1,000,000 (or all possible if fewer)
    2000                    -> the first 2000
    2000000-3000000         -> the 3rd million (skip 2M, then print 1M)
    --base example.com              -> pin the trailing labels (treat 'example.com' as the fixed base;
                               only the labels BEFORE it are permuted)

    cat subdomains.txt | subperiormeowtations.py 2000000-3000000 > 3rd_million.txt

    If the range runs past the end, it simply prints nothing more (never wraps).

Env:
    MAX_WORDS_PER_SLOT (default 200) — per-slot vocabulary cap. This is the only
    approximation: it drops each slot's long-tail words to bound the combination
    space. Raise it (e.g. 500) for smaller corpora, lower it for huge ones.
"""

import sys
import re
import math
import heapq
import os
from collections import Counter, defaultdict

PLACEHOLDER = "$sub$"
WORD_RE = re.compile(r"[a-z]+")
SPLIT_RE = re.compile(r"[a-z]+|[^a-z]+")
SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*://")
MAX_WORDS_PER_SLOT = int(os.environ.get("MAX_WORDS_PER_SLOT", "200"))
DEFAULT_LIMIT = 1_000_000


def normalize(line):
    line = line.strip().lower()
    line = SCHEME_RE.sub("", line)
    line = line.split("/", 1)[0]
    if "@" in line:
        line = line.rsplit("@", 1)[1]
    line = line.split(":", 1)[0]
    return line.strip(".")


def extract_template(domain, base=None):
    """Return (template, words). With `base`, the base's trailing labels are pinned
    (kept verbatim) and only the prefix labels become `$sub$` slots."""
    labels = domain.split(".")
    base_labels = base.split(".") if base else []
    prefix = labels
    fixed = ""
    if base_labels and len(labels) >= len(base_labels) and labels[-len(base_labels):] == base_labels:
        prefix = labels[:-len(base_labels)]
        fixed = ".".join(base_labels)
    template_labels = []
    words = []
    for label in prefix:
        new_parts = []
        for part in SPLIT_RE.findall(label):
            if WORD_RE.fullmatch(part):
                new_parts.append(PLACEHOLDER)
                words.append(part)
            else:
                new_parts.append(part)
        template_labels.append("".join(new_parts))
    if fixed:
        template_labels.append(fixed)
    return ".".join(template_labels), words


def fill_template(template, words):
    parts = template.split(PLACEHOLDER)
    out = []
    for i, part in enumerate(parts):
        out.append(part)
        if i < len(parts) - 1:
            out.append(words[i])
    return "".join(out)


def build_model(domains, base=None):
    word_positions = defaultdict(lambda: defaultdict(Counter))
    template_counts = Counter()
    for domain in domains:
        template, words = extract_template(domain, base)
        template_counts[template] += 1
        for pos, w in enumerate(words):
            word_positions[template][pos][w] += 1

    model = []
    for template, cnt in sorted(template_counts.items()):
        slots = []
        for pos in sorted(word_positions[template]):
            c = word_positions[template][pos]
            vocab = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_WORDS_PER_SLOT]
            total = sum(f for _, f in vocab)
            slots.append([(w, f, math.log(f / total)) for w, f in vocab])
        if slots:
            model.append((template, math.log(cnt), slots))
    return model


def template_stream(template, template_log, slots):
    """Yield (score, candidate) in exact descending score order for one template."""
    n = len(slots)

    def score(idx):
        return template_log + sum(slots[i][j][2] for i, j in enumerate(idx))

    start = tuple([0] * n)
    heap = [(-score(start), start, 0)]   # (neg_score, idx, last_advanced_slot)
    while heap:
        neg, idx, last = heapq.heappop(heap)
        s = -neg
        yield s, fill_template(template, [slots[i][j][0] for i, j in enumerate(idx)])
        for i in range(last, n):
            if idx[i] + 1 < len(slots[i]):
                nxt = list(idx)
                nxt[i] += 1
                nxt = tuple(nxt)
                new_s = s - slots[i][idx[i]][2] + slots[i][idx[i] + 1][2]
                heapq.heappush(heap, (-new_s, nxt, i))


def top_candidates(model, k, offset, existing):
    """Yield up to `k` candidates (most probable first) that are not in `existing`
    and lie beyond the first `offset` unseen candidates. Streams (no list in memory)."""
    streams = [template_stream(t, tl, sl) for t, tl, sl in model]
    heap = []
    for i, stream in enumerate(streams):
        try:
            s, cand = next(stream)
            heapq.heappush(heap, (-s, i, cand))
        except StopIteration:
            pass

    emitted = 0
    skipped = 0
    while heap and emitted < k:
        neg, i, cand = heapq.heappop(heap)
        try:
            s2, c2 = next(streams[i])
            heapq.heappush(heap, (-s2, i, c2))
        except StopIteration:
            pass
        if cand in existing:
            continue
        if skipped < offset:
            skipped += 1
            continue
        yield cand
        emitted += 1


def parse_arg(arg):
    """'2000' -> (0, 2000); '2000000-3000000' -> (2000000, 1000000)."""
    if "-" in arg:
        start, end = arg.split("-", 1)
        start = max(0, int(start))
        end = max(start, int(end))
        return start, end - start
    n = max(0, int(arg))
    return 0, n


def main(argv):
    offset, k = 0, DEFAULT_LIMIT
    base = None
    args = list(argv[1:])
    if "--base" in args:
        i = args.index("--base")
        if i + 1 < len(args):
            base = normalize(args[i + 1])
        del args[i:i + 2]
    if args:
        offset, k = parse_arg(args[0])

    domains = {normalize(line) for line in sys.stdin}
    domains.discard("")
    if not domains or k == 0:
        return 0

    model = build_model(sorted(domains), base)
    for cand in top_candidates(model, k, offset, domains):
        print(cand)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
