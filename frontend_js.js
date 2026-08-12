// Configuração do WebSocket
const WS_URL = "ws://127.0.0.1:8080/ws/live";

let socket;
const canvas = document.getElementById('slamCanvas');
const ctx = canvas.getContext('2d');
const statusBadge = document.getElementById('status-connection');

// Estado global
let latestGrid = null;
let phosphorAlpha = 0.06;
let sweepAngle = -Math.PI / 2;
const sweepSpeed = 0.015;
const cellW = canvas.width / 50;
const cellH = canvas.height / 50;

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
    updateDeviceList('bluetooth-list', data.devices_bluetooth, 'mac', 'rssi');
    updateDeviceList('network-list', data.devices_network, 'ip', 'mac');
    if (data.grid) latestGrid = data.grid;
  };
}

// Loop de animação independente do WebSocket (60 FPS)
function animationLoop() {
  // Phosphor fade
  ctx.fillStyle = `rgba(13, 17, 23, ${phosphorAlpha})`;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Grid
  if (latestGrid) drawGrid(latestGrid);

  // Radar sweep
  drawRadarSweep();

  // Anchors (drawn last so they stay on top)
  drawSensorAnchor(5, 5, "Nó A");
  drawSensorAnchor(45, 5, "Nó B");
  drawSensorAnchor(25, 45, "Nó C");

  // Advance sweep
  sweepAngle += sweepSpeed;
  if (sweepAngle > Math.PI * 1.5) sweepAngle = -Math.PI / 2;

  requestAnimationFrame(animationLoop);
}

// Desenha grid 50x50
function drawGrid(grid) {
  for (let r = 0; r < 50; r++) {
    const row = grid[r];
    const y = r * cellH;
    for (let c = 0; c < 50; c++) {
      const prob = row[c];
      if (prob > 0.7) {
        ctx.fillStyle = `rgba(255, 51, 51, ${prob})`;
      } else if (prob < 0.3) {
        ctx.fillStyle = `rgba(0, 255, 102, ${1 - prob})`;
      } else {
        ctx.fillStyle = "#1c2128";
      }
      ctx.fillRect(c * cellW, y, cellW, cellH);
    }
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
function updateDeviceList(elementId, devices, key1, key2) {
  const ul = document.getElementById(elementId);
  ul.innerHTML = "";

  if (!devices || devices.length === 0) {
    ul.innerHTML = `<li class="empty">Nenhum dispositivo detectado</li>`;
    return;
  }

  for (let i = 0; i < devices.length; i++) {
    const dev = devices[i];
    const li = document.createElement('li');
    li.innerHTML = `<span><b>${dev.name || 'Desconhecido'}</b> (${dev[key1]})</span> <span>${dev[key2]}</span>`;
    ul.appendChild(li);
  }
}

// Start
initWebSocket();
animationLoop();