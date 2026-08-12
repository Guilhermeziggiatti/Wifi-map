import asyncio
import random
import math
from typing import Callable


class MockNodeSimulator:
    def __init__(self, callback: Callable[[str, float], None], get_selected_mac: Callable[[], str]):
        self.callback = callback
        self.get_selected_mac = get_selected_mac
        self.running = False
        self.mode = "normal"
        self.mode_timer = 0
        
        self.base_rssi = {
            'A': -45.0,
            'B': -48.0,
            'C': -50.0
        }
        
        self.anchor_positions = {
            'A': (5, 5),
            'B': (45, 5),
            'C': (25, 45)
        }
        
        # Moving target simulation
        self.target_pos = [25.0, 25.0]  # Start in center
        self.target_velocity = [0.0, 0.0]
        self.target_active = False

    async def run(self, interval: float = 0.5):
        self.running = True
        while self.running:
            self._generate_readings()
            self._update_mode()
            self._update_target()
            await asyncio.sleep(interval)

    def stop(self):
        self.running = False

    def _update_target(self):
        selected_mac = self.get_selected_mac()
        self.target_active = selected_mac is not None
        
        if self.target_active:
            # Random walk for the target
            self.target_velocity[0] += random.gauss(0, 0.5)
            self.target_velocity[1] += random.gauss(0, 0.5)
            
            # Damping
            self.target_velocity[0] *= 0.9
            self.target_velocity[1] *= 0.9
            
            # Update position
            self.target_pos[0] += self.target_velocity[0]
            self.target_pos[1] += self.target_velocity[1]
            
            # Bounce off walls
            margin = 5
            if self.target_pos[0] < margin:
                self.target_pos[0] = margin
                self.target_velocity[0] *= -0.5
            elif self.target_pos[0] > 50 - margin:
                self.target_pos[0] = 50 - margin
                self.target_velocity[0] *= -0.5
                
            if self.target_pos[1] < margin:
                self.target_pos[1] = margin
                self.target_velocity[1] *= -0.5
            elif self.target_pos[1] > 50 - margin:
                self.target_pos[1] = 50 - margin
                self.target_velocity[1] *= -0.5

    def _generate_readings(self):
        selected_mac = self.get_selected_mac()
        
        for anchor_id, base in self.base_rssi.items():
            noise = random.gauss(0, 1.0)
            rssi = base + noise
            
            if self.target_active:
                # Calculate if target is near the line between this anchor and others
                anchor_pos = self.anchor_positions[anchor_id]
                
                for other_id, other_pos in self.anchor_positions.items():
                    if other_id <= anchor_id:
                        continue
                    
                    # Distance from target to line segment
                    dist_to_line = self._point_to_line_distance(
                        self.target_pos, anchor_pos, other_pos
                    )
                    
                    # If target is close to the line, affect RSSI
                    if dist_to_line < 3.0:
                        # Human presence: high variance, signal drop
                        noise += random.gauss(-5, 8.0)
                        rssi = base + noise
                        break
            
            elif self.mode == "static_obstacle":
                noise -= 15
                noise += random.gauss(0, 0.5)
                rssi = base + noise
            elif self.mode == "human_presence":
                noise += random.gauss(0, 8.0)
                noise -= 10
                rssi = base + noise
            
            self.callback(anchor_id, rssi)

    def _point_to_line_distance(self, pt, line_start, line_end):
        """Distance from point to line segment"""
        x, y = pt
        x1, y1 = line_start
        x2, y2 = line_end
        
        # Line segment length squared
        dx = x2 - x1
        dy = y2 - y1
        length_sq = dx * dx + dy * dy
        
        if length_sq == 0:
            return math.hypot(x - x1, y - y1)
        
        # Project point onto line
        t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / length_sq))
        
        # Closest point on segment
        closest_x = x1 + t * dx
        closest_y = y1 + t * dy
        
        return math.hypot(x - closest_x, y - closest_y)

    def _update_mode(self):
        self.mode_timer += 1
        
        if self.mode_timer > 200:
            self.mode_timer = 0
            modes = ["normal", "static_obstacle", "human_presence"]
            self.mode = random.choice(modes)
            print(f"[Mock] Mode changed to: {self.mode}")


async def run_mock_nodes(processor, get_selected_mac, interval: float = 0.5):
    def rssi_callback(anchor_id: str, rssi: float):
        processor.update_rssi(anchor_id, rssi)
    
    simulator = MockNodeSimulator(rssi_callback, get_selected_mac)
    await simulator.run(interval)