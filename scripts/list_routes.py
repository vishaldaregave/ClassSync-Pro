import re

with open('backend/service/server.py', encoding='utf-8') as f:
    text = f.read()

routes = re.findall(r'app\.router\.add_(\w+)\(["\']([^"\']+)["\']', text)
print(f"Total routes found: {len(routes)}")
for method, path in sorted(set(routes)):
    print(f"{method.upper():6} {path}")
