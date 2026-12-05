"""CLI local de Strata v0.2.28 para Qwen4 en Pascal (Windows, sin GUI)."""
from __future__ import annotations

import argparse
import http.client
import json
import math
import os
import re
import secrets
import signal
import socket
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
APP = HOME / 'AppData/Local/Programs/Strata/control'
LOCAL = HOME / 'AppData/Local/Strata'
MODEL = HOME / 'Documents/Strata/Models/qwen4-35b-a3b'
SOURCE = LOCAL / 'install/strata-qwen4-35b-a3b-ud-q4_k_xl.json'
STOCK = LOCAL / 'components/shapes/q4_lite/engine/0.1.74-windows-x86_64-cuda-cuda12/strata.exe'
LOCAL_PYTHON = ROOT / 'runtime/python/python.exe'
PYTHON = next((p for p in (LOCAL_PYTHON, ROOT.parent / 'strata-p100/runtime/python/python.exe',
                           APP / 'python/python.exe') if p.is_file()), LOCAL_PYTHON)
TOKENIZER = HOME / 'Documents/Strata/packs/qwen4-35b-a3b-ud-q4_k_xl/tokenizer'
PROJECT = ROOT.parent
SCREAM = PROJECT / 'Scream-DFlash2'
HOST = '127.0.0.1'


def gpu_ids(value):
    if not re.fullmatch(r'(?:0|[1-9][0-9]*)(?:,(?:0|[1-9][0-9]*))*', value):
        raise ValueError('GPU: lista de índices separados por comas (ej. 0,1,2)')
    ids = list(map(int, value.split(',')))
    if len(set(ids)) != len(ids):
        raise ValueError('GPU: índices repetidos')
    return ids


def gpu_usage(csv, selected):
    rows: dict[int, int] = {}
    for line in csv.decode('ascii').splitlines():
        if line.strip():
            index, mib = map(int, line.split(','))
            rows[index] = mib
    for i in selected:
        if i not in rows:
            raise ValueError(f'GPU {i} no aparece en nvidia-smi')
        if rows[i] > 1024:
            raise ValueError(f'GPU {i} ya tiene {rows[i]} MiB asignados; cierra la otra carga antes de medir')
    return {i: rows[i] for i in selected}


def request_cases(long_records=197):
    cases = [('warmup', 'Warm-up: what is the capital of Canada?', 16)]
    prompts = [
        'Physics: Write a long, detailed article explaining how tides work, starting with a practical example and including common misconceptions.',
        'Programming: Write a complete, heavily commented Python implementation of an in-memory LRU cache and include unit tests and examples.',
        'Historia: Escribe en español un ensayo extenso sobre la historia del ferrocarril, con secciones y ejemplos concretos de varios países.',
    ]
    cases += [('short', q, 256) for q in prompts]
    for n, key in enumerate(('AMBER-VALID-79264', 'COBALT-VALID-61037', 'JADE-VALID-94180')):
        lines = [f'Record batch {n}; passkey: {key}. Remember this exact value.']
        lines += [f'Log entry {i:03d}: the gardener catalogued a seed sample and stored the result in a numbered drawer.' for i in range(long_records)]
        lines += ['Return the exact passkey at the start of the records, with no explanation.']
        cases.append(('long', '\n'.join(lines), 32))
    model = 'qwen4-35b-a3b-ud-q4_k_xl'
    return [(group, {'model': model, 'messages': [{'role': 'user', 'content': q}],
                     'max_tokens': limit, 'temperature': 0, 'seed': 42,
                     'reasoning_effort': 'none', 'stream': False}) for group, q, limit in cases]


def dflash_cases():
    template = request_cases()[0][1]
    warmup = {**template, 'max_tokens': 256, 'messages': [{'role': 'user', 'content':
              'Python: implement a strongly typed deque using a doubly linked list, with a complete collection of unittest cases. Start with the code.'}]}
    prompts = [('code', q) for q in (
        'Python: Write a complete in-memory LRU cache class with generics, a lock, statistics and unittest cases. Include comments and examples. Start with the code.',
        'Rust: Write a complete CSV reader for buffered input with quoted fields and escaped quotes. Include thorough tests for malformed input. Start with the code.',
        'TypeScript: Implement a documented stable priority queue with binary heap, custom comparator, and a comprehensive test suite. Start with the code.',
    )] + [('prose', q) for q in (
        'Physics: Write a long, detailed article explaining tides, starting with a practical example and including common misconceptions.',
        'Historia: Escribe un ensayo extenso sobre la historia del ferrocarril, con secciones y ejemplos de varios países.',
        'Biografía: Redacta un artículo largo sobre la obra de la compositora Florence Price, con contexto, ejemplos de piezas y análisis musical.',
    )]
    return [('warmup', warmup)] + [(g, {**template, 'max_tokens': 384,
             'messages': [{'role': 'user', 'content': q}]}) for g, q in prompts]


def dflash_settings(ns):
    value = getattr(ns, 'dflash2', None)
    if value is None:
        return {}
    if ns.backend != 'scream' or not ns.mtp:
        raise ValueError('--dflash2 requiere --backend scream --mtp')
    path = Path(value).resolve()
    if not path.is_file():
        raise ValueError(f'No existe el GGUF DFlash 2: {path}')
    with path.open('rb') as f:
        if f.read(4) != b'GGUF':
            raise ValueError(f'El borrador DFlash 2 no es GGUF: {path}')
    return {'FNX_DFLASH2': str(path), 'FNX_DFLASH2_STATS': '1'}


def api(port, endpoint, identity, key, data=None, timeout=300):
    conn = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        conn.request('GET' if data is None else 'POST', endpoint,
                     body=None if data is None else json.dumps(data).encode(),
                     headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {key}'})
        with conn.getresponse() as res:
            if res.getheader('X-Strata-Instance-Id') != identity:
                raise RuntimeError('El puerto no respondió con la identidad de esta instancia')
            if res.status != 200:
                raise RuntimeError(f'HTTP {res.status} en {endpoint}')
            return json.load(res)
    finally:
        conn.close()


def edit_cases():
    cpp = (ROOT / 'pascal/tcc_probe.cpp').read_text(encoding='utf-8').strip()
    md = (ROOT / 'pascal/fixtures/seed-inventory.md').read_text(encoding='utf-8').strip()
    edits = [(cpp, 'exactly two GPUs', 'exactly two P100 GPUs'),
             (md, '# Garden seed inventory', '# Seed inventory and cupboard map')]
    template = request_cases()[0][1]
    return [({**template, 'max_tokens': 2048, 'messages': [{'role': 'user', 'content':
              f'Return this entire file verbatim with one change: replace `{old}` with `{new}`. '
              f'Do not add commentary or a surrounding code fence.\n---\n{text}\n---\n'}]},
             text.replace(old, new, 1)) for text, old, new in edits]


def without(args, flag):
    i = args.index(flag) if flag in args else len(args)
    return args[:i] + args[i+2:]


def set_arg(args, flag, value):
    return without(args, flag) + [flag, str(value)]


def cuda_dll_dir(exe_dir, explicit=None):
    names = ('cublas64_12.dll', 'cublasLt64_12.dll', 'cudart64_12.dll')
    if explicit:
        candidates = [Path(explicit).resolve()]
    else:
        program_files = os.environ.get('ProgramW6432') or os.environ.get('ProgramFiles', 'C:/Program Files')
        fallback = Path(program_files) / 'NVIDIA GPU Computing Toolkit/CUDA/v12.9/bin'
        candidates = [exe_dir] + [Path(os.environ[k]) / 'bin' for k in ('CUDA_PATH_V12_9', 'CUDA_PATH')
                                  if os.environ.get(k)] + [fallback]
    for path in candidates:
        if all((path / name).is_file() for name in names):
            return path
    raise ValueError('No encuentro las DLL de CUDA 12; indica su carpeta bin con --cuda-bin')


def engine_overrides(entries):
    result = {}
    for entry in entries:
        key, sep, value = entry.partition('=')
        name = key.upper()
        if not sep or not re.fullmatch(r'(?:FNX_|STRATA_)[A-Z0-9_]+', name):
            raise ValueError(f'--env solo admite variables de ajuste FNX_* y STRATA_*: {key}')
        if name in {'STRATA_API_KEY', 'STRATA_KEEP_LEFTOVERS', 'STRATA_ISOLATED_PROCS_DIR', 'STRATA_LIFELINE', 'FNX_DFLASH2'}:
            raise ValueError(f'Variable reservada: {key}')
        result[name] = value
    return result


def config_for(ns, out):
    overrides = engine_overrides(ns.env)
    dflash = dflash_settings(ns)
    cfg: dict[str, Any]
    if ns.backend == 'scream':
        tokenizer = Path(ns.tokenizer).resolve()
        if not (tokenizer / 'tokenizer.json').is_file():
            raise ValueError(f'No existe tokenizer.json en {tokenizer}')
        cfg = {'tokenizer': str(tokenizer), 'model_name': 'qwen4-35b-a3b-ud-q4_k_xl'}
    else:
        d = json.loads(Path(ns.config).read_text(encoding='utf-8-sig'))
        cfg = {k: d[k] for k in ('args', 'tokenizer', 'model_name', 'arch', 'qwen4_mtp', 'qwen4_mtp_mode') if k in d}
        cfg['args'] = set_arg(without(cfg['args'], '--vision'), '--max-context', ns.context)
    cfg.update(exe=str(Path(ns.exe).resolve()), cwd=str(out), log=str(out / 'engine.log'),
               lib_dirs=[str(Path(ns.exe).resolve().parent)], gpu=gpu_ids(ns.gpu), gpu_order='as_given',
               gpus_asked=True, vision=None, host=HOST, port=ns.port, api_key='none', effort='off', thinking='off',
               drafting='mtp' if ns.mtp else 'off', qwen4_mtp_mode='on' if ns.mtp else 'off', mtp=ns.mtp)
    if not Path(cfg['exe']).is_file():
        raise ValueError(f'No existe el motor: {cfg["exe"]}')
    if overrides:
        cfg['env'] = overrides
    if ns.backend == 'scream':
        if len(cfg['gpu']) != 2:
            raise ValueError('Scream Qwen4 exige dos GPU, por ejemplo --gpu 0,1')
        preset = json.loads((SCREAM / 'profile/qwen4-35b-q4_k_xl-768k.template.json').read_text())
        engine_data = SCREAM / 'engine/data'
        model_path = Path(ns.model).resolve()
        if not model_path.is_file():
            raise ValueError(f'No existe el GGUF: {model_path}')
        # A desktop launch need not inherit any of VS's or CUDA's environment variables.
        cuda_bin = str(cuda_dll_dir(Path(cfg['exe']).parent, getattr(ns, 'cuda_bin', None)))
        if cuda_bin not in cfg['lib_dirs']:
            cfg['lib_dirs'].append(cuda_bin)
        # This is the native split line protocol, not the stock q4lite protocol/argument builder.
        for k in ('mtp', 'qwen4_mtp_mode'):
            cfg.pop(k, None)
        cfg.update(family='qwen4', _pascal_scream=True, args=[
            '--native', str(model_path), '--mtp', 'nextn', '--max-context', str(ns.context),
            '--spec', '4' if ns.mtp else '1', '--lookup', '15' if ns.mtp else '0',
            '--conversation-cache-mib', '0', '--batch', '1',
            '--draft-vocab', str(engine_data / 'draft_vocab_sl.bin'),
        ])
        cfg['env'] = {k: v for k, v in preset['env'].items() if '{{' not in v}
        cfg['env'].update(FNX_ARENA='0', FNX_EXPERT_RAM_GIB='off')
        cfg['env'].update(dflash)
        cfg['env'].update(overrides)
    return cfg


def stop_child(proc):
    # Closing the ownership pipe asks Strata to send QUIT. The engine is in Strata's kill-on-close job.
    if proc.stdin is not None:
        proc.stdin.close()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        print('Cierre por pipe agotado; deteniendo solo el proceso propio.', flush=True)
        proc.kill()
        proc.wait(timeout=15)


def wait_interactive(proc):
    # On Windows an untimed process wait can keep the main thread from handling console interrupts.
    while True:
        try:
            return proc.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            pass


def bench_identity(ready, pid, port, model):
    record = json.loads(ready.read_text(encoding='utf-8'))
    if (record.get('schema_version'), record.get('pid'), record.get('bound_host'), record.get('bound_port'),
            record.get('model_id'), record.get('api_state'), record.get('model_state')) != (
            1, pid, HOST, port, model, 'ready', 'ready') or not record.get('instance_id'):
        raise RuntimeError('El archivo ready no pertenece al servidor esperado')
    return record['instance_id']


def bench_sample(group, req, expected, response, wall):
    usage, choice = response['usage'], response['choices'][0]
    timings = response.get('timings') or {}
    row: dict[str, Any] = dict(
        group=group, input=usage['prompt_tokens'], output=usage['completion_tokens'],
        wall_s=round(wall, 4), decode=timings.get('predicted_per_second'),
        prefill=timings.get('prompt_per_second'), prompt_ms=timings.get('prompt_ms'),
        reused=timings.get('cache_n'), finish_reason=choice.get('finish_reason'),
        text=choice['message'].get('content'), timings=timings, completion_id=response.get('id'))
    invalid = []
    if response.get('model') != req['model'] or not row['completion_id']:
        invalid.append('identidad de respuesta')
    if row['reused'] != 0 or timings.get('prompt_n') != row['input']:
        invalid.append('prefijo no frío o conteo inconsistente')
    if (row['output'] <= 0 or timings.get('predicted_n') != row['output'] or
            not all(isinstance(row[k], (float, int)) and math.isfinite(row[k]) and row[k] > 0
                    for k in ('prefill', 'decode', 'prompt_ms'))):
        invalid.append('timings ausentes o inconsistentes')
    if group in ('short', 'code', 'prose') and (row['output'] != req['max_tokens'] or row['finish_reason'] != 'length'):
        invalid.append('generación corta antes del límite')
    if group in ('code', 'prose') and (not isinstance(row['text'], str) or not row['text'].strip()):
        invalid.append('respuesta sin texto')
    text = (row['text'] or '').strip()
    row['passkey'] = None if group != 'long' else int(
        req['messages'][0]['content'].split('; passkey: ')[1].split('.')[0] == text)
    if row['passkey'] == 0:
        invalid.append('clave incorrecta')
    if expected is not None:
        if text.startswith('```') and text.endswith('\n```'):
            text = text.split('\n', 1)[1][:-4].rstrip()
        row['exact_edit'] = text == expected
        if not row['exact_edit']:
            invalid.append('edición incorrecta')
    return {**row, 'valid': not invalid, 'invalid': invalid}


def run_bench(proc, ns, out, ready, key):
    original = dflash_cases() if ns.suite == 'dflash' else request_cases(ns.long_records)
    model = original[0][1]['model']
    start = time.monotonic()
    while proc.poll() is None and time.monotonic() - start < 900:
        try:
            identity = bench_identity(ready, proc.pid, ns.port, model)
            break
        except FileNotFoundError:
            pass  # The child publishes this atomically. Do not poll the TCP port before its ready record.
        time.sleep(1)
    else:
        raise RuntimeError(f'El servidor no arrancó (exit={proc.poll()}); lee {out}')
    models = api(ns.port, '/v1/models', identity, key, timeout=5)
    if not any(m.get('id') == model for m in models.get('data', [])):
        raise RuntimeError('El modelo esperado no aparece en /v1/models')
    print(f'API lista en {time.monotonic()-start:.1f} s', flush=True)
    rows = []
    examples = ([(g, q, None) for g, q in original] if ns.suite != 'edits' else [('warmup', original[0][1], None)])
    if ns.suite in ('all', 'edits'):
        examples += [('edit', q, expected) for q, expected in edit_cases()]
    for group, req, expected in examples:
        if proc.poll() is not None:
            raise RuntimeError('El servidor propio se detuvo antes de completar el benchmark')
        start = time.monotonic()
        response = api(ns.port, '/v1/chat/completions', identity, key, req)
        row = bench_sample(group, req, expected, response, time.monotonic() - start)
        rows.append(row)
        (out / 'bench.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
        print({k: v for k, v in row.items() if k not in ('text', 'timings')}, flush=True)
    for group in ('short', 'long', 'edit', 'code', 'prose'):
        valid = [r for r in rows if r['group'] == group and r['valid']]
        if valid:
            fields = ('prefill', 'wall_s') if group == 'long' else ('decode', 'prefill', 'wall_s')
            numbers = {field: round(statistics.median(r[field] for r in valid), 2) for field in fields}
            print(group, numbers, flush=True)
    failures = [r['group'] for r in rows if r['group'] != 'warmup' and not r['valid']]
    if failures:
        raise RuntimeError(f'Fallaron {len(failures)} comprobaciones de salida: {", ".join(failures)}; revisa {out / "bench.json"}')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=('serve', 'bench', 'plan'))
    p.add_argument('--backend', choices=('stock', 'scream'), default='stock')
    p.add_argument('--exe', help='Ejecutable alternativo; por defecto se usa el de --backend')
    p.add_argument('--config', default=str(SOURCE), help='JSON de instalación original, solo lectura')
    p.add_argument('--model', default=str(MODEL / 'Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf'))
    p.add_argument('--tokenizer', default=str(TOKENIZER), help='Carpeta de tokenizador de Qwen4 para el backend Scream')
    p.add_argument('--cuda-bin', help='Carpeta con las DLL de CUDA 12 para Scream, si CUDA está en una ruta distinta')
    p.add_argument('--gpu', help='Índices PCIe en orden; por defecto 1,2,0 para stock, 0,1 para Scream')
    p.add_argument('--port', type=int, default=18777)
    p.add_argument('--context', type=int, default=32768)
    p.add_argument('--suite', choices=('all', 'base', 'edits', 'dflash'), default='all', help='Selección para bench')
    p.add_argument('--long-records', type=int, default=197, help='Registros en cada prompt largo; 197 ≈ 5k tokens')
    p.add_argument('--mtp', action='store_true', help='Stock: añade MTP; Scream: amplía MTP de 1 a 4 y activa lookup de 15')
    p.add_argument('--dflash2', type=Path, help='Activa DFlash 2 con el GGUF Q8_0 del borrador local')
    p.add_argument('--out', type=Path, help='Directorio nuevo para logs y resultados')
    p.add_argument('--env', action='append', default=[], metavar='NAME=VALUE')
    ns = p.parse_args(argv)
    ns.exe = ns.exe or str({'stock': STOCK,
                            'scream': PROJECT / 'build-scream-dflash2/split/strata-split-2.exe'}[ns.backend])
    ns.gpu = ns.gpu or ('0,1' if ns.backend == 'scream' else '1,2,0')
    if not 1024 <= ns.port <= 65535 or not 8192 <= ns.context <= 1048576:
        p.error('Puerto 1024..65535; contexto 8192..1048576')
    if not 32 <= ns.long_records <= 1000 or ns.long_records * 25 + 128 > ns.context:
        p.error('--long-records debe estar entre 32 y 1000 y caber en --context')
    out = (ns.out or PROJECT / 'results' / (ns.backend + '-' + time.strftime('%Y%m%d-%H%M%S'))).resolve()
    try:
        cfg = config_for(ns, out)
        if ns.command == 'plan':
            print(json.dumps(cfg, ensure_ascii=False, indent=2))
            return
        if not PYTHON.is_file():
            raise ValueError(f'No existe el Python de Strata: {PYTHON}')
        with socket.socket() as s:
            if s.connect_ex((HOST, ns.port)) == 0:
                raise ValueError(f'El puerto {ns.port} ya se usa; elige otro')
        gpu_usage(subprocess.check_output(['nvidia-smi', '--query-gpu=index,memory.used',
                                           '--format=csv,noheader,nounits'], timeout=10), cfg['gpu'])
        out.mkdir(parents=True, exist_ok=False)
        settings = out / 'instance.json'
        settings.write_text(json.dumps(cfg, indent=2), encoding='utf-8')
        env = {k: v for k, v in os.environ.items() if k.upper() not in ('STRATA_API_KEY', 'STRATA_LIFELINE', 'FNX_DFLASH2')}
        env.update(PYTHONUTF8='1', PYTHONUNBUFFERED='1', PYTHONDONTWRITEBYTECODE='1',
                   STRATA_DRAFT_COSTS_DIR=str(out / 'tuning'), CUDA_DEVICE_ORDER='PCI_BUS_ID',
                   STRATA_KEEP_LEFTOVERS='1', STRATA_ISOLATED_PROCS_DIR=str(out / 'procs'),
                   STRATA_OWNER_ATTEST_KEY=secrets.token_hex(32))
        ready = out / 'ready.json'
        cmd = [str(PYTHON), '-m', 'serve.server', '--engine', 'strata', '--config', str(settings),
               '--host', HOST, '--port', str(ns.port), '--ready-file', str(ready),
               '--owner-fd', '0', '--shutdown-timeout', '5']
        # A console interrupt should reach this launcher, not abruptly end the native engine.
        def launch(args, log=None):
            return subprocess.Popen(args, cwd=ROOT / 'terminal', env=env, stdin=subprocess.PIPE,
                                    stdout=log, stderr=subprocess.STDOUT if log is not None else None,
                                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        (out / 'gpus-before.txt').write_bytes(subprocess.check_output(['nvidia-smi', '--query-gpu=index,name,pci.bus_id,pcie.link.width.current,driver_version,power.limit,temperature.gpu,memory.used', '--format=csv'], timeout=10))
        print(f'{ns.backend}; {ns.gpu}; logs: {out}; API: http://{HOST}:{ns.port}/v1', flush=True)
        if ns.command == 'bench':
            key = secrets.token_urlsafe(32)
            env['STRATA_API_KEY'] = key
            (out / 'benchmark-config.json').write_text(json.dumps({'suite': ns.suite, 'long_records': ns.long_records}), encoding='utf-8')
            with (out / 'server.log').open('wb') as log:
                proc = launch(cmd, log)
                try:
                    run_bench(proc, ns, out, ready, key)
                finally:
                    stop_child(proc)
        else:
            proc = launch(cmd + ['--no-api-key'])
            try:
                return wait_interactive(proc)
            finally:
                stop_child(proc)
    except (ValueError, OSError, RuntimeError, http.client.HTTPException, subprocess.SubprocessError) as e:
        p.exit(1, f'{e}\n')
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    if os.name == 'nt':
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    raise SystemExit(main())
