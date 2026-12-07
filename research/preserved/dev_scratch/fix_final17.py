with open('src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the exact pattern and fix it
# The pattern is: '...">') + (\n          (connected
# Should be: '...">') + (\n          connected

# Find the exact position
idx = content.find('") + (\n          (connected')
if idx >= 0:
    content = content[:idx] + content[idx:].replace(
        "') + (\n          (connected",
        "') + (\n          connected"
    )
    print(f"Fixed at position {idx}")
else:
    print("Pattern not found")

with open('src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js', 'w', encoding='utf-8') as f:
    f.write(content)

print('Fixed')