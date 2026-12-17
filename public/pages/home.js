import { api, chart, startPolling, toast } from '/assets/app.js';
import { bleSnapshot, onBleTelemetry, setBlePump } from '/assets/ble.js';

const q = selector => document.querySelector(selector);
let lastMoisture = null;
let manualDuration = 10;

function renderBle(payload = {}) {
  const connected = Boolean(payload.deviceId && payload.connected);
  q('#online').textContent = connected ? 'BLE connected' : 'BLE disconnected';
  q('#offline').hidden = connected;
  q('.status .dot')?.classList.toggle('off', !connected);
  if (!connected) return;
  const moisture = Number(payload.moisturePct);
  q('#soil').textContent = Number.isFinite(moisture) ? `${Math.round(moisture)}%` : '—';
  q('#gauge').style.setProperty('--value', `${Number.isFinite(moisture) ? moisture : 0}%`);
  q('#soilLabel').textContent = moisture < 35 ? 'Dry' : moisture >= 60 ? 'Wet' : 'Good';
  q('#temp').textContent = payload.tempC == null ? '—' : Number(payload.tempC).toFixed(1);
  q('#humidity').textContent = payload.humidityPct == null ? '—' : Number(payload.humidityPct).toFixed(0);
  q('#mode').textContent = payload.pumpOn ? 'PUMP ON' : 'BLE';
  if (lastMoisture !== moisture) ['#soil', '#temp', '#humidity'].forEach(selector => {
    const element = q(selector);
    element.classList.remove('value-updated');
    requestAnimationFrame(() => element.classList.add('value-updated'));
  });
  lastMoisture = moisture;
}

async function load() {
  if (bleSnapshot()?.connected) {
    renderBle(bleSnapshot());
    return;
  }
  try {
    const [status, history, events, settings] = await Promise.all([api('/status'), api('/history?range=1h'), api('/events'), api('/settings')]);
    q('#online').textContent = status.online ? 'Online' : 'Offline';
    q('#offline').hidden = status.online;
    q('.status .dot')?.classList.toggle('off', !status.online);
    const latest = status.latest;
    q('#soil').textContent = latest ? `${Math.round(latest.moisture_pct)}%` : '—';
    q('#gauge').style.setProperty('--value', `${latest?.moisture_pct || 0}%`);
    q('#soilLabel').textContent = (latest?.moisture_pct || 0) < settings.startBelowPct ? 'Dry' : (latest?.moisture_pct || 0) >= settings.stopAbovePct ? 'Wet' : 'Good';
    q('#dry').textContent = settings.startBelowPct;
    q('#wet').textContent = settings.stopAbovePct;
    chart(q('#soilSpark'), history.points, ['moisture_pct']);
    q('#feed').replaceChildren(...events.events.map(item => { const p = document.createElement('p'); p.textContent = new Date(item.ts * 1000).toLocaleTimeString() + ' · ' + (item.reason || item.type); return p; }));
  } catch (error) {
    if (error.message !== 'login') toast('Connect the ESP32 over Bluetooth from the Device page');
  }
  renderBle(bleSnapshot());
}

async function pumpCommand(on) {
  try {
    if (bleSnapshot()?.connected) await setBlePump(on);
    else await api('/manual', { method: 'POST', body: JSON.stringify({ action: on ? 'pump_on' : 'pump_off', durationSec: manualDuration }) });
    toast(on ? 'Pump command sent over BLE' : 'Pump stopped over BLE');
  } catch (error) { toast(error.message); }
}

q('#pump').onclick = () => pumpCommand(true);
q('#stop').onclick = () => pumpCommand(false);
const stopPolling = startPolling(load);
q('#auto').onclick = () => { q('#manualPanel').hidden = true; q('#mode').textContent = 'AUTO'; };
q('#manual').onclick = () => { q('#manualPanel').hidden = false; q('#mode').textContent = 'MANUAL'; };
document.querySelectorAll('[data-min]').forEach(button => button.onclick = () => { manualDuration = Number(button.dataset.min) * 60; q('#command').textContent = `Manual run: ${button.dataset.min} minutes`; });
const unsubscribeBle = onBleTelemetry(renderBle);
window.addEventListener('agro:before-navigate', () => { stopPolling(); unsubscribeBle(); }, { once: true });
