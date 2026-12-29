with open("resumo_semanal.html", "r", encoding="utf-8") as f:
    lines = f.readlines()

for i, l in enumerate(lines):
    if 'id="ov-noc-monitor-view"' in l:
        print(f"HTML starts at line {i+1}")
    if "function toggleOmniVistaNocMonitor()" in l:
        print(f"JS starts at line {i+1}")
    if "/* OMNIVISTA 2500 - CYBERPUNK NOC MONITOR" in l:
        print(f"CSS starts at line {i+1}")
