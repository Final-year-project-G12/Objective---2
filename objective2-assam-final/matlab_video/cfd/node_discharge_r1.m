% node_discharge_r1.m - the O2 node model under the SAME duty as the Fluent whole-tank discharge (ansys/criteria_0_optimal_reference):
% regime-1 frozen design (n-Tricosane, 330 capsules, R_in 29.9 mm), water starts at 30 C, every capsule starts melted at 70 C,
% no sun (collector off), no draw, adiabatic walls (loss UA = 0), safety shield off, 2 hours. Uses the verified kernel
% (matlab_video/m1_kernel_trace.m = M1-M3 kernel + recorder) with the regime-1 plant arrays from matlab_m2/m2_r1_pcm_B0.mat.
% Writes matlab_video/cfd/node_discharge_r1.csv (every 60 s): water mean/top, PCM mean, liquid fraction, heat given to the water.
here = fileparts(mfilename('fullpath')); addpath(fullfile(here, '..'));
d = load(fullfile(here, '..', '..', 'matlab_m2', 'm2_r1_pcm_B0.mat'));
H = 2; TW0 = 30; TP0 = 70; N = numel(d.m_w);
P = d.P(:); P(29) = 0;                                    % shield off (not reached in a discharge; kept off for a clean duty)
Ts = P(9); Tl = P(10); L = P(11); cps = P(12); cpl = P(13); x = P(14); cp = P(1);
hs = (cps + x)*Ts; span = L + x*(Tl - Ts); h70 = hs + span + (cpl + x)*(TP0 - Tl);     % same h(T) as the kernel
d.P = P; d.tamb = 20*ones(H,1); d.hod = mod((0:H-1)', 24); d.coll_a = zeros(H,1); d.coll_b = zeros(H,1); d.coll_circ = zeros(H,1);
d.demand24 = zeros(24,1); d.loss_ua = zeros(N,1); d.T0 = TW0*ones(N,1); d.h0 = h70*ones(N,1);
d.trace_from = 1; d.trace_every_s = 60;
[hr, ~, sc, tr] = m1_kernel_trace(d);
mw = d.m_w(:); mp = d.n_caps(:)*P(24);
t_min = tr.t_s/60; wmean = tr.T*mw/sum(mw); pmean = tr.Tp*mp/sum(mp); fm = tr.f*mp/sum(mp);
q_kJ = (tr.T - TW0)*(mw*cp)/1000;                          % heat gained by the water since t = 0 (kJ)
T = table(t_min, wmean, tr.T(:,end), pmean, fm, q_kJ, 'VariableNames', {'minute','water_mean_C','water_top_C','pcm_mean_C','liquid_fraction','heat_to_water_kJ'});
writetable(T, fullfile(here, 'node_discharge_r1.csv'));
fprintf('node model discharge r1: water %.2f -> %.2f C, PCM %.2f -> %.2f C, liquid %.3f -> %.3f, heat to water %.0f kJ (%d records)\n', ...
    wmean(1), wmean(end), pmean(1), pmean(end), fm(1), fm(end), q_kJ(end), numel(t_min));
