/* Pure helpers. Existing shifts_v1 schema is preserved. */
(function(root) {
  'use strict';
  const dateKey = (y,m,d) => [y,String(m+1).padStart(2,'0'),String(d).padStart(2,'0')].join('-');
  const positive = n => Number.isFinite(Number(n)) ? Math.max(0,Number(n)) : 0;
  const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
  const own = (o,k) => Object.prototype.hasOwnProperty.call(o,k);
  function equal(a,b) {
    if (a === b) return true;
    if (Array.isArray(a) && Array.isArray(b)) return a.length===b.length && a.every((v,i)=>equal(v,b[i]));
    return object(a)&&object(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>own(b,k)&&equal(a[k],b[k]));
  }
  // Three-way merge: concurrent edits to the same value stop sync, never guess.
  // Arrays (e.g. transactions) are atomic, so even deletion conflicts are safe.
  function merge(base,local,remote) {
    const conflicts=[];
    function walk(b,l,r,path) {
      if(equal(l,r)) return l;
      if(equal(l,b)) return r;
      if(equal(r,b)) return l;
      if(object(b)&&object(l)&&object(r)) {
        const entries=[];
        for(const k of new Set([...Object.keys(b),...Object.keys(l),...Object.keys(r)])) {
          const value=walk(own(b,k)?b[k]:undefined,own(l,k)?l[k]:undefined,own(r,k)?r[k]:undefined,path.concat(k));
          if(value!==undefined) entries.push([k,value]);
        }
        return Object.fromEntries(entries);
      }
      conflicts.push(path.join('.')||'данные');
      return l;
    }
    const value=walk(base,local,remote,[]);
    return {value,conflicts};
  }
  function month(state,prefix,today) {
    let worked=0, planned=0, actualHours=0, plannedHours=0, plannedShifts=0, actualShifts=0;
    for(const [key,day] of Object.entries(state.days||{})) {
      if(!key.startsWith(prefix+'-')||!object(day)) continue;
      const hours=positive(day.hours);
      const rate=day.rate!==undefined&&day.rate!==null&&day.rate!==''?positive(day.rate):positive(state.rate);
      const amount=hours*rate+positive(day.bonus);
      planned+=amount; plannedHours+=hours;
      if(day.type==='day'||day.type==='night'||day.type==='extra'||hours>0) plannedShifts++;
      if(key<=today){worked+=amount;actualHours+=hours;if(hours>0)actualShifts++;}
    }
    let expenses=0,income=0;
    for(const e of state.budgetEntries||[]) if(e&&String(e.date).startsWith(prefix+'-')){
      if(e.type==='expense') expenses+=positive(e.amount);
      if(e.type==='income') income+=positive(e.amount);
    }
    const deduction=positive(state.deductions?.[prefix]);
    return {worked,planned,actualHours,plannedHours,plannedShifts,actualShifts,expenses,income,deduction,earnedNet:worked-deduction,plannedNet:planned-deduction,balance:planned-deduction+income-expenses};
  }
  function plan(days,{start,pattern,hours,type,count}) {
    if(!/^\d{4}-\d{2}-\d{2}$/.test(start)||!['2/2','4/2','5/2','3/3'].includes(pattern)||!['day','night'].includes(type)||!Number.isFinite(hours)||hours<=0||hours>24||!Number.isInteger(count)||count<1||count>92) throw Error('Проверь параметры графика');
    const d=new Date(start+'T12:00:00Z');
    if(!Number.isFinite(d.getTime())||d.toISOString().slice(0,10)!==start) throw Error('Неверная дата');
    const [work,rest]=pattern.split('/').map(Number);
    const additions=[]; let skipped=0;
    for(let i=0;i<count;i++){
      const key=d.toISOString().slice(0,10); const on=i%(work+rest)<work;
      if(own(days,key)) skipped++;
      else additions.push([key,{type:on?type:'off',hours:on?hours:0,bonus:0}]);
      d.setUTCDate(d.getUTCDate()+1);
    }
    return {additions,skipped,shifts:additions.filter(([,d])=>d.hours>0).length};
  }
  function csv(state,prefix) {
    const rows=[['Дата','Тип','Часы','Ставка PLN','Бонус PLN','Начислено PLN']];
    const names={day:'Дневная',night:'Ночная',extra:'Доп. смена',off:'Выходной'};
    for(const [key,day] of Object.entries(state.days||{}).sort(([a],[b])=>a.localeCompare(b))) {
      if(!key.startsWith(prefix+'-')||!object(day))continue;
      const h=positive(day.hours),r=day.rate!==undefined&&day.rate!==null&&day.rate!==''?positive(day.rate):positive(state.rate),b=positive(day.bonus);
      rows.push([key,names[day.type]||'Без типа',h,r,b,h*r+b]);
    }
    return '\ufeff'+rows.map(row=>row.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(';')).join('\r\n');
  }
  const api={equal,merge,month,plan,csv,dateKey};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else root.ShiftsWorkspace=api;
})(typeof globalThis!=='undefined'?globalThis:this);
