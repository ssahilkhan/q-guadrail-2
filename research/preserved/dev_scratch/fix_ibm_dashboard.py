import re

with open('src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the ternary operator precedence issue
# Find the pattern: 'string') + (condition ? 'a' : 'b') + 'string'
# Replace with: 'string') + ((condition ? 'a' : 'b') + 'string'

# Pattern 1: The ternary at line 257 area
content = content.replace(
    "'<div class=\"card-content\" id=\"ibm-job-monitor\">') +\n          (connected\n            ? '<p>Submit a circuit to see job status here.</p>'\n            : '<p>Connect to IBM Quantum first.</p>') +\n          \"</div>\" +",
    "'<div class=\"card-content\" id=\"ibm-job-monitor\">') + ((\n          (connected\n            ? '<p>Submit a circuit to see job status here.</p>'\n            : '<p>Connect to IBM Quantum first.</p>') +\n          \"</div>\" +"
)

with open('src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js', 'w', encoding='utf-8') as f:
    f.write(content)

print('Fixed')