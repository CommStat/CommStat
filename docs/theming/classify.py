import csv,re,collections,sys
rows=list(csv.DictReader(open('raw_inventory.csv')))
def L(r): return int(r['line'])
def cat(r):
    f=r['file']; n=L(r); c=r['code']; v=r['value'].lower(); cl=c.lower()
    if r['comment']=='1': return 'X0 Comment only'
    if f=='brevity.py' and n==682: return 'T7 Help text & callouts'
    if f=='gridfinder.py' and n==56: return 'X1 Code fallback (never shown)'
    if '#ffff00' in c.lower(): return 'F7 Attention yellow'
    if f=='little_gucci.py' and n==3877: return 'T4 Input boxes'
    if f=='little_gucci.py' and 4510<=n<=4540: return 'T3 Data tables'
    if f=='little_gucci.py' and n==4773: return 'F10 Already-dark panels'
    if f=='little_gucci.py' and n in (4794,4806): return 'T4 Input boxes'
    if f=='little_gucci.py' and 5160<=n<=5180: return 'F8 Action buttons'
    if f=='little_gucci.py' and n==7587: return 'T6 Tooltips & right-click menus'
    if f=='little_gucci.py' and n==10242: return 'F3 RFI rows'
    if f=='qrz_lookup.py' and n==588: return 'F5 Connection / rig status'
    if f=='qrz_settings.py' and n in (284,466,467,484,485): return 'T2 Dialog panels'
    if f=='ui_helpers.py' and n==434: return 'T5 Selection highlight'
    if '.get(' in c and 'DEFAULT_COLORS' in c or "self.colors.get(key" in c: return 'X1 Code fallback (never shown)'
    # ---- fixed
    if f=='constants.py':
        if 'condition_' in c: return 'F1 StatRep condition'
        if 'WATCHLIST' in c or re.match(r"'[A-Z]+':",c.strip()): return 'F9 Map overlays & map pages'
        if 'COLOR_BTN' in c: return 'F8 Action buttons'
        if 'COLOR_INPUT' in c or 'COLOR_DISABLED' in c: return 'T4 Input boxes'
        if any(k in c for k in ('program_','menu_','title_bar_')): return 'T1 Program, menu, title bar'
        if any(k in c for k in ('newsfeed_','time_','feed_')): return 'F10 Already-dark panels'
        if 'data_' in c: return 'T3 Data tables'
        if 'module_' in c: return 'T2 Dialog panels'
    if (f=='statrep.py' and 84<=n<=88) or (f=='statrep.py' and 139<=n<=146) or (f=='statrep.py' and 713<=n<=715): return 'F1 StatRep condition'
    if f=='qrz_lookup.py' and 90<=n<=96: return 'F1 StatRep condition'
    if f=='qrz_lookup.py' and n in (1714,1892,2085): return 'F1 StatRep condition'
    if f=='little_gucci.py' and 10160<=n<=10200: return 'F2 Message source / SNR'
    if f=='little_gucci.py' and n==10243: return 'F3 RFI rows'
    if f=='alert.py' and 108<=n<=113: return 'F4 Alert levels'
    if f=='little_gucci.py' and 5585<=n<=5600: return 'F4 Alert levels'
    if f=='little_gucci.py' and 8380<=n<=8390: return 'F1 StatRep condition (map pins)'
    if (f=='little_gucci.py' and (3560<=n<=3590 or 9385<=n<=9410)) or (f=='js8_connectors.py' and 44<=n<=46) or (f=='qrz_settings.py' and n in (307,482)): return 'F5 Connection / rig status'
    if f=='little_gucci.py' and 5355<=n<=5530:
        return 'T2 Dialog panels' if 'dddddd' in v or v=='#000000' else 'F6 Filter-button states'
    if '#ffff00' in v and ('forward' in cl or f in ('statrep.py','group_incident.py','js8_direct_message.py')): return 'F7 Attention yellow'
    if re.search(r'_COL_(ADD|EDIT|DELETE|CLOSE|SAVE|CANCEL|RECONNECT|TEST|PLAY|INSTALL|REMOVE|MEMBERS|PRESETS|PURPLE|NAV|GRAY)\b',c) or (f=='little_gucci.py' and 4320<=n<=4330) or (f=='js8_direct_message.py' and n==778) or (f=='ui_helpers.py' and n==56) or (f=='little_gucci.py' and n==4818): return 'F8 Action buttons'
    if f=='little_gucci.py' and (7740<=n<=8100 or 8200<=n<=8620 or n==5030 or 5050<=n<=5160): return 'F9 Map overlays & map pages'
    if f=='qrz_lookup.py' and n==178: return 'F9 Map overlays & map pages'
    if f=='little_gucci.py' and (900<=n<=1100 or n in (5638,)) : return 'F10 Already-dark panels'
    if f=='little_gucci.py' and n in (5196,5197,5198,5199,5649,5650,5651,5652): return 'F10 Already-dark panels'
    if f=='little_gucci.py' and 760<=n<=780: return 'T3 Data tables'
    if f=='qrz_lookup.py' and (2110<=n<=2260): return 'F11 Printable report (stays light)'
    if f=='qrz_lookup.py' and n in (3527,3517): return 'F10 Already-dark panels'
    if '#ffd700' in v: return 'F12 Search highlight'
    # ---- themed
    if 'qtooltip' in cl or ('qmenu' in cl and 'ffffe1' in cl) or 'e6e600' in v: return 'T6 Tooltips & right-click menus'
    if '#cce5ff' in v or 'selection' in cl and f!='ui_helpers.py' : return 'T5 Selection highlight'
    if 'cce5ff' in v: return 'T5 Selection highlight'
    if '_LINK_COLOR' in c or v in ('#0000cc','#0078d7','#0055cc'): return 'T8 Links'
    if v in ('#aa0000','#cc0000','#ff0000') and ('note' in cl or 'tip' in cl or 'limitation' in cl or 'edit:' in cl or 'auto:' in cl or 'rf ack' in cl): return 'T9 Note / warning text'
    if f=='little_gucci.py' and n==7421: return 'T9 Note / warning text'
    if f=='help.py' or '<h3' in cl or '<div style="font-family: roboto' in cl or 'bgcolor' in cl or ('<p style="background' in cl) or 'qtextbrowser' in cl or (f=='help.py'): return 'T7 Help text & callouts'
    if f=='qrz_lookup.py' and 2640<=n<=2670: return 'T7 Help text & callouts'
    if any(k in cl for k in ('qlineedit','qcombobox','qplaintextedit','qtextedit','qspinbox','qcheckbox::indicator','placeholder','background-color:white','background-color: white')) or v in ('#e9ecef',) or (f=='ui_helpers.py' and n==61): return 'T4 Input boxes'
    if any(k in cl for k in ('gridline','qtablewidget','qheaderview','grid_color','_grid_line','qlistwidget','alt_bg')): return 'T3 Data tables'
    if '_counter' in cl or v in ('#444444','#888888','#888','#555','#555555','#999999','#999') : return 'T10 Secondary text & borders'
    if 'transparent' in v: return 'X2 Transparent (no colour)'
    if any(k in cl for k in ('qlabel','qframe','sep.setstylesheet','panel_bg','panel_fg','module_')): return 'T2 Dialog panels'
    return '?? Unsorted'
out=[]
for r in rows:
    r['category']=cat(r); out.append(r)
with open('color_inventory.csv','w',newline='') as fh:
    w=csv.DictWriter(fh,fieldnames=['category','file','line','value','code']); w.writeheader()
    for r in sorted(out,key=lambda r:(r['category'],r['file'],int(r['line']))): w.writerow({k:r[k] for k in w.fieldnames})
cnt=collections.Counter(r['category'] for r in out)
for k in sorted(cnt): print(f"{cnt[k]:4} {k}")
print('--- unsorted')
for r in out:
    if r['category'].startswith('??'): print(r['file'],r['line'],r['value'],'|',r['code'][:90])
