#!/usr/bin/env python3
"""Fail closed until genuine local release evidence and policy authorization exist.

The L10 decision did not approve qwen2.5:7b as an autonomous release authority.
This job never contacts a cloud judge and never represents a hosted job as Ollama.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'evals/gate_reference/report-release.json'


def main():
    # This first CI stage is deliberately closed. Root will add only measured
    # local evidence and a reviewed policy decision, not synthesize a green run.
    if not REFERENCE.is_file():
        message = 'Release blocked: no attested local Ollama release report is installed.'
    else:
        try:
            record = json.loads(REFERENCE.read_text())
        except (ValueError, OSError):
            message = 'Release blocked: local release reference is unreadable.'
        else:
            message = ('Release blocked: a saved report alone is not deployment authorization. '
                       'The local judge requires a separate human release decision.')
            print('Observed reference judge_model: ' + str(record.get('judge_model', 'missing')))
    print(message, file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
