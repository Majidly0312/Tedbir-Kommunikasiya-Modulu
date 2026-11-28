const $ = (selector, root = document) => root.querySelector(selector);
const ROLE = window.TKM_CONFIG?.role || 'supervisor';
const CURRENT_NAME = window.TKM_CONFIG?.displayName || '';
const STATUS_LABELS = {pending:'Gözləyir', approved:'Təsdiqləndi', rejected:'Rədd edildi', accepted:'Qəbul edildi', preparing:'Hazırlanır', delivered:'Çatdırıldı'};
let toastTimer;
let initialMessageScanComplete = false;
let lastSeenMessageId = 0;
let soundEnabled = localStorage.getItem('tkm_sound_enabled') !== 'false';
const messageSound = new Audio('/static/bip.mp3');
messageSound.preload = 'auto';

function updateSoundButton() {
  const button = $('#sound-toggle'); if (!button) return;
  button.textContent = soundEnabled ? 'Səs: Açıq' : 'Səs: Sönülü';
  button.setAttribute('aria-pressed', String(soundEnabled));
}
async function playMessageSound() {
  if (!soundEnabled) return;
  try { messageSound.currentTime = 0; await messageSound.play(); }
  catch (_) { toast('Mesaj səsini aktivləşdirmək üçün ekranda “Səs” düyməsinə toxunun.'); }
}


function toast(message) {
  const el = $('#toast'); if (!el) return;
  el.textContent = message; el.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
}
function node(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined && text !== null) el.textContent = String(text);
  return el;
}
async function api(url, data, method = 'POST') {
  const options = {method, headers:{'Accept':'application/json'}};
  if (data !== undefined) { options.headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(data); }
  const response = await fetch(url, options);
  const result = await response.json().catch(() => ({}));
  if (response.status === 401) { location.href = '/login'; throw new Error('Sessiya bitib.'); }
  if (!response.ok || result.ok === false) throw new Error(result.error || 'Əməliyyat alınmadı.');
  return result;
}
function openModal(id) { document.getElementById(id)?.classList.add('open'); }
function closeModal(id) { document.getElementById(id)?.classList.remove('open'); }

function addMessage(message) {
  const box = $('#messages'); if (!box || box.querySelector(`[data-id="${Number(message.id)}"]`)) return;
  const isNewIncoming = initialMessageScanComplete && Number(message.id) > lastSeenMessageId && message.sender_name !== CURRENT_NAME;
  const article = node('article', `message ${['normal','important','urgent'].includes(message.priority) ? message.priority : 'normal'}`);
  article.dataset.id = message.id;
  const meta = node('div', 'message-meta'); meta.append(node('strong', '', message.sender_name));
  meta.append(node('span', '', `${message.sender_role} · ${message.created_at}`));
  article.append(meta, node('div', 'message-body', message.body), node('div', 'message-foot', `${message.category} · ${message.status}`));
  box.append(article); box.scrollTop = box.scrollHeight;
  lastSeenMessageId = Math.max(lastSeenMessageId, Number(message.id));
  if (isNewIncoming) { playMessageSound(); if (message.priority === 'urgent' && navigator.vibrate) navigator.vibrate([180,80,180]); }
}
async function sendMessage(body, category = 'Mesaj', priority = 'normal') {
  try { const result = await api('/api/message', {body, category, priority}); addMessage(result.message); $('#chat-input').value = ''; }
  catch (error) { toast(error.message); }
}
function quickSend(label, category) {
  const order = category === 'Sifarişlər' || /su lazımdır|çay lazımdır|qəhvə lazımdır|su bitib|isti çay|kömək lazımdır/i.test(label);
  sendMessage(label, order ? 'Sifarişlər' : category, /təcili/i.test(label) ? 'urgent' : 'normal');
}
function renderButtons(buttons) {
  const box = $('#custom-buttons'); if (!box) return;
  box.replaceChildren();
  buttons.forEach(button => {
    const el = node('button', 'quick-btn custom', button.label); el.type = 'button';
    el.dataset.quickLabel = button.label; el.dataset.quickCategory = button.category; box.append(el);
  });
}
function renderBreaks(items) {
  const box = $('#break-list'); if (!box) return;
  box.replaceChildren();
  items.forEach(item => {
    const row = node('div', 'status-row'), info = node('div'), actions = node('div', 'status-actions');
    info.append(node('strong', '', item.requester_name), node('span', '', `${item.minutes} dəq · ${item.created_at}`));
    if (item.note) info.append(node('small', '', item.note));
    actions.append(node('span', `status ${item.status}`, STATUS_LABELS[item.status] || item.status));
    if (ROLE === 'admin' && item.status === 'pending') {
      const yes = node('button', '', 'Təsdiq'); yes.type = 'button'; yes.dataset.breakId = item.id; yes.dataset.breakStatus = 'approved';
      const no = node('button', 'danger', 'Rədd'); no.type = 'button'; no.dataset.breakId = item.id; no.dataset.breakStatus = 'rejected';
      actions.append(yes, no);
    }
    row.append(info, actions); box.append(row);
  });
}
function renderOrders(items) {
  const box = $('#orders-list'); if (!box) return;
  box.replaceChildren();
  items.forEach(item => {
    const row = node('div', 'status-row'), info = node('div'), actions = node('div', 'status-actions');
    info.append(node('strong', '', item.item), node('span', '', `${item.requester_name} · ${item.updated_at}`));
    actions.append(node('span', `status ${item.status}`, STATUS_LABELS[item.status] || item.status));
    if (['admin','presenter'].includes(ROLE)) {
      const select = node('select'); select.setAttribute('aria-label', 'Sifariş statusu'); select.dataset.orderId = item.id;
      [['','Status dəyiş'],['accepted','Qəbul et'],['preparing','Hazırlanır'],['delivered','Çatdırıldı'],['rejected','Rədd et']].forEach(([value,label]) => {
        const option = node('option','',label); option.value = value; select.append(option);
      });
      actions.append(select);
    }
    row.append(info, actions); box.append(row);
  });
}
async function refreshState() {
  try {
    const response = await fetch('/api/state', {headers:{'Accept':'application/json'}});
    if (response.status === 401) { location.href = '/login'; return; }
    if (!response.ok) return;
    const state = await response.json();
    state.messages.forEach(addMessage); renderBreaks(state.breaks); renderOrders(state.orders); renderButtons(state.buttons);
  } catch (_) { /* şəbəkə qısa müddətə kəsilə bilər; növbəti sorğuda yenidən yoxlanılır */ }
}
async function heartbeat() {
  try { await api('/api/heartbeat', {}); } catch (_) { /* növbəti intervalda yenidən cəhd edilir */ }
}

$('#chat-form')?.addEventListener('submit', event => {
  event.preventDefault(); const text = $('#chat-input').value.trim(); if (text) sendMessage(text, 'Mesaj', $('#priority').value);
});
document.addEventListener('click', async event => {
  const quick = event.target.closest('[data-quick-label]');
  if (quick) { quickSend(quick.dataset.quickLabel, quick.dataset.quickCategory); return; }
  const open = event.target.closest('[data-open]'); if (open) { openModal(open.dataset.open); return; }
  const close = event.target.closest('[data-close]'); if (close) { closeModal(close.dataset.close); return; }
  const breakButton = event.target.closest('[data-break-id]');
  if (breakButton) {
    let note = ''; if (breakButton.dataset.breakStatus === 'rejected') note = prompt('Rədd səbəbi (istəyə bağlı):') || '';
    try { await api(`/api/break/${breakButton.dataset.breakId}`, {status:breakButton.dataset.breakStatus, note}); toast('Fasilə sorğusu yeniləndi.'); await refreshState(); }
    catch (error) { toast(error.message); }
  }
});
$('#break-request')?.addEventListener('click', async () => {
  try { await api('/api/break', {minutes:Number($('#break-minutes').value), note:$('#break-note').value}); $('#break-note').value=''; toast('Fasilə sorğusu administratora göndərildi.'); await refreshState(); }
  catch (error) { toast(error.message); }
});
$('#orders-list')?.addEventListener('change', async event => {
  const select = event.target.closest('[data-order-id]'); if (!select || !select.value) return;
  try { await api(`/api/order/${select.dataset.orderId}`, {status:select.value}); toast('Sifariş statusu yeniləndi.'); await refreshState(); }
  catch (error) { toast(error.message); }
});
$('#button-form')?.addEventListener('submit', async event => {
  event.preventDefault();
  try { await api('/api/button', {label:$('#new-button-label').value, category:$('#new-button-category').value});
    closeModal('button-modal'); event.target.reset(); $('#new-button-category').value='Fərdi'; await refreshState(); toast('Fərdi düymə yaradıldı.'); }
  catch (error) { toast(error.message); }
});
$('#pin-form')?.addEventListener('submit', async event => {
  event.preventDefault();
  try { await api('/api/change-pin', {old_pin:$('#old-pin').value, new_pin:$('#new-pin').value}); closeModal('pin-modal'); event.target.reset(); toast('PIN uğurla dəyişdirildi.'); }
  catch (error) { toast(error.message); }
});

window.addEventListener('load', () => {
  const messages = $('#messages'); if (messages) { messages.scrollTop = messages.scrollHeight; messages.querySelectorAll('[data-id]').forEach(el => { lastSeenMessageId = Math.max(lastSeenMessageId, Number(el.dataset.id)); }); }
  updateSoundButton(); initialMessageScanComplete = true;
  $('#sound-toggle')?.addEventListener('click', async () => {
    soundEnabled = !soundEnabled; localStorage.setItem('tkm_sound_enabled', String(soundEnabled)); updateSoundButton();
    if (soundEnabled) { try { messageSound.currentTime = 0; await messageSound.play(); } catch (_) { toast('Brauzer səsə icazə vermədi. Yenidən toxunun.'); } }
  });
  refreshState(); heartbeat();
  setInterval(refreshState, 1300); setInterval(heartbeat, 15000);
});
