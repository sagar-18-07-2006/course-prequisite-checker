// Offline JavaScript port of the Python engine (same algorithms: rules, CSP with MRV + forward checking, branch & bound).
const GP={A:10,B:8,C:6,D:4,F:0},PASS=4,pts=g=>g in GP?GP[g]:-1;
const C={};DATA.courses.forEach(c=>C[c.code]=c);
const stu=(id,details)=>{if(details)return{...details,id,grades:details.grades||{}};const s=DATA.students.find(x=>x.id===id);if(!s)throw new Error("unknown student");return s};
const passed=(s,c,m=PASS)=>pts(s.grades[c])>=m, mp=c=>GP[c.min_prereq_grade];
const codes=e=>e==null?[]:typeof e==="string"?[e]:(e.all||e.any).flatMap(codes);
const ev=(e,f)=>e==null?true:typeof e==="string"?!!f(e):e.all?e.all.every(x=>ev(x,f)):e.any.some(x=>ev(x,f));
const offered=(c,s)=>c.offered==="both"||((s%2===1)===(c.offered==="odd"));
const desc=e=>e==null?"none":typeof e==="string"?e:"("+(e.all||e.any).map(desc).join(e.all?" AND ":" OR ")+")";
const f1=n=>Number.isInteger(n)?n.toFixed(1):String(n);
const credits=l=>l.reduce((t,c)=>t+C[c].credits,0), uniq=a=>[...new Set(a)];
function unmet(e,s,m){if(e==null)return[];
 if(typeof e==="string")return passed(s,e,m)?[]:[s.grades[e]?e+" grade "+s.grades[e]+" is below the required minimum":e+" not completed"];
 if(e.all)return e.all.flatMap(x=>unmet(x,s,m));
 return ev(e,c=>passed(s,c,m))?[]:["need at least one of: "+codes(e).join(", ")]}
function adviceFor(k,c,s){if(k.ok)return "";
 if(k.name==="not already passed")return "This course is already passed. Choose an uncompleted course; contact your academic advisor if a retake is required.";
 if(k.name==="program")return "This course is restricted to "+c.programs.join("/")+", not "+s.program+". Choose a course open to your branch or ask your department about an approved exception.";
 if(k.name==="minimum semester")return `You are in semester ${s.semester}; this course requires semester ${c.min_semester} or later. Wait until then and check its offering pattern again.`;
 if(k.name==="offered this semester"){let next=Math.max(s.semester,c.min_semester);while(!offered(c,next))next++;return `This course is offered in ${c.offered} semesters. Your earliest eligible offering is semester ${next}.`}
 if(k.name==="CGPA")return `Your CGPA is ${f1(s.cgpa)}, below the required ${f1(c.min_cgpa)}. Improve your CGPA under your institute's grading rules, then check eligibility again.`;
 if(k.name==="prerequisites")return `Complete the missing prerequisite(s) shown above with at least grade ${c.min_prereq_grade}. For an 'OR' requirement, passing any one listed alternative is sufficient.`;
 return ""}
 
function checkCourse(c,s){const k=[],sem=s.semester,add=(name,ok,msg,blocking=true)=>k.push({name,ok,msg,blocking});
 if(passed(s,c.code))add("not already passed",false,"already completed with grade "+s.grades[c.code]);
 else add("not already passed",true,c.code in s.grades?"previous grade "+s.grades[c.code]+" (retake allowed)":"not taken yet");
 const pok=!c.programs.length||c.programs.includes(s.program);
 add("program",pok,"open to "+(c.programs.length?c.programs.join("/"):"all programs")+(pok?"":" - not to "+s.program));
 add("minimum semester",sem>=c.min_semester,`needs semester >= ${c.min_semester}, student is in ${sem}`);
 add("offered this semester",offered(c,sem),`offered in ${c.offered} semesters; semester ${sem} is ${sem%2?"odd":"even"}`);
 add("CGPA",s.cgpa>=c.min_cgpa,`needs CGPA >= ${f1(c.min_cgpa)}, student has ${f1(s.cgpa)}`);
 const um=unmet(c.prereq,s,mp(c));
 add("prerequisites",!um.length,"requires "+desc(c.prereq)+(um.length?" -> missing: "+um.join("; "):" -> satisfied"));
 if(c.coreq.length){const t=c.coreq.filter(q=>!passed(s,q));add("co-requisites",true,t.length?"register together with "+t.join(", "):"already satisfied",false)}
 k.forEach(x=>{x.advice=x.name==="co-requisites"&&!x.blocking&&x.msg.startsWith("register together")?
  "Add "+x.msg.slice("register together with ".length)+" to the same semester registration, unless already completed.":adviceFor(x,c,s)});
 return{course:c.code+" "+c.title,eligible:k.every(x=>!x.blocking||x.ok),checks:k}}
function alts(e,s,m){if(e==null)return[[]];
 if(typeof e==="string")return passed(s,e,m)?[[]]:[[e]];
 if(e.all){let cb=[[]];for(const x of e.all){const a=alts(x,s,m);cb=cb.flatMap(p=>a.map(q=>uniq([...p,...q])))}return cb}
 const out=[];for(const x of e.any){const a=alts(x,s,m);if(a.some(z=>!z.length))return[[]];out.push(...a)}return out}
function needSets(targets,s,cap=200){const res=new Map();
 const rec=(needed,q)=>{if(res.size>=cap)return;if(!q.length){res.set([...needed].sort().join(","),[...needed].sort());return}
  const c=C[q[0]],rest=q.slice(1),cq=c.coreq.filter(x=>!passed(s,x));
  for(const alt of alts(c.prereq,s,mp(c))){const nw=uniq([...alt,...cq]).filter(x=>!needed.has(x)).sort();rec(new Set([...needed,...nw]),[...rest,...nw])}};
 const st=targets.filter(t=>!passed(s,t)).sort();rec(new Set(st),st);
 return[...res.values()].sort((a,b)=>credits(a)-credits(b)||a.length-b.length)}
function solve(dom,cons,mrv=true,fc=true,limit=300000){const vars=Object.keys(dom),by={};vars.forEach(v=>by[v]=[]);
 cons.forEach(c=>c.scope.forEach(v=>by[v].push(c)));const a={};let nodes=0,bt=0,hit=false;
 if(vars.some(v=>!dom[v].length))return{sol:null,nodes,bt,hit};
 const fcheck=(v,d)=>{const nd={...d};for(const c of by[v])for(const y of c.scope){if(y in a)continue;const keep=[];
  for(const w of nd[y]){a[y]=w;const g=c.fn(a);delete a[y];if(g)keep.push(w)}if(!keep.length)return null;nd[y]=keep}return nd};
 const rec=d=>{if(Object.keys(a).length===vars.length)return true;const free=vars.filter(v=>!(v in a));
  const v=mrv?free.reduce((m,x)=>d[x].length<d[m].length||(d[x].length===d[m].length&&by[x].length>by[m].length)?x:m):free[0];
  for(const val of d[v]){if(nodes>=limit){hit=true;return false}nodes++;a[v]=val;
   if(!by[v].every(c=>c.fn(a))){delete a[v];continue}
   const nd=fc?fcheck(v,d):d;if(nd&&rec(nd))return true;delete a[v];bt++;if(hit)return false}return false};
 const ok=rec({...dom});return{sol:ok?{...a}:null,nodes,bt,hit}}
function buildCSP(needed,s,H,cap){const N=new Set(needed),dom={},cons=[];
 for(const code of [...needed].sort()){const c=C[code];dom[code]=[];
  for(let m=s.semester;m<s.semester+H;m++)if(offered(c,m)&&m>=c.min_semester&&(!c.programs.length||c.programs.includes(s.program)))dom[code].push(m)}
 for(const code of [...needed].sort()){const c=C[code];if(c.prereq==null)continue;const m=mp(c);
  cons.push({scope:[code,...codes(c.prereq).filter(p=>N.has(p))],fn:a=>!(code in a)||ev(c.prereq,p=>passed(s,p,m)?true:N.has(p)?(p in a?a[p]<a[code]:true):false)})}
 for(const code of needed)for(const q of C[code].coreq)if(N.has(q))cons.push({scope:[code,q],fn:a=>!(code in a)||!(q in a)||a[q]<=a[code]});
 cons.push({scope:[...needed].sort(),fn:a=>{const t={};for(const v in a){t[a[v]]=(t[a[v]]||0)+C[v].credits;if(t[a[v]]>cap)return false}return true}});
 const ns=[...needed].sort();for(let i=0;i<ns.length;i++)for(let j=i+1;j<ns.length;j++){const x=ns[i],y=ns[j];
  if(C[x].slot&&C[x].slot===C[y].slot)cons.push({scope:[x,y],fn:a=>!(x in a)||!(y in a)||a[x]!==a[y]})}
 return{dom,cons}}
function apiPlan(d){const s=stu(d.student,d.student_details),cap=+d.max_credits||22,T=d.targets;
 const none=r=>({feasible:false,reason:r,horizon:0,schedule:[],warnings:[],effort:""});
 for(const t of T)if(!C[t])return none("unknown course "+t);
 if(T.every(t=>passed(s,t)))return{feasible:true,reason:"all target courses already completed",horizon:0,schedule:[],warnings:[],effort:""};
 const cands=needSets(T,s);let nodes=0,bt=0,att=0;
 for(let H=1;H<=10;H++)for(const nd of cands){const{dom,cons}=buildCSP(nd,s,H,cap);att++;const r=solve(dom,cons);nodes+=r.nodes;bt+=r.bt;
  if(r.sol){const g={};for(const c in r.sol)(g[r.sol[c]]=g[r.sol[c]]||[]).push(c);
   const ks=Object.keys(g).map(Number).sort((a,b)=>a-b);
   const w=nd.filter(c=>C[c].min_cgpa>s.cgpa).map(c=>`${c} needs CGPA >= ${f1(C[c].min_cgpa)} at registration (${Object.keys(s.grades).length?"current "+f1(s.cgpa):"no CGPA yet"}) - cannot be verified in advance`);
   return{feasible:true,reason:"",horizon:ks[ks.length-1]-s.semester+1,warnings:w,effort:`${att} CSP instance(s), ${nodes} nodes, ${bt} backtracks`,
    schedule:ks.map(k=>({semester:k,credits:credits(g[k]),courses:g[k].sort().map(c=>c+" "+C[c].title)}))}}}
 return none("no feasible plan within 10 semesters (check program restrictions, offering parity, credit cap)")}
function apiRecommend(d){const s=stu(d.student,d.student_details),mn=+d.min_credits||12,mx=+d.max_credits||22,pref=new Set(d.prefer||[]);
 const dep={};DATA.courses.forEach(c=>codes(c.prereq).forEach(p=>(dep[p]=dep[p]||[]).push(c.code)));
 const unlock=code=>{const seen=new Set(),st=[code];while(st.length)for(const v of dep[st.pop()]||[])if(!seen.has(v)){seen.add(v);st.push(v)}return seen.size};
 const score=code=>2*unlock(code)+0.1*C[code].credits+(C[code].core_for.includes(s.program)?5:0)+(pref.has(code)?10:0);
 const cands=DATA.courses.filter(c=>checkCourse(c,s).eligible).map(c=>c.code).sort((a,b)=>score(b)-score(a));
 const sc={};cands.forEach(c=>sc[c]=score(c));const suf=Array(cands.length+1).fill(0);
 for(let i=cands.length-1;i>=0;i--)suf[i]=suf[i+1]+sc[cands[i]];
 let best={score:-1,sel:null,cr:0},cnt=0;
 const valid=sel=>{const sl=sel.map(c=>C[c].slot).filter(Boolean);return sl.length===new Set(sl).size&&sel.every(c=>C[c].coreq.every(q=>passed(s,q)||sel.includes(q)))};
 const rec=(i,sel,cr,sco)=>{cnt++;if(i===cands.length){if(cr>=mn&&valid(sel)&&(sco>best.score||(sco===best.score&&cr>best.cr)))best={score:sco,sel:[...sel],cr};return}
  if(sco+suf[i]<best.score)return;const c=C[cands[i]];
  if(cr+c.credits<=mx&&(!c.slot||sel.every(x=>C[x].slot!==c.slot))){sel.push(c.code);rec(i+1,sel,cr+c.credits,sco+sc[c.code]);sel.pop()}
  rec(i+1,sel,cr,sco)};
 rec(0,[],0,0);
 return{courses:best.sel?best.sel.sort().map(c=>`${c} ${C[c].title} (${C[c].credits} cr)`):[],credits:best.sel?best.cr:0,score:best.sel?Math.round(best.score*100)/100:0,candidates:cands,explored:cnt}}
const LOCAL={"/api/meta":()=>({catalog:DATA.name,courses:DATA.courses.map(c=>({code:c.code,title:c.title,credits:c.credits,min_semester:c.min_semester,offered:c.offered,programs:c.programs})),students:DATA.students}),
 "/api/check":d=>checkCourse(C[d.course],stu(d.student,d.student_details)),"/api/plan":apiPlan,"/api/recommend":apiRecommend};
