from pathlib import Path
import re
for p in sorted(Path('src/q_guardian/api/v1/endpoints').glob('*.py')):
    text=p.read_text(encoding='utf-8', errors='ignore').splitlines()
    i=0
    while i < len(text):
        line=text[i]
        m=re.search(r'@router\.(get|post|put|delete|patch)\("([^"]*)"', line)
        if m:
            print(f"{p.name}:{i+1}:{m.group(1).upper()} {m.group(2)}")
        else:
            m2=re.search(r'@router\.(get|post|put|delete|patch)\(', line)
            if m2:
                # look ahead few lines for path
                block=' '.join(text[i:i+4])
                m3=re.search(r'@router\.(get|post|put|delete|patch)\(\s*"([^"]*)"', block)
                if m3:
                    print(f"{p.name}:{i+1}:{m3.group(1).upper()} {m3.group(2)}")
        i+=1
