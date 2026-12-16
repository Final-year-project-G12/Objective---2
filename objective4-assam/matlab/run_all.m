function run_all(parts, regs)
%RUN_ALL  Objective 4 (Assam) experiments on the MATLAB twin.  run_all()  or  run_all({'validate','arms','hold','edges','faults','checks','swap'})
%   Replay year 2023 (an Objective 3 validation year, a fidelity check not an unbiased performance figure); frozen PPO / SAC / DQN of Objective 3.
%   Output tables: ../results_matlab/*.csv
if nargin < 1 || isempty(parts), parts = {'validate', 'arms', 'hold', 'edges', 'faults', 'checks', 'swap'}; end
if nargin < 2 || isempty(regs), regs = 0:2; end
here = fileparts(mfilename('fullpath')); out = fullfile(here, '..', 'results_matlab', sprintf('r%d', regs(1))); if numel(regs) > 1, out = fullfile(here, '..', 'results_matlab'); end
if ~exist(out, 'dir'), mkdir(out); end
REG = regs; AG = {'ppo', 'sac', 'dqn'};
for c = REG
    PAR{c + 1} = load_twin_params(c); PLN{c + 1} = load_twin_params(c, [], 1, 1);
    for a = 1:3, POL{c + 1, a} = jsondecode(fileread(fullfile(here, '..', 'export', sprintf('r%d', c), ['policy_' AG{a} '.json']))); end
end
arms = {'water_only_B0', 'pcm_B0', 'pcm_ppo', 'pcm_sac', 'pcm_dqn'};

if any(strcmp(parts, 'validate'))      % twin vs the Python reference year, ideal sensors, interlock off (the Python environment has no interlock)
    T = table();
    for c = REG
        R = readtable(fullfile(here, '..', 'export', sprintf('r%d', c), 'reference_2023.csv'));
        for k = 1:3
            nm = {'plain', 'b0', 'ppo'}; P = PAR{c + 1}; pol = []; if k == 1, P = PLN{c + 1}; end; if k == 3, pol = POL{c + 1, 1}; end
            [S, L] = simulate_hours(P, pol, 'Interlock', false); r = R(strcmp(R.arm, nm{k}), :);
            row = table(c, string(nm{k}), max(abs(L.T_w - r.T_w)), max(abs(L.T_p - r.T_p)), S.delivered_kWh, sum(r.q_load_J) / 3.6e6, 100 * mean(L.pump == r.pump & L.mode == r.mode), ...
                S.shield_water_substeps, sum(r.sh_w), 'VariableNames', {'regime', 'arm', 'max_dT_water_C', 'max_dT_pcm_C', 'delivered_matlab_kWh', 'delivered_python_kWh', 'identical_actions_pct', 'shield_matlab', 'shield_python'});
            T = [T; row]; %#ok<AGROW>
        end
        fprintf('validate regime %d\n', c);
    end
    writetable(T, fullfile(out, 'validation_matlab_vs_python.csv'));
end

if any(strcmp(parts, 'arms'))
    T = table();
    for c = REG
        for k = 1:5
            P = PAR{c + 1}; pol = []; if k == 1, P = PLN{c + 1}; end; if k >= 3, pol = POL{c + 1, k - 2}; end
            [S, L] = simulate_hours(P, pol); T = [T; arm_row(c, arms{k}, 'ideal', S, L, P)]; %#ok<AGROW>
            if k >= 3
                [S2, L2] = simulate_hours(P, pol, 'Sensors', struct('noise', 1, 'seed', 7));
                T = [T; arm_row(c, arms{k}, 'noisy (0.3 K, 2% GHI, 0.5%/h dropouts)', S2, L2, P)]; %#ok<AGROW>
            end
            writetable(L, fullfile(out, sprintf('hourly_2023_r%d_%s.csv', c, arms{k})));
        end
        fprintf('arms regime %d\n', c);
    end
    writetable(T, fullfile(out, 'arms_2023.csv'));
end

if any(strcmp(parts, 'hold'))          % retention: from each arm's own 18:00 state, no sun, no draw, up to 72 h; 12 start days
    days = round(linspace(15, 345, 12)); th = [30 40 45 50]; T = table();
    for c = REG
        for k = 1:4
            P = PAR{c + 1}; pol = []; if k == 1, P = PLN{c + 1}; end; if k >= 3, pol = POL{c + 1, k - 2}; end
            i17 = find(P.W.local_hour == 17, 1) - 1;   % 0-based index of the first 17:00 local hour (the weather file starts at 05:00 local)
            cap = days * 24 + i17; [~, ~, ~, caps] = simulate_hours(P, pol, 'Capture', cap);
            W = P.W; W.GHI_Wm2(:) = 0;
            for d = days
                st = caps.(sprintf('h%d', d * 24 + i17));
                [~, L] = simulate_hours(P, [], 'Weather', W, 'Start', d * 24 + i17 + 1, 'Hours', 72, 'State', st, 'VolMult', 0, 'Interlock', false);
                writetable(L, fullfile(out, sprintf('trace_hold_r%d_%s_d%d.csv', c, arms{k}, d)));   % hourly trace, used for the hold and retention videos
                row = table(c, string(arms{k}), d, st.Tw, 'VariableNames', {'regime', 'arm', 'day', 'T_w_18h'});
                for t = th
                    i = find(L.T_w < t, 1); if isempty(i), hh = 72; cen = 1; else, hh = i; cen = 0; end
                    row.(sprintf('hold_%dC_h', t)) = hh; row.(sprintf('censored_%dC', t)) = cen;
                end
                T = [T; row]; %#ok<AGROW>
            end
        end
        fprintf('hold regime %d\n', c);
    end
    writetable(T, fullfile(out, 'hold_test_days.csv'));
    G = groupsummary(T, {'regime', 'arm'}, 'mean', setdiff(T.Properties.VariableNames, {'regime', 'arm', 'day'})); writetable(G, fullfile(out, 'hold_test_summary.csv'));
end

if any(strcmp(parts, 'edges'))         % 8 cases x 4 arms x 3 regimes, 72 h from the same pre-dawn state of day 120
    T = table();
    for c = REG
        for k = 1:4
            P = PAR{c + 1}; pol = []; if k == 1, P = PLN{c + 1}; end; if k >= 3, pol = POL{c + 1, k - 2}; end
            h0 = 120 * 24 + (find(P.W.local_hour == 6, 1) - 1);   % local 06:00 of day 120
            [~, ~, ~, caps] = simulate_hours(P, pol, 'Capture', h0 - 1); st = caps.(sprintf('h%d', h0 - 1));
            cases = {'clear', 'no_sunlight', 'rain_cloud', 'low_temperature', 'heat_wave', 'sensor_blackout_12h', 'dead_pyranometer', 'stuck_pyranometer'};
            for ci = 1:numel(cases)
                nm = cases{ci}; seg = P.W(h0 + 1:min(h0 + 75, height(P.W)), :); sens = struct('noise', 0);
                switch nm
                    case 'clear', hh = seg.local_hour; seg.GHI_Wm2 = max(0, 950 * sin(pi * (hh - 6) / 12)) .* (hh >= 6 & hh <= 18);
                    case 'no_sunlight', seg.GHI_Wm2(:) = 0;
                    case 'rain_cloud', seg.GHI_Wm2 = 0.2 * seg.GHI_Wm2;
                    case 'low_temperature', seg.T_amb_C = seg.T_amb_C - 10;
                    case 'heat_wave', seg.T_amb_C = seg.T_amb_C + 8; seg.GHI_Wm2 = 1.15 * seg.GHI_Wm2;
                    case 'sensor_blackout_12h', sens = struct('noise', 1, 'seed', 3, 'fault', 'blackout', 'fstart', 24, 'fhours', 12);
                    case 'dead_pyranometer', sens = struct('noise', 1, 'seed', 3, 'fault', 'dead_pyranometer', 'fstart', 0);
                    case 'stuck_pyranometer', sens = struct('noise', 1, 'seed', 3, 'fault', 'stuck_pyranometer', 'fstart', 12);
                end
                [S, Lh] = simulate_hours(P, pol, 'Weather', seg, 'Start', 0, 'Hours', 72, 'State', st, 'Sensors', sens);
                writetable(Lh, fullfile(out, sprintf('trace_edge_r%d_%s_%s.csv', c, arms{k}, nm)));   % hourly trace, used for the videos
                T = [T; table(c, string(arms{k}), string(nm), S.delivered_kWh, S.delivered_at_target_kWh, S.unmet_kWh, S.shield_water_substeps, S.violation_substeps, S.max_water_C, S.max_pcm_C, S.interlock_overrides, ...
                    'VariableNames', {'regime', 'arm', 'case', 'delivered_kWh', 'delivered_at_45_kWh', 'unmet_kWh', 'shield_substeps', 'violation_substeps', 'max_water_C', 'max_pcm_C', 'interlock_overrides'})]; %#ok<AGROW>
            end
        end
        fprintf('edges regime %d\n', c);
    end
    writetable(T, fullfile(out, 'edge_cases.csv'));
end

if any(strcmp(parts, 'faults'))        % 20 seeds, PPO, 10 days from day 150, per regime
    T = table(); h0 = 150 * 24;
    cases = {'healthy', 'dead_pyranometer', 'stuck_pyranometer', 'blackout_12h'};
    for c = REG
        for ci = 1:4
            for seed = 0:19
                sens = struct('noise', 1, 'seed', seed);
                switch cases{ci}
                    case 'dead_pyranometer', sens.fault = 'dead_pyranometer'; sens.fstart = 0;
                    case 'stuck_pyranometer', sens.fault = 'stuck_pyranometer'; sens.fstart = 12;
                    case 'blackout_12h', sens.fault = 'blackout'; sens.fstart = 48; sens.fhours = 12;
                end
                S = simulate_hours(PAR{c + 1}, POL{c + 1, 1}, 'Start', h0, 'Hours', 240, 'Sensors', sens);
                T = [T; table(c, string(cases{ci}), seed, S.delivered_kWh, S.shield_water_substeps, S.violation_substeps, S.interlock_overrides, ...
                    'VariableNames', {'regime', 'case', 'seed', 'delivered_kWh', 'shield_substeps', 'violation_substeps', 'interlock_overrides'})]; %#ok<AGROW>
            end
        end
        fprintf('faults regime %d\n', c);
    end
    writetable(T, fullfile(out, 'sensor_faults_20seeds.csv'));
    G = groupsummary(T, {'regime', 'case'}, {'mean', 'std', 'sum'}, {'delivered_kWh', 'shield_substeps', 'violation_substeps'}); writetable(G, fullfile(out, 'sensor_faults_summary.csv'));
end

if any(strcmp(parts, 'checks'))        % restart, energy balance, zero input
    T = table();
    for c = REG
        P = PAR{c + 1}; pol = POL{c + 1, 1};
        [Sf, ~] = simulate_hours(P, pol, 'Interlock', false);
        [Sa, ~, st] = simulate_hours(P, pol, 'Hours', 4380, 'Interlock', false);
        [Sb, ~] = simulate_hours(P, pol, 'Start', 4380, 'State', st, 'Interlock', false);
        restart = abs(Sa.delivered_kWh + Sb.delivered_kWh - Sf.delivered_kWh);
        [S0, ~] = simulate_hours(P, [], 'Interlock', false);
        dE = (S0.E_final_J - S0.E_initial_J) / 3.6e6; bal = S0.collector_kWh - S0.delivered_kWh - S0.loss_kWh;
        W = P.W; W.GHI_Wm2(:) = 0; W.T_amb_C(:) = P.init_water_C;
        [~, Lz] = simulate_hours(load_twin_params(c, [], 1, 1), [], 'Weather', W, 'Hours', 48, 'VolMult', 0, 'Interlock', false);
        T = [T; table(c, restart, dE - bal, 100 * abs(dE - bal) / S0.collector_kWh, max(abs(Lz.T_w - P.init_water_C)), ...
            'VariableNames', {'regime', 'restart_abs_diff_kWh', 'energy_residual_kWh', 'energy_residual_pct_of_collector', 'zero_input_max_dT_C'})]; %#ok<AGROW>
        fprintf('checks regime %d\n', c);
    end
    writetable(T, fullfile(out, 'checks.csv'));
end

if any(strcmp(parts, 'swap'))          % O1 shortlist PCMs, geometry fixed, flow x0.7 / 1.0 / 1.3 ; B0 and the PPO controller
    alts = jsondecode(fileread(fullfile(here, '..', 'export', 'pcm_alternatives.json'))); nm = fieldnames(alts); T = table();
    for c = REG
        for a = 1:numel(nm)
            r = alts.(nm{a}); cps = pick(r, 'Cp_solid_kJ_kgK', 'Cp_avg_kJ_kgK'); cpl = pick(r, 'Cp_liquid_kJ_kgK', 'Cp_avg_kJ_kgK');
            ov = struct('Tm_C', r.Tm_C, 'latent_J_kg', r.latent_heat_kJ_kg * 1000, 'k', r.TC_W_mK, 'cp_s', cps * 1000, 'cp_l', cpl * 1000);
            for fm = [0.7 1.0 1.3]
                P = load_twin_params(c, ov, fm); [S0, ~] = simulate_hours(P, []); [S1, ~] = simulate_hours(P, POL{c + 1, 1});
                T = [T; table(c, string(nm{a}), fm, r.Tm_C, S0.delivered_kWh, S1.delivered_kWh, S0.shield_water_substeps, S1.shield_water_substeps, S1.violation_substeps, ...
                    'VariableNames', {'regime', 'pcm', 'flow_mult', 'Tm_C', 'B0_delivered_kWh', 'PPO_delivered_kWh', 'B0_shield', 'PPO_shield', 'PPO_violations'})]; %#ok<AGROW>
            end
        end
        fprintf('swap regime %d\n', c);
    end
    writetable(T, fullfile(out, 'pcm_swap.csv'));
end
fprintf('run_all done: %s\n', strjoin(parts, ', '));
end

function row = arm_row(c, arm, sens, S, L, P)
win = L.hod >= 18 | L.hod < 9;
kg = S.m_pcm_kg; if kg > 0, perkg = S.delivered_kWh / kg; else, perkg = NaN; end
row = table(c, string(arm), string(sens), S.delivered_kWh, S.delivered_at_target_kWh, sum(L.q_load_Wh(win)) / 1000, S.unmet_kWh, S.solar_fraction, S.shield_water_substeps, S.violation_substeps, ...
    S.max_water_C, S.max_pcm_C, S.pump_hours, S.pcm_bypass_hours, S.melt_cycles, S.interlock_overrides, perkg, S.delivered_kWh / P.collector.area_m2, ...
    'VariableNames', {'regime', 'arm', 'sensors', 'delivered_kWh', 'delivered_at_45_kWh', 'window_18_09_kWh', 'unmet_kWh', 'solar_fraction', 'shield_substeps', 'violation_substeps', ...
    'max_water_C', 'max_pcm_C', 'pump_hours', 'bypass_hours', 'melt_cycles', 'interlock_overrides', 'kWh_per_kg_pcm', 'kWh_per_m2'});
end

function v = pick(r, a, b)
if isfield(r, a) && ~isempty(r.(a)) && ~isnan(r.(a)), v = r.(a); else, v = r.(b); end
end
