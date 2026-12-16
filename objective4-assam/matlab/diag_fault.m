P = load_twin_params(0); pol = jsondecode(fileread('../export/r0/policy_ppo.json')); h0 = 150*24;
[S0, L0] = simulate_hours(P, pol, 'Start', h0, 'Hours', 240, 'Sensors', struct('noise', 0));
[S1, L1] = simulate_hours(P, pol, 'Start', h0, 'Hours', 240, 'Sensors', struct('noise', 0, 'fault', 'dead_pyranometer', 'fstart', 0));
fprintf('actions differ in %d of 240 hours; delivered %.3f vs %.3f; max GHI %.0f\n', sum(L0.pump ~= L1.pump | L0.mode ~= L1.mode), S0.delivered_kWh, S1.delivered_kWh, max(L0.GHI));
h0 = 100*24;
[S0, L0] = simulate_hours(P, pol, 'Start', h0, 'Hours', 240, 'Sensors', struct('noise', 0));
[S1, L1] = simulate_hours(P, pol, 'Start', h0, 'Hours', 240, 'Sensors', struct('noise', 0, 'fault', 'dead_pyranometer', 'fstart', 0));
fprintf('day100: actions differ in %d of 240 hours; delivered %.3f vs %.3f; max GHI %.0f\n', sum(L0.pump ~= L1.pump | L0.mode ~= L1.mode), S0.delivered_kWh, S1.delivered_kWh, max(L0.GHI));
