"""Recompute deterministic checks from saved raw forms; make no model calls."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from judge_ablation_100 import ARMS, ROOT, normalized, parse, quote_found, save, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, required=True)
    args = parser.parse_args()
    source = args.source_root
    sys.path.insert(0, str(source / 'src'))
    from slidemate.core.ingest import read_deck

    output = ROOT / 'results/ablation_100'
    slots = json.loads((output / 'selection.json').read_text())['slots']
    contexts = {}
    changes = Counter()
    for slot in slots:
        run = slot['run']
        if run not in contexts:
            deck_path = source / 'runs' / run / 'inputs'
            if sha(deck_path / 'deck.json') != slot['deck_sha256']:
                raise ValueError(f'changed deck: {run}')
            deck = read_deck(deck_path)
            lecture = '\n\n'.join(f'[p.{s.page}]\n{s.grounding_text().strip()}'
                                   for s in deck.slides if s.grounding_text().strip())
            contexts[run] = normalized(lecture)
        for arm in ARMS:
            name = slot['item_id'].replace(':', '__') + '.json'
            path = output / 'judge' / arm / name
            result = json.loads(path.read_text())
            if result['status'] != 'ok':
                continue
            raw = parse(result['raw'][-1])
            generated = json.loads((output / 'generation' / arm / name).read_text())
            task = generated['task']
            quotes = [entry['quote'] for entry in (task.get('evidence') or [])
                      if isinstance(entry, dict) and isinstance(entry.get('quote'), str)]
            context = contexts[run]
            raw['has_exact_quote'] = any(quote_found(q, context) for q in quotes)
            raw['grounded_in_lecture'] = bool(
                raw['grounded_in_lecture'] and all(quote_found(q, context) for q in quotes)
                and quote_found(raw['evidence_quote'], context))
            raw['is_open_ended'] = bool(raw['is_open_ended'] and not task.get('options'))
            if raw != result['form']:
                changes[arm] += 1
                result['previous_form'] = result['form']
                result['form'] = raw
                result['validation_note'] = 'Recomputed exact quote matching without a minimum quote length.'
                save(path, result)
    print(json.dumps({'changed_forms': dict(changes), 'model_calls': 0}, sort_keys=True))


if __name__ == '__main__':
    main()
