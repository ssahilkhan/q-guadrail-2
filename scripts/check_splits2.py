import json
from pathlib import Path

run_dir = Path('artifacts/training/deepset-rf-test')
splits_dir = run_dir / 'splits'

print('Split counts:')
for pool_file in splits_dir.glob('*.jsonl'):
    count = 0
    benign = 0
    malicious = 0
    try:
        with open(pool_file, encoding='utf-8') as f:
            for line in f:
                count += 1
                record = json.loads(line)
                if record.get('label') == 0:
                    benign += 1
                elif record.get('label') == 1:
                    malicious += 1
    except UnicodeDecodeError:
        with open(pool_file, encoding='latin-1') as f:
            for line in f:
                count += 1
                record = json.loads(line)
                if record.get('label') == 0:
                    benign += 1
                elif record.get('label') == 1:
                    malicious += 1
    print(f'  {pool_file.stem}: {count} samples ({benign} benign, {malicious} malicious)')

# Check leakage report
leakage_path = run_dir / 'leakage_report.json'
if leakage_path.exists():
    with open(leakage_path) as f:
        leakage = json.load(f)
    print(f'\nLeakage report: {json.dumps(leakage, indent=2)}')

# Check evaluation results
eval_path = run_dir / 'evaluation.json'
if eval_path.exists():
    with open(eval_path) as f:
        eval_data = json.load(f)
    print(f'\nEvaluation results:')
    for key, value in eval_data.items():
        if key != 'datasets':
            print(f'  {key}: {value}')