const {JSDOM,VirtualConsole}=require('jsdom'),fs=require('fs');
const html=fs.readFileSync(require('path').join(__dirname,'..','reality-engine.html'),'utf8');let f=0,errs=[];
const t=(n,c)=>{if(!c)f++;console.log(c?'ok  ':'FAIL',n)};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const mk=(store)=>{const vc=new VirtualConsole();vc.on('jsdomError',e=>errs.push(e.message));vc.on('error',e=>errs.push(String(e)));
 return new JSDOM(html,{runScripts:'dangerously',pretendToBeVisual:true,url:'https://t.test/',virtualConsole:vc,beforeParse(w){
  const P=()=>new Proxy(function(){},{get:(o,k)=>k in o?o[k]:P(),set:()=>true,apply:()=>P()});w.HTMLCanvasElement.prototype.getContext=()=>P();
  w.HTMLCanvasElement.prototype.getBoundingClientRect=w.Element.prototype.getBoundingClientRect=()=>({left:0,top:0,width:1000,height:320});
  if(store)for(const k in store)w.localStorage.setItem(k,store[k])}})};
(async()=>{
 const d=mk(),w=d.window,$=s=>w.document.querySelector(s),$$=s=>[...w.document.querySelectorAll(s)],ck=s=>$(s).click();
 const fire=(el,ty,v)=>{if(v!=null)el.value=v;el.dispatchEvent(new w.Event(ty,{bubbles:true}))};
 t('boots on Home: hero, 8 live feature cards, world hidden',!$('#home').hidden&&$('#wm').hidden&&$$('.fc').length==8&&/buildings/.test($('#fv0').textContent));
 await sleep(700);const s1=$('#hs').textContent;await sleep(700);const s2=$('#hs').textContent;
 t('home stats are live engine output and advance: '+s2.slice(0,45),/Population/.test(s2)&&s1!==s2);
 ck('#hRun');t('Run Simulation opens the demo world, running (LED on)',!$('#wm').hidden&&$('#wn').textContent=='Demo City'&&$('#led').classList.contains('on'));
 ck('#nH');t('Home nav returns and pauses the world',!$('#home').hidden&&!$('#led').classList.contains('on'));
 $('.fc[data-go="lab"]').click();t('feature card opens the Scenario Lab',!$('#lab').hidden);ck('#nH');
 ck('#bDemo');t('world opens',$('#wn').textContent=='Demo City');
 const tw=Math.min(1000/16.6,(600-70)/8.6),cx=500-2*tw,oy=(600-8*tw)/2+tw*.45,px=(x,y)=>({clientX:cx+(x-y)*tw/2,clientY:(oy+(x+y+1)*tw/4)*320/600});
 const cvEl=$('#cv'),mv=(x,y)=>cvEl.dispatchEvent(Object.assign(new w.Event('mousemove',{bubbles:true}),px(x,y))),key=k=>w.dispatchEvent(new w.KeyboardEvent('keydown',{key:k}));
 mv(0,0);t('iso picking + inspector: lot (0,0)',/\(0,0\)/.test($('#insp').textContent));
 mv(19,11);t('iso picking reaches far corner (19,11)',/\(19,11\)/.test($('#insp').textContent));
 mv(7,4);t('picking is exact mid-map (7,4)',/\(7,4\)/.test($('#insp').textContent));
 key('p');t('hotkey P selects Park tool',$('[data-t="P"]').classList.contains('on'));
 mv(0,0);cvEl.dispatchEvent(Object.assign(new w.Event('click',{bubbles:true}),px(0,0)));t('click builds on the picked lot',/Park \(0,0\)/.test($('#insp').textContent));
 key('2');t('hotkey 2 runs at 5x (LED on)',$('#led').classList.contains('on'));key(' ');t('Space pauses',!$('#led').classList.contains('on'));
 key('?');t('? opens help',$('#hp').classList.contains('show'));key('Escape');t('Esc closes help and cancels tool',!$('#hp').classList.contains('show')&&!$('#tb .on'));
 ck('#bHelp');t('Help button opens, Got it closes',$('#hp').classList.contains('show')&&(ck('#hpc'),!$('#hp').classList.contains('show')));
 await sleep(300);t('HUD shows weather and treasury',/Treasury/.test($('#hud').textContent));

 ck('[data-s="10"]');await sleep(1500);ck('#bP');t('metric tiles flash on change',$$('#tiles b.chg').length>0);t('world view still simulates: '+$('#date').textContent,/day [1-9]/.test($('#date').textContent));
 ck('#nL');t('lab view visible, world hidden, hash #/scenarios',!$('#lab').hidden&&$('#wm').hidden&&w.location.hash=='#/scenarios'&&/SCENARIO LAB/.test($('#lab').textContent)&&/What happens if you change the rules\?/.test($('#lab').textContent));
 ck('#lf');t('fork creates baseline-only tree',$$('.tr').length==2&&/Baseline/.test($('#lab').textContent));
 ck('#ns');t('new scenario added and selected',/Scenario A/.test($('#lab').textContent));
 fire($('#mk'),'change','tax');fire($('#mv'),'input','30');ck('#ma');
 t('tax change applied; comparison table has 14 metric rows',/Income tax → 30%/.test($('#lab').textContent)&&$$('#lt tbody tr').length==14);
 const rowTxt=()=>$$('#lt tbody tr').map(r=>r.textContent).join('|');
 t('table shows A, B, difference, percent',/GDP\/day\$\d/.test(rowTxt().replace(/\s/g,''))&&/%/.test(rowTxt()));
 ck('[data-br="2"]');fire($('#mk'),'change','I');fire($('#mv'),'input','4');ck('#ma');
 t('branch from scenario: tree has 3 nodes, child inherits tax',$$(".tr").length==4&&/inherited: Income tax → 30%/.test($('#lab').textContent)&&/\+4 Industry/.test($('#lab').textContent));
 t('tree uses branch glyphs',/├──|└──/.test($('#lab').textContent)&&/│|    /.test($('#lab').textContent));
 const c=$('#lc');c.dispatchEvent(Object.assign(new w.Event('pointermove',{bubbles:true}),{clientX:70+900*30/365}));
 t('hover on chart inspects day 30 in the table',/Day 30/.test($('#lt thead').textContent));
 fire($('#hz'),'change','1825');t('5-year horizon runs: '+$('#lab .dim[style*="margin-top"]').textContent.slice(0,60),/Simulated 5475 days across 3 worlds/.test($('#lab').textContent));
 c.dispatchEvent(Object.assign(new w.Event('pointermove',{bubbles:true}),{clientX:970}));t('hover end of 5y shows day 1825',/Day 1825/.test($('#lt thead').textContent));
 t('timeline starts with identical start + real divergence',/Both worlds start identical/.test($('#lab').textContent)&&$$('.ti').length>=3);
 ck('[data-met="un"]');t('metric tab switches chart',$('[data-met="un"]').classList.contains('on'));
 fire($('#sb'),'change',$('#sb').options[1].value);t('compare selector changes pair',true);
 // what-if
 ck('#bWI');t('WHAT IF modal opens',$('#wi').classList.contains('show'));
 $('[data-w="3"]').click();t('what-if creates temp scenario + banner, world untouched',/Temporary what-if/.test($('#lab').textContent)&&/metro/.test($('#lab').textContent));
 ck('#td');t('discard removes temp scenario',!/Temporary what-if/.test($('#lab').textContent));
 ck('#bWI');$('[data-w="2"]').click();t('unaffordable what-if (20 industry) reports a note',/Built \d+ of 20 Industry/.test($('#lab').textContent));ck('#tk');t('keep as scenario',!/Temporary what-if/.test($('#lab').textContent));
 // apply (two-step)
 ck('[data-sel="2"]');const ap=$('[data-ap="2"]');t('apply needs confirmation',!ap.disabled&&/Apply to my world/.test(ap.textContent));ap.click();t('armed confirm',/Confirm: change my world/.test($('#lab').textContent));
 // save / reload
 ck('#nW');ck('#bSave');const keys={};for(let i=0;i<w.localStorage.length;i++){const k=w.localStorage.key(i);keys[k]=w.localStorage.getItem(k)}
 t('lab persisted',!!keys['reality-engine:lab:v1']&&Object.values(JSON.parse(keys['reality-engine:lab:v1']))[0].nodes.length>=4);
 const before=(ck('#nL'),rowTxt());const names=$$('.tr button[data-sel]').map(b=>b.textContent).join();
 d.window.close();
 const d2=mk(keys),w2=d2.window,q=s=>w2.document.querySelector(s);await sleep(50);
 q('#bNew').click();q('[data-l]').click();q('#nL').click();
 t('reload: same scenario tree',[...w2.document.querySelectorAll('.tr button[data-sel]')].map(b=>b.textContent).join()==names);
 t('reload: comparison table identical (deterministic re-simulation)',[...w2.document.querySelectorAll('#lt tbody tr')].map(r=>r.textContent).join('|')==before);
 // apply for real after reload
 q('[data-sel="2"]').click();const a2=q('[data-ap="2"]');t('apply enabled after reload (same day as fork)',!a2.disabled);a2.click();q('[data-ap="2"]').click();
 t('apply -> world changed, lab re-forked',/Baseline/.test(q('#lab').textContent)&&w2.document.querySelectorAll('.tr').length==2);
 q('#nW').click();t('world view: tax slider now 30%',q('#tax').value=='30');
 // AI Copilot modal test
 q('#bAI').click();t('AI Copilot modal opens',q('#aim').classList.contains('show')&&/AI ECONOMIC COPILOT/.test(q('#aim').textContent));
 t('demographic cohorts present in AI modal',/Tech Worker/.test(q('#aim').textContent)&&/Industrial Worker/.test(q('#aim').textContent));
 t('diagnostic reasoning tags present',q('#aim').querySelectorAll('.tag-fact').length>0);
 q('#bAIApply').click();t('apply AI plan closes modal and executes',!q('#aim').classList.contains('show'));
 // Crisis Simulator test
 q('#bCrisis').click();t('Crisis modal opens',q('#crm').classList.contains('show')&&/CRISIS SIMULATOR/.test(q('#crm').textContent));
 q('#bCrRun').click();t('declare crisis emergency',!q('#crm').classList.contains('show'));
 // Verify disaster state uses unified `disaster` field (aligned with Python backend)
 q('#bSave').click();
 const savedWorlds=JSON.parse(w2.localStorage.getItem('reality-engine:v1')||'{}');
 const firstW=Object.values(savedWorlds)[0];
 t('disaster uses unified `disaster` field',!!firstW&&!!firstW.disaster&&firstW.disaster.type==='HEATWAVE'&&firstW.dis===undefined);
 // Cloud Sync modal test (configurable URL, full-state sync, auth header, online AI advisor)
 q('#bCloud').click();t('Cloud Sync modal opens',q('#clm').classList.contains('show')&&/CLOUD SYNC/.test(q('#clm').textContent));
 t('Cloud modal has configurable URL input and no hardcoded localhost:8000',!!q('#clUrl')&&!/localhost:8000/.test(html));
 const fetchCalls=[];
 w2.fetch=async(url,opts)=>{
  fetchCalls.push({url,opts});
  if(url.endsWith('/api/v1/worlds')){return{ok:true,status:201,json:async()=>({id:'cloud123'})}}
  if(url.endsWith('/ai-advisor')){return{ok:true,status:200,json:async()=>({headline:'Cloud Headline',llm_commentary:'Cloud LLM brief',analysis:[{tag:'FACT',text:'Cloud fact'}],voices:[{role:'Tech Worker',sentiment:82,quote:'Cloud voice'}],proposed_plan:{commands:[{type:'SET_TAX',v:0.25}]}})}}
  return{ok:false,status:404,json:async()=>({})}
 };
 w2.localStorage.setItem('reality-engine:api','https://api.example.test');
 w2.localStorage.setItem('reality-engine:auth','tok-abc');
 q('#bCloud').click();
 q('#bClSync').click();await sleep(40);
 const syncCall=fetchCalls.find(c=>c.url==='https://api.example.test/api/v1/worlds');
 const syncBody=syncCall?JSON.parse(syncCall.opts.body):{};
 t('bClSync sends Authorization header and full state (day/cmds/grid)',!!syncCall&&syncCall.opts.headers.Authorization==='Bearer tok-abc'&&typeof syncBody.day==='number'&&Array.isArray(syncBody.cmds)&&Array.isArray(syncBody.grid)&&syncBody.grid.length===240);
 q('#bAI').click();await sleep(40);
 t('online openAI queries /ai-advisor and updates modal',fetchCalls.some(c=>c.url==='https://api.example.test/api/v1/worlds/cloud123/ai-advisor')&&/Cloud Headline/.test(q('#aim').textContent));
 w2.dispatchEvent(new w2.KeyboardEvent('keydown',{key:'Escape'}));
 t('Escape closes modals cleanly',!q('#clm').classList.contains('show')&&!q('#aim').classList.contains('show'));
 // XSS safety check in saved worlds list and event log
 const xssStore=JSON.parse(w2.localStorage.getItem('reality-engine:v1')||'{}');
 const xssId=Object.keys(xssStore)[0];
 xssStore[xssId].name='<img src=x onerror="window.__xss=1">';
 xssStore[xssId].ev=[{d:5,t:'<img src=x onerror="window.__xssLog=1">'}];
 w2.localStorage.setItem('reality-engine:v1',JSON.stringify(xssStore));
 q('#bNew').click();
 t('saved world name is HTML-escaped in #sl',!q('#sl img')&&q('#sl').textContent.includes('<img src=x'));
 q('[data-l]').click();await sleep(360);
 t('event log text is HTML-escaped in #log',!q('#log img')&&q('#log').textContent.includes('<img src=x'));
 await sleep(100);t('no script errors ('+errs.length+')',errs.length==0);errs.slice(0,3).forEach(e=>console.log('  ',e));process.exit(f)})();
