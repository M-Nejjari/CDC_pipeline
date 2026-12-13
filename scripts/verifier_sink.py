import argparse, json, subprocess, time, urllib.request, urllib.error
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8083'
LOG = []
SINK = json.loads((ROOT/'connectors/postgres-sink.json').read_bytes())['name']
SOURCE = 'postgres-commandes'

def report(label, value):
    line = label + '\n' + (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2))
    LOG.append(line); print(line, flush=True)

def api(method, path):
    req = urllib.request.Request(BASE + path, method=method,
        headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read().decode(); return json.loads(body) if body else None
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'{method} {path}: {e.code}') from e

def sql(target, query):
    container, user, db = ('bd2-postgres','postgres','commandes') if target == 'source' else ('bd2-postgres-sink','sink_user','commandes_cible')
    r = subprocess.run(['docker','exec',container,'psql','-X','-v','ON_ERROR_STOP=1','-U',user,'-d',db,'-qAt','-c',query],capture_output=True,text=True,check=True,timeout=15)
    return r.stdout.strip()

def wait(label, fn, timeout=50):
    end=time.monotonic()+timeout
    last_error=None
    while time.monotonic()<end:
        try:
            result=fn()
            if result: return result
        except (urllib.error.URLError, subprocess.CalledProcessError, RuntimeError) as exc:
            last_error=exc
        time.sleep(.5)
    raise RuntimeError('Délai dépassé : '+label) from last_error

def status(name=SINK):
    return api('GET',f'/connectors/{name}/status')

def running(name=SINK):
    s=status(name)
    return s if s['connector']['state']=='RUNNING' and s.get('tasks') and all(t['state']=='RUNNING' for t in s['tasks']) else False


def row(db, i):
    return sql(db, f"SELECT id,statut,montant FROM public.commandes WHERE id={i}")

def insert():
    return int(sql('source', "INSERT INTO public.commandes (client_id,montant,statut) VALUES (991029,125.00,'EN_ATTENTE') RETURNING id"))

def check(i, expected):
    source = row('source', i)
    if source != expected:
        raise RuntimeError(f"Source {i} : {source!r} au lieu de {expected!r}")
    wait(f"cible {i} = {expected!r}", lambda: row('sink', i) == expected)
    target = row('sink', i)
    report(str(i), {'source': source or None, 'cible': target or None})
    if target != expected:
        raise RuntimeError(f"La cible a change pendant le controle de {i}")

def paused():
    s = status()
    return s['connector']['state'] == 'PAUSED' and s['tasks'] and all(t['state'] == 'PAUSED' for t in s['tasks'])

def payment(i):
    for path in (ROOT/'data'/'nifi-output'/'mise-a-jour').glob('*.jsonl'):
        try:
            header, value = path.read_bytes().split(b'\n', 1)
            meta = json.loads(header)
            after = json.loads(value)['payload']['after']
            if json.loads(meta['key'])['payload']['id'] == i and after['id'] == i and after['statut'] == 'PAYEE':
                return path.name
        except (ValueError, KeyError, TypeError):
            continue

def verify(pause):
    wait('source RUNNING', lambda: running(SOURCE))
    wait('sink RUNNING', running)
    control = insert()
    baseline = f'{control}|EN_ATTENTE|125.00'
    check(control, baseline)
    i = insert()
    initial = f'{i}|EN_ATTENTE|125.00'
    check(i, initial)
    paid = f'{i}|PAYEE|125.00'
    try:
        if pause:
            api('PUT', f'/connectors/{SINK}/pause')
            wait('sink PAUSED', paused)
            wait('source RUNNING', lambda: running(SOURCE))
        sql('source', f"UPDATE public.commandes SET statut='PAYEE' WHERE id={i} AND client_id=991029")
        if pause:
            report('NiFi', wait('paiement NiFi', lambda: payment(i)))
            source, target = row('source', i), row('sink', i)
            report('PAUSED', {'source': source, 'cible': target})
            if source != paid or target != initial or not paused():
                raise RuntimeError('Etat inattendu pendant la pause')
    finally:
        if pause:
            api('PUT', f'/connectors/{SINK}/resume')
            wait('sink RUNNING', running)
    check(i, paid)
    sql('source', f"UPDATE public.commandes SET montant=150.00 WHERE id={i} AND client_id=991029")
    check(i, f'{i}|PAYEE|150.00')
    sql('source', f'DELETE FROM public.commandes WHERE id={i} AND client_id=991029')
    check(i, '')
    check(control, baseline)
    wait('source RUNNING', lambda: running(SOURCE))
    wait('sink RUNNING', running)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--pause', action='store_true')
    args = parser.parse_args()
    dest = ROOT/'preuves'/'runs'
    dest.mkdir(parents=True, exist_ok=True)
    path = dest/f'{time.time_ns()}.txt'
    try:
        report('Horodatage UTC', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
        verify(args.pause)
        report('Bilan', 'PASS')
    except Exception as exc:
        report('Bilan', f'FAIL {exc}')
        raise
    finally:
        path.write_text('\n\n'.join(LOG)+'\n', encoding='utf-8')
