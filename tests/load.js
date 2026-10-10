const fs=require('fs'),vm=require('vm');
module.exports=(file=require('path').join(__dirname,'..','reality-engine.html'),tf=s=>s)=>{
 const h=fs.readFileSync(file,'utf8');
 const js=tf(h.split('<script>')[1].split('// ---------- persistence ----------')[0])+';this.E={};for(const n of ["newWorld","step","cmd","replay","sig","runNode","chainMods","applyMod","diverge","LM","clone","B","N","mt","rnd","h01","weather"])try{this.E[n]=eval(n)}catch(e){}';
 const cx={performance};vm.createContext(cx);vm.runInContext(js,cx);return cx.E};
