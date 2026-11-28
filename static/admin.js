const $ = (selector, root = document) => root.querySelector(selector);
const ROLE_LABELS = {admin:'İdarəçi', presenter:'Aparıcı', supervisor:'Nəzarətçi'};
const CURRENT_ADMIN_ID = Number(window.TKM_ADMIN_ID || 0);
const STATUS_LABELS = {pending:'Gözləyir', approved:'Təsdiqləndi', rejected:'Rədd edildi', accepted:'Qəbul edildi', preparing:'Hazırlanır', delivered:'Çatdırıldı'};
let toastTimer;
function el(tag, cls, text) { const n=document.createElement(tag); if(cls)n.className=cls; if(text!==undefined&&text!==null)n.textContent=String(text); return n; }
function toast(text) { const box=$('#toast'); box.textContent=text; box.classList.add('show'); clearTimeout(toastTimer); toastTimer=setTimeout(()=>box.classList.remove('show'),2600); }
async function api(url,data,method='POST') {
  const options={method,headers:{Accept:'application/json'}};
  if(data!==undefined){options.headers['Content-Type']='application/json';options.body=JSON.stringify(data);}
  const response=await fetch(url,options); const result=await response.json().catch(()=>({}));
  if(response.status===401){location.href='/login';throw new Error('Sessiya bitib.');}
  if(!response.ok||result.ok===false)throw new Error(result.error||'Əməliyyat alınmadı.'); return result;
}
function renderStats(s) {
  const box=$('#stats-grid'); box.replaceChildren();
  [['İstifadəçilər',s.active_users+' / '+s.users],['Onlayn heyət',s.online],['Mesajlar',s.messages],['Gözləyən sifarişlər',s.pending_orders],['Gözləyən fasilələr',s.pending_breaks]].forEach(([label,value])=>{
    const card=el('div','stat-card');card.append(el('span','',label),el('strong','',value));box.append(card);
  });
}
function rowInfo(title,sub){const info=el('div','admin-row-info');info.append(el('strong','',title));if(sub)info.append(el('small','',sub));return info;}
function renderUsers(items){const box=$('#admin-users');box.replaceChildren();
  items.forEach(user=>{const row=el('div','admin-row'),info=rowInfo(user.display_name,`${user.username} · ${ROLE_LABELS[user.role]||user.role} · ${user.active?'Aktiv':'Deaktiv'}`),actions=el('div','admin-actions');
    const pin=el('button','outline','PIN yenilə');pin.type='button';pin.addEventListener('click',async()=>{const value=prompt(`${user.display_name} üçün yeni PIN (4–12 rəqəm):`);if(value===null)return;try{await api(`/api/admin/users/${user.id}/pin`,{pin:value});toast('PIN yeniləndi. İstifadəçinin əvvəlki sessiyaları bağlandı.');await refresh();}catch(e){toast(e.message);}});
    actions.append(pin);
    if(user.id!==CURRENT_ADMIN_ID){const toggle=el('button',user.active?'danger':'outline',user.active?'Deaktiv et':'Aktiv et');toggle.type='button';toggle.addEventListener('click',async()=>{if(!confirm(`${user.display_name} hesabının statusu dəyişdirilsin?`))return;try{await api(`/api/admin/users/${user.id}/active`,{active:!user.active});toast('Hesab statusu yeniləndi.');await refresh();}catch(e){toast(e.message);}});actions.append(toggle);}
    row.append(info,actions);box.append(row);
  }); if(!items.length)box.append(el('p','empty-state','İstifadəçi yoxdur.'));
}
function renderSessions(items){const box=$('#admin-sessions');box.replaceChildren();
  items.forEach(s=>{const row=el('div','admin-row'),info=rowInfo(s.display_name,`${ROLE_LABELS[s.role]||s.role} · Son aktivlik: ${s.last_seen} · ${s.user_agent||'Cihaz məlumatı yoxdur'}`),actions=el('div','admin-actions');
    const revoke=el('button','danger','Sessiyanı bağla');revoke.type='button';revoke.addEventListener('click',async()=>{try{await api(`/api/admin/sessions/${s.id}/revoke`,{});toast('Sessiya bağlandı.');await refresh();}catch(e){toast(e.message);}});actions.append(revoke);row.append(info,actions);box.append(row);
  });if(!items.length)box.append(el('p','empty-state','Hazırda onlayn istifadəçi yoxdur.'));
}
function renderOrders(items){const box=$('#admin-orders');box.replaceChildren();items.forEach(o=>{const row=el('div','admin-row'),info=rowInfo(o.item,`${o.requester_name} · ${o.updated_at}`),status=el('span',`status ${o.status}`,STATUS_LABELS[o.status]||o.status);row.append(info,status);box.append(row);});if(!items.length)box.append(el('p','empty-state','Sifariş yoxdur.'));}
function renderBreaks(items){const box=$('#admin-breaks');box.replaceChildren();items.forEach(b=>{const row=el('div','admin-row'),info=rowInfo(`${b.requester_name} — ${b.minutes} dəqiqə`,`${b.created_at}${b.note?' · '+b.note:''}`),status=el('span',`status ${b.status}`,STATUS_LABELS[b.status]||b.status);row.append(info,status);box.append(row);});if(!items.length)box.append(el('p','empty-state','Fasilə sorğusu yoxdur.'));}
function renderButtons(items){const box=$('#admin-buttons');box.replaceChildren();items.forEach(b=>{const row=el('div','admin-row'),info=rowInfo(b.label,b.category),actions=el('div','admin-actions'),remove=el('button','danger','Sil');remove.type='button';remove.addEventListener('click',async()=>{if(!confirm(`“${b.label}” düyməsi silinsin?`))return;try{await api(`/api/admin/buttons/${b.id}`,undefined,'DELETE');toast('Düymə silindi.');await refresh();}catch(e){toast(e.message);}});actions.append(remove);row.append(info,actions);box.append(row);});if(!items.length)box.append(el('p','empty-state','Fərdi düymə yaradılmayıb.'));}
async function heartbeat(){try{await api('/api/heartbeat',{});}catch(_){}}
async function refresh(){try{const [summary,data]=await Promise.all([api('/api/admin/summary'),api('/api/admin/data')]);renderStats(summary);renderUsers(data.users);renderSessions(data.sessions);renderOrders(data.orders);renderBreaks(data.breaks);renderButtons(data.buttons);}catch(e){toast(e.message);}}
$('#admin-user-form').addEventListener('submit',async event=>{event.preventDefault();const data=Object.fromEntries(new FormData(event.target));try{await api('/api/admin/users',data);event.target.reset();toast('Yeni istifadəçi yaradıldı.');await refresh();}catch(e){toast(e.message);}});
$('#refresh-admin').addEventListener('click',refresh);
window.addEventListener('load',()=>{refresh();heartbeat();setInterval(refresh,7000);setInterval(heartbeat,15000);});
