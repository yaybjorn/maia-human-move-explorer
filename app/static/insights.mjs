const message = document.querySelector('#message');
const dashboard = document.querySelector('#dashboard');
const sales = document.querySelector('#sales');
const courses = document.querySelector('#courses');
const reviews = document.querySelector('#reviews');
const status = document.querySelector('#review-status');
const platform = document.querySelector('#platform');
const rating = document.querySelector('#rating');
const search = document.querySelector('#search');
const node = (tag, text, cls) => { const n=document.createElement(tag); if(text != null)n.textContent=text; if(cls)n.className=cls; return n; };
const time = value => { if(!value) return 'time unavailable'; const d=new Date(value); return Number.isNaN(+d) ? 'time unavailable' : d.toLocaleString(); };
const sourceText = s => !s?.data ? 'Unavailable' : `${time(s.checkedAt)}${!s.ok?' · last attempt failed; retained data':Date.now()-Date.parse(s.checkedAt)>48*3600*1000?' · stale':''}`;
const current = s => s?.ok && s.checkedAt && Number.isFinite(Date.parse(s.checkedAt)) && Date.now()-Date.parse(s.checkedAt)<=48*3600*1000;
const courseTitle = value => value === 'com.gingergm.openingdrill.portsmouth.gambit.import.r115' ? 'Portsmouth Gambit' : value;
const metric = (label, value, source) => { const card=node('div',null,'metric'); card.append(node('span',label),node('strong',value),node('small',source)); return card; };
try {
  const response=await fetch('/studio/api/insights',{credentials:'same-origin',cache:'no-store'});
  if(!response.ok) throw new Error(response.status===401||response.status===403 ? 'Sign in to Studio with reporting access to view this page.' : 'Reporting data is temporarily unavailable.');
  const data=await response.json(), s=data.sources;
  const a=s.appleSales?.data ? s.appleSales.data.courses.reduce((sum,row)=>sum+row.units,0) : null;
  const b=s.androidSales?.data ? s.androidSales.data.units : null;
  sales.append(metric('Combined recorded units',a===null||b===null||!current(s.appleSales)||!current(s.androidSales)?'Unavailable':String(a+b),'Available only when both sources are current'),metric('Apple',a===null?'Unavailable':String(a),sourceText(s.appleSales)),metric('Android',b===null?'Unavailable':String(b),sourceText(s.androidSales)));
  if(a===null) courses.append(node('p','Apple course details unavailable.'));
  else if(!s.appleSales.data.courses.length) courses.append(node('p','No recorded Apple course purchases.'));
  else for(const c of s.appleSales.data.courses){const row=node('div',null,'course-row');row.append(node('span',courseTitle(c.course)),node('strong',String(c.units)));courses.append(row);}
  if(a!==null) courses.append(node('p',`Excluded Apple transactions: ${s.appleSales.data.zeroPriceExcluded} zero-price, ${s.appleSales.data.unknownPriceExcluded} price unavailable.`,'note'));
  const androidCourses=document.querySelector('#android-courses');
  if(b===null) androidCourses.append(node('p','Android course details unavailable.'));
  else if(!s.androidSales.data.courses.length) androidCourses.append(node('p','No recorded Android course purchases.'));
  else for(const c of s.androidSales.data.courses){const row=node('div',null,'course-row');row.append(node('span',c.course),node('strong',String(c.units)));androidCourses.append(row);}
  const all=[...(s.appleReviews?.data?s.appleReviews.data:[]),...(s.androidReviews?.data?s.androidReviews.data:[])].sort((a,b)=>String(b.date).localeCompare(String(a.date)));
  const summary=document.querySelector('#rating-summary');
  summary.hidden=!s.appleReviews?.data&&!s.androidReviews?.data;
  for(const name of ['appleReviews','androidReviews']) { const dates=(s[name]?.data||[]).map(r=>r.date).filter(d=>d&&!Number.isNaN(Date.parse(d))).sort(); const label=name==='appleReviews'?'Apple':'Android'; document.querySelector('#coverage').append(node('p',`${label} review dates in retained records: ${dates.length ? time(dates[0])+' – '+time(dates[dates.length-1]) : 'unknown'}. Archive collection start: ${s[name]?.archiveStartedAt ? time(s[name].archiveStartedAt) : 'unknown'}; earlier historical coverage is unknown.`,'note')); }
  const counts=[5,4,3,2,1].map(stars=>all.filter(r=>Number(r.rating)===stars).length);
  const max=Math.max(1,...counts);
  counts.forEach((count,index)=>{const row=node('div',null,'rating-row');const bar=node('span',null,'rating-track');const fill=node('span',null,'rating-fill');fill.style.width=`${count/max*100}%`;bar.append(fill);row.append(node('span',`${5-index} ★`),bar,node('span',String(count)));summary.append(row);});
  function render(){ reviews.replaceChildren(); const list=all.filter(r=>(platform.value==='all'||r.platform===platform.value)&&(rating.value==='all'||String(r.rating)===rating.value)&&[r.title,r.text,r.author].some(v=>String(v||'').toLocaleLowerCase().includes(search.value.trim().toLocaleLowerCase()))); status.textContent=`${list.length} shown · Apple: ${sourceText(s.appleReviews)} · Android: ${sourceText(s.androidReviews)}`; if(!list.length)reviews.append(node('p','No matching reviews in the available sources.')); for(const r of list){const card=node('article',null,'review');card.append(node('small',`${r.platform} · ${time(r.date)}${r.territory?' · '+r.territory:''}`),node('div','★'.repeat(Math.max(0,Math.min(5,Number(r.rating)||0)))+'☆'.repeat(5-Math.max(0,Math.min(5,Number(r.rating)||0))),'stars'));if(r.title)card.append(node('h3',r.title));if(r.text)card.append(node('p',r.text));if(r.author)card.append(node('small',r.author));reviews.append(card);} }
  platform.addEventListener('change',render);rating.addEventListener('change',render);search.addEventListener('input',render);render();message.hidden=true;dashboard.hidden=false;
} catch(error) {message.replaceChildren(node('span',error.message),document.createTextNode(' '));const link=node('a','Open Studio sign in');link.href='/studio';message.append(link);}
