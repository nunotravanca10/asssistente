import re

with open('resumo_semanal.html', 'r', encoding='utf-8') as f:
    lines = f.readlines()

in_script = False
brace_depth = 0
top_level_statements = []

for idx, line in enumerate(lines):
    l = line.strip()
    if '<script id="weekly-data-script">' in l:
        continue
    if '<script>' in l:
        in_script = True
        continue
    if '</script>' in l:
        in_script = False
        continue
    if not in_script:
        continue

    # Count braces ignoring strings and comments (simple check)
    clean_line = re.sub(r'//.*', '', l)
    clean_line = re.sub(r'".*?"', '', clean_line)
    clean_line = re.sub(r"'.*?'", '', clean_line)
    clean_line = re.sub(r"`.*?`", '', clean_line)

    opens = clean_line.count('{')
    closes = clean_line.count('}')
    
    if brace_depth == 0 and l and not l.startswith('//') and not l.startswith('/*') and not l.startswith('*'):
        if not l.startswith('function ') and not l.startswith('const ') and not l.startswith('let ') and not l.startswith('var '):
            top_level_statements.append((idx + 1, l))

    brace_depth += (opens - closes)

print(f"Top-level executable statements found: {len(top_level_statements)}")
for line_no, st in top_level_statements:
    print(f"  Line {line_no}: {st[:100]}")
