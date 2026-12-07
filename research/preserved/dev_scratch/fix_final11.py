with open('src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the extra ( on the ternary line
content = content.replace(
    "'<div class=\"card-content\" id=\"ibm-job-monitor\">') + (\n          (connected",
    "'<div class=\"card-content\" id=\"ibm-job-monitor\">') + (\n          connected"
)

with open('src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js', 'w', encoding='utf-8') as f:
    f.write(content)

print('Fixed')