P = load_twin_params(0); d = 100; cap = d*24 + 17;
[~, ~, ~, caps] = simulate_hours(P, [], 'Capture', cap); st = caps.(sprintf('h%d', cap));
fprintf('state at 18:00 of day %d: Tw %.2f Tp %.2f f %.2f\n', d, st.Tw, st.Tp, st.f);
W = P.W; W.GHI_Wm2(:) = 0;
[~, L] = simulate_hours(P, [], 'Weather', W, 'Start', d*24 + 18, 'Hours', 72, 'State', st, 'VolMult', 0, 'Interlock', false);
disp(L.T_w(1:6)'); disp(L.hod(1:3)');
