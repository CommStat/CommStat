import re,sys,pathlib,csv,collections
root=pathlib.Path(sys.argv[1])
HEX=re.compile(r'#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b')
RGBA=re.compile(r'rgba?\([^)]*\)')
NAMED=re.compile(r'(?<![\w-])(?:color|background(?:-color)?|border(?:-color)?|gridline-color|selection-(?:background-)?color|fill|stroke)\s*[:=]\s*["\']?(white|black|red|green|blue|yellow|gray|grey|orange|purple|transparent|lightgray|darkgray|silver|navy)\b',re.I)
QTC=re.compile(r'Qt\.(white|black|red|green|blue|yellow|gray|darkGray|lightGray|darkGreen|darkRed|cyan|magenta|transparent)\b')
QRGB=re.compile(r'QColor\(\s*\d+\s*,\s*\d+\s*,\s*\d+')
rows=[]
for f in sorted(root.glob('*.py')):
    for i,line in enumerate(f.read_text(errors='replace').splitlines(),1):
        s=line.strip()
        if s.startswith('#') and not HEX.match(s): 
            if not HEX.search(s): continue
        found=[]
        for m in HEX.finditer(line):
            # skip things like '#  comment' with hex-looking words? keep
            found.append(('hex',m.group()))
        found+= [('rgba',m.group()) for m in RGBA.finditer(line)]
        found+= [('named',m.group(1)) for m in NAMED.finditer(line)]
        found+= [('qt',m.group(1)) for m in QTC.finditer(line)]
        found+= [('qrgb',m.group()) for m in QRGB.finditer(line)]
        comment = s.startswith('#')
        for kind,val in found:
            rows.append(dict(file=f.name,line=i,kind=kind,value=val,comment=int(comment),code=s[:200]))
with open('raw_inventory.csv','w',newline='') as fh:
    w=csv.DictWriter(fh,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
c=collections.Counter(r['kind'] for r in rows); print(len(rows),c)
print('comment-only',sum(r['comment'] for r in rows))
print(collections.Counter(r['file'] for r in rows).most_common())
