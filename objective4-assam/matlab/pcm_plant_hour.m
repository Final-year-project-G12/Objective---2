function [st, o] = pcm_plant_hour(P, st, I, Ta, hod, pump, mode, mains, volMult)
%PCM_PLANT_HOUR  One hour of the frozen Objective 2 single-node plant (tank + PCM node + HWB collector + shield), backward Euler sub-steps.
%   st : struct Tw, Tp, h, f.   pump in {0,1}, mode in {0..3} (0 = PCM bed bypassed; 1,2,3 = min / nominal / max flow).
if nargin < 9, volMult = 1.0; end
col = P.collector; dt = P.dt_s; nsubH = round(3600 / dt);
drawSub = P.demand(mod(round(hod), 24) + 1) * volMult / nsubH;
if P.n > 0, flow = P.flows(mode + 1); else, flow = 0; end
if flow > 0, vel = flow / P.water.rho / P.Ax; else, vel = 0; end
pcmOn = (P.n > 0) && (mode > 0);
o = struct('q_coll', 0, 'q_load', 0, 'q_pcm', 0, 'q_loss', 0, 'q_unmet', 0, 'draw', 0, 'edel', 0, 'sh_w', 0, 'sh_p', 0, 'viol', 0, 'Tmax_w', st.Tw, 'Tmax_p', st.Tp);
cpw = P.water.cp; Tw = st.Tw; Tp = st.Tp; h = st.h; f = st.f;
ua0 = 0;
if pcmOn, ua0 = ua_eff(P, vel, f); end
for s1 = 1:nsubH
    inBand = (P.n > 0) && (P.Ts - P.band_margin_K <= Tp) && (Tp <= P.Tl + P.band_margin_K);
    if inBand, nsub = P.nsub_band; else, nsub = 1; end
    if pcmOn
        uap = ua_eff(P, vel, f);
        if uap > 0
            tau = P.mpcm * P.cp_min / uap;
            nsub = min(max(nsub, max(1, ceil(dt / (0.5 * tau)))), 60);
        end
    end
    dts = dt / nsub;
    for s2 = 1:nsub
        draw = drawSub / nsub; mrate = draw / dts;
        if I <= col.min_irradiance_cutoff_Wm2
            ac = 0; bc = 0; circ = false;
        else
            ac = col.area_m2 * (col.fr_tau_alpha * I + col.fr_ul_W_m2K * Ta); bc = col.area_m2 * col.fr_ul_W_m2K; circ = true;
        end
        if ~pump, circ = false; end
        if Tw >= P.shield_water_C, circ = false; o.sh_w = o.sh_w + 1; end
        if pcmOn
            ua = ua_eff(P, vel, f);
            if Tp >= P.shield_pcm_C && Tw > Tp, ua = 0; o.sh_p = o.sh_p + 1; end
        else
            ua = 0;
        end
        baseC = P.mw * cpw / dts + mrate * cpw + ua + P.u_tank * P.atank;
        baseR = P.mw * cpw * Tw / dts + mrate * cpw * mains + ua * Tp + P.u_tank * P.atank * Ta;
        Tn = NaN;
        if circ
            c = baseC + bc; rhs = baseR + ac; Tt = rhs / c;
            if ac - bc * Tt < 0, circ = false; else, Tn = Tt; end
        end
        if ~circ, Tn = baseR / baseC; end
        if circ, qc = max(ac - bc * Tn, 0); else, qc = 0; end
        ql = max(mrate * cpw * (Tn - mains), 0);
        if mrate > 0, qu = mrate * cpw * max(P.target_C - Tn, 0); else, qu = 0; end
        if P.n > 0, qp = ua * (Tn - Tp); else, qp = 0; end
        qlos = P.u_tank * P.atank * (Tn - Ta);
        if P.n > 0
            hn = h + qp * dts / P.mpcm; [Tpn, fn] = T_f_of_h(P, hn);
        else
            hn = 0; Tpn = Tn; fn = 0;
        end
        if Tn > P.max_water_C || (P.n > 0 && Tpn > P.max_pcm_C), o.viol = o.viol + 1; end
        if draw > 0
            o.draw = o.draw + draw; o.edel = o.edel + draw * cpw * max(min(Tn, P.target_C) - mains, 0);
        end
        o.q_coll = o.q_coll + qc * dts; o.q_load = o.q_load + ql * dts; o.q_pcm = o.q_pcm + qp * dts; o.q_loss = o.q_loss + qlos * dts; o.q_unmet = o.q_unmet + qu * dts;
        Tw = Tn; Tp = Tpn; h = hn; f = fn;
        o.Tmax_w = max(o.Tmax_w, Tn); o.Tmax_p = max(o.Tmax_p, Tpn);
    end
end
st.Tw = Tw; st.Tp = Tp; st.h = h; st.f = f;
end

function [T, f] = T_f_of_h(P, h)
pc = P.pcm;
if h < P.hs
    T = h / (pc.cp_s + pc.wall_cp); f = 0;
elseif h <= P.hl
    f = min(max((h - P.hs) / P.span, 0), 1); T = P.Ts + f * (P.Tl - P.Ts);
else
    T = P.Tl + (h - P.hl) / (pc.cp_l + pc.wall_cp); f = 1;
end
end

function ua = ua_eff(P, vel, f)
% total effective conductance of all capsules: Wakao-Kaguei film + aluminium wall + lumped PCM conduction r_in/(5 k_eff A_in)
if P.n <= 0, ua = 0; return; end
d = P.d_m; area = P.area_m2;
re = max(P.water.rho * vel * d / P.mu, 1e-6);
hw = (2 + 1.1 * re^0.6 * P.water.pr^(1/3)) * P.water.k / d;
rconv = 1 / (hw * area);
tw = P.pcm_integration.capsule_wall_thickness_m; kw = P.pcm_integration.capsule_wall_conductivity_W_mK;
rwall = tw / (kw * area);
keff = P.pcm.k; if f >= 0.5, keff = keff * P.pcm_integration.liquid_convection_enhancement; end
rin = d / 2 - tw; ain = 4 * pi * rin^2;
rpcm = rin / (5.0 * keff * ain);
ua = P.n / (rconv + rwall + rpcm);
end
