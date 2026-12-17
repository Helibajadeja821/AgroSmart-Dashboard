import { bleSupported, connectBle, onBleTelemetry, setBlePump } from '/assets/ble.js';
import { toast } from '/assets/app.js';

const q = selector => document.querySelector(selector);
const dialog = q('#connectDialog');
const connectButton = q('#connectDevice');
const bleButton = q('#bleConnect');

function render(payload = {}) {
  const connected = payload.connected !== false;
  q('#bleStatus').textContent = connected ? 'Bluetooth connected' : 'Bluetooth disconnected';
  q('#bleStatus').className = `pill ${connected ? 'online' : ''}`;
  const temp = payload.tempC == null ? '—' : Number(payload.tempC).toFixed(1);
  const humidity = payload.humidityPct == null ? '—' : Number(payload.humidityPct).toFixed(0);
  q('#bleTelemetry').textContent = Number.isFinite(payload.moisturePct)
    ? `Soil ${Math.round(payload.moisturePct)}% · ${temp}°C · ${humidity}% RH`
    : 'Waiting for sensor data';
  q('#blePumpOn').disabled = !connected;
  q('#blePumpOff').disabled = !connected;
  q('#deviceCount').textContent = connected && payload.deviceId ? '1 device' : '0 devices';
  const list = q('#devices');
  list.replaceChildren();
  const item = document.createElement('article');
  item.className = 'device-row';
  const title = document.createElement('div');
  const name = document.createElement('strong');
  name.textContent = payload.deviceId || 'AgroSmart ESP32';
  const detail = document.createElement('span');
  detail.className = 'muted';
  detail.textContent = connected ? 'Direct browser BLE connection' : 'Connect from the button above';
  title.append(name, detail);
  const state = document.createElement('div');
  state.className = `device-meta ${connected ? 'online' : 'offline'}`;
  state.textContent = connected ? 'Connected' : 'Offline';
  item.append(title, state);
  list.append(item);
}

async function connect() {
  q('#pairingError').textContent = '';
  if (!bleSupported()) {
    q('#pairingError').textContent = 'Use Chrome or Edge on HTTPS to connect with Web Bluetooth.';
    return;
  }
  bleButton.disabled = true;
  try {
    await connectBle();
    dialog.close();
    toast('ESP32 connected over Bluetooth');
  } catch (error) {
    q('#pairingError').textContent = error.name === 'NotFoundError' ? 'No device selected.' : error.message;
  } finally {
    bleButton.disabled = false;
  }
}

connectButton.onclick = () => { q('#pairingError').textContent = ''; dialog.showModal(); };
q('#closeDialog').onclick = () => dialog.close();
bleButton.onclick = connect;
q('#blePumpOn').onclick = () => setBlePump(true).then(() => toast('LED/relay turned on')).catch(error => toast(error.message));
q('#blePumpOff').onclick = () => setBlePump(false).then(() => toast('LED/relay turned off')).catch(error => toast(error.message));
render({ connected: false });
const unsubscribeBle = onBleTelemetry(render);
window.addEventListener('agro:before-navigate', unsubscribeBle, { once: true });
