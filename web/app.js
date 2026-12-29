"use strict";
const $ = id => document.getElementById(id);
const symbols = [
  ['Якорь','<circle cx="32" cy="12" r="6"/><path d="M32 18V55M18 25H46M8 35Q10 51 32 55Q54 51 56 35M6 45L8 35L17 39M47 39L56 35L58 45"/>'],
  ['Медуза','<path d="M8 33C8-1 56-1 56 33Q50 40 44 33Q38 40 32 33Q26 40 20 33Q14 40 8 33M15 38C23 47 10 47 16 54M27 39C35 47 22 50 28 59M40 38C32 45 45 50 38 56M50 38Q46 45 53 50M18 25Q18 20 24 17"/>'],
  ['Рыба','<path d="M17 31Q39 6 59 32Q39 58 17 33L5 44V20L17 31M42 20Q33 32 42 44M25 25L31 32L25 38"/><circle cx="47" cy="30" r="1.5"/>'],
  ['Ракушка','<path d="M26 51L6 29Q3 18 15 18Q16 10 24 12Q32 4 40 12Q48 10 49 18Q61 18 58 29L38 51ZM15 18L28 46M25 13L31 46M39 13L34 46M49 18L37 46M26 56H38"/>'],
  ['Маяк','<path d="M10 55H54M21 53L25 25H39L43 53M20 24H44M25 23V13H39V23M20 13L32 5L44 13M7 16L15 19M49 19L57 16M24 37L39 30M23 47L41 40"/>'],
  ['Кит','<path d="M7 36Q10 17 29 22C43 25 41 41 51 31Q42 29 43 20L52 22L60 16Q63 30 55 31C52 58 9 59 7 36ZM8 37Q14 42 25 39M26 15L22 7M33 15L38 8"/><circle cx="22" cy="31" r="1.5"/>']
];
const compass='<g stroke="#86c8c9" stroke-width="1.4"><circle cx="32" cy="32" r="20"/><circle cx="32" cy="32" r="25" stroke-dasharray="1 5.54"/><path d="M18 18L46 46M18 46L46 18"/></g><path fill="#f3d09a" stroke="none" d="M32 3L37 27L61 32L37 37L32 61L27 37L3 32L27 27Z"/><circle cx="32" cy="32" r="4" fill="#16485d" stroke="none"/>';
let account, state, registering=false, busy=false;
async function request(path,method='GET',data,retry=true){
  const headers={};
  if(data) headers['Content-Type']='application/json';
  if(account) headers.Authorization='Bearer '+account.access;
  const r=await fetch('/api/'+path,{method,headers,body:JSON.stringify(data),cache:'no-store'});
  if(r.status===401 && retry && account && !['auth/login','auth/refresh'].includes(path)){
    await renew();
    return request(path,method,data,false);
  }
  if(r.status===204) return;
  const result=await r.json();
  if(!r.ok) throw Object.assign(new Error(result.detail),{status:r.status});
  return result;
}
function signedOut(){
  account=state=null;
  $('gate').hidden=false;
  $('play').hidden=true;
  $('password').value='';
  $('exit').hidden=true;
}
async function renew(){
  const refresh=async()=>{
    const next=await request('auth/refresh','POST');
    if(account && next.id!==account.id) throw Object.assign(new Error('Пользователь изменился. Обновите страницу.'),{status:401});
    account=next;
  };
  return navigator.locks ? navigator.locks.request('nautilus-auth',refresh) : refresh();
}
async function perform(fn){
  if(busy) return;
  busy=true;
  $('message').textContent='';
  try{await fn();}
  catch(e){
    if(e.status===401 && account) signedOut();
    $('message').textContent=e.status ? e.message : 'Нет связи с сервером. Проверьте сеть и обновите страницу.';
    if(e.status===409 && account) await load();
  }finally{busy=false;}
}
async function load(){
  render(await request('progress'));
}
function render(s){
  const wasFocused=document.activeElement.closest("#board .card");
  state=s;
  $('gate').hidden=true;
  $('play').hidden=false;
  $('exit').hidden=false;
  $('name').textContent='ИГРОК / '+account.login;
  for(const key of ['moves','score','best']) $(key).textContent=s[key];
  $('pairs').textContent=s.pairs+' / 6';
  const up=s.cards.filter(x=>x!==null).length-s.matched.length;
  $('info').textContent=s.won?'Все пары найдены! Итог — '+s.score+' очков.':up===1?'Найдите вторую такую же карту.':up===2?'Карты разные. Выберите первую карту новой пары.':'Открывайте по две карты. Найдите все 6 пар.';
  s.cards.forEach((face,i)=>{
    const card=$('board').children[i];
    const done=s.matched.includes(i);
    card.disabled=done;
    card.className='card'+(done?' done':face!==null?' open':'');
    card.setAttribute('aria-label','Карта '+(i+1)+', '+(face===null?'закрыта':symbols[face][0])+(done?', пара найдена':''));
    card.innerHTML='<svg viewBox="0 0 64 64" aria-hidden="true" fill="none" stroke="#113e50" stroke-linecap="round" stroke-linejoin="round" stroke-width="3.3">'+(face===null?compass:symbols[face][1])+'</svg>';
  });
  if(wasFocused?.disabled) (s.won ? $("reset") : document.querySelector(".card:enabled")).focus();
}
for(let card=0;card<12;card++){
  const el=document.createElement('button');
  el.onclick=()=>perform(async()=>render(await request('progress','PATCH',{card,version:state.version})));
  $('board').append(el);
}
$('reset').onclick=()=>perform(async()=>{
  if(state.won || confirm('Начать заново? Текущая партия будет сброшена.'))
    render(await request('progress/reset','POST',{version:state.version}));
});
$('mode').onclick=()=>{
  registering=!registering;
  $('heading').textContent=registering?'Регистрация':'Вход в игру';
  $('enter').textContent=registering?'Зарегистрироваться':'Войти';
  $('password').autocomplete=registering?'new-password':'current-password';
  $('mode').textContent=registering?'Уже есть аккаунт':'Создать аккаунт';
  $('message').textContent='';
};
$('auth').onsubmit=e=>{
  e.preventDefault();
  perform(async()=>{
    const data={login:$('login').value,password:$('password').value};
    if(registering){
      await request('auth/register','POST',data);
      $('mode').click();
    }
    account=await request('auth/login','POST',data);
    $('password').value='';
    await load();
  });
};
$('exit').onclick=()=>perform(async()=>{await request('auth/logout','POST');signedOut();});
$('ranking').onclick=()=>perform(async()=>{
  const rows=await request('leaderboard');
  $('list').textContent=rows.length?'':'Завершите первую партию, чтобы попасть в рейтинг.';
  for(const r of rows){
    const li=document.createElement('li'),b=document.createElement('b');
    b.textContent=r.best;
    li.append(b,r.login);
    $('list').append(li);
  }
  $('records').showModal();
});
$('close').onclick=()=>$('records').close();
perform(async()=>{
  if(!document.cookie.split("; ").includes("sea_session=1")) return;
  try{await renew();await load();}
  catch(e){if(e.status!==401)throw e;signedOut();}
});
