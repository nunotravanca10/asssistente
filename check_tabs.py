with open('resumo_semanal.html', 'r', encoding='utf-8') as f:
    c = f.read()

tabs = ['resumo', 'emails', 'infracontrol', 'weather', 'cyber', 'rds', 'omnivista']
for t in tabs:
    btn = f'btn-tab-{t}' in c
    pane = f'id="tab-{t}"' in c
    print(f"Tab {t}: button={btn}, pane={pane}")
