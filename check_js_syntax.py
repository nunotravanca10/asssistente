import re

with open('resumo_semanal.html', 'r', encoding='utf-8') as f:
    content = f.read()

# Extract main script
m = re.search(r'<script>(.*?)</script>', content, re.DOTALL)
if not m:
    print("Script tag not found!")
    exit()

js = m.group(1)
print(f"JavaScript extracted: {len(js)} chars, {len(js.splitlines())} lines.")

# Check brace balance
stack = []
lines = js.splitlines()
in_string = False
string_char = ''
in_line_comment = False
in_block_comment = False

errors = []
for line_idx, line in enumerate(lines):
    i = 0
    while i < len(line):
        ch = line[i]
        if not in_string and not in_block_comment:
            if ch == '/' and i + 1 < len(line) and line[i+1] == '/':
                break
            if ch == '/' and i + 1 < len(line) and line[i+1] == '*':
                in_block_comment = True
                i += 2
                continue
        if in_block_comment:
            if ch == '*' and i + 1 < len(line) and line[i+1] == '/':
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if not in_string:
            if ch in ('"', "'", '`'):
                in_string = True
                string_char = ch
                i += 1
                continue
            if ch in ('(', '[', '{'):
                stack.append((ch, line_idx + 1, i + 1))
            elif ch in (')', ']', '}'):
                if not stack:
                    errors.append(f"Unexpected closing {ch} at line {line_idx+1}:{i+1}")
                else:
                    open_ch, o_line, o_col = stack.pop()
                    expected = {'(': ')', '[': ']', '{': '}'}[open_ch]
                    if ch != expected:
                        errors.append(f"Mismatched {open_ch} (line {o_line}) with {ch} at line {line_idx+1}:{i+1}")
        else:
            if ch == '\\':
                i += 2
                continue
            if ch == string_char:
                if string_char != '`' or True: # basic string end
                    in_string = False
        i += 1
    if in_string and string_char != '`':
        # Single or double quotes cannot span multiple lines unless escaped
        # (Template literals ` can span multiple lines)
        errors.append(f"Unclosed string {string_char} on line {line_idx+1}")
        in_string = False

if stack:
    for open_ch, o_line, o_col in stack[-5:]:
        errors.append(f"Unclosed {open_ch} from line {o_line}:{o_col}")

print(f"Total syntax check errors found: {len(errors)}")
for e in errors[:10]:
    print("  ", e)
