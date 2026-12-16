"""Gymnasium wrapper: training episodes = random windows; reward = paired improvement over a shadow passive-PCM tank."""
import numpy as np
import gymnasium as gym
from gymnasium import spaces

from src.o3.common import make_core, TRAIN_YEARS

W_VIOL = 5.0        # per violating substep-hour fraction (hard limits; shield makes this ~0)
W_SHIELD = 0.02     # per water-shield hour (discourages riding the 72 C shield)
R_SCALE = 20.0      # kWh -> reward units (hourly unmet differences are ~1e-3 kWh)


def decode_action(mode, a):
    if mode == "discrete8":
        a = int(a); return a // 4, a % 4
    if mode == "box":
        return int(a[0] > 0), int(np.clip((float(a[1]) + 1.0) / 2.0 * 4.0, 0, 3.999))
    return int(a[0]), int(a[1])


class SWHEnv(gym.Env):
    def __init__(self, cid, years=TRAIN_YEARS, window_h=336, seed=0, noise=True, action_mode="multidiscrete"):
        self.action_mode = action_mode
        self.cid, self.years, self.W = cid, list(years), window_h
        self.rng = np.random.default_rng(seed)
        self.cores = {}
        # multidiscrete (PPO) | discrete8 (DQN: a -> (a//4, a%4)) | box (SAC: pump = a0>0, mode = bins of a1)
        self.action_space = {"multidiscrete": lambda: spaces.MultiDiscrete([2, 4]), "discrete8": lambda: spaces.Discrete(8),
                             "box": lambda: spaces.Box(-1.0, 1.0, shape=(2,), dtype=np.float32)}[action_mode]()
        self.observation_space = spaces.Box(-5, 5, shape=(13,), dtype=np.float32)

    def _pair(self, y):
        if y not in self.cores:
            self.cores[y] = (make_core(self.cid, y), make_core(self.cid, y))
        return self.cores[y]

    def reset(self, seed=None, options=None):
        if seed is not None:
            self.rng = np.random.default_rng(seed)
        y = int(self.rng.choice(self.years))
        self.core, self.shadow = self._pair(y)
        start = int(self.rng.integers(0, self.core.n_hours - self.W - 4))
        Tw, Tp = float(self.rng.uniform(28, 58)), float(self.rng.uniform(28, 58))
        self.core.reset(start, Tw, Tp); self.shadow.reset(start, Tw, Tp)
        self.t = 0
        return self.core.obs(), {}

    def step(self, action):
        o = self.core.step(*decode_action(self.action_mode, action))
        s = self.shadow.step(1, 2)
        r = R_SCALE * (s["q_unmet"] - o["q_unmet"]) / 3.6e6 - W_VIOL * o["viol"] / 24.0 - W_SHIELD * (o["sh_w"] > 0)
        self.t += 1
        return self.core.obs(), float(r), False, self.t >= self.W, {}
