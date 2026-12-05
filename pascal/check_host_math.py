"""Check Win32 FP16 oracle without GPU, using arbitrary-precision integer reference."""
import argparse
import bisect
import random
import struct
import subprocess


def units(x):
    """Finite binary16 value in integer units of 2^-24."""
    e, mant = (x >> 10) & 31, x & 1023
    n = (1024 + mant) << (e - 1) if e else mant
    return -n if x & 0x8000 else n


POSITIVE = [units(h) << 24 for h in range(0x7C00)] + [65536 << 48]


def fma(a, b, c):
    n = units(a) * units(b) + (units(c) << 24)
    if not n:
        return 0x8000 if not (units(a) * units(b)) and ((a ^ b) & c & 0x8000) else 0
    x = abs(n)
    j = bisect.bisect_left(POSITIVE, x)
    if j >= 0x7C01:
        result = 0x7C00
    else:
        low, high = x - POSITIVE[j - 1], POSITIVE[j] - x
        result = j - 1 if low < high or (low == high and j & 1) else j
    return result | (0x8000 if n < 0 else 0)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('exe')
    args = p.parse_args()
    rng = random.Random(20261205)
    cases = [(0x3E00, 0x3956, 1)]
    def draw():
        return rng.randrange(0x7C00) | (rng.randrange(2) << 15)
    for _ in range(200000):
        cases.append((draw(), draw(), draw()))
    cases.extend((x, y, z) for x in (0, 0x8000, 1, 0x7BFF, 0xFBFF)
                 for y in (0, 0x8000, 1, 0x3C00, 0x7BFF)
                 for z in (0, 0x8000, 1, 0x8001, 0x7BFF))
    expected = list(map(lambda c: fma(*c), cases))
    result = subprocess.run([args.exe], input=b''.join(struct.pack('<HHH', *c) for c in cases),
                            capture_output=True, check=True, timeout=30)
    actual = [v for (v,) in struct.iter_unpack('<H', result.stdout)]
    if len(actual) != len(expected):
        raise AssertionError((len(expected), len(actual)))
    for n, (want, got) in enumerate(zip(expected, actual)):
        if want != got:
            raise AssertionError((cases[n], want, got))
    print(f'FP16 FMA: {len(cases)} vectors matched an independent integer oracle')


if __name__ == '__main__':
    main()
