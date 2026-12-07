with open('src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix: remove the extra ')' after the ternary on line 191
content = content.replace(
    'connected ? "Connected - " + (selectedBackend ? selectedBackend.name : "backend selected") : "Disconnected") +',
    'connected ? "Connected - " + (selectedBackend ? selectedBackend.name : "backend selected") : "Disconnected" +'
)

with open('src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js', 'w', encoding='utf-8') as f:
    f.write(content)

print('Fixed')