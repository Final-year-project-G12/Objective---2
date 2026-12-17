% make_o2_day_videos.m - Objective 2 one-day animation of the FROZEN common-plant design, one video per Assam regime.
% Plant: 100 L tank, 2.0 m2 collector, 150 L/day, always-charge control (B0, the released O3 policy), safety shield in the model.
% Model: MATLAB re-implementation of the O2 10-node tank + PCM-capsule model (matlab_m1/m1_kernel.m, the M1-M3 checkpoint kernel),
% run here as m1_kernel_trace.m (same physics plus a 10-minute state recorder). Weather: NASA POWER at the regime medoid, year 2021
% (selection year; the 2006-2010 test years are not used). Day: the sunniest day of 2021 at that medoid (export_day_inputs.py).
% The year is simulated from 1 January so the day starts from the model's own state. The water-only tank runs the same inputs.
% Check before drawing: the traced kernel must reproduce the Python reference (M2 export) hour by hour to 1e-6.
% Simulator output, not CFD and not experiment. Run: matlab -batch "run('matlab_video/make_o2_day_videos.m')"
here = fileparts(mfilename('fullpath')); vdir = fullfile(here, 'videos'); if ~exist(vdir, 'dir'), mkdir(vdir); end
EVERY = 600; Ht = 0.799; Dt = 0.399; Rt = Dt/2; N = 10; hL = Ht/N; cm = jet(256); TMIN = 20; TMAX = 75;
if ~exist('PLAIN60', 'var'), PLAIN60 = false; end    % true: compare with a 60 L water-only tank (same water volume as the PCM tank; export_plain60.py)
if PLAIN60, plabel = 'water-only 60 L tank'; vsuf = '_vs_water60L'; else, plabel = 'water-only 100 L tank'; vsuf = ''; end
if ~exist('REGIMES', 'var'), REGIMES = 0:3; end      % e.g. matlab -batch "REGIMES = 1; run('make_o2_day_videos.m')"
for c = REGIMES
    day = load(fullfile(here, sprintf('day_r%d.mat', c)));
    nm = @(s) strtrim(char(s));
    R = cell(1,2); tags = {'pcm_B0', 'plain_B0'};
    for k = 1:2
        if PLAIN60 && k == 2
            d = load(fullfile(here, sprintf('m2_r%d_plain60_B0.mat', c))); tags{2} = 'plain60_B0';
        else
            d = load(fullfile(here, '..', 'matlab_m2', sprintf('m2_r%d_%s.mat', c, tags{k})));
        end
        last = day.row_last; full_hr = d.py_hr;
        for fld = {'tamb','hod','coll_a','coll_b','coll_circ'}, d.(fld{1}) = d.(fld{1})(1:last); end
        d.trace_from = day.row_first; d.trace_every_s = EVERY;
        [hr, ~, ~, tr] = m1_kernel_trace(d);
        err = max(abs(hr(:) - reshape(full_hr(1:last,:), [], 1)));
        fprintf('regime %d %s: traced kernel vs Python reference, max |diff| over %d h = %.2e\n', c, tags{k}, last, err);
        assert(err < 1e-6, 'traced kernel does not reproduce the Python reference');
        R{k} = struct('d', d, 'hr', hr(day.row_first:last,:), 'tr', tr);
    end
    P = R{1}; W = R{2}; d = P.d; tr = P.tr; nf = numel(tr.t_s); th = tr.t_s/3600;
    ncap = d.n_caps(:); mcap = d.P(24); dcap = d.P(22); mp = ncap*mcap; mpt = sum(mp);
    fm = (tr.f*mp)/mpt; tpm = (tr.Tp*mp)/mpt; mw = d.m_w(:); twm = (tr.T*mw)/sum(mw);
    % ---- capsule layout: layers spread evenly over the height, each layer tied to its node; rings at true capsule size ----
    perlayer = round(median(ncap(ncap > 0)));    % typical layer (a node holding twice that has two layers)
    nl = sum(ceil(ncap/perlayer)); lay_node = zeros(nl,1); lay_n = zeros(nl,1); q = 0;
    for i = 1:N
        nli = ceil(ncap(i)/perlayer);
        for j = 1:nli, q = q + 1; lay_node(q) = i; lay_n(q) = round(ncap(i)/nli); end
    end
    ring_r = [Rt - dcap/2 - 0.003, Rt - dcap/2 - 0.003 - 0.87*dcap, Rt - dcap/2 - 0.003 - 1.74*dcap, 0];
    ring_n = max(floor(2*pi*ring_r(1:3)/(dcap*1.02)), 1); ring_n(4) = 1;
    X = []; Y = []; Z = []; NODE = [];
    for l = 1:nl
        z = (l - 0.5)*Ht/nl; left = lay_n(l); rr = 1;
        while left > 0 && rr <= 4
            m = min(left, ring_n(rr)); ph = (0:m-1)'*2*pi/m + (mod(l,2)*pi/max(m,1));
            X = [X; ring_r(rr)*cos(ph)]; Y = [Y; ring_r(rr)*sin(ph)]; Z = [Z; z*ones(m,1)]; NODE = [NODE; lay_node(l)*ones(m,1)]; %#ok<AGROW>
            left = left - m; rr = rr + 1;
        end
    end
    ncap_drawn = numel(X); front = false(size(X));                      % every capsule is drawn (no cut-away)
    [sx, sy, sz] = sphere(10); rs = dcap/2;
    % ---- figure ----
    f = figure('Visible', 'off', 'Position', [20 20 1938 1002], 'Color', 'w');
    axT = axes(f, 'Position', [0.01 0.06 0.25 0.66]); axF = axes(f, 'Position', [0.27 0.06 0.25 0.66]);
    hS = gobjects(ncap_drawn, 1); hF = gobjects(ncap_drawn, 1);
    for ax = [axT axF]
        hold(ax, 'on'); axis(ax, 'equal'); axis(ax, 'off'); view(ax, -37.5, 18); xlim(ax, [-Rt Rt]*1.05); ylim(ax, [-Rt Rt]*1.05); zlim(ax, [0 Ht]);
        th0 = linspace(0, 2*pi, 80); plot3(ax, Rt*cos(th0), Rt*sin(th0), 0*th0, 'k', 'LineWidth', 1.5); plot3(ax, Rt*cos(th0), Rt*sin(th0), Ht + 0*th0, 'k', 'LineWidth', 1.5);
        for i = 1:N-1, plot3(ax, Rt*cos(th0), Rt*sin(th0), i*hL + 0*th0, '-', 'Color', [.75 .75 .75]); end
    end
    % water: translucent coloured shell per node, front quarter open
    thw = linspace(0, 2*pi, 60); hWsh = gobjects(N,1);
    for i = 1:N
        [cx, cz] = meshgrid(thw, [(i-1)*hL i*hL]);
        hWsh(i) = surf(axT, Rt*cos(cx), Rt*sin(cx), cz, 'EdgeColor', 'none', 'FaceAlpha', 0.18, 'CData', zeros(size(cx)), 'FaceColor', 'flat');
    end
    for j = 1:ncap_drawn
        if ~front(j), hS(j) = surf(axT, X(j) + rs*sx, Y(j) + rs*sy, Z(j) + rs*sz, 'EdgeColor', 'none', 'FaceColor', 'flat', 'CData', zeros(size(sx))); end
        hF(j) = surf(axF, X(j) + rs*sx, Y(j) + rs*sy, Z(j) + rs*sz, 'EdgeColor', 'none', 'FaceColor', 'flat', 'CData', zeros(size(sx)));
    end
    for ax = [axT axF], camlight(ax, 'headlight'); lighting(ax, 'gouraud'); end
    colormap(axT, cm); caxis(axT, [TMIN TMAX]); cbT = colorbar(axT, 'Position', [0.245 0.15 0.007 0.45]); cbT.Label.String = 'temperature (C): water and PCM';
    colormap(axF, cm); caxis(axF, [0 1]); cbF = colorbar(axF, 'Position', [0.505 0.15 0.007 0.45]); cbF.Label.String = 'PCM liquid fraction (0 solid, 1 melted)';
    title(axT, {'Temperature: water and capsules', sprintf('all %d capsules shown', ncap_drawn)});
    title(axF, {'Liquid fraction: all capsules', sprintf('%d capsules, %d layers, up to %d per layer', sum(ncap), nl, perlayer)});
    yc = ((1:N) - 0.5)*hL*1000;
    axP = axes(f, 'Position', [0.565 0.54 0.13 0.26]); hold(axP, 'on'); grid(axP, 'on');
    hPw = plot(axP, tr.T(1,:), yc, 'b-o', 'LineWidth', 1.6, 'MarkerFaceColor', 'b'); hPp = plot(axP, tr.Tp(1,ncap > 0), yc(ncap > 0), 'r-s', 'LineWidth', 1.4, 'MarkerFaceColor', 'r');
    xline(axP, 45, ':'); xlim(axP, [TMIN TMAX]); ylim(axP, [0 Ht*1000]); xlabel(axP, 'temperature (C)'); ylabel(axP, 'height (mm)'); title(axP, 'Along the tank height'); legend(axP, {'water','PCM'}, 'Location', 'northwest');
    axG = axes(f, 'Position', [0.74 0.54 0.24 0.26]); hold(axG, 'on'); bar(axG, (0:23) + 0.5, day.ghi(:), 1, 'FaceColor', [0.93 0.72 0.2], 'EdgeColor', 'w');
    hGl = xline(axG, 0, 'm', 'LineWidth', 1.5); xlim(axG, [0 24]); xticks(axG, 0:3:24); xlabel(axG, 'local time (h)'); ylabel(axG, 'GHI (W/m^2)'); grid(axG, 'on');
    title(axG, sprintf('Input from the dataset: sunshine (GHI), %.2f kWh/m^2', day.ghi_day_kWh));
    axD = axes(f, 'Position', [0.565 0.31 0.30 0.14]); hold(axD, 'on'); grid(axD, 'on');
    plot(axD, th, tr.T(:,end), 'b-', 'LineWidth', 1.6); plot(axD, th, twm, 'c-', 'LineWidth', 1.3); plot(axD, th, tpm, 'r-', 'LineWidth', 1.6);
    plot(axD, W.tr.t_s/3600, W.tr.T(:,end), 'k--', 'LineWidth', 1.2); plot(axD, (0:23) + 0.5, day.tamb(:), '-', 'Color', [.5 .5 .5]); yline(axD, 45, ':');
    hDl = xline(axD, 0, 'm', 'LineWidth', 1.5); xlim(axD, [0 24]); xticks(axD, 0:3:24); ylabel(axD, 'C'); title(axD, 'Temperatures over the day');
    legend(axD, {'water top (outlet)', 'water mean', 'PCM mean', [plabel ' top'], 'ambient (dataset)', '45 C service'}, 'Position', [0.875 0.31 0.11 0.14], 'FontSize', 8);
    axQ = axes(f, 'Position', [0.565 0.05 0.19 0.13]); hold(axQ, 'on'); grid(axQ, 'on');
    plot(axQ, th, tr.q_coll/1000, '-', 'Color', [0.85 0.5 0], 'LineWidth', 1.3); plot(axQ, th, tr.q_pcm/1000, 'r-'); plot(axQ, th, tr.q_load/1000, '-', 'Color', [0.4 0.4 0.9]); yline(axQ, 0, 'k:');
    hQl = xline(axQ, 0, 'm', 'LineWidth', 1.5); xlim(axQ, [0 24]); xticks(axQ, 0:6:24); xlabel(axQ, 'local time (h)'); ylabel(axQ, 'kW');
    legend(axQ, {'collector -> tank', 'water -> PCM (+melt / -freeze)', 'hot water drawn'}, 'Position', [0.565 0.185 0.19 0.07], 'FontSize', 7);
    axM = axes(f, 'Position', [0.79 0.05 0.19 0.13]); hold(axM, 'on'); grid(axM, 'on'); plot(axM, th, fm, 'm-', 'LineWidth', 1.6);
    hMl = xline(axM, 0, 'm', 'LineWidth', 1.5); xlim(axM, [0 24]); ylim(axM, [0 1.02]); xticks(axM, 0:6:24); xlabel(axM, 'local time (h)'); ylabel(axM, 'liquid fraction'); title(axM, 'PCM melted share (all capsules)');
    ann1 = annotation(f, 'textbox', [0.005 0.94 0.99 0.055], 'EdgeColor', 'none', 'FontSize', 12, 'Interpreter', 'tex', 'String', ...
        sprintf('\\bfAssam regime %d - frozen O2 design\\rm: %s, %d capsules (R_{in} %.1f mm), %s, PCM %.1f kg (%.0f %% fill)  |  100 L tank, 2 m^2 collector, %.0f L/day', ...
        c, nm(day.pcm), day.N, day.R_in_mm, nm(day.arrangement), day.pcm_mass_kg, 100*day.fraction, day.demand_L_day));
    ann2 = annotation(f, 'textbox', [0.005 0.895 0.99 0.045], 'EdgeColor', 'none', 'FontSize', 13, 'Interpreter', 'none', 'String', '');
    ann3 = annotation(f, 'textbox', [0.005 0.855 0.99 0.045], 'EdgeColor', 'none', 'FontSize', 13, 'Interpreter', 'none', 'String', '');
    annotation(f, 'textbox', [0.005 0.0 0.54 0.05], 'EdgeColor', 'none', 'FontSize', 8, 'Color', [.35 .35 .35], 'Interpreter', 'none', 'String', ...
        sprintf('MATLAB 10-node tank + PCM-capsule model (O2 node model, M1-M3 kernel), always-charge control with the in-model safety shield.\nSimulator output, not CFD or experiment. Capsules drawn at true size; ring layout is schematic.'));
    vw = VideoWriter(fullfile(vdir, sprintf('assam_o2_day_regime%d%s.mp4', c, vsuf)), 'MPEG-4'); vw.FrameRate = 8; vw.Quality = 95; open(vw);
    for k = 1:nf
        Tn = tr.T(k,:); Tp = tr.Tp(k,:); fk = tr.f(k,:); lt = th(k);
        for i = 1:N, set(hWsh(i), 'CData', Tn(i)*ones(2, numel(thw))); end
        for j = 1:ncap_drawn
            i = NODE(j);
            if ~front(j), set(hS(j), 'CData', Tp(i)*ones(size(sx))); end
            set(hF(j), 'CData', fk(i)*ones(size(sx)));
        end
        set(hPw, 'XData', Tn); set(hPp, 'XData', Tp(ncap > 0));
        for hl = [hGl hDl hQl hMl], set(hl, 'Value', lt); end
        if tr.circ(k) > 0.5, pump = 'collector pump ON'; elseif tr.T(k,end) >= d.P(30), pump = 'pump OFF: shield (water at the limit)'; else, pump = 'pump OFF: no useful sun'; end
        set(ann2, 'String', sprintf('Day from the dataset: %s (medoid %s, %d)   |   %02d:%02d local   |   %s', nm(day.date), nm(day.medoid), day.year, floor(lt), round(mod(lt,1)*60), pump));
        set(ann3, 'String', sprintf('water top %.1f C, water mean %.1f C, PCM mean %.1f C, PCM melted %.0f %%   |   %s top %.1f C', ...
            Tn(end), twm(k), tpm(k), 100*fm(k), plabel, W.tr.T(min(k, size(W.tr.T,1)), end)));
        writeVideo(vw, getframe(f));
    end
    close(vw); close(f);
    fprintf('regime %d: %s, %d frames, PCM melted share %.2f -> max %.2f, water top max %.1f C\n', c, nm(day.date), nf, fm(1), max(fm), max(tr.T(:,end)));
end
