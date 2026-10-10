// Calibration regression suite: golden values + structural coherence + determinism + legacy equivalence
const L=require('./load'),E=L();let f=0;const t=(n,c)=>{if(!c)f++;console.log(c?'ok  ':'FAIL',n)};
const run=(seed,days,cb)=>{const w=E.newWorld('x',seed);for(let d=1;d<=days;d++){E.step(w);cb&&cb(w,d)}return w};
const g={};run(42,365,(w,d)=>{if([1,30,200,365].includes(d))g[d]=E.sig(w)});
t('seed 42 day 1 golden',g[1]=='1|2472.0382|150230.97|1.00000022');
t('seed 42 day 30 golden',g[30]=='30|2470.2315|154248.35|1.00002576');
t('seed 42 day 200 golden',g[200]=='200|2477.5439|170392.34|0.99992646');
t('seed 42 day 365 golden',g[365]=='365|2476.0321|182431.80|0.99977027');
t('determinism: second run identical',E.sig(run(42,365))==g[365]);
for(const s of [42,1,2,3,7,99]){let mn=1e9,sum=0,n=0,r1=0;const w=run(s,365,(w,d)=>{mn=Math.min(mn,w.treasury);if(d==1)r1=w.m.net/w.m.rev;if(d>200){sum+=w.m.net/w.m.rev;n++}});const m=w.m;
 t(`seed ${s}: coherent start economy (d1 net ${(r1*100).toFixed(1)}%, d200-365 net ${(sum/n*100).toFixed(1)}%, min treasury ${(mn/1e3).toFixed(0)}k, un ${(m.un*100).toFixed(1)}%, infl ${(m.infl*100).toFixed(1)}%)`,
  Math.abs(r1)<.03&&Math.abs(sum/n)<.03&&mn>=0&&m.un>.05&&m.un<.09&&Math.abs(m.infl)<.015&&Math.abs(m.pop/2472-1)<.05&&m.ssi>70&&m.ssi<90)}
// scenarios from the calibrated baseline
const snap=E.clone(E.newWorld('g',42)),N=[{id:1,parent:0,mods:[]},{id:2,parent:0,mods:[{k:'tax',v:.3}]},{id:3,parent:0,mods:[{k:'B',t:'I',n:5}]},{id:4,parent:0,mods:[{k:'tax',v:.15}]}];
const r=N.map(n=>E.runNode(snap,N,n,365)),ix=k=>E.LM.findIndex(x=>x[0]==k);
t('baseline scenario == plain stepping (day 365)',r[0].sig==g[365]);
t('scenario tax 30% golden',r[1].sig=='365|2427.5898|1999954.93|1.00418102');
t('scenario +5 industry golden',r[2].sig=='365|2999.9982|5614609.02|1.44774468');
t('comparison: 30% tax > baseline revenue and treasury; GDP lower',r[1].S[365][ix('rev')]>r[0].S[365][ix('rev')]&&r[1].S[365][ix('tre')]>r[0].S[365][ix('tre')]&&r[1].S[365][ix('gdp')]<r[0].S[365][ix('gdp')]);
t('policy still bites (not hardcoded): 15% tax runs a deficit, 30% a surplus',r[3].S[365][ix('tre')]<r[3].S[0][ix('tre')]&&r[1].S[365][ix('tre')]>r[1].S[0][ix('tre')]);
// replay
const c=E.newWorld('r',5);for(let i=0;i<90;i++){E.step(c);if(i==20)E.cmd(c,{type:'SET_TAX',v:.3});if(i==40)E.cmd(c,{type:'BUILD',k:5,t:'C'});if(i==60)E.cmd(c,{type:'SET_SVC',v:9})}
t('replay: 3-command run golden + verified',E.sig(c)=='90|2556.7402|405844.80|1.00588693'&&E.replay(c));
t('replay verifies every scenario world',r.every(x=>E.replay(x.w)));
// legacy equivalence: reverting ONLY the calibration constants reproduces the pre-calibration engine exactly
const old=L(undefined,s=>s.replace('(att-ATT0)','(att-.62)').replace('(tight-1+NU)','(tight-1)').replace(/\/\*CALSTART\*\/[\s\S]*?\/\*CALEND\*\//,'').replace('tax:.23,','tax:.2,'));
const o=old.newWorld('a',42);for(let i=0;i<200;i++)old.step(o);
t('legacy equivalence: old constants -> old state (seed 42 day 200 = -$733k)',old.sig(o)=='200|2999.9891|-733516.09|0.97699521');
const oc=old.newWorld('r',5);for(let i=0;i<90;i++){old.step(oc);if(i==20)old.cmd(oc,{type:'SET_TAX',v:.3});if(i==40)old.cmd(oc,{type:'BUILD',k:5,t:'C'});if(i==60)old.cmd(oc,{type:'SET_SVC',v:9})}
t('legacy equivalence: old 3-command run',old.sig(oc)=='90|2919.7937|343729.60|1.00018525');
process.exit(f)
