const [base, key, deviceId = 'fake-device'] = process.argv.slice(2);
if (!base || !key) { console.error('Usage: node scripts/fake-device.js <server-url> <device-key> [device-id>'); process.exit(2); }
const headers = {'content-type':'application/json','x-device-id':deviceId,'x-device-key':key};
const body = {deviceId,raw:2400,moisturePct:40,pumpOn:false,mode:'idle',rssi:-55,uptimeSec:20,fw:'1.0.0'};
const r = await fetch(`${base}/api/device/telemetry`, {method:'POST',headers,body:JSON.stringify(body)});
console.log(r.status, await r.text());
