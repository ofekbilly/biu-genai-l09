"""noise.py - deterministic character / word noise injection (stdlib only).

Usage: python -m uv run noise.py FILE --type char|word --level 0.2 --seed 42
"""
import argparse
import random
import re
import sys

ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
_POS = {c: (r, i) for r, row in enumerate(ROWS) for i, c in enumerate(row)}

RANDOM_WORDS = [
    "banana", "spaceship", "violin", "umbrella", "penguin",
    "bicycle", "cactus", "telescope", "sandwich", "volcano",
]

WORD_RE = re.compile(r"[A-Za-z]+(?:['-][A-Za-z]+)*")


def neighbors(ch):
    """Return QWERTY keyboard neighbours of a letter (same case)."""
    low = ch.lower()
    if low not in _POS:
        return []
    r, i = _POS[low]
    out = []
    for dr in (-1, 0, 1):
        rr = r + dr
        if not 0 <= rr < len(ROWS):
            continue
        for di in (-1, 0, 1):
            ii = i + di
            if (dr, di) != (0, 0) and 0 <= ii < len(ROWS[rr]):
                out.append(ROWS[rr][ii])
    return [c.upper() for c in out] if ch.isupper() else out


def char_noise(text, level, seed):
    """Corrupt a fraction `level` of alphabetic chars: neighbour-replace,
    delete, or swap with the next char. Punctuation/whitespace untouched."""
    rng = random.Random(seed)
    chars = list(text)
    alpha_idx = [i for i, c in enumerate(chars) if c.isalpha()]
    k = round(len(alpha_idx) * level)
    targets = set(rng.sample(alpha_idx, k)) if k else set()
    out = []
    i = 0
    while i < len(chars):
        c = chars[i]
        if i not in targets:
            out.append(c)
            i += 1
            continue
        op = rng.choice(("replace", "delete", "swap"))
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        if op == "swap" and not nxt.isalpha():
            op = "replace"  # never move punctuation/whitespace
        if op == "replace":
            nb = neighbors(c)
            out.append(rng.choice(nb) if nb else c)
            i += 1
        elif op == "delete":
            i += 1
        else:  # swap with next alphabetic char
            out.extend([nxt, c])
            i += 2
    return "".join(out)


def word_noise(text, level, seed):
    """Replace a fraction `level` of words with random unrelated words,
    keeping punctuation, whitespace and the capitalisation pattern."""
    rng = random.Random(seed)
    matches = list(WORD_RE.finditer(text))
    k = round(len(matches) * level)
    targets = set(rng.sample(range(len(matches)), k)) if k else set()
    out, last = [], 0
    for n, m in enumerate(matches):
        out.append(text[last:m.start()])
        word = m.group()
        if n in targets:
            new = rng.choice([w for w in RANDOM_WORDS if w != word.lower()])
            if word.isupper() and len(word) > 1:
                new = new.upper()
            elif word[0].isupper():
                new = new.capitalize()
            word = new
        out.append(word)
        last = m.end()
    out.append(text[last:])
    return "".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description="Inject reproducible noise into a text file.")
    p.add_argument("file")
    p.add_argument("--type", choices=["char", "word"], required=True)
    p.add_argument("--level", type=float, default=0.2)
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args(argv)
    if not 0.0 <= a.level <= 1.0:
        p.error("--level must be between 0 and 1")
    with open(a.file, encoding="utf-8") as f:
        text = f.read()
    fn = char_noise if a.type == "char" else word_noise
    sys.stdout.reconfigure(encoding="utf-8")
    print(fn(text, a.level, a.seed), end="" if text.endswith("\n") else "\n")


if __name__ == "__main__":
    main()
