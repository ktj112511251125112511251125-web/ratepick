"""Persist collected public rates without overwriting concurrent main changes.

CI only: use the current HEAD as the collection base, preserve independent
source updates, and give the remote version priority on same-source conflicts.
No force-push or automatic resolution of code changes.
"""
import json
import subprocess
import time
from pathlib import Path

DATA = Path('site/data/rates.json')
MISSING = object()


def validate(state):
    if not isinstance(state, dict) or not isinstance(state.get('sources'), dict):
        raise ValueError('Invalid rate data: sources must be an object')
    for source in state['sources'].values():
        if not isinstance(source, dict) or not isinstance(source.get('rows', []), list):
            raise ValueError('Invalid rate data: malformed source')
    return state


def merge_states(base, collected, remote):
    """Three-way, source-level merge. Never replace concurrently edited sources."""
    for state in (base, collected, remote):
        validate(state)
    if base.get('schema_version') != remote.get('schema_version'):
        raise ValueError('Rate schema changed on main during collection; start a new run')
    if base.get('schema_version') != collected.get('schema_version'):
        raise ValueError('Collector unexpectedly changed rate schema')
    before, incoming, current = (state['sources'] for state in (base, collected, remote))
    result = dict(remote, sources=dict(current))
    conflicts = []
    changed = False
    for sid in dict.fromkeys([*before, *incoming]):
        old = before.get(sid, MISSING)
        new = incoming.get(sid, MISSING)
        latest = current.get(sid, MISSING)
        if new == old or new == latest:
            continue
        if latest != old:
            conflicts.append(sid)
            continue
        if new is MISSING:
            result['sources'].pop(sid, None)
        else:
            result['sources'][sid] = new
        changed = True
    # A partial run must not make the snapshot timestamp older than main.
    if changed or (remote == base and collected != base):
        stamps = [s for s in (remote.get('updated_at'), collected.get('updated_at')) if s]
        if stamps:
            result['updated_at'] = max(stamps)
    return result, conflicts


def git(root, *args, capture=True, check=True):
    return subprocess.run(['git', *args], cwd=root, text=True, encoding='utf-8',
                          stdout=subprocess.PIPE if capture else None,
                          check=check)


def revision(root, ref):
    return git(root, 'rev-parse', ref).stdout.strip()


def read_revision(root, ref):
    return validate(json.loads(git(root, 'show', f'{ref}:{DATA.as_posix()}').stdout))


def fetch_main(root):
    git(root, 'fetch', '--no-tags', 'origin', 'refs/heads/main', capture=False)
    return revision(root, 'FETCH_HEAD')


def sync(root, attempts=3):
    root = Path(root).resolve()
    # Only the CI-generated data file may be modified before synchronization.
    unexpected = set(git(root, 'diff', '--name-only', 'HEAD').stdout.splitlines()) - {DATA.as_posix()}
    if unexpected:
        raise RuntimeError('Unexpected tracked changes; refusing to reset: ' + ', '.join(sorted(unexpected)))
    base = read_revision(root, 'HEAD')
    collected = validate(json.loads((root / DATA).read_text(encoding='utf-8')))
    for attempt in range(1, attempts + 1):
        remote_sha = fetch_main(root)
        remote = read_revision(root, remote_sha)
        merged, conflicts = merge_states(base, collected, remote)
        for sid in conflicts:
            print(f'::warning::Concurrent update to {sid}; preserved main version', flush=True)
        # Move only the disposable Actions checkout to the latest remote commit.
        # The collected snapshot is already held in memory (and by the workflow).
        git(root, 'reset', '--hard', remote_sha, capture=False)
        if merged == remote:
            print('No rate data changes to publish; main is up to date.', flush=True)
            return
        (root / DATA).write_text(json.dumps(merged, ensure_ascii=False, allow_nan=False, indent=2) + '\n', encoding='utf-8')
        git(root, 'add', '--', DATA.as_posix())
        git(root, 'commit', '-m', 'Update public rate data', capture=False)
        pushed = git(root, 'push', 'origin', 'HEAD:refs/heads/main', capture=False, check=False)
        if pushed.returncode == 0:
            print('Rate data saved successfully.', flush=True)
            return
        if attempt == attempts:
            raise RuntimeError('Could not save rate data after bounded retries')
        # Retry only when main advanced. Auth/branch policy failures are not races.
        if fetch_main(root) == remote_sha:
            raise RuntimeError('Git push failed without main advancing; check permissions or repository policy')
        print(f'Main advanced during push; safely retrying ({attempt + 1}/{attempts}).', flush=True)
        time.sleep(attempt)


if __name__ == '__main__':
    sync(Path(__file__).resolve().parent)
