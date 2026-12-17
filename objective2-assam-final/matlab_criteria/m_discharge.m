function out = m_discharge(d, Tend, Tw0, Tp0)
% Whole-tank DISCHARGE of one design in the MATLAB 10-node tank + PCM-capsule model (same equations as matlab_m1/m1_kernel.m, independent of Python):
% water starts at Tw0, every capsule starts melted at Tp0, no sun, no draw, no collector circulation, adiabatic walls (the same duty as the Fluent discharge).
% Returns time, node water temperatures, node PCM temperatures and liquid fractions after every main step, plus the heat passed from capsules to water.
P = d.P(:); m_w = d.m_w(:); n_caps = d.n_caps(:); N = numel(m_w);
cp = P(1); rho_w = P(2); dt = P(6); kcond = P(7); Acs = P(8); Ts = P(9); Tl = P(10); L = P(11); cps = P(12); cpl = P(13); x = P(14);
k_pcm = P(15); enh = P(16); kw = P(17); pr = P(18); mu = P(19); wall_t = P(20); wall_k = P(21); dcap = P(22); area_cap = P(23); m_cap = P(24);
margin = P(25); stiff = P(26); n_band = round(P(27)); max_sub = round(P(28)); c_cond = P(35);
loss_ua = zeros(N,1); mains = Tw0; tam = Tw0; has_pcm = sum(n_caps) > 0;
m_pcm_node = n_caps*m_cap; m_pcm_tot = sum(m_pcm_node); cp_min_eff = min(cps, cpl) + x;
T = Tw0*ones(N,1); h = zeros(N,1); Tp = T; f = zeros(N,1);
for i = 1:N
    if n_caps(i) > 0, h(i) = h_of_T(Tp0, Ts, Tl, L, cps, cpl, x); [Tp(i), f(i)] = T_f_of_h(h(i), Ts, Tl, L, cps, cpl, x); end
end
nst = round(Tend/dt); t_s = zeros(nst+1,1); TT = zeros(nst+1,N); TP = zeros(nst+1,N); FF = zeros(nst+1,N); Q = zeros(nst+1,1);
TT(1,:) = T'; TP(1,:) = Tp'; FF(1,:) = f'; qcum = 0;
for st = 1:nst
    in_band = false; n_sub = 1;
    for i = 1:N
        if n_caps(i) > 0 && Ts - margin <= Tp(i) && Tp(i) <= Tl + margin, in_band = true; end
    end
    if in_band, n_sub = n_band; end
    for i = 1:N
        if n_caps(i) > 0
            ua_p = ua_node(n_caps(i), dcap, area_cap, 0, f(i), rho_w, kw, pr, mu, wall_t, wall_k, k_pcm, enh, c_cond);
            if ua_p > 0, tau = m_pcm_node(i)*cp_min_eff/ua_p; ns = ceil(dt/(stiff*tau)); if ns > n_sub, n_sub = ns; end, end
        end
    end
    if n_sub > max_sub, n_sub = max_sub; end
    dts = dt/n_sub;
    for sb = 1:n_sub
        UA = zeros(N,1);
        for i = 1:N
            if n_caps(i) > 0, UA(i) = ua_node(n_caps(i), dcap, area_cap, 0, f(i), rho_w, kw, pr, mu, wall_t, wall_k, k_pcm, enh, c_cond); end
        end
        Tn = solve_step(T, Tp, UA, m_w, loss_ua, tam, N, cp, mains, 0, 0, false, 1, 0, 0, kcond, dts);
        for i = 1:N
            if n_caps(i) > 0
                q = UA(i)*(Tn(i) - Tp(i)); qcum = qcum + q*dts;
                hn = h(i) + q*dts/m_pcm_node(i); [tpn, fn] = T_f_of_h(hn, Ts, Tl, L, cps, cpl, x);
                h(i) = hn; Tp(i) = tpn; f(i) = fn;
            end
        end
        T = mix_inversions(Tn, m_w, N);
        for i = 1:N, if n_caps(i) <= 0, Tp(i) = T(i); end, end
    end
    t_s(st+1) = st*dt; TT(st+1,:) = T'; TP(st+1,:) = Tp'; FF(st+1,:) = f'; Q(st+1) = qcum/3.6e6;
end
out = struct('t', t_s, 'T', TT, 'Tp', TP, 'f', FF, 'Q_kWh', Q, 'n_caps', n_caps, 'm_w', m_w, 'm_pcm_node', m_pcm_node);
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
