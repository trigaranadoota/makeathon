"""
simulation_bridge.py

The PyBullet 3D simulation runs CONTINUOUSLY from the moment the backend starts.
  - IDLE mode:  bottles appear and travel the full belt every ~4 seconds
  - TRIGGERED:  when detection.py calls sim.trigger("PASS"|"FAIL") the next
                bottle uses the real result and the arm reacts accordingly.

Judges always see the conveyor + arm in motion even before placing anything
in front of the camera.
"""

import pybullet as p
import pybullet_data
import threading
import time
import math
from collections import deque


class ArmSimulation:
    def __init__(self):
        self.ready        = False
        self.total_pass   = 0
        self.total_fail   = 0
        self._lock        = threading.Lock()
        self._trigger_queue: deque = deque()

        t = threading.Thread(target=self._run, daemon=True)
        t.start()

        deadline = time.time() + 20
        while not self.ready and time.time() < deadline:
            time.sleep(0.25)
        if not self.ready:
            print("[PyBullet] WARNING: sim did not initialise in 20 s")

    # ── primitive helpers ─────────────────────────────────────────────────

    def _box(self, pos, half, color, mass=0):
        c = p.createCollisionShape(p.GEOM_BOX, halfExtents=half)
        v = p.createVisualShape(p.GEOM_BOX, halfExtents=half, rgbaColor=color)
        return p.createMultiBody(mass, c, v, pos)

    def _cyl(self, pos, r, h, color, mass=0):
        c = p.createCollisionShape(p.GEOM_CYLINDER, radius=r, height=h)
        v = p.createVisualShape(p.GEOM_CYLINDER, radius=r, length=h, rgbaColor=color)
        return p.createMultiBody(mass, c, v, pos)

    def _ease(self, t):
        return t * t * (3 - 2 * t)

    # ── scene ─────────────────────────────────────────────────────────────

    def _build_scene(self):
        p.loadURDF("plane.urdf")

        # Conveyor body
        self._box([0, 0, 0.3], [2.0, 0.25, 0.05], [0.22, 0.22, 0.22, 1])
        for i in range(-4, 5):
            self._box([i*0.4, 0, 0.355], [0.04, 0.23, 0.001], [0.38, 0.38, 0.38, 1])
        # Inspection marker
        self._box([0, 0, 0.356], [0.015, 0.25, 0.001], [1, 1, 0, 1])

        # Rejection bin (red)
        for off, sz in [
            ([0,     0.55, 0.15], [0.25, 0.02, 0.15]),
            ([0,     0.75, 0.15], [0.25, 0.02, 0.15]),
            ([ 0.25, 0.65, 0.15], [0.02, 0.1,  0.15]),
            ([-0.25, 0.65, 0.15], [0.02, 0.1,  0.15]),
            ([0,     0.65, 0.02], [0.25, 0.1,  0.02]),
        ]:
            self._box(off, sz, [0.9, 0.1, 0.1, 0.85])

        # Good bin (green)
        for off, sz in [
            ([2.2,  0,    0.15], [0.02, 0.25, 0.15]),
            ([2.5,  0.25, 0.15], [0.3,  0.02, 0.15]),
            ([2.5, -0.25, 0.15], [0.3,  0.02, 0.15]),
            ([2.5,  0,    0.02], [0.3,  0.25, 0.02]),
        ]:
            self._box(off, sz, [0.1, 0.85, 0.1, 0.85])

        # Robotic arm
        self._cyl([0, -0.45, 0.35], 0.06, 0.15, [0.15, 0.15, 0.7, 1])
        self._link1  = self._box([0.2,  -0.45, 0.45], [0.22, 0.035, 0.035], [0.2, 0.2, 0.85, 1])
        self._link2  = self._box([0.55, -0.45, 0.45], [0.18, 0.03,  0.03 ], [0.3, 0.3, 0.95, 1])
        self._pusher = self._box([0.75, -0.45, 0.42], [0.06, 0.06,  0.06 ], [1.0, 0.5, 0.0,  1])
        self._bottle = None

    # ── animation ─────────────────────────────────────────────────────────

    def _spawn_bottle(self, defective):
        if self._bottle is not None:
            try:
                p.removeBody(self._bottle)
            except Exception:
                pass
        color = [0.9, 0.15, 0.15, 1] if defective else [0.1, 0.85, 0.1, 1]
        c = p.createCollisionShape(p.GEOM_CYLINDER, radius=0.05, height=0.18)
        v = p.createVisualShape(p.GEOM_CYLINDER, radius=0.05, length=0.18, rgbaColor=color)
        self._bottle = p.createMultiBody(0.3, c, v, [-1.5, 0, 0.48])

    def _move_bottle(self, tx, ty, tz, steps=40):
        if self._bottle is None:
            return
        s, orn = p.getBasePositionAndOrientation(self._bottle)
        for i in range(steps):
            t = self._ease(i / steps)
            p.resetBasePositionAndOrientation(
                self._bottle,
                [s[0]+(tx-s[0])*t, s[1]+(ty-s[1])*t, s[2]+(tz-s[2])*t],
                orn)
            p.stepSimulation()
            time.sleep(1/120)

    def _move_arm(self, tx, ty, steps=40):
        angle = math.atan2(ty + 0.45, tx)
        r     = math.sqrt(tx**2 + (ty + 0.45)**2)
        for i in range(steps):
            t  = self._ease(i / steps)
            ca = -0.3 + (angle + 0.3) * t
            cr =  0.4 + (r - 0.4)    * t
            co = math.cos(ca)
            so = math.sin(ca)
            q  = p.getQuaternionFromEuler([0, 0, ca])
            p.resetBasePositionAndOrientation(self._link1,
                [cr*0.5*co, -0.45+cr*0.5*so, 0.45], q)
            p.resetBasePositionAndOrientation(self._link2,
                [cr*0.9*co, -0.45+cr*0.9*so, 0.45], q)
            p.resetBasePositionAndOrientation(self._pusher,
                [cr*1.1*co, -0.45+cr*1.1*so, 0.42], q)
            p.stepSimulation()
            time.sleep(1/120)

    # ── sequences ─────────────────────────────────────────────────────────

    def _do_pass(self):
        self.total_pass += 1
        self._spawn_bottle(defective=False)
        self._move_bottle(-0.5, 0,   0.48, 30)
        self._move_bottle( 0,   0,   0.48, 20)   # inspection zone
        time.sleep(0.25)
        self._move_bottle( 1.5, 0,   0.48, 45)   # passes through to good bin

    def _do_fail(self):
        self.total_fail += 1
        self._spawn_bottle(defective=True)
        self._move_bottle(-0.5, 0,   0.48, 30)
        self._move_bottle( 0,   0,   0.48, 20)   # inspection zone — arm fires
        time.sleep(0.3)
        self._move_arm( 0.1,  0,    35)           # extend
        time.sleep(0.1)
        self._move_bottle(0, 0.6, 0.35, 25)       # push into reject bin
        time.sleep(0.1)
        self._move_arm( 0,  -0.45, 35)            # retract

    # ── HUD ───────────────────────────────────────────────────────────────

    def _hud(self):
        total = self.total_pass + self.total_fail
        rate  = (self.total_fail / total * 100) if total > 0 else 0.0
        for txt, pos, rgb in [
            (f"PASS: {self.total_pass}",    [-1.5, -0.5, 0.9], [0.1, 0.9, 0.1]),
            (f"FAIL: {self.total_fail}",    [ 0.0, -0.5, 0.9], [0.9, 0.1, 0.1]),
            (f"RATE: {rate:.1f}%",          [ 1.2, -0.5, 0.9], [1.0, 1.0, 0.0]),
            ("[ INSPECTION ZONE ]",         [-0.3,  0.35, 0.75],[1.0, 1.0, 0.0]),
            ("REJECT BIN",                  [-0.1,  0.65, 0.55],[1.0, 0.3, 0.3]),
            ("GOOD BIN",                    [ 2.5,  0.35, 0.55],[0.1, 0.9, 0.1]),
        ]:
            p.addUserDebugText(txt, pos, textColorRGB=rgb, textSize=1.2, lifeTime=0.6)

    # ── MAIN LOOP ─────────────────────────────────────────────────────────

    def _run(self):
        p.connect(p.GUI)
        p.setAdditionalSearchPath(pybullet_data.getDataPath())
        p.setGravity(0, 0, -9.81)
        p.resetDebugVisualizerCamera(
            cameraDistance=2.8, cameraYaw=50,
            cameraPitch=-28, cameraTargetPosition=[0.5, 0, 0.4])
        p.configureDebugVisualizer(p.COV_ENABLE_GUI, 0)
        p.configureDebugVisualizer(p.COV_ENABLE_SHADOWS, 1)
        self._build_scene()
        self.ready = True
        print("[PyBullet] Simulation ready. Continuous idle loop starting...")

        idle_counter = 0
        frame        = 0

        while True:
            try:
                # ── real detection result? ──
                trigger = None
                with self._lock:
                    if self._trigger_queue:
                        trigger = self._trigger_queue.popleft()
                        idle_counter = 0  # reset idle cycle on real event

                if trigger == "FAIL":
                    self._do_fail()
                elif trigger == "PASS":
                    self._do_pass()
                else:
                    # ── IDLE demo loop (no camera detection happening) ──
                    # Every 3rd bottle is a FAIL so the arm visibly moves
                    # without any object in front of the camera.
                    idle_counter += 1
                    if idle_counter % 3 == 0:
                        self._do_fail()
                    else:
                        self._do_pass()

                if frame % 30 == 0:
                    self._hud()

                p.stepSimulation()
                time.sleep(1/120)
                frame += 1

            except Exception as e:
                print(f"[PyBullet] loop error: {e}")
                break

    # ── public API ────────────────────────────────────────────────────────

    def trigger(self, status: str):
        """Called by main.py on each real detection. Thread-safe."""
        with self._lock:
            if len(self._trigger_queue) < 5:
                self._trigger_queue.append(status)


# ── module-level singleton (imported directly by main.py) ────────────────────
sim = ArmSimulation()
