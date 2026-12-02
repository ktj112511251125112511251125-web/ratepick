"""Run the actual regression suite without contacting public finance services.

The production collector is a separate workflow step. This runner does not
suppress failures or publish test data, and never needs production API keys.
"""
import hashlib
import io
import os
import socket
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'site/data/rates.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def main():
    for name in ('FSS_API_KEY', 'FSS_PENSION_API_KEY', 'RATEPICK_SOURCES',
                 'RATEPICK_PENSION_DISCLOSURE_URL'):
        os.environ.pop(name, None)
    os.chdir(ROOT)
    before = digest(DATA)
    attempts = []

    def denied(*args, **kwargs):
        attempts.append('External network or browser requested during unit tests')
        raise OSError('External network disabled for unit tests; use a fixture/mock')

    output = io.StringIO()
    # No socket connections or actual browser launches should occur in parser
    # unit tests. Local file-based Git integration tests run in subprocesses.
    with patch.object(socket.socket, 'connect', denied), \
         patch.object(socket.socket, 'connect_ex', denied), \
         patch.object(socket, 'getaddrinfo', denied), \
         patch('playwright.sync_api.sync_playwright', side_effect=denied):
        suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests'))
        result = unittest.TextTestRunner(stream=output, verbosity=2, buffer=True).run(suite)
    logs = output.getvalue()
    print(logs, end='', flush=True)
    unchanged = digest(DATA) == before
    passed = result.wasSuccessful() and not attempts and unchanged
    summary = [
        '# RATEPICK regression tests', '',
        f'Result: {"PASS" if passed else "FAIL"}',
        f'Executed: {result.testsRun}; failures: {len(result.failures)}; errors: {len(result.errors)}; skipped: {len(result.skipped)}',
        f'Unexpected external calls: {len(attempts)}',
        f'Published rates.json unchanged: {unchanged}', '',
        'No production API credentials are used by this test step.',
    ]
    if result.failures or result.errors:
        summary += ['', '## Failed tests', '```text']
        for test, trace in result.failures + result.errors:
            summary.extend([str(test), trace[:5000]])
        summary.append('```')
    if attempts:
        summary += ['', 'A test attempted real network/browser access. Restore the matching offline test files.']
    if not unchanged:
        summary += ['', 'ERROR: tests changed the published data file. Deployment blocked.']
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write('\n'.join(summary)+'\n')
    print('\n'.join(summary), flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
