import asyncio
import time
import random
from typing import Optional, Callable
from backend.app.schemas import UltrasonicReading, VisionReading

class ScenarioSimulator:
    """
    Simulator for testing without physical hardware.
    Scenarios:
    1. 'steady_rise': gradual rise from normal to RED threshold and overflow.
    2. 'hand_over_sensor': sudden jump < 10cm simulating someone obstructing sensor.
    3. 'debris': water rises with debris detected by vision.
    4. 'wifi_loss': simulator pauses transmission to test offline failsafe.
    5. 'sensor_noise': noisy ultrasonic values with occasional out-of-range spikes.
    """
    def __init__(self, reading_callback: Callable, vision_callback: Optional[Callable] = None):
        self.reading_callback = reading_callback
        self.vision_callback = vision_callback
        self.active_task: Optional[asyncio.Task] = None
        self.is_running = False
        self.current_scenario = "none"
        self.sensor_height = 100.0

    async def start(self, scenario: str = "steady_rise", interval_s: float = 2.0, speed_multiplier: float = 1.0):
        if self.is_running:
            await self.stop()
        self.is_running = True
        self.current_scenario = scenario
        self.active_task = asyncio.create_task(self._run_loop(scenario, interval_s, speed_multiplier))

    async def stop(self):
        self.is_running = False
        if self.active_task:
            self.active_task.cancel()
            try:
                await self.active_task
            except asyncio.CancelledError:
                pass
            self.active_task = None
        self.current_scenario = "none"

    async def _run_loop(self, scenario: str, interval_s: float, speed_multiplier: float):
        step_interval = interval_s / max(0.1, speed_multiplier)
        start_time = time.time()

        if scenario == "steady_rise":
            # Start at empty: distance = 95cm (level = 5cm), rise up to 90cm (level = 90cm)
            level = 10.0
            while self.is_running and level <= 92.0:
                dist = max(2.5, self.sensor_height - level)
                # Add small realistic ultrasonic jitter (+- 0.3 cm)
                jittered_dist = dist + random.uniform(-0.3, 0.3)
                await self.reading_callback(UltrasonicReading(
                    node_id="sim_node_01",
                    distance_cm=round(jittered_dist, 2),
                    timestamp=time.time(),
                    is_simulated=True
                ))
                # Trigger vision check occasionally
                if self.vision_callback and random.random() < 0.3:
                    await self.vision_callback(VisionReading(
                        gauge_cm=round(level + random.uniform(-0.2, 0.2), 2),
                        confidence=0.92,
                        debris_present=False,
                        person_present=False,
                        notes="Simulated clear staff gauge reading"
                    ))
                level += 2.5
                await asyncio.sleep(step_interval)

        elif scenario == "hand_over_sensor":
            # Normal level at 20cm (dist = 80cm), then sudden hand placed at 5cm distance (jump = 75cm!)
            await self.reading_callback(UltrasonicReading(
                node_id="sim_node_01",
                distance_cm=80.0,
                timestamp=time.time(),
                is_simulated=True
            ))
            await asyncio.sleep(step_interval)
            # Sudden jump
            for _ in range(5):
                if not self.is_running: break
                await self.reading_callback(UltrasonicReading(
                    node_id="sim_node_01",
                    distance_cm=4.5,  # Hand right below sensor
                    timestamp=time.time(),
                    is_simulated=True
                ))
                await asyncio.sleep(step_interval)

        elif scenario == "debris":
            level = 45.0
            while self.is_running and level <= 85.0:
                dist = self.sensor_height - level
                await self.reading_callback(UltrasonicReading(
                    node_id="sim_node_01",
                    distance_cm=round(dist, 2),
                    timestamp=time.time(),
                    is_simulated=True
                ))
                if self.vision_callback:
                    await self.vision_callback(VisionReading(
                        gauge_cm=round(level, 2),
                        confidence=0.88,
                        debris_present=True,
                        person_present=False,
                        notes="Simulated tree branches / plastic blocking drain channel"
                    ))
                level += 4.0
                await asyncio.sleep(step_interval)

        elif scenario == "sensor_noise":
            # Rapid fluctuating readings including < 2cm and > 400cm
            spurious_values = [75.0, 74.8, 1.2, 75.1, 420.0, 30.0, 74.9]
            for val in spurious_values:
                if not self.is_running: break
                await self.reading_callback(UltrasonicReading(
                    node_id="sim_node_01",
                    distance_cm=val,
                    timestamp=time.time(),
                    is_simulated=True
                ))
                await asyncio.sleep(step_interval)
