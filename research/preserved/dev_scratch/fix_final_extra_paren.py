with open('src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix: remove the extra '(' before 'connected' on line 257
# The pattern is: "          (connected" -> "          connected"
content = content.replace(
    "          (connected",
    "          connected"
)

with open('src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js', 'w', encoding='utf-8') as f:
    f.write(content)

print('Fixed')