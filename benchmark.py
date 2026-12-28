"""Measure page generation with sample progress. Does not log in or touch SQLite."""
from statistics import median
from time import perf_counter

from cards import _encoded, background, card, font, title_lines
from database import ROOT, bank


def measure():
    pages = {m: [] for m in range(1, 13)}
    scores = [10,7,4,9,10,5,2,7]
    for (m, slot), (title, _, _) in sorted(bank(ROOT/"challenges-2027.csv").items()):
        if m <= len(scores):
            pages[m].append(dict(id=(m-1)*10+slot, slot=slot, name=title, earned=slot <= scores[m-1]))

    def sample(m):
        start = perf_counter()
        buf = card(2027, pages, m)
        return (perf_counter()-start)*1000, len(buf.getvalue())

    print("Rendering only. Excludes SQLite, Discord, network and device display.")
    for m, name in ((0,"Overview"),(1,"January"),(8,"August"),(12,"Sealed")):
        cold, repeat = [], []
        for _ in range(5):
            for cached in (_encoded, background, font, title_lines):
                cached.cache_clear()
            ms, size = sample(m)
            cold.append(ms)
            repeat.append(sample(m)[0])
        print(f"{name:10} {size/1000:6.1f} kB    uncached {median(cold):7.1f} ms"
              f"    cached {median(repeat):7.3f} ms")


if __name__ == "__main__":
    measure()
