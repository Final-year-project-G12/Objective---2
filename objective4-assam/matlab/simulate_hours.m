function [S, L, stEnd, caps] = simulate_hours(P, pol, varargin)
%SIMULATE_HOURS  Closed-loop software-in-the-loop run, one step per hour:
%   weather -> sensors (noise, dropouts, faults) -> 13-field observation -> frozen policy -> safety interlock -> plant.
%   pol = [] -> B0 (always charge: pump on, nominal flow).   Name-value options:
%   'Weather' table (GHI_Wm2, T_amb_C, local_hour), 'Start' (0-based hour), 'Hours', 'State' (struct Tw,Tp,h,f), 'Sensors' (struct, see sensor_model), 'Interlock' (default true),
%   'Mains', 'VolMult', 'Capture' (0-based hours after which the plant state is stored).
ip = inputParser;
addParameter(ip, 'Weather', P.W); addParameter(ip, 'Start', 0); addParameter(ip, 'Hours', []); addParameter(ip, 'State', []);
addParameter(ip, 'Sensors', struct('noise', 0)); addParameter(ip, 'Interlock', true); addParameter(ip, 'Mains', P.mains_C);
addParameter(ip, 'VolMult', 1.0); addParameter(ip, 'Capture', []);
parse(ip, varargin{:}); o = ip.Results;
W = o.Weather; n = height(W) - o.Start; if ~isempty(o.Hours), n = o.Hours; end
if isempty(o.State), st = init_state(P); else, st = o.State; end
stale = 0; latched = false; nOver = 0; lastSensed = []; sensState = struct('last', [], 'stuck', []);
tot = struct('load', 0, 'unmet', 0, 'coll', 0, 'draw', 0, 'edel', 0, 'sh_w', 0, 'sh_p', 0, 'viol', 0, 'Tmw', 0, 'Tmp', 0, 'pump_h', 0, 'bypass_h', 0, 'loss', 0, 'melt', 0);
E0 = stored(P, st); wasLiq = st.f >= 0.999; caps = struct();
names = {'hour', 'hod', 'GHI', 'T_amb', 'T_w', 'T_p', 'f', 'pump', 'mode', 'q_load_Wh', 'q_unmet_Wh', 'q_coll_Wh', 'q_loss_Wh', 'edel_Wh', 'draw_kg', 'sh_w', 'viol'};
L = zeros(n, numel(names));
for k = 1:n
    h = o.Start + k - 1;
    I = W.GHI_Wm2(h + 1); Ta = W.T_amb_C(h + 1); hod = W.local_hour(h + 1);
    truth = struct('Tw', st.Tw, 'Tp', st.Tp, 'GHI', I, 'Tamb', Ta);
    [sensed, sensState] = sensor_model(truth, h, o.Sensors, sensState);
    bad = any(isnan([sensed.Tw sensed.Tp sensed.Tamb sensed.GHI]));
    if isempty(pol) || P.plain
        act = [1 2];
    else
        if bad
            if isempty(lastSensed), use = truth; use = struct('Tw', truth.Tw, 'Tp', truth.Tp, 'GHI', truth.GHI, 'Tamb', truth.Tamb); else, use = lastSensed; end
        else
            use = sensed; lastSensed = sensed;
        end
        fest = min(max((use.Tp - P.Ts) / (P.Tl - P.Ts), 0), 1);
        fc = zeros(1, 3);
        for j = 1:3, fc(j) = W.GHI_Wm2(min(h + j, height(W) - 1) + 1); end
        obs = build_obs(use, fest, P.mains_C, hod, P.demand(mod(round(hod), 24) + 1) * o.VolMult, fc);
        [pu, mo] = policy_forward(pol, obs); act = [pu mo];
    end
    if o.Interlock
        % safety interlock, independent of the policy: stale sensors (> 2 h) or a latched implausible reading -> fail-safe (pump on, PCM bypassed);
        % sensed temperature within 1.5 K of the hard limits (above the plant shield at 72 / 62 C, so it never fires in healthy operation) -> pump off.
        if bad, stale = stale + 1; else, stale = 0; end
        if ~bad && (sensed.Tw > 110 || sensed.Tw < -10 || sensed.Tp > 110 || sensed.Tp < -10), latched = true; end
        if stale > 2 || latched
            act = [1 0]; nOver = nOver + 1;
        elseif ~bad && (sensed.Tw >= P.max_water_C - 1.5 || (~P.plain && sensed.Tp >= P.max_pcm_C - 1.5))
            act(1) = 0; nOver = nOver + 1;
        end
    end
    [st, oo] = pcm_plant_hour(P, st, I, Ta, hod, act(1), act(2), o.Mains, o.VolMult);
    tot.load = tot.load + oo.q_load; tot.unmet = tot.unmet + oo.q_unmet; tot.coll = tot.coll + oo.q_coll; tot.draw = tot.draw + oo.draw; tot.edel = tot.edel + oo.edel;
    tot.sh_w = tot.sh_w + oo.sh_w; tot.sh_p = tot.sh_p + oo.sh_p; tot.viol = tot.viol + oo.viol; tot.loss = tot.loss + oo.q_loss;
    tot.Tmw = max(tot.Tmw, oo.Tmax_w); tot.Tmp = max(tot.Tmp, oo.Tmax_p); tot.pump_h = tot.pump_h + (act(1) == 1); tot.bypass_h = tot.bypass_h + (act(2) == 0);
    if ~P.plain
        if st.f >= 0.999, wasLiq = true; end
        if st.f <= 0.001 && wasLiq, tot.melt = tot.melt + 1; wasLiq = false; end
    end
    if ismember(h, o.Capture), caps.(sprintf('h%d', h)) = st; end
    L(k, :) = [h, hod, I, Ta, st.Tw, st.Tp, st.f, act(1), act(2), oo.q_load / 3600, oo.q_unmet / 3600, oo.q_coll / 3600, oo.q_loss / 3600, oo.edel / 3600, oo.draw, oo.sh_w, oo.viol];
end
L = array2table(L, 'VariableNames', names);
ideal = tot.draw * P.water.cp * (P.target_C - o.Mains);
S = struct('delivered_kWh', tot.load / 3.6e6, 'delivered_at_target_kWh', tot.edel / 3.6e6, 'unmet_kWh', tot.unmet / 3.6e6, ...
    'solar_fraction', min(max(1 - tot.unmet / ideal, 0), 1), 'collector_kWh', tot.coll / 3.6e6, 'loss_kWh', tot.loss / 3.6e6, 'shield_water_substeps', tot.sh_w, ...
    'shield_pcm_substeps', tot.sh_p, 'violation_substeps', tot.viol, 'max_water_C', tot.Tmw, 'max_pcm_C', tot.Tmp, 'pump_hours', tot.pump_h, 'pcm_bypass_hours', tot.bypass_h, ...
    'melt_cycles', tot.melt, 'interlock_overrides', nOver, 'E_initial_J', E0, 'E_final_J', stored(P, st), 'm_pcm_kg', P.mpcm);
stEnd = st;
end

function st = init_state(P)
st.Tw = P.init_water_C;
if P.plain
    st.h = 0; st.Tp = st.Tw; st.f = 0;
else
    Tp = P.Ts - 5.0; st.h = (P.pcm.cp_s + P.pcm.wall_cp) * Tp; st.Tp = Tp; st.f = 0;
end
end

function E = stored(P, st)
E = P.mw * P.water.cp * st.Tw;
if ~P.plain, E = E + P.mpcm * st.h; end
end
