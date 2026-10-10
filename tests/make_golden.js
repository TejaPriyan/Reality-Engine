// Generates backend/tests/golden.json from the JS engine (the reference implementation).
const E=require('./load')(),fs=require('fs'),path=require('path');
const row=w=>[w.day,w.pop,w.wage,w.price,w.treasury,w.poll,w.ssi,w.infl,w.m.gdp,w.m.un,w.m.net,w.m.rev];
const out={fields:['day','pop','wage','price','treasury','poll','ssi','infl','gdp','un','net','rev'],runs:{}};
for(const seed of [42,7,2026,4294967295]){const w=E.newWorld('g',seed),r=[row(w)];for(let d=0;d<365;d++){E.step(w);r.push(row(w))}out.runs['seed'+seed]={seed,rows:r,grid:w.grid.join(','),rs:w.rs,sig:E.sig(w)}}
const cmds={20:{type:'SET_TAX',v:.3},40:{type:'BUILD',k:5,t:'C'},60:{type:'SET_SVC',v:9},80:{type:'BUILD',k:0,t:'P'},100:{type:'NOPE'}};
const c=E.newWorld('c',5),rows=[row(c)],errs={};for(let i=0;i<120;i++){E.step(c);if(cmds[i]){errs[i]=E.cmd(c,{...cmds[i]})}rows.push(row(c))}
out.runs.commands={seed:5,cmds,errs,rows,grid:c.grid.join(','),sig:E.sig(c)};
out.rng={seed:42,rnd:(()=>{const w=E.newWorld('r',42);w.rs=42;return Array.from({length:8},()=>E.rnd(w))})(),h01:Array.from({length:10},(_,d)=>E.h01(42,d))};
fs.writeFileSync(path.join(__dirname,'..','backend','tests','golden.json'),JSON.stringify(out));console.log('golden written',Object.keys(out.runs).join(','))
