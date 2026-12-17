const SERVICE_UUID = '7b7a0001-5a11-4f2b-9c90-7a6a4f6d1001';
const TELEMETRY_UUID = '7b7a0002-5a11-4f2b-9c90-7a6a4f6d1001';
const CONTROL_UUID = '7b7a0003-5a11-4f2b-9c90-7a6a4f6d1001';
const DEVICE_KEY = 'agrosmart.ble.device';
let device = null;
let telemetryCharacteristic = null;
let controlCharacteristic = null;
let latest = null;
let attachPromise = null;
let reconnectTimer = null;
const listeners = new Set();
const decoder = new TextDecoder();
const encoder = new TextEncoder();

export function bleSupported() { return 'bluetooth' in navigator; }
export function onBleTelemetry(listener) { listeners.add(listener); if (latest) listener(latest); return () => listeners.delete(listener); }
export function bleSnapshot() { return latest || JSON.parse(localStorage.getItem('agrosmart.ble.telemetry') || 'null'); }
function publish(payload) { latest = payload; localStorage.setItem('agrosmart.ble.telemetry', JSON.stringify(payload)); listeners.forEach(listener => listener(payload)); }
function onTelemetry(event) { try { publish({ ...JSON.parse(decoder.decode(event.target.value)), connected: true }); } catch { /* Wait for the next sample. */ } }
function scheduleReconnect() { if (localStorage.getItem('agrosmart.ble.autoResume') === 'false' || !device || reconnectTimer) return; reconnectTimer = setTimeout(() => { reconnectTimer = null; attach(device).catch(scheduleReconnect); }, 1500); }
async function attach(selected) {
  if (device === selected && selected.gatt?.connected && telemetryCharacteristic && controlCharacteristic) return device;
  if (attachPromise) return attachPromise;
  const isNewDevice = device !== selected;
  device = selected;
  if (isNewDevice) device.addEventListener('gattserverdisconnected', () => {
    telemetryCharacteristic = null;
    controlCharacteristic = null;
    publish({ ...(bleSnapshot() || {}), connected: false });
    scheduleReconnect();
  });
  attachPromise = (async () => {
    const server = device.gatt.connected ? device.gatt : await device.gatt.connect();
    const service = await server.getPrimaryService(SERVICE_UUID);
    telemetryCharacteristic = await service.getCharacteristic(TELEMETRY_UUID);
    controlCharacteristic = await service.getCharacteristic(CONTROL_UUID);
    await telemetryCharacteristic.startNotifications();
    telemetryCharacteristic.addEventListener('characteristicvaluechanged', onTelemetry);
    const current = await telemetryCharacteristic.readValue().catch(() => null);
    if (current) onTelemetry({ target: { value: current } });
    localStorage.setItem(DEVICE_KEY, device.id || device.name || 'agrosmart-esp32');
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
    return device;
  })();
  try { return await attachPromise; } finally { attachPromise = null; }
}
export async function connectBle() {
  if (!bleSupported()) throw new Error('Web Bluetooth is not supported in this browser');
  const selected = await navigator.bluetooth.requestDevice({ filters: [{ services: [SERVICE_UUID] }], optionalServices: [SERVICE_UUID] });
  localStorage.setItem('agrosmart.ble.autoResume', 'true');
  return attach(selected);
}
export async function resumeBle() {
  if (localStorage.getItem('agrosmart.ble.autoResume') === 'false' || !bleSupported() || !navigator.bluetooth.getDevices) return null;
  const saved = localStorage.getItem(DEVICE_KEY);
  const devices = await navigator.bluetooth.getDevices();
  const selected = devices.find(item => item.id === saved) || devices[0];
  return selected ? attach(selected) : null;
}
export async function disconnectBle() { localStorage.setItem('agrosmart.ble.autoResume', 'false'); clearTimeout(reconnectTimer); reconnectTimer = null; if (device?.gatt?.connected) device.gatt.disconnect(); telemetryCharacteristic = null; controlCharacteristic = null; publish({ ...(bleSnapshot() || {}), connected: false }); }
export async function setBlePump(on) { if (!controlCharacteristic) throw new Error('Connect the ESP32 over Bluetooth first'); await controlCharacteristic.writeValue(encoder.encode(JSON.stringify({ pump: Boolean(on) }))); }
