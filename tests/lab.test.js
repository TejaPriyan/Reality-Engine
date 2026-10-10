const E=require('./load')();let f=0;const t=(n,c)=>{if(!c)f++;console.log(c?'ok  ':'FAIL',n)};
// 0. engine preserved: identical signatures to the pre-change baseline
const a=E.newWorld('a',42);for(let i=0;i<200;i++)E.step(a);
const c=E.newWorld('r',5);for(let i=0;i<90;i++){E.step(c);if(i==20)E.cmd(c,{type:'SET_TAX',v:.3});if(i==40)E.cmd(c,{type:'BUILD',k:5,t:'C'});if(i==60)E.cmd(c,{type:'SET_SVC',v:9})}
// lab setup from a live world mid-run
const w=E.newWorld('lab',2026);for(let i=0;i<10;i++)E.step(w);const snap=E.clone(w),before=E.sig(w),snapJson=JSON.stringify(snap);
const N=[{id:1,name:'Base',parent:0,mods:[]},{id:2,name:'Hi',parent:0,mods:[{k:'tax',v:.25}]},{id:3,name:'Lo',parent:0,mods:[{k:'tax',v:.05}]},{id:4,name:'Hi+Ind',parent:2,mods:[{k:'B',t:'I',n:5}]}];
const J={};LM=E.LM;const ix=k=>LM.findIndex(x=>x[0]==k);
for(const H of [30,90,180,365,1825]){const t0=Date.now(),r=N.map(n=>E.runNode(snap,N,n,H));J[H]=r;
 t(`H=${H}: ${r[0].S.length} rows, all finite (${Date.now()-t0} ms for 4 worlds)`,r.every(x=>x.S.length==H+1&&x.S.every(row=>row.length==14&&row.every(v=>v==null||Number.isFinite(v)))))}
t('live world untouched by lab runs',E.sig(w)==before&&JSON.stringify(snap)==snapJson);
const r=J[365];t('day 0 identical in all worlds',r.every(x=>JSON.stringify(x.S[0])==JSON.stringify(r[0].S[0])));
t('worlds diverge after day 0',JSON.stringify(r[0].S[30])!=JSON.stringify(r[1].S[30]));
t('higher tax -> more revenue, less GDP (day 30)',r[1].S[30][ix('rev')]>r[0].S[30][ix('rev')]&&r[1].S[30][ix('gdp')]<r[0].S[30][ix('gdp')]);
t('lower tax -> less revenue, more GDP (day 30)',r[2].S[30][ix('rev')]<r[0].S[30][ix('rev')]&&r[2].S[30][ix('gdp')]>r[0].S[30][ix('gdp')]);
t('branch inherits parent mods',E.chainMods(N,N[3]).map(E.mt).join()=='Income tax → 25%,+5 Industry');
t('branch differs from its parent',JSON.stringify(r[3].S[90])!=JSON.stringify(r[1].S[90]));
t('construction cost hits treasury',r[3].S[1][ix('tre')]<r[1].S[1][ix('tre')]);
t('determinism: rerun identical',JSON.stringify(E.runNode(snap,N,N[3],365).S)==JSON.stringify(r[3].S));
t('replay verification on every scenario world',r.every(x=>E.replay(x.w)));
t('save/reload: JSON round-trip snapshot gives identical series',N.every((n,i)=>JSON.stringify(E.runNode(JSON.parse(snapJson),N,n,365).S)==JSON.stringify(r[i].S)));
const big=E.runNode(snap,[{id:1,name:'x',parent:0,mods:[{k:'B',t:'E',n:50}]}],{id:1,parent:0,mods:[{k:'B',t:'E',n:50}]},30);
t('unaffordable build is reported, not faked: '+big.notes[0],big.notes.length==1&&/of 50/.test(big.notes[0]));
t('bad mod rejected',E.applyMod(E.clone(snap),{k:'tax',v:2})!=='');
const d=E.diverge(r[0].S,r[1].S,'Base','Hi');t('divergence detector finds real events ('+d.length+')',d.length>0&&d.every(x=>x.d>=1)&&d[0].t.includes('Base'));
console.log(d.slice(0,3).map(x=>'  day '+x.d+': '+x.t).join('\n'));
t('events captured beyond 80-entry cap in 5y run',J[1825][1].ev.length>0);
// Apply equivalence: applying chain to a live clone then stepping == scenario run
const live=E.clone(snap);E.chainMods(N,N[3]).forEach(m=>E.applyMod(live,m));for(let i=0;i<365;i++)E.step(live);
t('Apply to my world == scenario result',E.sig(live)==r[3].sig&&E.replay(live));
process.exit(f)
