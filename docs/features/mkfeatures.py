import json,os,re,sys,subprocess,collections
R=os.path.abspath(sys.argv[1])+'/'; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from features import F,NEG
os.chdir(R); W=json.load(open('/tmp/markers.json')); by=collections.defaultdict(list)
for t in W: by[re.sub(r'_V\d+\w?$','',t)].append(t)
bad=[]; esc=lambda p:p.replace(' ','%20')
def L(p): return '[%s](../%s)'%(os.path.basename(p),esc(p))
o=['# What the system does','','As of 30 December 2026. Each line is tied to the code by the name written beside the code that does it, such as','`[THE_KEY_IS_COMPUTED_V1]`; search the repository for a name to find the code, the reason for it, and the tests that use it.','Every named feature, by area, is in [FEATURE-INDEX.md](FEATURE-INDEX.md), and every test is in [TESTS.md](TESTS.md).','']
rows=0; tested=0; data=[]
for h,LL in F:
    o+=['## '+h,'','| what it does | in the code | tests that name it |','|---|---|---|']; sec=[]
    for w,ms in LL:
        c,ts,names=[],[],[]
        for m in ms.split():
            if m not in by: bad.append(m); continue
            for t in by[m]:
                names.append(t); c+=[f for f,_ in W[t]['code']]; ts+=[f for f,_ in W[t]['test']]
        c=list(dict.fromkeys(c)); ts=[x for x in dict.fromkeys(ts)]
        rows+=1; tested+=bool(ts); sec.append((w,c[:3],ts[:3]))
        o.append('| %s<br><sub>%s</sub> | %s | %s |'%(w,' '.join('`%s`'%n for n in names[:4]),', '.join(L(x) for x in c[:3]),', '.join(L(x) for x in ts[:3]) or 'none by this name'))
    o.append(''); data.append((h,sec))
if bad: sys.exit('no such marker: '+' '.join(bad))
o+=['## What is refused, and the test that shows it','','| what is tried | what happens | test |','|---|---|---|']
for a,b,f,k in NEG:
    if not os.path.exists(f) or k not in open(f,encoding='utf-8').read(): bad.append(f+' lacks '+k)
    o.append('| %s | %s | %s |'%(a,b,L(f)))
if bad: sys.exit('\n'.join(bad))
open('docs/FEATURES.md','w').write('\n'.join(o)+'\n')
json.dump(dict(features=data,neg=NEG),open('/tmp/features.json','w'))
# the index
g=collections.defaultdict(list)
AREA=[(r'opt/frognet_semantic/core','The channel, the Roles and the wire'),(r'opt/frognet_semantic/(proxy|daemon)','The proxy and the daemon'),(r'opt/frognet_semantic/(discovery|frognet_route|oracles|internet_tunnels)','Discovery, routes and tunnels'),(r'opt/frognet_semantic/ribbit/(cpp|python|docs|experiments)','The memory'),(r'opt/frognet_semantic/ribbit/examples/([^/]+)','ex'),(r'opt/frognet_semantic/agent_workload','PyTorch and distributed computing'),(r'opt/fdf/src/fdf-source/fdf','Regions, admission and Role services'),(r'opt/fdf/src/fdf-source/rinab/kart','FrogNet Kart'),(r'opt/fdf/src/fdf-source/rinab','The region and its memory host'),(r'opt/fdf/src/(frognet-android|frognet-ram-java)','Android and Windows'),(r'opt/fdf/src/openeoc-app','OpenEOC'),(r'opt/fdf/src/role-admin','The Role Admin app'),(r'var/www','The web service'),(r'usr/local/bin/installer','The installer'),(r'(usr|etc)/','A node\'s own services'),(r'','Other')]
for t,v in W.items():
    if not v['code']: continue
    p=v['code'][0][0]
    for r,n in AREA:
        m=re.match(r,p)
        if m: g['The conversion or application: '+m.group(1) if n=='ex' else n].append(t); break
x=['# Every named feature','','Generated on 30 December 2026 from the names in the code (`python3 docs/features/mkfeatures.py`). A name is a sentence: what the','code beside it does. The link is to the first place it is written, where the reason for it is. T marks a name that a test','uses; D marks one another document uses.','']
n=0
for a in sorted(g,key=lambda k:(k.startswith('The conversion'),k)):
    x+=['## %s (%d)'%(a,len(g[a])),'']
    for t in sorted(g[a]):
        v=W[t]; f,i=v['code'][0]; name=re.sub(r'_V\d+\w?$','',t).lower().replace('_',' '); n+=1
        x.append('- [%s](../%s#L%d)%s%s'%(name,esc(f),i+1,' T' if v['test'] else '',' D' if v['doc'] else ''))
    x.append('')
open('docs/FEATURE-INDEX.md','w').write('\n'.join(x)+'\n')
# the tests
fs=[f for f in subprocess.run(['git','ls-files'],capture_output=True,text=True).stdout.split('\n')+subprocess.run(['git','ls-files','-o','--exclude-standard'],capture_output=True,text=True).stdout.split('\n') if f]
isT=re.compile(r'(^|/)test[_-][^/]*\.(py|cpp|sh|mjs|c)$|[_-](test|tier|oracle|check|sim)\.(py|sh|cpp)$|Test\.java$|/tests/[^/]+\.(py|cpp|sh)$'); skip=re.compile(r'third_party|/stock/|/front/|retired|results|evidence|node_modules|/history/')
neg=re.compile(r'refus|reject|not taken|wrong (password|key|secret)|CONTROL|must not|never|malformed|damaged|poison',re.I)
tt=collections.defaultdict(list); N=0; NG=0
for f in sorted(set(fs)):
    if not isT.search(f) or skip.search(f): continue
    s=open(f,encoding='utf-8',errors='replace').read(); 
    m=re.search(r'"""\s*(.+?)(?:"""|\n\s*\n)',s,re.S) if f.endswith('.py') else re.search(r'(?:^(?:#|//)(?!!| ?Copyright| ?SPDX|#|\s*$).*\n)+',s,re.M)
    d=re.sub(r'^\s*(#+|//+)\s?','',m.group(0 if not f.endswith('.py') else 1),flags=re.M) if m else ''
    d=re.sub(r'\[[A-Z0-9_]+_V\d+\w?\]','',re.sub(r'\s+',' ',d)); d=re.sub(r'^\S*?%s\s*(--|-|:|—)?\s*'%re.escape(os.path.basename(f)),'',d).strip(' -"#=:')
    if re.match(r'(Copyright|SPDX|usr/bin|-\*-)',d): d=''
    d=re.split(r'(?<=[.!?])\s',d)[0][:260].replace('|','/')
    N+=1; h=bool(neg.search(s)); NG+=h; tt[os.path.dirname(f)].append((f,d,h))
y=['# Every test','','Generated on 30 December 2026 (`python3 docs/features/mkfeatures.py`): %d tests written for this system. "refuses" marks a test that'%N,'also checks something that must not happen: a refusal, a control that must fail, or damaged input (%d of them). The suites'%NG,'of the systems converted, which are other people\'s, are run as well and are listed with each conversion in','[the record](../opt/frognet_semantic/ribbit/examples/README.md). How to run the simulator is [SIMULATOR.md](SIMULATOR.md).','']
for d in sorted(tt):
    y+=['## `%s`'%d,'','| test | what it checks | |','|---|---|---|']+['| [%s](../%s) | %s | %s |'%(os.path.basename(f),esc(f),q or '','refuses' if h else '') for f,q,h in tt[d]]+['']
open('docs/TESTS.md','w').write('\n'.join(y)+'\n'); json.dump([N,NG,n,rows,tested],open('/tmp/fcount.json','w'))
print('features',rows,'with a test by name',tested,'index',n,'tests',N,'refusing',NG)
