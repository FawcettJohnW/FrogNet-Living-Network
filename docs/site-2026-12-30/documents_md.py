import sys,os,subprocess,re
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from catalog import *
R0=os.path.abspath(sys.argv[1])+'/'
def date(p):
    m=re.search(r'(2026)-?(\d\d)-?(\d\d)',os.path.basename(p))
    if m: return '-'.join(m.groups())
    st=subprocess.run(['git','status','--porcelain','--',p],cwd=R0,capture_output=True,text=True).stdout
    return '2026-12-30' if st else subprocess.run(['git','log','-1','--format=%ad','--date=short','--',p],cwd=R0,capture_output=True,text=True).stdout.strip()
def md(p): return '../'+p.replace(' ','%20') if not p.startswith('docs/') else p[5:].replace(' ','%20') or './'
o=['# Every document and recording\n','As of 30 December 2026. Dates are the date in a document’s name, or the date it last changed. Where two documents\ndiffer, the architecture document and the code are right.\n']
for h,L in DOCS:
    o.append('## '+h+'\n'); o.append('| document | what it is for | date |\n|---|---|---|')
    for p,t,w in L:
        assert os.path.exists(R0+p),p
        o.append(f'| [{t}]({md(p)}) | {w} | {date(p)} |')
    o.append('')
o.append('## Recordings\n')
for h,L in VID:
    o.append('### '+h+'\n'); o.append('| recording | what it shows |\n|---|---|')
    o+= [f'| [{t}]({u}) | {w} |' for u,t,w in L]; o.append('')
o.append('## History\n\nKept as the record of how the system was built. They describe the system on their own dates.\n\n| where | what |\n|---|---|')
for p,w in HIST:
    assert os.path.exists(R0+p),p
    o.append(f'| [{p}]({md(p)}) | {w} |')
open(R0+'docs/DOCUMENTS.md','w').write('\n'.join(o)+'\n')
