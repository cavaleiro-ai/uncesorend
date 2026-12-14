import json, sys, subprocess, numpy as np
SR=44100
def load(p):
    raw=subprocess.run(['ffmpeg','-v','error','-i',p,'-f','s16le','-ac','1','-ar',str(SR),'-'],capture_output=True).stdout
    return np.frombuffer(raw,np.int16).astype(np.float32)/32768
d=json.load(open('src/narracao.json',encoding='utf8'))
db=lambda x: 20*np.log10(np.sqrt(np.mean(x**2))+1e-9)
res=[]
for sc in d['scenes']:
    a=load('public/'+sc['audio']); w=sc['words']
    for i in range(len(w)-1):
        g0,g1=w[i]['endMs']+30,w[i+1]['startMs']-30
        if g1-g0>=80:
            seg=a[int(g0/1000*SR):int(g1/1000*SR)]; win=int(0.02*SR)
            fr=[seg[k:k+win] for k in range(0,len(seg)-win,win)]
            if not fr: continue
            e=[db(f) for f in fr]; j=int(np.argmax(e)); f=fr[j]
            zcr=np.mean(np.abs(np.diff(np.sign(f))))/2
            res.append((max(e),zcr,sc['id'],w[i]['text'],g1-g0))
res.sort(reverse=True)
print('pausas medidas:',len(res),'| acima de -30 dB:',sum(r[0]>-30 for r in res),'| acima de -40 dB:',sum(r[0]>-40 for r in res))
for r in res[:15]: print(f"{r[0]:6.1f} dB zcr={r[1]:.2f} {r[2]} após '{r[3]}' ({r[4]} ms)")
