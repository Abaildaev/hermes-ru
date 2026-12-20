'use strict';
const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e;};
const btn=(text,handler,cls)=>{const e=el('button',text,cls);e.type='button';e.onclick=handler;return e;};
const icons={settings:'M4 6h8m4 0h4M4 18h2m4 0h10M14 3v6M8 15v6',plane:'M21 3 3 10l8 3 3 8 7-18ZM11 13 21 3',send:'M12 20V4m-7 7 7-7 7 7',down:'m6 9 6 6 6-6',clip:'m8 12 7-7a4 4 0 1 1 6 5L11 20a6 6 0 0 1-9-8l10-9m6 4L9 16a2 2 0 0 1-3-3l8-8'};
for(const node of document.querySelectorAll('[data-icon]'))node.innerHTML='<svg viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" fill="none"><path d="'+icons[node.dataset.icon]+'"/></svg>';
const providers={ou:'OpenUncensored',ds:'DeepSeek'};
const urls={ou:'https://openuncensored.com/',ds:'https://platform.deepseek.com/api_keys'};
let state,id=null,selected,image=null,busy=false,read=0;
const find=name=>state.models.find(m=>m.id===name);
function notice(message=''){
  for(const name of ['problem','warning'])$(name).hidden=true;
  const tag=$($('dialog').open?'warning':'problem');
  tag.textContent=message;tag.hidden=!message;
}
async function api(path,body){
  const response=await fetch('/api/'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Hermes-RU':'1'},body:JSON.stringify(body)});
  const data=await response.json().catch(()=>({error:'Нет ответа от сервера. Обновите страницу.'}));
  if(!response.ok)throw Error(data.error);
  return data;
}
function handle(error){notice(error instanceof TypeError?'Нет связи с сервером. Повторите попытку.':error.message);}
async function change(data){
  notice();
  try{state=await api('settings',data);draw();return true;}catch(e){handle(e);return false;}
}
function photo(url){
  image=url;$('attached').hidden=!url;
  if(url)$('preview').src=url;else $('preview').removeAttribute('src');
}
function fresh(){
  if(busy)return;
  read++;id=null;$('messages').replaceChildren();$('prompt').value='';photo(null);
  document.body.classList.remove('expanded');notice();draw();$('prompt').focus();
}
function draw(){
  const m=find(selected), saved=state.keys[m.provider];
  $('active').textContent=m.label;
  $('account').textContent=saved?'Настройки':'Добавить ключ';
  $('status').classList.toggle('saved',saved);
  $('tgState').textContent=state.telegram.name?'Подключён':'';
  $('welcome').hidden=!!id || busy;
  $('headline').textContent=saved?'Чем могу помочь?':'Подключите Hermes';
  $('subtitle').textContent=saved?providers[m.provider]+' · '+m.label:m.provider==='ou'?'Один ключ OpenUncensored для четырёх моделей. Можно сменить модель в меню сверху.':'Для оригинального DeepSeek понадобится отдельный ключ. Другие модели подключаются через OpenUncensored.';
  $('intro').hidden=saved;$('tips').hidden=!saved;$('composer').hidden=!saved;
  $('key').placeholder=m.provider==='ou'?'ou-…':'sk-…';$('providerLabel').textContent='Ключ '+providers[m.provider];
  $('getKey').href=urls[m.provider];$('switch').textContent=m.provider==='ou'?'Выбрать оригинальный DeepSeek':'Выбрать OpenUncensored';
  $('hint').textContent=saved?'Клавиша Enter отправляет сообщение. Shift + Enter добавляет строку.':'Ключ сохраняется на вашем сервере. Проверка пройдёт при первом сообщении.';
  $('clip').hidden=!m.vision;$('mode').textContent=m.vision?'Текст и фото до 8 МБ':'Только текст';
  $('history').replaceChildren();
  if(!state.chats.length)$('history').append(el('p','Здесь появятся ваши диалоги'));
  for(const chat of state.chats){
    const row=el('div',null,'item'+(chat.id===id?' active':''));
    const open=btn(chat.title,()=>view(chat));open.title=chat.title;
    const del=btn('×',async()=>{
      if(busy||!confirm('Удалить этот диалог и его вложения?'))return;
      try{state=await api('delete',{id:chat.id});if(id===chat.id)fresh();else draw();}catch(e){handle(e);}
    });del.setAttribute('aria-label','Удалить диалог');
    row.append(open,del);$('history').append(row);
  }
  for(const key of ['send','prompt','clip','new','models','status','prefs','telegram','remove'])$(key).disabled=busy;
}
function turn(question,url,model,reply){
  const box=el('article',null,'turn'),q=el('div',question,'question'), by=el('div',null,'reply');
  if(url){
    const pic=el('img');pic.src=url;pic.alt='Фотография';pic.loading='lazy';
    if(url.startsWith('/')){const a=el('a');a.href=url;a.target='_blank';a.rel='noopener';a.append(pic);q.prepend(a);}else q.prepend(pic);
  }
  const icon=el('img');icon.src='/mark.svg';icon.alt='';
  by.append(icon,el('b','Hermes'),el('span',model.label));
  box.append(q,by,el('p',reply||'Готовлю ответ…',reply?'':'pending'));$('messages').append(box);return box;
}
async function view(chat,after=false){
  if(busy)return;
  if(!after&&($('prompt').value||image)&&!confirm('Открыть другой чат и убрать черновик?'))return;
  const seq=++read;
  try{
    const turns=await api('chats/'+chat.id);
    if(read!==seq||busy)return;
    id=chat.id;selected=chat.model;photo(null);$('prompt').value='';
    document.body.classList.remove('expanded');
    $('messages').replaceChildren();draw();
    for(const item of turns)turn(item.question,item.photo?'/api/photo/'+item.n:null,find(item.model),item.answer);
    $('scroll').scrollTop=$('scroll').scrollHeight;
  }catch(e){handle(e);}
}
async function pick(m){
  const reset=id&&find(selected).provider!==m.provider;
  if(reset&&!confirm('Для другого провайдера откроется новый чат. Текущий останется в истории. Перейти?'))return;
  if(image&&!m.vision){notice('Сначала уберите прикреплённое фото.');return;}
  if(!await change({action:'model',model:m.id}))return;
  selected=m.id;$('dialog').close();$('key').value='';notice();if(reset)fresh();else draw();
}
function dialog(name,title){
  notice();document.body.classList.remove('expanded');
  for(const item of ['choices','settings','link'])$(item).hidden=item!==name;
  $('caption').textContent=title;$('dialog').showModal();
}
$('models').onclick=()=>{
  $('choices').replaceChildren();
  for(const p of ['ou','ds']){
    $('choices').append(el('h3',providers[p]+(p==='ds'?' · резерв':'')+(state.keys[p]?' · ключ сохранён':'')));
    for(const m of state.models.filter(m=>m.provider===p)){
      const row=btn('',()=>pick(m),'option'+(selected===m.id?' selected':'')),label=el('span',m.label);
      label.append(el('small',(p==='ou'?'Uncensored · ':'')+(m.vision?'Текст и фото':'Только текст')));
      row.append(label,el('b',selected===m.id?'✓':''));$('choices').append(row);
    }
  }
  dialog('choices','Выбор модели');
};
function settings(){
  $('keys').replaceChildren();
  for(const p of ['ou','ds']){
    const row=el('form',null,'keyrow'),line=el('div',null,'inline'),input=el('input');
    Object.assign(input,{type:'password',autocomplete:'off',required:true,maxLength:500,placeholder:state.keys[p]?'Новый ключ':p==='ou'?'ou-…':'sk-…'});
    const label=el('label',providers[p]+(p==='ou'?' · 4 модели':' · резерв')+(state.keys[p]?' · ключ сохранён':''));input.setAttribute('aria-label',label.textContent);
    const save=el('button',state.keys[p]?'Заменить':'Сохранить','primary');
    line.append(input,save);row.append(label,line);
    row.onsubmit=async e=>{e.preventDefault();if(await change({action:'key',provider:p,key:input.value})){input.value='';if(!id)selected=state.selected;draw();settings();}};
    if(state.keys[p])row.append(btn('Удалить ключ',async()=>{if(confirm('Удалить ключ '+providers[p]+'?')&&await change({action:'remove',provider:p}))settings();},'danger'));
    $('keys').append(row);
  }
  $('tools').checked=state.tools;
  dialog('settings','Ключи и инструменты');
}
$('tools').onchange=async()=>{if(!await change({action:'tools',enabled:$('tools').checked}))$('tools').checked=state.tools;};
$('prefs').onclick=$('status').onclick=settings;
$('telegram').onclick=()=>{
  const tg=state.telegram;
  $('botFields').hidden=!!tg.name;$('disconnect').hidden=!tg.name;
  $('botStatus').textContent=tg.name?'Бот @'+tg.name+' · '+find(tg.model).label+'. Команда /model меняет модель, /new начинает новый чат. '+tg.error:'';
  $('botModel').replaceChildren(...state.models.map(m=>new Option(m.label,m.id,false,m.id===selected)));
  dialog('link','Личный бот Telegram');
};
$('link').onsubmit=async e=>{e.preventDefault();if(await change({action:'telegram',bot:$('bot').value,owner:$('owner').value,model:$('botModel').value})){$('bot').value='';$('telegram').click();}};
$('disconnect').onclick=async()=>{if(confirm('Отключить бота Telegram?')&&await change({action:'disconnect'}))$('telegram').click();};
$('close').onclick=()=>$('dialog').close();
$('dialog').onclose=()=>{$('bot').value='';$('keys').replaceChildren();};
$('switch').onclick=()=>pick(state.models[find(selected).provider==='ou'?4:0]);
$('connect').onsubmit=async e=>{e.preventDefault();if(await change({action:'key',provider:find(selected).provider,key:$('key').value})){$('key').value='';$('prompt').focus();}};
$('new').onclick=()=>{if((!image&&!$('prompt').value)||confirm('Убрать черновик и начать новый чат?'))fresh();};
$('open').onclick=()=>document.body.classList.add('expanded');
$('shut').onclick=$('shade').onclick=()=>document.body.classList.remove('expanded');
$('clip').onclick=()=>$('file').click();
$('remove').onclick=()=>photo(null);
function attach(file){
  if(!file||busy)return;
  if(!find(selected).vision)return notice('Для фото выберите DeepSeek.');
  if(!['image/jpeg','image/webp','image/png'].includes(file.type)||!file.size||file.size>8388608)return notice('Выберите PNG, JPEG или WebP до 8 МБ.');
  const reader=new FileReader(),seq=read;
  reader.onload=()=>{if(!busy&&seq===read&&find(selected).vision){photo(reader.result);notice();$('prompt').focus();}};
  reader.readAsDataURL(file);
}
$('file').onchange=e=>{attach(e.target.files[0]);e.target.value='';};
$('prompt').onpaste=e=>{const file=[...e.clipboardData.files].find(f=>f.type.startsWith('image/'));if(file){e.preventDefault();attach(file);}};
$('prompt').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('composer').requestSubmit();}};
$('prompt').oninput=()=>{const e=$('prompt');e.style.height='auto';e.style.height=e.scrollHeight+'px';};
$('tips').onclick=e=>{if(e.target.tagName==='BUTTON'){$('prompt').value=e.target.textContent;$('prompt').focus();}};
$('composer').onsubmit=async e=>{
  e.preventDefault();
  const text=$('prompt').value.trim(),url=image;
  if(busy||(!text&&!url))return;
  busy=true;read++;notice();$('prompt').value='';$('prompt').oninput();photo(null);draw();
  const pending=turn(text,url,find(selected));$('scroll').scrollTop=$('scroll').scrollHeight;
  try{
    const res=await api('send',{model:selected,text,image:url,id});
    state=res.state;id=res.id;busy=false;draw();
    const reply=pending.querySelector('.pending');reply.className='';reply.textContent=res.reply;
    $('scroll').scrollTop=$('scroll').scrollHeight;
  }catch(e){pending.remove();$('prompt').value=text;photo(url);handle(e);}
  finally{busy=false;draw();$('prompt').focus();}
};
api('state').then(data=>{state=data;selected=data.selected;draw();}).catch(handle);
