// ConfiguraÃ§Ã£o do WebSocket
const WS_URL = "ws://127.0.0.1:8080/ws/live";

let socket;
const canvas = document.getElementById('slamCanvas');
const ctx = canvas.getContext('2d');
const statusBadge = document.getElementById('status-connection');
const dropdown = document.getElementById('bluetooth-dropdown');

// Chat elements
const chatInput = document.getElementById('chat-input');
const btnSend = document.getElementById('btn-send-chat');
const chatMessages = document.getElementById('chat-messages');
const alertBox = document.getElementById('chat-alert-box');

// Estado global
let latestGrid = null;
let phosphorAlpha = 0.06;
let sweepAngle = -Math.PI / 2;
const sweepSpeed = 0.015;
const cellW = canvas.width / 50;
const cellH = canvas.height / 50;
let knownDevices = new Set();
let bleChatActive = true;
let selectedBluetoothDevice = null;

// Vetor Direcional (RSSI Delta)
let previousRssiValue = -100;
let pulseScale = 1;
let directionArrow = "â¬Œ";
let arrowColor = "#58a6ff";
let subText = "Aguardando calibraÃ§Ã£o de movimento...";
let targetDistanceInMeters = 0;

function isClassicBluetoothDevice(device) {
  return Boolean(device?.name && device.name.startsWith("Classico:"));
}

function updateBleChatState(isActive) {
  bleChatActive = Boolean(isActive);

  if (!bleChatActive) {
    alertBox.style.display = "block";
    alertBox.style.backgroundColor = "rgba(255, 51, 51, 0.15)";
    alertBox.style.borderColor = "#ff3333";
    alertBox.style.color = "#ff3333";
    alertBox.textContent = "Modulo WinRT ausente no SO. Chat via Hardware BLE desativado (Modo Somente-Leitura).";
    chatInput.disabled = true;
    chatInput.placeholder = "Chat indisponivel (Sem WinRT)...";
    btnSend.disabled = true;
    return;
  }

  alertBox.style.backgroundColor = "";
  alertBox.style.borderColor = "";
  alertBox.style.color = "";

  if (dropdown.value === 'all') {
    alertBox.style.display = "none";
    chatInput.disabled = true;
    chatInput.placeholder = "Digite uma mensagem via radio...";
    btnSend.disabled = true;
    return;
  }

  chatInput.disabled = false;
  chatInput.placeholder = `Escrever para [${dropdown.value}]...`;
  btnSend.disabled = false;
}

// InicializaÃ§Ã£o
function initWebSocket() {
  socket = new WebSocket(WS_URL);

  socket.onopen = () => {
    statusBadge.textContent = "Conectado";
    statusBadge.className = "badge connected";
  };

  socket.onclose = () => {
    statusBadge.textContent = "Reconectando...";
    statusBadge.className = "badge connecting";
    setTimeout(initWebSocket, 3000);
  };

  socket.onmessage = (event) => {
    const data = JSON.parse(event.data);

    if (data.ble_chat_active !== undefined) {
      updateBleChatState(data.ble_chat_active);
    }

    if (data.type === "incoming_chat") {
      alertBox.style.display = "block";
      alertBox.textContent = `ðŸ’¬ Nova mensagem de ${data.from_mac}!`;
      appendChatMessage("peer-msg", `${data.from_mac}: ${data.message}`);

      dropdown.value = data.from_mac;
      if (bleChatActive) {
        chatInput.disabled = false;
        btnSend.disabled = false;
        chatInput.placeholder = `Escrever para [${data.from_mac}]...`;
      }
    }

    if (data.devices_bluetooth) {
      data.devices_bluetooth.forEach(dev => {
        if (!knownDevices.has(dev.mac)) {
          knownDevices.add(dev.mac);
          const opt = document.createElement('option');
          opt.value = dev.mac;
          opt.textContent = `${dev.name || 'Dispositivo'} (${dev.mac})`;
          dropdown.appendChild(opt);
        }
      });

      const selectedMac = dropdown.value;
      const filteredBluetooth = selectedMac === 'all'
        ? data.devices_bluetooth
        : data.devices_bluetooth.filter(d => d.mac === selectedMac);
      selectedBluetoothDevice = filteredBluetooth[0] || null;

      updateDeviceList('bluetooth-list', filteredBluetooth, 'mac', 'rssi', true);
    }

    updateDeviceList('network-list', data.devices_network, 'ip', 'mac', false);
    if (data.grid) latestGrid = data.grid;
  };
}

// Loop de animaÃ§Ã£o independente do WebSocket (60 FPS)
function animationLoop() {
  ctx.fillStyle = `rgba(13, 17, 23, ${phosphorAlpha})`;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  if (latestGrid) drawGrid(latestGrid);

  drawRadarSweep();

  drawSensorAnchor(5, 5, "NÃ³ A (Wi-Fi Base)");
  drawSensorAnchor(45, 5, "NÃ³ B");
  drawSensorAnchor(25, 45, "NÃ³ C");

  sweepAngle += sweepSpeed;
  if (sweepAngle > Math.PI * 1.5) sweepAngle = -Math.PI / 2;

  requestAnimationFrame(animationLoop);
}

function drawGrid(grid) {
  const rows = grid.length;
  const cols = grid[0].length;

  for (let r = 0; r < rows; r++) {
    const row = grid[r];
    const y = r * cellH;
    for (let c = 0; c < cols; c++) {
      const prob = row[c];
      const x = c * cellW;

      if (prob > 0.6) {
        ctx.fillStyle = "rgba(255, 51, 51, 0.8)";
        ctx.fillRect(x, y, cellW, cellH);
      } else if (prob < 0.4) {
        ctx.fillStyle = "rgba(0, 255, 102, 0.4)";
        ctx.fillRect(x, y, cellW, cellH);
      }
    }
  }

  const selectedMac = dropdown.value;
  const currentRssi = selectedBluetoothDevice?.rssi;

  if (selectedMac !== 'all' && typeof currentRssi === "number" && currentRssi > -100) {
    const measuredPower = -50;
    const environmentalFactor = 2.2;
    targetDistanceInMeters = Math.pow(10, (measuredPower - currentRssi) / (10 * environmentalFactor));
    if (targetDistanceInMeters > 10) targetDistanceInMeters = 10;

    const centerX = canvas.width / 2;
    const centerY = canvas.height / 2;
    const distanceInPixels = targetDistanceInMeters * 22;
    const targetX = centerX + Math.cos(sweepAngle) * distanceInPixels;
    const targetY = centerY + Math.sin(sweepAngle) * distanceInPixels;

    const rssiDelta = currentRssi - previousRssiValue;
    if (rssiDelta > 1.5) {
      directionArrow = "â¬†ï¸ APROXIMAÃ‡ÃƒO DETECTADA";
      arrowColor = "#00ff66";
      subText = "Alvo encurtando distÃ¢ncia em relaÃ§Ã£o ao perÃ­metro.";
      pulseScale = 1.3;
    } else if (rssiDelta < -1.5) {
      directionArrow = "â¬‡ï¸ AFASTAMENTO DETECTADA";
      arrowColor = "#ff3333";
      subText = "Alvo recuando para fora da zona de cobertura.";
      pulseScale = 0.8;
    } else if (Math.abs(rssiDelta) <= 1.5 && previousRssiValue > -100) {
      directionArrow = "â¬Œ DISTÃ‚NCIA ESTÃVEL";
      arrowColor = "#58a6ff";
      subText = "Alvo mantendo posiÃ§Ã£o constante.";
    }

    if (Math.random() < 0.1) previousRssiValue = currentRssi;

    ctx.save();
    ctx.strokeStyle = "rgba(88, 166, 255, 0.15)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(centerX, 0);
    ctx.lineTo(centerX, canvas.height);
    ctx.moveTo(0, centerY);
    ctx.lineTo(canvas.width, centerY);
    ctx.stroke();

    const targetPulse = 1 + Math.sin(Date.now() * 0.01) * 0.2;

    ctx.shadowColor = "#ff3333";
    ctx.shadowBlur = 15;
    ctx.fillStyle = "#ff3333";
    ctx.beginPath();
    ctx.arc(targetX, targetY, 7 * targetPulse, 0, Math.PI * 2);
    ctx.fill();

    ctx.strokeStyle = "rgba(255, 51, 51, 0.5)";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.arc(targetX, targetY, 14 * targetPulse, 0, Math.PI * 2);
    ctx.stroke();
    ctx.shadowBlur = 0;

    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 10px monospace";
    ctx.fillText(`ALVO: ${targetDistanceInMeters.toFixed(1)}m`, targetX + 18, targetY + 4);
    ctx.restore();

    ctx.save();
    ctx.fillStyle = "#ffffff";
    ctx.font = "12px sans-serif";
    ctx.fillText(`STATUS TELEMETRIA: ${subText}`, 20, 430);
    ctx.fillStyle = arrowColor;
    ctx.font = "bold 14px monospace";
    ctx.fillText(`${directionArrow} | SINAL: [${currentRssi} dBm]`, 20, 455);
    ctx.fillStyle = "#ff3333";
    ctx.fillText(`DISTÃ‚NCIA DO CHIP DE RÃDIO: ${targetDistanceInMeters.toFixed(2)} METROS`, 20, 480);
    ctx.restore();
  }
}

function drawRadarSweep() {
  const cx = canvas.width / 2;
  const cy = canvas.height / 2;
  const radius = Math.max(canvas.width, canvas.height) * 0.7;

  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(sweepAngle);

  const grad = ctx.createLinearGradient(0, 0, radius, 0);
  grad.addColorStop(0, "rgba(88, 166, 255, 0.6)");
  grad.addColorStop(0.5, "rgba(88, 166, 255, 0.15)");
  grad.addColorStop(1, "rgba(88, 166, 255, 0)");

  const beamWidth = 0.08;
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.arc(0, 0, radius, -beamWidth, beamWidth);
  ctx.closePath();
  ctx.fillStyle = grad;
  ctx.fill();

  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.lineTo(radius, 0);
  ctx.strokeStyle = "#58a6ff";
  ctx.lineWidth = 2;
  ctx.shadowColor = "#58a6ff";
  ctx.shadowBlur = 12;
  ctx.stroke();
  ctx.shadowBlur = 0;

  ctx.restore();
}

function drawSensorAnchor(gridX, gridY, label) {
  const x = gridX * cellW;
  const y = gridY * cellH;
  ctx.fillStyle = "#58a6ff";
  ctx.beginPath();
  ctx.arc(x, y, 6, 0, 2 * Math.PI);
  ctx.fill();
  ctx.fillStyle = "#ffffff";
  ctx.font = "10px sans-serif";
  ctx.fillText(label, x - 12, y - 10);
}

function updateDeviceList(elementId, devices, key1, key2, isBluetooth) {
  const ul = document.getElementById(elementId);
  ul.innerHTML = "";

  if (!devices || devices.length === 0) {
    ul.innerHTML = `<li class="empty">Nenhum dispositivo na area de varredura real</li>`;
    return;
  }

  for (let i = 0; i < devices.length; i++) {
    const dev = devices[i];
    const li = document.createElement('li');
    li.className = "device-item-cyber";

    if (isBluetooth) {
      const isClassic = isClassicBluetoothDevice(dev);
      const cleanName = isClassic
        ? dev.name.replace("Classico:", "").trim()
        : (dev.name || "Aparelho Bluetooth");

      let badgeHtml = "";
      let subDetailHtml = "";
      if (isClassic) {
        badgeHtml = `<span class="badge-tech classic-badge">CLASSICO</span>`;
        subDetailHtml = `<span class="tech-mac">MAC: ${dev[key1]}</span>`;
      } else {
        const rssi = typeof dev[key2] === "number" ? dev[key2] : "N/A";
        let signalColor = "#00ff66";
        if (typeof rssi === "number" && rssi < -80) signalColor = "#ff3333";
        else if (typeof rssi === "number" && rssi < -65) signalColor = "#ffaa00";
        badgeHtml = `<span class="badge-tech ble-badge">BLE</span>`;
        subDetailHtml = `<span class="tech-mac" style="color: ${signalColor}">Sinal: ${rssi} dBm</span> | <span class="tech-mac">MAC: ${dev[key1]}</span>`;
      }

      li.innerHTML = `
        <div class="device-info-wrapper">
          <div class="device-header-row">
            <strong class="device-name-text">${cleanName}</strong>
            ${badgeHtml}
          </div>
          <div class="device-meta-row">${subDetailHtml}</div>
        </div>
      `;
    } else {
      li.innerHTML = `
        <div class="device-info-wrapper">
          <div class="device-header-row">
            <strong class="device-name-text">${dev.name || 'Equipamento IP'}</strong>
            <span class="badge-tech wifi-badge">WI-FI</span>
          </div>
          <div class="device-meta-row">
            <span class="tech-mac">IP: ${dev[key1]}</span> | <span class="tech-mac">MAC: ${dev[key2]}</span>
          </div>
        </div>
      `;
    }
    ul.appendChild(li);
  }
}

dropdown.addEventListener('change', () => {
  const selectedMac = dropdown.value;
  if (!bleChatActive) {
    updateBleChatState(false);
    return;
  }

  if (selectedMac !== 'all') {
    chatInput.disabled = false;
    btnSend.disabled = false;
    chatInput.placeholder = `Escrever para [${selectedMac}]...`;

    alertBox.style.display = "block";
    alertBox.textContent = `âš ï¸ Dispositivo PrÃ³ximo Detectado! Entrando no canal privado...`;
    appendChatMessage("system-msg", `[Sistema] Tentando pareamento RFCOMM com ${selectedMac}...`);

    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({
        type: "select_device",
        mac: selectedMac
      }));
    }
  } else {
    chatInput.disabled = true;
    btnSend.disabled = true;
    alertBox.style.display = "none";
    chatInput.placeholder = `Digite uma mensagem via rÃ¡dio...`;
  }
});

function sendChatMessage() {
  const msg = chatInput.value.trim();
  if (!msg || !bleChatActive) return;

  const selectedMac = dropdown.value;
  if (selectedMac === 'all') return;

  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({
      type: "chat_message",
      mac: selectedMac,
      message: msg
    }));
  }

  appendChatMessage("my-msg", `VocÃª: ${msg}`);
  chatInput.value = "";
}

btnSend.addEventListener('click', sendChatMessage);
chatInput.addEventListener('keypress', (e) => { if (e.key === 'Enter') sendChatMessage(); });

function appendChatMessage(className, text) {
  const div = document.createElement('div');
  div.className = className;
  div.textContent = text;
  chatMessages.appendChild(div);
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

initWebSocket();
animationLoop();
