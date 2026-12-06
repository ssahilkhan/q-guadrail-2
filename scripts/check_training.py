import json
from pathlib import Path

run_dir = Path('artifacts/training/deepset-rf-test')
splits_path = run_dir / 'splits.json'
if splits_path.exists():
    with open(splits_path) as f:
        splits = json.load(f)
    print('Training run splits:')
    for pool, records in splits.items():
        if records:
            benign = sum(1 for r in records if r.get('label') == 0)
            malicious = sum(1 for r in records if r.get('label') == 1)
            print(f'  {pool}: {len(records)} samples ({benign} benign, {malicious} malicious)')

config_path = run_dir / 'training_config.json'
if config_path.exists():
    with open(config_path) as f:
        config = json.load(f)
    print('\nTraining config:')
    print(f'  test_size: {config.get("test_size")}')
    print(f'  validation_size: {config.get("validation_size")}')
    print(f'  max_samples_per_class: {config.get("max_samples_per_class")}')