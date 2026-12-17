function [hr, node_T, sc] = m1_kernel(d)
% M1 - independent MATLAB implementation of the 10-node tank + PCM capsule time stepper (equations of
% src/simulation/tank_model_multinode.py). Inputs d: struct of the numeric arrays exported by scripts/m1_export_kernel_inputs.py.
% Outputs: hourly record (21 columns as in the Python kernel), node temperatures, scalar sums sc (30 entries, 1-based).
tamb = d.tamb(:); hod = d.hod(:) + 1; coll_a = d.coll_a(:); coll_b = d.coll_b(:); coll_circ = d.coll_circ(:);
demand24 = d.demand24(:); m_w = d.m_w(:); n_caps = d.n_caps(:); loss_ua = d.loss_ua(:); P = d.P(:); T0 = d.T0(:); h0 = d.h0(:);
nh = numel(tamb); N = numel(m_w);
cp = P(1); rho_w = P(2); mains = P(3); target = P(4); mdot_c = P(5); dt = P(6); kcond = P(7); Acs = P(8);
Ts = P(9); Tl = P(10); L = P(11); cps = P(12); cpl = P(13); x = P(14);
k_pcm = P(15); enh = P(16); kw = P(17); pr = P(18); mu = P(19);
wall_t = P(20); wall_k = P(21); dcap = P(22); area_cap = P(23); m_cap = P(24);
margin = P(25); stiff = P(26); n_band = round(P(27)); max_sub = round(P(28));
shield = P(29); byp_w = P(30); byp_p = P(31); max_w = P(32); max_p = P(33); c_cond = P(35);
ncap_tot = sum(n_caps); has_pcm = ncap_tot > 0; m_pcm_node = n_caps * m_cap; m_pcm_tot = ncap_tot * m_cap;
cp_min_eff = min(cps, cpl) + x;
T = T0; h = zeros(N,1); Tp = zeros(N,1); f = zeros(N,1);
for i = 1:N
    if n_caps(i) > 0
        h(i) = h0(i); [Tp(i), f(i)] = T_f_of_h(h(i), Ts, Tl, L, cps, cpl, x);
    else
        Tp(i) = T(i);
    end
end
h_mains = h_of_T(mains, Ts, Tl, L, cps, cpl, x);
hr = zeros(nh, 21); node_T = zeros(nh, N); sc = zeros(30,1);
m_w_tot = sum(m_w);
sc(8) = sum(m_w*cp.*T + m_pcm_node.*h);
max_water = max(T); max_pcm = -1e9;
for i = 1:N
    if n_caps(i) > 0 && Tp(i) > max_pcm, max_pcm = Tp(i); end
end
nsteps = round(3600/dt); cycles = 0; fm = 0;
if has_pcm, fm = sum(f .* m_pcm_node / m_pcm_tot); end
was_liquid = fm >= 0.999; n_done = 0;
for ih = 1:nh
    n_done = ih; tam = tamb(ih); a_c = coll_a(ih); b_c = coll_b(ih); circ_allowed = coll_circ(ih) > 0.5;
    hour_mass = demand24(hod(ih)); mdot_d = hour_mass/3600; step_draw = hour_mass/nsteps;
    hq_c = 0; hq_l = 0; hq_p = 0; hq_loss = 0; hq_un = 0; hq_ln = 0; h_draw = 0; h_vol = 0; h_edel = 0;
    t_top_min = 1e9; t_top_max = -1e9; t_p_max = -1e9; f_min = 1e9; f_max = -1e9;
    for st = 1:nsteps
        in_band = false;
        if has_pcm
            for i = 1:N
                if n_caps(i) > 0 && Ts - margin <= Tp(i) && Tp(i) <= Tl + margin, in_band = true; end
            end
        end
        if in_band, n_sub = n_band; else, n_sub = 1; end
        if has_pcm
            v_max = (mdot_c + mdot_d)/(rho_w*Acs);
            for i = 1:N
                if n_caps(i) > 0
                    ua_p = ua_node(n_caps(i), dcap, area_cap, v_max, f(i), rho_w, kw, pr, mu, wall_t, wall_k, k_pcm, enh, c_cond);
                    if ua_p > 0
                        tau = m_pcm_node(i)*cp_min_eff/ua_p; ns = ceil(dt/(stiff*tau));
                        if ns > n_sub, n_sub = ns; end
                    end
                end
            end
            if n_sub > max_sub, n_sub = max_sub; end
        end
        dts = dt/n_sub;
        for sb = 1:n_sub
            circ = circ_allowed;
            if shield > 0.5 && T(N) >= byp_w
                circ = false; sc(14) = sc(14) + 1; sc(27) = sc(27) + dts;
            end
            k_ret = 1;
            if circ
                t_out = T(1) + max(a_c - b_c*T(1), 0)/(mdot_c*cp);
                for j = N:-1:1
                    if T(j) <= t_out, k_ret = j; break; end
                end
            end
            UA = zeros(N,1); pcm_sh = false;
            if has_pcm
                for i = 1:N
                    if n_caps(i) > 0
                        thr = mdot_d; if circ, thr = thr + mdot_c; end
                        v = thr/(rho_w*Acs);
                        ua = ua_node(n_caps(i), dcap, area_cap, v, f(i), rho_w, kw, pr, mu, wall_t, wall_k, k_pcm, enh, c_cond);
                        if shield > 0.5 && Tp(i) >= byp_p && T(i) > Tp(i)
                            ua = 0; sc(15) = sc(15) + 1; pcm_sh = true;
                        end
                        UA(i) = ua;
                    end
                end
            end
            if pcm_sh, sc(28) = sc(28) + dts; end
            Tn = solve_step(T, Tp, UA, m_w, loss_ua, tam, N, cp, mains, mdot_d, mdot_c, circ, k_ret, a_c, b_c, kcond, dts);
            if circ && (a_c - b_c*Tn(1)) < 0
                circ = false;
                Tn = solve_step(T, Tp, UA, m_w, loss_ua, tam, N, cp, mains, mdot_d, mdot_c, false, 1, a_c, b_c, kcond, dts);
            end
            if circ, q_coll = max(a_c - b_c*Tn(1), 0); else, q_coll = 0; end
            t_top = Tn(N); q_load_net = mdot_d*cp*(t_top - mains); q_load = max(q_load_net, 0);
            if mdot_d > 0, q_un = mdot_d*cp*max(target - t_top, 0); else, q_un = 0; end
            q_loss = sum(loss_ua .* (Tn - tam)); q_pcm_sum = 0;
            if has_pcm
                for i = 1:N
                    if n_caps(i) > 0
                        q = UA(i)*(Tn(i) - Tp(i)); q_pcm_sum = q_pcm_sum + q;
                        hn = h(i) + q*dts/m_pcm_node(i);
                        [tpn, fn] = T_f_of_h(hn, Ts, Tl, L, cps, cpl, x);
                        if tpn < -50 || tpn > 500
                            tpn = min(max(tpn, -50), 500); hn = h_of_T(tpn, Ts, Tl, L, cps, cpl, x); sc(13) = sc(13) + 1;
                        end
                        w = m_pcm_node(i)/m_pcm_tot; sc(16) = sc(16) + w*abs(fn - f(i));
                        h(i) = hn; Tp(i) = tpn; f(i) = fn;
                        if q >= 0, sc(6) = sc(6) + q*dts; else, sc(7) = sc(7) - q*dts; end
                    end
                end
            end
            Tn = mix_inversions(Tn, m_w, N);
            T = Tn;
            for i = 1:N
                if n_caps(i) <= 0, Tp(i) = T(i); end
            end
            sc(1) = sc(1) + q_coll*dts; sc(2) = sc(2) + q_load*dts; sc(3) = sc(3) + q_load_net*dts;
            sc(4) = sc(4) + q_loss*dts; sc(5) = sc(5) + q_un*dts;
            hq_c = hq_c + q_coll*dts; hq_l = hq_l + q_load*dts; hq_ln = hq_ln + q_load_net*dts; hq_p = hq_p + q_pcm_sum*dts;
            hq_loss = hq_loss + q_loss*dts; hq_un = hq_un + q_un*dts;
            dm = step_draw/n_sub;
            if dm > 0
                h_draw = h_draw + dm; if t_top >= target, h_vol = h_vol + dm; end
                h_edel = h_edel + dm*cp*max(min(t_top, target) - mains, 0);
            end
            t_top_min = min(t_top_min, t_top); t_top_max = max(t_top_max, t_top); bad = false;
            for i = 1:N
                max_water = max(max_water, T(i)); if T(i) > max_w, bad = true; end
                if n_caps(i) > 0
                    max_pcm = max(max_pcm, Tp(i)); t_p_max = max(t_p_max, Tp(i)); if Tp(i) > max_p, bad = true; end
                end
            end
            if bad, sc(12) = sc(12) + 1; sc(29) = sc(29) + dts; end
            if has_pcm
                fm = sum(f .* m_pcm_node / m_pcm_tot); f_min = min(f_min, fm); f_max = max(f_max, fm);
            end
        end
    end
    t_mean = sum(T .* m_w / m_w_tot); e_rel = sum(m_w*cp.*(T - mains)); e_rec = sum(m_w*cp.*max(T - target, 0));
    tp_mean = 0; fm = 0;
    if has_pcm
        h_target = h_of_T(target, Ts, Tl, L, cps, cpl, x);
        for i = 1:N
            if n_caps(i) > 0
                e_rel = e_rel + m_pcm_node(i)*(h(i) - h_mains); e_rec = e_rec + m_pcm_node(i)*max(h(i) - h_target, 0);
                tp_mean = tp_mean + Tp(i)*m_pcm_node(i)/m_pcm_tot; fm = fm + f(i)*m_pcm_node(i)/m_pcm_tot;
            end
        end
        t_p_rec = t_p_max;
    else
        tp_mean = t_mean; f_min = 0; f_max = 0; t_p_rec = t_mean;
    end
    node_T(ih,:) = T';
    hr(ih,:) = [T(N) t_mean tp_mean fm hq_c/3600 hq_l/3600 hq_p/3600 hq_loss/3600 hq_un/3600 h_draw h_vol h_edel/3600 t_top_min t_top_max ...
                t_p_rec f_min f_max e_rel/3.6e6 e_rec/3.6e6 T(1) hq_ln/3600];
    sc(17) = sc(17) + fm; if T(N) >= target, sc(18) = sc(18) + 1; end
    sc(19) = sc(19) + h_draw; sc(20) = sc(20) + h_vol; sc(21) = sc(21) + h_edel;
    if has_pcm
        if fm >= 0.999 && ~was_liquid, was_liquid = true; end
        if fm <= 0.001 && was_liquid, cycles = cycles + 1; was_liquid = false; end
        if ih > 1, sc(22) = min(sc(22), fm); else, sc(22) = fm; end
        sc(23) = max(sc(23), fm);
    end
end
sc(9) = sum(m_w*cp.*T + m_pcm_node.*h); sc(10) = max_water; sc(11) = max_pcm; sc(24) = n_done; sc(26) = cycles;
end

function hh = h_of_T(T, Ts, Tl, L, cps, cpl, x)
hs = (cps + x)*Ts; span = L + x*(Tl - Ts);
if T < Ts
    hh = (cps + x)*T;
elseif T <= Tl
    hh = hs + span*(T - Ts)/(Tl - Ts);
else
    hh = hs + span + (cpl + x)*(T - Tl);
end
end

function [T, f] = T_f_of_h(h, Ts, Tl, L, cps, cpl, x)
hs = (cps + x)*Ts; span = L + x*(Tl - Ts); hl = hs + span;
if h < hs
    T = h/(cps + x); f = 0;
elseif h <= hl
    if span > 0, f = (h - hs)/span; else, f = 1; end
    f = min(max(f, 0), 1); T = Ts + f*(Tl - Ts);
else
    T = Tl + (h - hl)/(cpl + x); f = 1;
end
end

function ua = ua_node(n, d, area, v, f, rho, kw, pr, mu, wall_t, wall_k, k_pcm, enh, c_cond)
if n <= 0, ua = 0; return; end
re = max(rho*v*d/mu, 1e-6); nu = 2 + 1.1*re^0.6*pr^(1/3); hw = nu*kw/d;
if f >= 0.5, k_eff = k_pcm*enh; else, k_eff = k_pcm; end
r_in = d/2 - wall_t; a_in = 4*pi*r_in^2;
r_tot = 1/(hw*area) + wall_t/(wall_k*area) + r_in/(c_cond*k_eff*a_in); ua = n/r_tot;
end

function Tnew = solve_step(T, Tp, UA, m_w, loss_ua, tamb, N, cp, mains, mdot_d, mdot_c, circ, k_ret, a, b, kcond, dts)
A = zeros(N,N); r = zeros(N,1); ext_in = zeros(N,1); ext_out = zeros(N,1);
ext_in(1) = ext_in(1) + mdot_d; ext_out(N) = ext_out(N) + mdot_d;
if circ, ext_out(1) = ext_out(1) + mdot_c; ext_in(k_ret) = ext_in(k_ret) + mdot_c; end
F = zeros(max(N-1,1),1); run = 0;
for i = 1:N-1
    run = run + ext_in(i) - ext_out(i); F(i) = run;
end
for i = 1:N
    A(i,i) = A(i,i) + m_w(i)*cp/dts + loss_ua(i) + UA(i) + ext_out(i)*cp;
    r(i) = r(i) + m_w(i)*cp/dts*T(i) + loss_ua(i)*tamb + UA(i)*Tp(i);
    if i == 1, r(1) = r(1) + mdot_d*cp*mains; end
    if i > 1
        Fb = F(i-1);
        if Fb > 0, A(i,i-1) = A(i,i-1) - Fb*cp; else, A(i,i) = A(i,i) - Fb*cp; end
        A(i,i) = A(i,i) + kcond; A(i,i-1) = A(i,i-1) - kcond;
    end
    if i < N
        Fa = F(i);
        if Fa > 0, A(i,i) = A(i,i) + Fa*cp; else, A(i,i+1) = A(i,i+1) + Fa*cp; end
        A(i,i) = A(i,i) + kcond; A(i,i+1) = A(i,i+1) - kcond;
    end
end
if circ, A(k_ret,1) = A(k_ret,1) - (mdot_c*cp - b); r(k_ret) = r(k_ret) + a; end
Tnew = A \ r;
end

function T = mix_inversions(T, m_w, N)
start = zeros(N,1); mass = zeros(N,1); en = zeros(N,1); nb = 0;
for j = 1:N
    nb = nb + 1; start(nb) = j; mass(nb) = m_w(j); en(nb) = m_w(j)*T(j);
    while nb > 1 && en(nb-1)/mass(nb-1) > en(nb)/mass(nb) + 1e-12
        mass(nb-1) = mass(nb-1) + mass(nb); en(nb-1) = en(nb-1) + en(nb); nb = nb - 1;
    end
end
for k = 1:nb
    if k < nb, e = start(k+1) - 1; else, e = N; end
    T(start(k):e) = en(k)/mass(k);
end
end
