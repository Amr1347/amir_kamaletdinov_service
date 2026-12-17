"""Горячие функции из профиля py-spy: python -m scripts.profile_top results/profile_raw.txt"""
import re
import sys
from collections import Counter

FR = re.compile(r"^(.*?) \((.*?):(\d+)\)$")


def main(path):
    total = 0
    incl, leaf = Counter(), Counter()
    for line in open(path, encoding="utf-8"):
        line = line.rstrip()
        if not line:
            continue
        stack, n = line.rsplit(" ", 1)
        n = int(n)
        total += n
        frames = []
        for f in stack.split(";"):
            m = FR.match(f)
            frames.append((m.group(1), m.group(2), m.group(3)) if m else (f, "", ""))
        seen = set()
        for fn, file, ln in frames:
            key = f"{fn} ({file.split(chr(92))[-1].split('/')[-1]})"
            if key not in seen:
                incl[key] += n
                seen.add(key)
        fn, file, ln = frames[-1]
        leaf[f"{fn} ({file.split(chr(92))[-1].split('/')[-1]}:{ln})"] += n
    print(f"Всего снимков: {total}\n")
    print("Включая вызываемые (доля снимков со стеком через функцию):")
    print("| Функция | Доля, % |\n|---|---|")
    for k, v in incl.most_common(25):
        print(f"| {k} | {100 * v / total:.1f} |")
    print("\nГде именно стоит процесс (последняя функция стека):")
    print("| Функция | Доля, % |\n|---|---|")
    for k, v in leaf.most_common(12):
        print(f"| {k} | {100 * v / total:.1f} |")


if __name__ == "__main__":
    main(sys.argv[1])
