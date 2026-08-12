// Configuração do WebSocket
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

// Vetor Direcional (RSSI Delta)
let previousRssiValue = -100;
let pulseScale = 1;
let directionArrow = "⬌";
let arrowColor = "#58a6ff";
let subText = "Aguardando calibração de movimento...";
let targetDistanceInMeters = 0;

function isClassicBluetoothDevice(device) {
  return Boolean(device?.name && device.name.startsWith("Classico:"));
}

// Inicialização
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
    
    // Handle incoming chat messages
    if (data.type === "incoming_chat") {
      alertBox.style.display = "block";
      alertBox.textContent = `💬 Nova mensagem de ${data.from_mac}!`;
      appendChatMessage("peer-msg", `${data.from_mac}: ${data.message}`);
      
      // Auto-select the device that messaged us
      dropdown.value = data.from_mac;
      chatInput.disabled = false;
      btnSend.disabled = false;
      chatInput.placeholder = `Escrever para [${data.from_mac}]...`;
    }
    
    // Alimentar o Dropdown dinamicamente com novos dispositivos encontrados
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
      
      // Filtrar a lista com base na escolha do Dropdown
      const selectedMac = dropdown.value;
      const filteredBluetooth = selectedMac === 'all' 
        ? data.devices_bluetooth 
        : data.devices_bluetooth.filter(d => d.mac === selectedMac);
        
      updateDeviceList('bluetooth-list', filteredBluetooth, 'mac', 'rssi', true);
    }

    updateDeviceList('network-list', data.devices_network, 'ip', 'mac', false);
    if (data.grid) latestGrid = data.grid;
  };
}

// Loop de animação independente do WebSocket (60 FPS)
function animationLoop() {
  // Phosphor fade
  ctx.fillStyle = `rgba(13, 17, 23, ${phosphorAlpha})`;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Grid - Renderização de Alta Definição + Proximity Ring
  if (latestGrid) drawGrid(latestGrid);

  // Radar sweep
  drawRadarSweep();

  // Anchors (drawn last so they stay on top)
  drawSensorAnchor(5, 5, "Nó A (Wi-Fi Base)");
  drawSensorAnchor(45, 5, "Nó B");
  drawSensorAnchor(25, 45, "Nó C");

  // Advance sweep
  sweepAngle += sweepSpeed;
  if (sweepAngle > Math.PI * 1.5) sweepAngle = -Math.PI / 2;

  requestAnimationFrame(animationLoop);
}

// Desenha grid 50x50 com Thresholding + Anel de Proximidade
function drawGrid(grid) {
  const rows = grid.length;
  const cols = grid[0].length;

  // 1. Renderiza a matriz de calor instantânea
  for (let r = 0; r < rows; r++) {
    const row = grid[r];
    const y = r * cellH;
    for (let c = 0; c < cols; c++) {
      const prob = row[c];
      const x = c * cellW;
      
      if (prob > 0.6) {
        ctx.fillStyle = "rgba(255, 51, 51, 0.8)"; // Obstáculo (Vermelho)
        ctx.fillRect(x, y, cellW, cellH);
      } else if (prob < 0.4) {
        ctx.fillStyle = "rgba(0, 255, 102, 0.4)"; // Humano/Livre (Verde)
        ctx.fillRect(x, y, cellW, cellH);
      }
    }
  }

  // 2. Vetor Direcional + Alvo Radar: Calcula distância real e plota bolinha vermelha
  const selectedMac = dropdown.value;
  let currentRssi = -100;
  
  // Busca o RSSI atual do dispositivo selecionado
  const listItems = document.querySelectorAll('#bluetooth-list li');
  listItems.forEach(li => {
    if (li.innerHTML.includes(selectedMac)) {
      const match = li.innerHTML.match(/\[(-\d+) dBm\]/);
      if (match) currentRssi = parseInt(match[1]);
    }
  });

  if (selectedMac !== 'all' && currentRssi > -100) {
    // 1. EQUAÇÃO DE PROPAGAÇÃO DE SINAL (Log-Distance Path Loss Model)
    const measuredPower = -50;
    const environmentalFactor = 2.2;
    targetDistanceInMeters = Math.pow(10, (measuredPower - currentRssi) / (10 * environmentalFactor));
    if (targetDistanceInMeters > 10) targetDistanceInMeters = 10;

    // 2. POSIÇÃO VETORIAL NO FEIXE ROTATIVO
    const centerX = canvas.width / 2;
    const centerY = canvas.height / 2;
    const distanceInPixels = targetDistanceInMeters * 22;
    const targetX = centerX + Math.cos(sweepAngle) * distanceInPixels;
    const targetY = centerY + Math.sin(sweepAngle) * distanceInPixels;

    // 3. TENDÊNCIA DIRECIONAL
    const rssiDelta = currentRssi - previousRssiValue;
    if (rssiDelta > 1.5) {
      directionArrow = "⬆️ APROXIMAÇÃO DETECTADA";
      arrowColor = "#00ff66";
      subText = "Alvo encurtando distância em relação ao perímetro.";
      pulseScale = 1.3;
    } else if (rssiDelta < -1.5) {
      directionArrow = "⬇️ AFASTAMENTO DETECTADA";
      arrowColor = "#ff3333";
      subText = "Alvo recuando para fora da zona de cobertura.";
      pulseScale = 0.8;
    } else if (Math.abs(rssiDelta) <= 1.5 && previousRssiValue > -100) {
      directionArrow = "⬌ DISTÂNCIA ESTÁVEL";
      arrowColor = "#58a6ff";
      subText = "Alvo mantendo posição constante.";
    }
    
    if (Math.random() < 0.1) previousRssiValue = currentRssi;

    // 4. RENDERIZAÇÃO DA MIRA TELESCÓPICA
    ctx.save();
    ctx.strokeStyle = "rgba(88, 166, 255, 0.15)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(centerX, 0); ctx.lineTo(centerX, canvas.height);
    ctx.moveTo(0, centerY); ctx.lineTo(canvas.width, centerY);
    ctx.stroke();

    // 🔴 5. BOLINHA VERMELHA PULSANTE (ALVO RADAR)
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

    // 6. TELEMETRIA INFERIOR
    ctx.save();
    ctx.fillStyle = "#ffffff";
    ctx.font = "12px sans-serif";
    ctx.fillText(`STATUS TELEMETRIA: ${subText}`, 20, 430);
    ctx.fillStyle = arrowColor;
    ctx.font = "bold 14px monospace";
    ctx.fillText(`${directionArrow} | SINAL: [${currentRssi} dBm]`, 20, 455);
    ctx.fillStyle = "#ff3333";
    ctx.fillText(`DISTÂNCIA DO CHIP DE RÁDIO: ${targetDistanceInMeters.toFixed(2)} METROS`, 20, 480);
    ctx.restore();
  }
}

// Radar sweep beam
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

// Anchors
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

// Device lists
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

// Dropdown change handler - activates chat
dropdown.addEventListener('change', () => {
  const selectedMac = dropdown.value;
  if (selectedMac !== 'all') {
    chatInput.disabled = false;
    btnSend.disabled = false;
    chatInput.placeholder = `Escrever para [${selectedMac}]...`;
    
    // Dispara o alerta visual de pareamento
    alertBox.style.display = "block";
    alertBox.textContent = `⚠️ Dispositivo Próximo Detectado! Entrando no canal privado...`;
    appendChatMessage("system-msg", `[Sistema] Tentando pareamento RFCOMM com ${selectedMac}...`);
    
    // Avisa o backend via WebSocket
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
    chatInput.placeholder = `Digite uma mensagem via rádio...`;
  }
});

// Chat functions
function sendChatMessage() {
  const msg = chatInput.value.trim();
  if (!msg) return;
  
  const selectedMac = dropdown.value;
  if (selectedMac === 'all') return;
  
  // Envia o pacote de mensagem para o servidor
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({
      type: "chat_message",
      mac: selectedMac,
      message: msg
    }));
  }
  
  appendChatMessage("my-msg", `Você: ${msg}`);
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

// Start
initWebSocket();
animationLoop();
