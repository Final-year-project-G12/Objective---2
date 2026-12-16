"""Train a PPO controller for one regime / seed.  python scripts/o3/train_ppo.py --cid 0 --seed 1 --steps 1500000
Checkpoints every --ckpt steps are scored on the VALIDATION years (2021-2023, full-year rollouts); the best-validation checkpoint is kept.
Training uses 2016-2020 only. Test years (2024-2025) and the O2 held-out years (2011-2015) are never touched here."""
import argparse, json, sys, time
from pathlib import Path
import numpy as np
import torch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from stable_baselines3 import PPO, DQN, SAC
from stable_baselines3.common.vec_env import DummyVecEnv
from stable_baselines3.common.callbacks import BaseCallback
from src.o3.gym_env import SWHEnv, decode_action
from src.o3.common import make_core, rollout, VAL_YEARS, BASE


def policy_from_model(model, mode="multidiscrete"):
    def pol(core):
        a, _ = model.predict(core.obs(), deterministic=True)
        return decode_action(mode, a)
    return pol


def val_score(model, cid, mode="multidiscrete"):
    """Mean paired unmet-energy reduction vs passive PCM over the validation years (kWh/yr, higher is better), plus violations."""
    pol, g, v = policy_from_model(model, mode), [], 0
    for y in VAL_YEARS:
        base = rollout(make_core(cid, y), lambda c: (1, 2))
        r = rollout(make_core(cid, y), pol)
        g.append(base["unmet_kWh"] - r["unmet_kWh"]); v += r["violation_substeps"]
    return float(np.mean(g)), v


class Ckpt(BaseCallback):
    def __init__(self, cid, every, out, mode="multidiscrete"):
        super().__init__(); self.mode = mode; self.cid, self.every, self.out, self.next, self.best, self.log = cid, every, out, every, -1e9, []
    def _on_step(self):
        if self.num_timesteps >= self.next:
            self.next += self.every
            s, v = val_score(self.model, self.cid, self.mode)
            self.log.append({"steps": self.num_timesteps, "val_unmet_reduction_kWh": s, "val_violation_substeps": v})
            print(f"  step {self.num_timesteps}: val unmet reduction vs passive = {s:+.3f} kWh/yr, violations {v}", flush=True)
            if s > self.best and v == 0:
                self.best = s; self.model.save(str(self.out / "best_model"))
            (self.out / "val_curve.json").write_text(json.dumps(self.log, indent=1))
        return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--cid", type=int, required=True); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--steps", type=int, default=1_500_000); ap.add_argument("--ckpt", type=int, default=150_000); ap.add_argument("--n_envs", type=int, default=8); ap.add_argument("--algo", default="ppo", choices=["ppo", "dqn", "sac"])
    a = ap.parse_args()
    torch.set_num_threads(1)
    out = BASE / "results/o3" / f"{a.algo}_regime{a.cid}_seed{a.seed}"; out.mkdir(parents=True, exist_ok=True)
    mode = {"ppo": "multidiscrete", "dqn": "discrete8", "sac": "box"}[a.algo]
    env = DummyVecEnv([(lambda i=i: SWHEnv(a.cid, seed=a.seed * 100 + i, action_mode=mode)) for i in range(a.n_envs)])
    if a.algo == "ppo":
        model = PPO("MlpPolicy", env, seed=a.seed, n_steps=512, batch_size=1024, n_epochs=8, learning_rate=3e-4, gamma=0.99, gae_lambda=0.95,
                    ent_coef=0.01, clip_range=0.2, policy_kwargs=dict(net_arch=[128, 128]), verbose=0, device="cpu")
    elif a.algo == "dqn":
        model = DQN("MlpPolicy", env, seed=a.seed, learning_rate=5e-4, buffer_size=200_000, learning_starts=5000, batch_size=256, gamma=0.99,
                    train_freq=4, gradient_steps=2, target_update_interval=2000, exploration_fraction=0.3, exploration_final_eps=0.05,
                    policy_kwargs=dict(net_arch=[128, 128]), verbose=0, device="cpu")
    else:
        model = SAC("MlpPolicy", env, seed=a.seed, learning_rate=3e-4, buffer_size=200_000, learning_starts=5000, batch_size=256, gamma=0.99,
                    train_freq=4, gradient_steps=2, policy_kwargs=dict(net_arch=[128, 128]), verbose=0, device="cpu")
    t = time.time(); cb = Ckpt(a.cid, a.ckpt, out, mode)
    model.learn(a.steps, callback=cb)
    model.save(str(out / "final_model"))
    (out / "train_info.json").write_text(json.dumps({"algo": a.algo, "cid": a.cid, "seed": a.seed, "steps": a.steps, "wall_s": time.time() - t, "best_val": cb.best}, indent=1))
    print("done", time.time() - t)
