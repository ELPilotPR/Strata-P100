"""Run the isolated Windows DFlash 2 comparison (A, B, B, A)."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import statistics
import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .pascal import PYTHON, ROOT
else:
    from pascal import PYTHON, ROOT

FIELDS = 'index,uuid,pcie.link.width.current,clocks.applications.graphics,clocks.applications.memory,power.limit'
EXPECTED = ('code', 'code', 'code', 'prose', 'prose', 'prose')


def gpu_state():
    return subprocess.check_output(['nvidia-smi', '--query-gpu=' + FIELDS, '--format=csv'], timeout=10)


def file_sha256(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def review_rounds(line):
    rounds = re.search(r'\bdflash2 (\d+) rounds', line)
    positions = re.search(r'\bdflash2 by position: ([^;]*);', line)
    counts = [tuple(map(int, m)) for m in re.findall(r'(\d+)/(\d+)', positions[1])] if positions else []
    return dict(dflash_rounds=int(rounds[1]) if rounds else 0,
                dflash_proposed=sum(t for _, t in counts),
                dflash_accepted=sum(k for k, _ in counts),
                dflash_accepted_after_first=sum(k for k, _ in counts[1:]))


def main():
    cli = ROOT / 'pascal/pascal.py'
    draft = ROOT / 'runtime/dflash2-Qwen4-35B-A3B-Q8_0.gguf'
    output = ROOT.parent / 'results/dflash2-ab'
    exe = ROOT.parent / 'build-scream-dflash2/split/strata-split-2.exe'
    binary_hash = file_sha256(exe)
    output.mkdir(exist_ok=False)
    before = gpu_state()
    (output / 'gpu-settings-before.csv').write_bytes(before)
    settings = list(csv.reader(before.decode('ascii').splitlines()))[1:]
    if {int(row[0]): int(row[2]) for row in settings} != {0: 16, 1: 8, 2: 4}:
        raise ValueError('Unexpected PCIe topology; not running comparison')
    runs = []
    returncodes = []
    for name in ('a1', 'b1', 'b2', 'a2'):
        d2 = name.startswith('b')
        run = output / name
        if file_sha256(exe) != binary_hash:
            raise RuntimeError('The executable changed during the comparison')
        args = [str(PYTHON), '-B', '-u', str(cli), 'bench', '--backend', 'scream', '--mtp',
                '--gpu', '0,1', '--suite', 'dflash', '--port', '18785', '--out', str(run),
                '--env', 'FNX_DFLASH2_STATS=1']
        args += ['--dflash2', str(draft)] if d2 else []
        gpu_csv = output / f'{name}-gpu.csv'
        with (output / f'{name}.log').open('xb') as log, gpu_csv.open('xb') as telemetry:
            sampler = subprocess.Popen(['nvidia-smi', '--query-gpu=timestamp,index,uuid,memory.used,utilization.gpu',
                                        '--format=csv,noheader,nounits', '--loop-ms=1000'],
                                       stdout=telemetry, stderr=subprocess.DEVNULL)
            try:
                rc = subprocess.run(args, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT).returncode
            finally:
                if sampler.poll() is None:
                    sampler.terminate()
                sampler.wait(timeout=10)
        returncodes.append(rc)
        print(f'{name} DFlash={d2} exit={rc}', flush=True)
        peaks = {}
        for item in csv.reader(gpu_csv.read_text(encoding='ascii').splitlines()):
            if len(item) == 5:
                index, memory = int(item[1]), int(item[3])
                peaks[index] = max(peaks.get(index, 0), memory)
        if set(peaks) != {0, 1, 2} or peaks[2] > 512:
            raise RuntimeError(f'{name}: missing GPU telemetry or activity on the third card: {peaks}')
        samples = run / 'bench.json'
        if not samples.is_file():
            break
        rows = json.loads(samples.read_text(encoding='utf-8'))[1:]
        if tuple(r['group'] for r in rows) != EXPECTED:
            break
        engine = (run / 'engine.log').read_text(encoding='utf-8', errors='replace')
        stats = re.findall(r'(?m)^session: drafts by source: (.*)', engine)
        if len(stats) != len(rows) + 1:
            raise RuntimeError(f'{name} has {len(stats)} stats lines instead of {len(rows)+1}')
        warm = review_rounds(stats[0])
        if d2 and warm['dflash_rounds'] == 0:
            raise RuntimeError(f'{name}: DFlash 2 did not run during warmup; no warmed speedup is valid')
        for i, row in enumerate(rows):
            row.update(review_rounds(stats[i + 1]))
        if not d2 and (warm['dflash_rounds'] or any(row['dflash_rounds'] for row in rows)):
            raise RuntimeError(f'{name}: DFlash 2 ran in a baseline pass')
        (output / f'{name}-verified.json').write_text(json.dumps({'bin_sha256': binary_hash,
            'max_vram_mib_by_gpu': peaks, 'warmup': warm, 'samples': rows}, indent=2), encoding='utf-8')
        print('  ', [(r['group'], r['decode'], r['dflash_rounds'], r['valid']) for r in rows], flush=True)
        runs.append(rows)
    after = gpu_state()
    (output / 'gpu-settings-after.csv').write_bytes(after)
    if before != after or file_sha256(exe) != binary_hash:
        raise RuntimeError('GPU settings or link widths differ from start')
    if len(runs) != 4:
        raise RuntimeError(f'Incomplete comparison; exit codes {returncodes}; see {output}')
    statrows = []
    for i, group in enumerate(EXPECTED):
        rows = [r[i] for r in runs]
        same = all(isinstance(r['text'], str) and r['text'].strip() for r in rows) and len({r['text'] for r in rows}) == 1
        valid = all(r['valid'] for r in rows)
        a, b = [statistics.median(rows[j]['decode'] for j in pair) for pair in ((0, 3), (1, 2))] if valid else (None, None)
        statrows.append(dict(case=i+1, group=group, a1=rows[0]['decode'], a2=rows[3]['decode'],
                             b1=rows[1]['decode'], b2=rows[2]['decode'], off=a, on=b,
                             decode_gain_pct=round((b/a-1)*100, 2) if same and a is not None and b is not None else None,
                             same=same, valid=valid, b1_rounds=rows[1]['dflash_rounds'], b2_rounds=rows[2]['dflash_rounds'],
                             b1_proposed=rows[1]['dflash_proposed'], b2_proposed=rows[2]['dflash_proposed'],
                             b1_kept_after_first=rows[1]['dflash_accepted_after_first'], b2_kept_after_first=rows[2]['dflash_accepted_after_first']))
    with (output / 'comparison.csv').open('x', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(statrows[0]))
        writer.writeheader()
        writer.writerows(statrows)
    (output / 'comparison.json').write_text(json.dumps(statrows, indent=2), encoding='utf-8')
    for row in statrows:
        print(row)
    if not all(not x for x in returncodes) or not all(r['valid'] and r['same'] for r in statrows):
        raise RuntimeError(f'Sample validity or text parity failed; see {output / "comparison.csv"}')
    if not any(r['b1_kept_after_first'] > 0 and r['b2_kept_after_first'] > 0 for r in statrows):
        raise RuntimeError('No DFlash 2 draft beyond the mixed first position was accepted for the same prompt in both B runs')


if __name__ == '__main__':
    main()
