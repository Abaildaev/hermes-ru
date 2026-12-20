// Однократная инициализация новой CRM. Пароль читается со стандартного ввода.
// Не меняет пароль существующего владельца. В журнал не выводятся приглашение и сессия.
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const base = 'http://127.0.0.1:8770';
const login = process.argv[2] || 'owner';
const password = readFileSync(0,'utf8').trim();
if (!/^[a-zA-Z][a-zA-Z0-9_.-]{2,31}$/.test(login) || password.length<16 || password.length>150 ||
    /[\x00-\x1f]/.test(password)) throw Error('Проверьте имя владельца и длину нового пароля.');
const command = join(process.env.HOME,'.hermes','scripts','ai-seller');
const state = await fetch(base+'/api/state',{headers:{'x-seller-key':readFileSync(join(process.env.HOME,'ai-recruiter','data','cli.key'),'utf8').trim()},redirect:'error',signal:AbortSignal.timeout(10000)});
if (!state.ok || (await state.json()).users.length) throw Error('Ожидается готовая новая CRM без владельца.');
const link = execFileSync(command,['start-link'],{encoding:'utf8',timeout:15000,stdio:['ignore','pipe','ignore']}).trim();
const token = new URLSearchParams(new URL(link).hash.slice(1)).get('invite');
if (!token) throw Error('Не найдено приглашение для первого входа.');
const post=(name,body,cookie='')=>fetch(base+'/api/'+name,{method:'POST',headers:{Origin:base,'Content-Type':'application/json',Cookie:cookie},body:JSON.stringify(body),redirect:'error',signal:AbortSignal.timeout(15000)});
const res=await post('accept',{token,login,password});
if (!res.ok) throw Error('Не удалось создать владельца CRM. Код '+res.status);
const cookie=res.headers.get('set-cookie').split(';')[0];
if (!(await post('logout',{},cookie)).ok) throw Error('Закройте сеанс установки.');
console.log('Вход владельца создан, сеанс установки закрыт.');
