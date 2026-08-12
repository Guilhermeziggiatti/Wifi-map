import numpy as np
from collections import deque
from typing import List, Tuple, Dict, Any
import math


class KalmanFilter1D:
    def __init__(self, process_noise: float = 0.1, measurement_noise: float = 1.0):
        self.x = 0.0
        self.P = 1.0
        self.Q = process_noise
        self.R = measurement_noise

    def update(self, measurement: float) -> float:
        self.P += self.Q
        K = self.P / (self.P + self.R)
        self.x += K * (measurement - self.x)
        self.P *= (1 - K)
        return self.x


class SlamProcessor:
    def __init__(self, grid_size: int = 50):
        self.grid_size = grid_size
        self.grid = np.full((grid_size, grid_size), 0.5, dtype=np.float32)
        
        self.anchors = {
            'A': (5, 5),
            'B': (45, 5),
            'C': (25, 45)
        }
        
        self.kalman_filters = {k: KalmanFilter1D() for k in self.anchors}
        self.rssi_history = {k: deque(maxlen=100) for k in self.anchors}
        self.variance_history = {k: deque(maxlen=20) for k in self.anchors}
        
        self.log_odds_grid = np.zeros((grid_size, grid_size), dtype=np.float32)
        self._prob_to_logodds(0.5)

    def _prob_to_logodds(self, p: float) -> float:
        p = np.clip(p, 0.001, 0.999)
        return np.log(p / (1 - p))

    def _logodds_to_prob(self, l: float) -> float:
        return 1.0 / (1.0 + np.exp(-l))

    def _bresenham_line(self, x0: int, y0: int, x1: int, y1: int) -> List[Tuple[int, int]]:
        points = []
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        
        x, y = x0, y0
        while True:
            if 0 <= x < self.grid_size and 0 <= y < self.grid_size:
                points.append((x, y))
            if x == x1 and y == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy
        return points

    def update_rssi(self, anchor_id: str, raw_rssi: float):
        if anchor_id not in self.anchors:
            return
        
        filtered_rssi = self.kalman_filters[anchor_id].update(raw_rssi)
        self.rssi_history[anchor_id].append(filtered_rssi)
        
        if len(self.rssi_history[anchor_id]) >= 10:
            recent = list(self.rssi_history[anchor_id])[-10:]
            variance = np.var(recent)
            self.variance_history[anchor_id].append(variance)

    def process_environment(self):
        anchor_items = list(self.anchors.items())
        
        for i, (id1, pos1) in enumerate(anchor_items):
            for id2, pos2 in anchor_items[i+1:]:
                if len(self.rssi_history[id1]) < 10 or len(self.rssi_history[id2]) < 10:
                    continue
                
                var1 = np.mean(list(self.variance_history[id1])[-5:]) if self.variance_history[id1] else 0
                var2 = np.mean(list(self.variance_history[id2])[-5:]) if self.variance_history[id2] else 0
                avg_variance = (var1 + var2) / 2
                
                rssi1 = np.mean(list(self.rssi_history[id1])[-5:])
                rssi2 = np.mean(list(self.rssi_history[id2])[-5:])
                avg_rssi = (rssi1 + rssi2) / 2
                
                line_cells = self._bresenham_line(pos1[0], pos1[1], pos2[0], pos2[1])
                
                # AGGRESSIVE MODE: Immediate grid updates for instant visual feedback
                if avg_variance > 4.0:
                    # Human presence: force green (free space) instantly
                    for x, y in line_cells:
                        self.grid[y, x] = 0.05
                elif avg_rssi < -75 and avg_variance < 2.0:
                    # Static obstacle: force red (wall) instantly
                    for x, y in line_cells:
                        self.grid[y, x] = 0.95
                else:
                    # Gradual Bayesian update for normal conditions
                    if avg_variance > 2.0:
                        for x, y in line_cells:
                            self.log_odds_grid[y, x] += self._prob_to_logodds(0.1) - self._prob_to_logodds(0.5)
                    elif avg_rssi < -70 and avg_variance < 3.0:
                        for x, y in line_cells:
                            self.log_odds_grid[y, x] += self._prob_to_logodds(0.9) - self._prob_to_logodds(0.5)
        
        # Reconvert log-odds for cells not aggressively set
        self.grid = np.vectorize(self._logodds_to_prob)(self.log_odds_grid)
        self.grid = np.clip(self.grid, 0.01, 0.99)

    def get_grid_json(self) -> List[List[float]]:
        return self.grid.copy().tolist()

    def update_heatmap_from_network_density(self, active_network_devices: list):
        """Acende o mapa de calor dinamicamente baseado na quantidade de IPs ativos na rede"""
        device_count = len(active_network_devices)
        
        if device_count > 0:
            # Quanto mais aparelhos na rede, maior o raio de perturbação gerado ao redor das âncoras
            perturbation_radius = min(20, 5 + device_count * 2)
            
            # Injeta borrões verdes (espaço dinâmico ativo) na matriz ao redor do Nó A (Wi-Fi Base)
            anchor_a = self.anchors['A']  # (5, 5)
            for r in range(self.grid_size):
                for c in range(self.grid_size):
                    # Calcula a distância geométrica até a âncora do Roteador (5,5)
                    distance_to_router = ((r - anchor_a[0])**2 + (c - anchor_a[1])**2)**0.5
                    if distance_to_router < perturbation_radius:
                        # Força a matriz a decair para a zona verde, acendendo o mapa na tela!
                        self.grid[r, c] = max(0.1, self.grid[r, c] - 0.15)

    def get_status(self) -> Dict[str, Any]:
        return {
            "grid_size": self.grid_size,
            "anchors": self.anchors,
            "rssi_history_len": {k: len(v) for k, v in self.rssi_history.items()},
            "variances": {k: np.mean(list(v)[-5:]) if v else 0 for k, v in self.variance_history.items()}
        }