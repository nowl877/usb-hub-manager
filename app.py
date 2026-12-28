from flask import Flask, jsonify, render_template_string
from pathlib import Path
import subprocess
import re
import os

app = Flask(__name__)

USB_SYS = Path("/sys/bus/usb/devices")
SERIAL_SYS = Path("/dev/serial/by-path")

HTML = """
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>USB HUB Manager</title>
<style>
body {
    margin:0; padding:24px;
    background:#0f172a; color:#e2e8f0;
    font-family:Arial,sans-serif;
}
header {margin-bottom:25px}
h1 {margin:0 0 8px;font-size:26px}
.subtitle {color:#94a3b8}
.hub {
    background:#1e293b;
    border:1px solid #334155;
    border-radius:14px;
    padding:20px;
    margin-bottom:22px;
}
.hub-title {font-size:20px;font-weight:bold;margin-bottom:8px}
.hub-info {color:#94a3b8;font-size:13px;margin-bottom:18px}
.ports {
    display:grid;
    grid-template-columns:repeat(auto-fit,minmax(180px,1fr));
    gap:12px;
}
.port {
    background:#0f172a;
    border:1px solid #334155;
    border-radius:10px;
    padding:15px;
}
.port.active {border-color:#16a34a}
.number {font-size:18px;font-weight:bold}
.status {margin:12px 0;font-size:13px;color:#94a3b8}
.ip {font-weight:bold;color:#38bdf8;min-height:20px}
.path {font-size:11px;color:#64748b;margin-top:10px}
button {
    background:#334155;color:#94a3b8;
    border:0;border-radius:6px;
    padding:9px;margin-top:12px;
    cursor:not-allowed;
}
.empty {color:#94a3b8}

button.control {
    cursor:pointer;
    margin-top:8px;
    padding:8px;
    font-size:12px;
    color:white;
}
button.on {background:#15803d}
button.off {background:#b91c1c}
button.restart {background:#2563eb}
button.control:disabled {opacity:.45;cursor:wait}
button.sim-check {
    background:#475569;color:white;cursor:pointer;
    margin-top:8px;font-size:12px;padding:8px 12px;
}
button.sim-check:disabled {opacity:.5;cursor:wait}
.sim-info {font-size:12px;margin-top:8px;line-height:1.6;color:#cbd5e1}


/* MANUAL_SIGNAL_V1 */
.signal-btn {
    background:transparent;
    border:1px solid #475569;
    border-radius:7px;
    padding:6px 9px;
    margin-top:8px;
    color:#94a3b8;
    cursor:pointer;
    display:inline-flex;
    align-items:flex-end;
    gap:3px;
}
.signal-btn:hover {border-color:#38bdf8}
.signal-btn [id^="signal-bars-"] {
    display:inline-flex;
    align-items:flex-end;
    gap:2px;
    height:18px;
}
.signal-btn:disabled {opacity:.5;cursor:wait}
/* COMPACT_SIGNAL_ICON_V1 */
.signal-bar {
    display:inline-block;
    width:5px;
    flex:0 0 5px;
    background:#475569;
    border-radius:2px 2px 0 0;
    vertical-align:bottom;
}
.signal-btn #signal-bars-placeholder {display:inline-flex;}
.signal-bar.lit {background:#22c55e}
.signal-info {
    font-size:12px;
    color:#cbd5e1;
    line-height:1.6;
    margin-top:5px;
}
</style>
</head>
<body>
<header>
<h1>USB HUB Manager</h1>
<div class="subtitle">Мониторинг USB-хабов и модемов</div>
</header>
<div id="content">Загрузка оборудования...</div>
<script>
function esc(s) {
    return String(s).replace(/[&<>"']/g,
        c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
async function refresh() {
    try {
        const r = await fetch('/api/hubs');
        if (!r.ok) throw new Error('HTTP '+r.status);
        const data = await r.json();
        let html = '';
        for (const hub of data.hubs) {
            html += `<section class="hub">
                <div class="hub-title">${esc(hub.name)}</div>
                <div class="hub-info">USB: ${esc(hub.path)}
                · Контроллер: ${esc(hub.controller || 'не найден')}</div>
                <div class="ports">`;
            for (const p of hub.ports) {
                html += `<div class="port ${p.modem?'active':''}">
                    <div class="number">USB ${p.number}</div>
                    <div style="margin:7px 0;font-size:12px;font-weight:bold;
                        color:${p.power === true ? '#22c55e' :
                                p.power === false ? '#ef4444' : '#94a3b8'}">
                        ${p.power === true ? '● Питание ВКЛ' :
                          p.power === false ? '● Питание ВЫКЛ' :
                          '● Питание неизвестно'}
                    </div>
                    <div class="status">${p.modem?'Модем подключён':'Порт свободен'}</div>
                    ${p.modem ? `
                    <div style="font-size:12px;color:#e2e8f0;margin-top:7px">
                      ${esc(p.model || 'USB-модем')}
                    </div>
                    <div style="font-size:11px;color:#94a3b8;margin-top:4px">
                      ID: ${esc(p.usb_id || '—')}
                    </div>
                    <div style="font-size:11px;color:#94a3b8;margin-top:4px">
                      Интерфейс: ${esc((p.interfaces || []).join(', ') || 'не определён')}
                    </div>
                    ` : ''}
                    ${p.modem ? `
                    <div class="sim-info" id="sim-${p.number}">
                      SIM: не проверено
                    </div>
                    <button class="sim-check"
                      onclick="checkSim(${p.number})"
                      ${simBusy.has(p.number) ? 'disabled' : ''}>Проверить SIM</button>
                    ` : ''}
                    ${p.modem ? `
                    <div style="margin-top:8px">
                      <button class="signal-btn"
                        title="Нажмите для проверки сигнала"
                        onclick="checkSignal(${p.number})"
                        ${signalBusy.has(p.number) ? 'disabled' : ''}>
                        <span id="signal-bars-${p.number}">
                          ${signalBars(signalResults[p.number]?.bars ?? 0)}
                        </span>
                        <span>Сигнал</span>
                      </button>
                      ${(p.usb_id || '').startsWith('2c7c:') ? `
                      <button class="signal-btn" title="Проверить температуру"
                        onclick="checkTemp(${p.number})">
                        🌡 <span id="temp-${p.number}">${tempText(p.number)}</span>
                      </button>` : ''}
                      <div class="signal-info" id="signal-${p.number}">
                        ${renderSignal(signalResults[p.number])}
                      </div>
                    </div>
                    ` : ''}
                    <div class="ip">${esc(p.ip || (p.modem?'IP не назначен':'—'))}</div>
                    <div class="path">${esc(p.usb_path || '')}</div>
                    ${(p.number >= 1 && p.number <= 10) ? `
                    <div style="display:flex;flex-wrap:wrap;gap:5px">
                      <button class="control on" onclick="controlPort(${p.number},'on')">Включить</button>
                      <button class="control off" onclick="controlPort(${p.number},'off')">Выключить</button>
                      <button class="control restart" onclick="controlPort(${p.number},'restart')">Перезагрузить</button>
                    </div>
                    ` : '<button disabled>Порт не проверен</button>'}
                </div>`;
            }
            html += '</div></section>';
        }
        // MANUAL_SIM_CHECK_V1
        for (const hub of data.hubs) {
            for (const p of hub.ports) {
                const old = simDevices[p.number];
                const identity = `${p.usb_path}|${p.usb_id}`;
                if (!p.modem || (old && old.identity !== identity)) {
                    delete simResults[p.number];
                    delete signalResults[p.number];
                }
                if (p.modem) {
                    simDevices[p.number] = {identity};
                } else {
                    delete simDevices[p.number];
                }
            }
        }
        document.getElementById('content').innerHTML =
            html || '<div class="empty">Управляемые хабы пока не обнаружены</div>';
        for (const [port, result] of Object.entries(simResults)) {
            const element = document.getElementById('sim-' + port);
            if (element) element.innerHTML = renderSim(result);
        }

    } catch(e) {
        document.getElementById('content').textContent = 'Ошибка: '+e.message;
    }
}


// SIM_BUTTON_BUSY_FIX_V1
const simBusy = new Set();
const simResults = {};
const simDevices = {};

function renderSim(result) {
    if (result.loading) return 'SIM: проверка...';
    if (result.error) return 'SIM: ошибка — ' + esc(result.error);

    return 'SIM: ' + esc(result.sim) +
        '<div>Оператор: ' + esc(result.operator || '—') + '</div>' +
        '<div style="color:#64748b">Проверено: ' +
        esc(result.checkedAt || '—') + '</div>';
}

async function checkSim(port) {
    if (simBusy.has(port)) return;
    simBusy.add(port);

    const button = document.querySelector(
        `.sim-check[onclick="checkSim(${port})"]`
    );
    if (button) button.disabled = true;

    const identity = simDevices[port]?.identity;
    simResults[port] = {loading:true};

    const element = document.getElementById('sim-' + port);
    if (element) element.innerHTML = renderSim(simResults[port]);

    try {
        const response = await fetch('/api/check-sim', {
            method:'POST',
            headers:{'Content-Type':'application/json'},
            body:JSON.stringify({port})
        });
        const data = await response.json();

        if (!response.ok || !data.ok)
            throw new Error(data.error || 'Ошибка проверки');

        if (simDevices[port]?.identity === identity) {
            simResults[port] = {
                sim:data.sim,
                operator:data.operator,
                checkedAt:new Date().toLocaleTimeString()
            };
        }
    } catch(e) {
        if (simDevices[port]?.identity === identity)
            simResults[port] = {error:e.message};
    } finally {
        const el = document.getElementById('sim-' + port);
        if (el && simResults[port])
            el.innerHTML = renderSim(simResults[port]);
        const btn = document.querySelector(
            `.sim-check[onclick="checkSim(${port})"]`
        );
        simBusy.delete(port);
        if (btn) btn.disabled = false;
    }
}


const signalResults = {};
const signalBusy = new Set();

function signalBars(level) {
    let html = '';
    for (let i = 1; i <= 4; i++) {
        html += `<span class="signal-bar ${i <= level ? 'lit' : ''}"
                    style="height:${2+i*4}px"></span>`;
    }
    return html;
}

function renderSignal(result) {
    if (!result) return 'Не проверено';
    if (result.loading) return 'Проверка сигнала...';
    if (result.error) return 'Ошибка: ' + esc(result.error);

    let html = esc(result.label || 'Неизвестно');

    if (result.details)
        html += '<div>' + esc(result.details) + '</div>';

    if (result.checkedAt)
        html += '<div style="color:#64748b">Проверено: ' +
                esc(result.checkedAt) + '</div>';

    return html;
}

async function checkSignal(port) {
    if (signalBusy.has(port)) return;
    signalBusy.add(port);

    const identity = simDevices[port]?.identity;
    signalResults[port] = {loading:true};

    const btn = document.querySelector(
        `.signal-btn[onclick="checkSignal(${port})"]`
    );
    if (btn) btn.disabled = true;

    const info = document.getElementById('signal-' + port);
    if (info) info.innerHTML = renderSignal(signalResults[port]);

    try {
        const response = await fetch('/api/check-signal', {
            method:'POST',
            headers:{'Content-Type':'application/json'},
            body:JSON.stringify({port})
        });

        const data = await response.json();

        if (!response.ok || !data.ok)
            throw new Error(data.error || 'Ошибка проверки');

        if (simDevices[port]?.identity === identity) {
            signalResults[port] = {
                bars:data.bars,
                label:data.label,
                details:data.details,
                checkedAt:new Date().toLocaleTimeString()
            };
        }
    } catch(e) {
        if (simDevices[port]?.identity === identity)
            signalResults[port] = {error:e.message};
    } finally {
        signalBusy.delete(port);
        const el = document.getElementById('signal-' + port);
        if (el && signalResults[port])
            el.innerHTML = renderSignal(signalResults[port]);

        const bars = document.getElementById('signal-bars-' + port);
        if (bars)
            bars.innerHTML = signalBars(signalResults[port]?.bars ?? 0);

        const button = document.querySelector(
            `.signal-btn[onclick="checkSignal(${port})"]`
        );
        if (button) button.disabled = false;
    }
}

const tempResults = {};

function tempText(port) {
    const r = tempResults[port];
    return r && r.id === simDevices[port]?.identity ? r.text : '—';
}

async function checkTemp(port) {
    const id = simDevices[port]?.identity;
    const show = text => {
        tempResults[port] = {id, text};
        const el = document.getElementById('temp-' + port);
        if (el) el.textContent = tempText(port);
    };
    show('...');
    try {
        const res = await fetch('/api/check-temp', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({port})
        });
        const data = await res.json();
        if (!data.ok) throw new Error(data.error);
        show(data.temp + ' °C');
    } catch (e) {
        show('ошибка');
        alert(e.message);
    }
}

let actionBusy = false;

async function controlPort(port, action) {
    if (actionBusy) return;

    const names = {
        on: "ВКЛЮЧИТЬ",
        off: "ВЫКЛЮЧИТЬ",
        restart: "ПЕРЕЗАГРУЗИТЬ"
    };

    if (!names[action]) return;

    if (!confirm(
        names[action] + " питание USB " + port + "?\\n" +
        "Действие выполняется на реальном оборудовании."
    )) return;

    actionBusy = true;
    document.querySelectorAll("button.control").forEach(
        b => b.disabled = true
    );

    try {
        const response = await fetch("/api/control", {
            method: "POST",
            headers: {"Content-Type":"application/json"},
            body: JSON.stringify({port, action})
        });

        const data = await response.json();
        if (!response.ok || !data.ok)
            throw new Error(data.error || "Ошибка контроллера");

        alert(data.message);
    } catch(e) {
        alert("Ошибка: " + e.message);
    } finally {
        actionBusy = false;
        await refresh();
    }
}

refresh();
setInterval(refresh,5000);
</script>
</body>
</html>
"""

def command(args, timeout=3):
    try:
        return subprocess.check_output(
            args, text=True, stderr=subprocess.DEVNULL,
            timeout=timeout
        )
    except (OSError, subprocess.SubprocessError):
        return ""

def usb_devices():
    result = {}
    for dev in USB_SYS.iterdir():
        if not re.fullmatch(r"\d+-[\d.]+", dev.name):
            continue
        try:
            vendor = (dev / "idVendor").read_text().strip()
            product = (dev / "idProduct").read_text().strip()
            result[dev.name] = {
                "vendor":vendor, "product":product,
                "path":dev.name
            }
        except OSError:
            continue
    return result

def modem_ips():
    result = {}
    namespaces = command(["ip", "netns", "list"])
    for line in namespaces.splitlines():
        match = re.match(r"^(mpq\d+)\b", line)
        if not match:
            continue
        ns = match.group(1)
        number = re.search(r"\d+$", ns).group()
        ip = ""
        root_interface = "mq" + number
        output = command(["ip", "-4", "-o", "addr", "show", root_interface])
        m = re.search(r"inet\s+([\d.]+)/", output)
        if m:
            ip = m.group(1)

        interfaces = command(["ip", "netns", "exec", ns,
                              "ip", "-o", "link", "show"])
        for iface in re.findall(r"\d+:\s+(wwan[\w-]+):", interfaces):
            driver = command(["ip", "netns", "exec", ns,
                              "ethtool", "-i", iface])
            bus = re.search(r"bus-info:\s+usb-.*?-([\d.]+)", driver)
            if bus:
                result["1-" + bus.group(1)] = ip
    return result


# MODEM_DETAILS_V1

def modem_details(usb_path, dev):
    """Определяет модель и сетевые интерфейсы USB-модема."""
    base = USB_SYS / usb_path

    def read_field(name):
        try:
            return (base / name).read_text().strip()
        except OSError:
            return ""

    vendor = dev["vendor"]
    product = dev["product"]

    if vendor == "12d1" and product == "14dc":
        model = "Huawei E3372 HiLink"
    elif vendor == "2c7c" and product == "0125":
        model = "Quectel EG25-GC"
    else:
        model = read_field("product") or read_field("manufacturer") or "USB-модем"

    interfaces = []

    for interface in USB_SYS.glob(usb_path + ":*"):
        net = interface / "net"
        if net.is_dir():
            try:
                interfaces.extend(x.name for x in net.iterdir())
            except OSError:
                pass

    return {
        "model": model,
        "usb_id": vendor + ":" + product,
        "interfaces": sorted(set(interfaces)),
    }


# MODEM_INTERFACE_IP_V1
def interface_ipv4(interfaces):
    """Получает IPv4-адреса сетевых интерфейсов."""
    addresses = []

    for iface in interfaces:
        output = command(["ip", "-4", "-o", "addr", "show", "dev", iface])

        for address in re.findall(r"\binet\s+([0-9.]+)/\d+", output):
            if address not in addresses:
                addresses.append(address)

    return ", ".join(addresses)

def controller_paths(devices):
    controllers = {}
    for path, dev in devices.items():
        if dev["vendor"] != "1a86" or dev["product"] != "7523":
            continue
        parent = path.rsplit(".",1)[0] if "." in path else path
        controllers[parent] = path
    return controllers


# HUB_POWER_STATUS_V1
def hub_power_states():
    import serial

    try:
        with control_lock:
            with serial.Serial(
                find_hub_controller(),
                9600,
                timeout=2,
                write_timeout=2
            ) as ser:
                mask = hub_read(ser)

        value = int.from_bytes(mask, "little")
        return {
            n: bool(value & (1 << (n - 1)))
            for n in range(1, 11)
        }
    except Exception as exc:
        app.logger.warning("Не удалось прочитать питание: %s", exc)
        return {}

def discover():
    power_states = hub_power_states()
    devices = usb_devices()
    ips = modem_ips()
    controllers = controller_paths(devices)
    hubs = []

    for parent, controller in sorted(controllers.items()):
        serial_device = ""
        if SERIAL_SYS.exists():
            for item in SERIAL_SYS.iterdir():
                try:
                    target = str(item.resolve())
                    if controller.replace("-", ":", 1) in item.name:
                        serial_device = target
                except OSError:
                    pass

        ports = []
        for n in range(1,11):
            port_paths = {
                1: ".2.1",
                2: ".2.2",
                3: ".2.3",
                4: ".2.4",
                5: ".3.1",
                6: ".3.2",
                7: ".3.3",
                8: ".3.4",
                9: ".4.1",
                10: ".4.2",
            }
            usb_path = parent + port_paths[n]
            dev = devices.get(usb_path)
            is_modem = bool(dev and dev["vendor"] in ("2c7c", "12d1"))
            details = modem_details(usb_path, dev) if is_modem else {
                "model": "", "usb_id": "", "interfaces": []
            }
            ports.append({
                "number":n,
                "power":power_states.get(n),
                "modem":is_modem,
                "ip":(
                    ips.get(usb_path)
                    or interface_ipv4(details["interfaces"])
                ) if is_modem else "",
                "usb_path":usb_path if is_modem else "",
                **details
            })

        hubs.append({
            "name":"USB HUB №" + str(len(hubs)+1),
            "path":parent,
            "controller":serial_device or controller,
            "ports":ports
        })

    return hubs


# USB_HUB_CONTROL_V1
from flask import request
import serial
import threading
import time

# PORTABLE_CONTROLLER_V1
def find_hub_controller():
    """Ищет единственный CH340/CH341 по USB VID:PID."""
    candidates = []

    for tty in sorted(Path("/sys/class/tty").glob("ttyUSB*")):
        try:
            device = (tty / "device").resolve()

            for parent in (device, *device.parents):
                vendor_file = parent / "idVendor"
                product_file = parent / "idProduct"

                if not vendor_file.exists() or not product_file.exists():
                    continue

                vendor = vendor_file.read_text().strip()
                product = product_file.read_text().strip()

                if (vendor, product) == ("1a86", "7523"):
                    candidates.append("/dev/" + tty.name)

                break
        except OSError:
            continue

    if not candidates:
        raise RuntimeError("Контроллер CH340/CH341 не найден")

    if len(candidates) != 1:
        raise RuntimeError(
            "Найдено несколько CH340/CH341: " +
            ", ".join(candidates)
        )

    return candidates[0]


# DYNAMIC_CONTROLLER_V1
CONTROL_DEVICE = None
EXPECTED_PATH = None
control_lock = threading.Lock()

def crc16_hub(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc

def hub_packet(data):
    return data + crc16_hub(data).to_bytes(2, "little")

def hub_exchange(ser, command):
    ser.reset_input_buffer()
    ser.write(hub_packet(command))
    ser.flush()
    response = ser.read(12)

    if len(response) != 12 or response[:2] != bytes.fromhex("F3 01"):
        raise RuntimeError("Неверный ответ контроллера")

    crc = int.from_bytes(response[-2:], "little")
    if crc16_hub(response[:-2]) != crc:
        raise RuntimeError("Ошибка CRC")

    return response[2:10]

def hub_read(ser):
    return hub_exchange(ser, bytes.fromhex("F3 03"))

def hub_write(ser, mask):
    answer = hub_exchange(ser, bytes.fromhex("F3 02") + mask)
    if answer != mask:
        raise RuntimeError("Контроллер не подтвердил запись")
    actual = hub_read(ser)
    if actual != mask:
        raise RuntimeError("Состояние после записи не совпадает")

@app.route("/api/control", methods=["POST"])
def api_control():
    data = request.get_json(silent=True) or {}
    port = data.get("port")
    action = data.get("action")

    if type(port) is not int or port not in range(1, 11):
        return jsonify(ok=False, error="Разрешены порты USB 1–10"), 403

    if action not in ("on", "off", "restart"):
        return jsonify(ok=False, error="Неизвестная команда"), 400

    if not control_lock.acquire(blocking=False):
        return jsonify(ok=False, error="Контроллер занят"), 409

    try:
        # Защита от случайного выбора другого CH340
        controller = find_hub_controller()

        with serial.Serial(
            controller, 9600,
            timeout=2, write_timeout=2
        ) as ser:
            original = hub_read(ser)
            mask = int.from_bytes(original, "little")
            bit = 1 << (port - 1)

            if action == "on":
                target = (mask | bit).to_bytes(8, "little")
                if target != original:
                    hub_write(ser, target)
                message = f"USB {port}: питание включено"

            elif action == "off":
                target = (mask & ~bit).to_bytes(8, "little")
                if target != original:
                    hub_write(ser, target)
                message = f"USB {port}: питание выключено"

            else:
                if not (mask & bit):
                    raise RuntimeError(
                        "Порт выключен. Сначала нажми «Включить»"
                    )

                target = (mask & ~bit).to_bytes(8, "little")
                try:
                    hub_write(ser, target)
                    time.sleep(5)
                finally:
                    # Восстанавливаем исходную маску
                    restored = False
                    for attempt in range(3):
                        try:
                            hub_write(ser, original)
                            restored = True
                            break
                        except Exception:
                            time.sleep(1)
                    if not restored:
                        raise RuntimeError(
                            "ВНИМАНИЕ: восстановление питания "
                            "не подтверждено!"
                        )

                message = f"USB {port}: питание перезапущено"

        return jsonify(ok=True, message=message)

    except Exception as e:
        app.logger.exception("Ошибка управления USB")
        return jsonify(ok=False, error=str(e)), 500
    finally:
        control_lock.release()


# MANUAL_SIM_CHECK_V1_BACKEND
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

sim_check_lock = threading.Lock()

def check_quectel_sim(device):
    with serial.Serial(
        device, 115200, timeout=2, write_timeout=2
    ) as ser:

        def at(cmd):
            ser.reset_input_buffer()
            ser.write((cmd + "\r").encode())
            ser.flush()
            time.sleep(0.8)
            return ser.read(2048).decode(errors="replace")

        pin = at("AT+CPIN?")

        if "+CPIN: READY" in pin:
            sim = "Установлена"
        elif "NOT INSERTED" in pin.upper():
            sim = "Отсутствует"
        elif "+CPIN:" in pin:
            sim = "Заблокирована или требует PIN"
        else:
            sim = "Неизвестно"

        operator = ""
        if sim == "Установлена":
            cops = at("AT+COPS?")
            match = re.search(
                r'\+COPS:\s*\d+,\d+,"([^"]+)"',
                cops
            )
            if match:
                # OPERATOR_NAME_FIX_V1
                raw_name = match.group(1).strip()
                normalized = raw_name.upper()

                if "LIFECELL" in normalized:
                    operator = "lifecell"
                elif "KYIVSTAR" in normalized:
                    operator = "Kyivstar"
                elif "VODAFONE" in normalized:
                    operator = "Vodafone"
                else:
                    operator = raw_name

        return sim, operator


# HUAWEI_AUTO_GATEWAY_V1
def huawei_gateway(interfaces):
    """Определяет IP шлюза Huawei по маршрутам интерфейса."""
    for iface in interfaces:
        output = command([
            "ip", "-4", "route", "show", "dev", iface
        ])

        for line in output.splitlines():
            match = re.search(
                r"\bvia\s+(\d+\.\d+\.\d+\.\d+)\b",
                line
            )
            if match:
                return match.group(1)

    return None


def check_huawei_sim(host):
    # HUAWEI_OPERATOR_V1
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({})
    )

    with opener.open(
        f"http://{host}/api/webserver/SesTokInfo",
        timeout=4
    ) as response:
        root = ET.fromstring(response.read())

    session = root.findtext("SesInfo")
    token = root.findtext("TokInfo")

    if not session or not token:
        raise RuntimeError("Huawei не выдал сессию или токен")

    def api_get(endpoint):
        req = urllib.request.Request(
            f"http://{host}{endpoint}",
            headers={
                "__RequestVerificationToken": token,
                "Cookie": session,
                "Referer": f"http://{host}/html/index.html",
            }
        )

        with opener.open(req, timeout=4) as response:
            result = ET.fromstring(response.read())

        if result.tag == "error":
            raise RuntimeError(
                "Huawei API: " + str(result.findtext("code"))
            )

        return result

    status = api_get("/api/monitoring/status")
    sim_status = status.findtext("SimStatus")

    if sim_status == "255":
        return "Отсутствует", ""

    if sim_status != "1":
        return "Неизвестно", ""

    operator = ""

    try:
        plmn = api_get("/api/net/current-plmn")

        raw_name = (
            plmn.findtext("FullName")
            or plmn.findtext("ShortName")
            or ""
        ).strip()

        numeric = (plmn.findtext("Numeric") or "").strip()
        normalized = raw_name.upper()

        if "KYIVSTAR" in normalized or numeric in ("25503", "25502"):
            operator = "Kyivstar"
        elif "LIFECELL" in normalized or numeric in ("25506",):
            operator = "lifecell"
        elif "VODAFONE" in normalized or numeric in ("25501",):
            operator = "Vodafone"
        else:
            operator = raw_name or numeric

    except Exception as exc:
        app.logger.warning(
            "Не удалось определить оператора Huawei: %s", exc
        )

    return "Установлена", operator

@app.route("/api/check-sim", methods=["POST"])
def api_check_sim():
    data = request.get_json(silent=True) or {}
    try:
        port = int(data.get("port", 0))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Неверный порт"), 400

    if port not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10):
        return jsonify(ok=False, error="Неверный порт"), 400

    if not sim_check_lock.acquire(blocking=False):
        return jsonify(ok=False, error="Другая проверка уже выполняется"), 409

    try:
        hubs = discover()
        found = next(
            (p for h in hubs for p in h["ports"]
             if p["number"] == port and p["modem"]),
            None
        )
        if not found:
            return jsonify(ok=False, error="Модем не подключён"), 404

        usb_path = found["usb_path"]
        usb_id = found["usb_id"]

        if usb_id.startswith("2c7c:"):
            matches = []
            for entry in Path("/sys/class/tty").glob("ttyUSB*"):
                try:
                    if usb_path + ":" in str(entry.resolve()):
                        matches.append(entry.name)
                except OSError:
                    pass

            if not matches:
                raise RuntimeError("AT-порт Quectel не найден")

            device = "/dev/" + sorted(matches)[0]
            sim, operator = check_quectel_sim(device)

        elif usb_id.startswith("12d1:"):
            interfaces = found.get("interfaces", [])
            host = huawei_gateway(interfaces)
            if not host:
                raise RuntimeError("Шлюз Huawei не найден")

            sim, operator = check_huawei_sim(host)

        else:
            raise RuntimeError("Тип модема не поддерживается")

        return jsonify(ok=True, sim=sim, operator=operator)

    except Exception as exc:
        app.logger.warning("Ошибка проверки SIM: %s", exc)
        return jsonify(ok=False, error=str(exc)), 500
    finally:
        sim_check_lock.release()


# MANUAL_SIGNAL_V1_BACKEND
signal_check_lock = threading.Lock()

def check_quectel_signal(device):
    with serial.Serial(
        device, 115200, timeout=2, write_timeout=2
    ) as ser:

        def at(cmd):
            ser.reset_input_buffer()
            ser.write((cmd + "\r").encode())
            ser.flush()
            time.sleep(0.8)
            return ser.read(2048).decode(errors="replace")

        csq = at("AT+CSQ")
        match = re.search(r"\+CSQ:\s*(\d+),(\d+)", csq)

        if not match:
            raise RuntimeError("Нет ответа AT+CSQ")

        value = int(match.group(1))

        if value == 99:
            return 0, "Сигнал недоступен", ""

        if value > 31:
            raise RuntimeError("Некорректный CSQ")

        dbm = -113 + 2 * value
        bars = min(4, max(0, round(value * 4 / 31)))

        details = f"RSSI: {dbm} dBm · CSQ: {value}/31"

        qcsq = at("AT+QCSQ")
        lte = re.search(
            r'\+QCSQ:\s*"LTE",\s*(-?\d+),\s*(-?\d+),'
            r'\s*(-?\d+),\s*(-?\d+)',
            qcsq
        )

        if lte:
            rsrp = int(lte.group(2))
            rsrq = int(lte.group(4))
            details += f" · RSRP: {rsrp} dBm · RSRQ: {rsrq} dB"

        return bars, f"{bars}/4 деления", details


def check_huawei_signal(host):
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({})
    )

    with opener.open(
        f"http://{host}/api/webserver/SesTokInfo",
        timeout=4
    ) as response:
        root = ET.fromstring(response.read())

    session = root.findtext("SesInfo")
    token = root.findtext("TokInfo")

    if not session or not token:
        raise RuntimeError("Huawei не выдал токен")

    req = urllib.request.Request(
        f"http://{host}/api/device/signal",
        headers={
            "__RequestVerificationToken":token,
            "Cookie":session,
            "Referer":f"http://{host}/html/index.html",
        }
    )

    with opener.open(req, timeout=4) as response:
        root = ET.fromstring(response.read())

    if root.tag == "error":
        raise RuntimeError(
            "Huawei API: " + str(root.findtext("code"))
        )

    def numeric(field):
        value = root.findtext(field)
        if not value:
            return None
        match = re.search(r"-?\d+", value)
        return int(match.group()) if match else None

    rsrp = numeric("rsrp")
    rssi = numeric("rssi")
    rsrq = numeric("rsrq")
    sinr = numeric("sinr")

    if all(x is None for x in (rsrp, rssi, rsrq, sinr)):
        return 0, "Сигнал недоступен", ""

    if rsrp is not None:
        if rsrp >= -85:
            bars = 4
        elif rsrp >= -95:
            bars = 3
        elif rsrp >= -105:
            bars = 2
        elif rsrp >= -115:
            bars = 1
        else:
            bars = 0
    elif rssi is not None:
        bars = max(0, min(4, round((rssi + 113) / 15)))
    else:
        bars = 0

    parts = []
    for name, value, unit in (
        ("RSRP", rsrp, "dBm"),
        ("RSSI", rssi, "dBm"),
        ("RSRQ", rsrq, "dB"),
        ("SINR", sinr, "dB"),
    ):
        if value is not None:
            parts.append(f"{name}: {value} {unit}")

    return bars, f"{bars}/4 деления", " · ".join(parts)


@app.route("/api/check-signal", methods=["POST"])
def api_check_signal():
    data = request.get_json(silent=True) or {}

    try:
        port = int(data.get("port", 0))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Неверный порт"), 400

    if port not in range(1, 11):
        return jsonify(ok=False, error="Неверный порт"), 400

    if not signal_check_lock.acquire(blocking=False):
        return jsonify(
            ok=False,
            error="Другая проверка сигнала выполняется"
        ), 409

    try:
        hubs = discover()
        found = next(
            (p for h in hubs for p in h["ports"]
             if p["number"] == port and p["modem"]),
            None
        )

        if not found:
            return jsonify(
                ok=False, error="Модем не подключён"
            ), 404

        usb_path = found["usb_path"]
        usb_id = found["usb_id"]

        if usb_id.startswith("2c7c:"):
            matches = []

            for entry in Path("/sys/class/tty").glob("ttyUSB*"):
                try:
                    if usb_path + ":" in str(entry.resolve()):
                        matches.append(entry.name)
                except OSError:
                    pass

            if not matches:
                raise RuntimeError("AT-порт Quectel не найден")

            device = "/dev/" + sorted(matches)[0]

            bars, label, details = check_quectel_signal(device)

        elif usb_id.startswith("12d1:"):
            interfaces = found.get("interfaces", [])

            host = huawei_gateway(interfaces)
            if not host:
                raise RuntimeError("Шлюз Huawei не найден")

            bars, label, details = check_huawei_signal(host)

        else:
            raise RuntimeError("Модем не поддерживается")

        return jsonify(
            ok=True,
            bars=bars,
            label=label,
            details=details
        )

    except Exception as exc:
        app.logger.warning("Ошибка проверки сигнала: %s", exc)
        return jsonify(ok=False, error=str(exc)), 500

    finally:
        signal_check_lock.release()

# MODEM_TEMP_V1
@app.route("/api/check-temp", methods=["POST"])
def api_check_temp():
    port = (request.get_json(silent=True) or {}).get("port")
    found = next((x for h in discover() for x in h["ports"]
                  if x["number"] == port and x["modem"]), None)
    if not found or not found["usb_id"].startswith("2c7c:"):
        return jsonify(ok=False, error="Модем Quectel не найден"), 404
    if not signal_check_lock.acquire(blocking=False):
        return jsonify(ok=False, error="Модем занят, повторите"), 409
    try:
        ttys = [(str(e.resolve()), e.name)
                for e in Path("/sys/class/tty").glob("ttyUSB*")]
        ttys = [t for t in ttys if found["usb_path"] + ":" in t[0]]
        # интерфейс 1.2 у Quectel обычно AT-порт
        ttys.sort(key=lambda t: (":1.2/" not in t[0], t[1]))
        for _, name in ttys:
            with serial.Serial("/dev/" + name, 115200,
                               timeout=1, write_timeout=1) as ser:
                ser.reset_input_buffer()
                ser.write(b"AT+QTEMP\r")
                answer = ser.read(2048).decode(errors="replace")
            values = []
            for line in answer.splitlines():
                if line.startswith("+QTEMP:"):
                    data = line.split(":", 1)[1].replace('"', "")
                    values += [int(v) for v in
                               re.findall(r"(?:^|,)\s*(-?\d+)(?=\s*(?:,|$))", data)]
            values = [v for v in values if -40 <= v <= 125]
            if values:
                return jsonify(ok=True, temp=max(values))
        return jsonify(ok=False, error="Нет ответа на AT+QTEMP"), 500
    except Exception as exc:
        return jsonify(ok=False, error=str(exc)), 500
    finally:
        signal_check_lock.release()

@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/hubs")
def api_hubs():
    return jsonify({"hubs":discover()})

if __name__ == "__main__":
    app.run(host="0.0.0.0",port=8080)
