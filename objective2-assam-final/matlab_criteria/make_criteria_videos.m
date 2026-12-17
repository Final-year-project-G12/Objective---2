% Assam regime 0: the optimum + six alternative designs ("criteria"), whole-tank DISCHARGE in the MATLAB 10-node tank + PCM-capsule model.
% Water starts at 30 C, every capsule starts melted at 70 C, no sun, no draw, adiabatic walls (the same duty as the Fluent discharge pictures).
% Outputs (matlab_criteria/videos and /figs): tank + capsule setup figure, one video per design (water temperature, capsule temperature,
% capsule liquid fraction, temperature profile along the tank, time series), two side-by-side comparison videos, and a summary figure.
% Simulator output (MATLAB re-implementation of the Python node model), not CFD and not experiment.
here = fileparts(mfilename('fullpath')); vdir = fullfile(here, 'videos'); fdir = fullfile(here, 'figs');
if ~exist(vdir, 'dir'), mkdir(vdir); end
if ~exist(fdir, 'dir'), mkdir(fdir); end
TEND = 7200; TW0 = 30; TP0 = 70; NK = 7; FRAMES = 0:60:TEND;           % one frame per simulated minute
G = readtable(fullfile(here, '..', 'results', 'g31_criteria_r0.csv'));
D = cell(1,NK); R = cell(1,NK);
for k = 1:NK
    D{k} = load(fullfile(here, sprintf('crit_%d.mat', k-1))); R{k} = m_discharge(D{k}, TEND, TW0, TP0);
    R{k}.wavg = (R{k}.m_w' * R{k}.T')' / sum(R{k}.m_w);
    R{k}.pavg = (R{k}.m_pcm_node' * R{k}.Tp')' / max(sum(R{k}.m_pcm_node), eps);
    R{k}.fm = (R{k}.m_pcm_node' * R{k}.f')' / max(sum(R{k}.m_pcm_node), eps);
    R{k}.q = -R{k}.Q_kWh;                                              % heat given from capsules to water (kWh)
    for q = {'T','Tp','f'}, R{k}.([q{1} '_i']) = interp1(R{k}.t, R{k}.(q{1}), FRAMES(:), 'linear'); end
    R{k}.wavg_i = interp1(R{k}.t, R{k}.wavg, FRAMES(:)); R{k}.fm_i = interp1(R{k}.t, R{k}.fm, FRAMES(:)); R{k}.pavg_i = interp1(R{k}.t, R{k}.pavg, FRAMES(:));
    fprintf('%s | water %.1f -> %.1f C, liquid %.2f -> %.2f, heat %.2f kWh\n', strtrim(D{k}.name), R{k}.wavg(1), R{k}.wavg(end), R{k}.fm(1), R{k}.fm(end), R{k}.q(end));
end
cm = jet(256); W = 0.399; Ht = 0.799; N = 10; hL = Ht/N; V_NODE = 0.100/N;

% ---------------- 1. setup figure: tank, layers, capsules of every design ----------------
f = figure('Visible','off','Position',[50 50 1900 950],'Color','w');
for k = 1:NK
    ax = subplot(2,4,k); draw_tank(ax, D{k}, W, Ht, N, V_NODE); axis(ax, 'equal'); axis(ax, 'off'); xlim(ax,[-0.02 W+0.02]); ylim(ax,[-0.03 Ht+0.03]);
    title(ax, sprintf('%s\nR_{in} %.1f mm, %d capsules, PCM %.1f kg, %s', strtrim(D{k}.name), D{k}.R_in*1000, D{k}.N, D{k}.pcm_mass, strtrim(char(D{k}.arrangement))), 'FontSize', 9);
end
ax = subplot(2,4,8); axis(ax,'off'); text(0,0.9,{'Tank and capsule set-up','100 L vertical cylinder, H/D = 2, 10 equal water layers (nodes).', ...
    'Grey layers hold no PCM; coloured circles are capsules in a front-plane cut-away, drawn at true size.', 'The number of circles drawn per layer is proportional to the PCM volume in that layer.', ...
    'Collector loop and draw are off in the discharge; heat only goes capsules -> water.'}, 'FontSize', 10, 'VerticalAlignment', 'top');
exportgraphics(f, fullfile(fdir, 'criteria_setup.png'), 'Resolution', 110); close(f);

% ---------------- 2. one video per design ----------------
if ~exist('RUN_VIDEOS', 'var'), RUN_VIDEOS = true; end
for k = 1:NK*RUN_VIDEOS
    f = figure('Visible','off','Position',[50 50 1760 990],'Color','w');
    axT = axes(f,'Position',[0.02 0.26 0.24 0.56]); axF = axes(f,'Position',[0.30 0.26 0.24 0.56]);
    hT = draw_tank(axT, D{k}, W, Ht, N, V_NODE); hF = draw_tank(axF, D{k}, W, Ht, N, V_NODE);
    for ax = [axT axF], axis(ax,'equal'); axis(ax,'off'); xlim(ax,[-0.02 W+0.02]); ylim(ax,[-0.03 Ht+0.03]); end
    title(axT, 'Water and capsule temperature (C)'); title(axF, 'Capsule liquid fraction (water not coloured)');
    colormap(axT, cm); caxis(axT, [TW0 TP0]); cb = colorbar(axT, 'Position', [0.265 0.32 0.008 0.46]); cb.Label.String = 'C';
    colormap(axF, cm); caxis(axF, [0 1]); cb2 = colorbar(axF, 'Position', [0.545 0.32 0.008 0.46]); cb2.Label.String = 'liquid fraction';
    axP = axes(f,'Position',[0.62 0.55 0.17 0.29]); hold(axP,'on'); yc = ((1:N)-0.5)*hL; plot(axP, R{k}.T_i(1,:), yc, '-', 'Color', [.7 .7 .7]); plot(axP, R{k}.T_i(end,:), yc, '--', 'Color', [.7 .7 .7]);
    hP = plot(axP, R{k}.T_i(1,:), yc, 'b-o', 'LineWidth', 1.6, 'MarkerSize', 4); xlabel(axP,'water temperature (C)'); ylabel(axP,'height in tank (m)'); title(axP,'Temperature along the tank'); grid(axP,'on'); xlim(axP,[28 52]); ylim(axP,[0 Ht]);
    axQ = axes(f,'Position',[0.83 0.55 0.15 0.29]); hold(axQ,'on'); plot(axQ, R{k}.t/60, R{k}.q, 'k-'); hQ = plot(axQ, 0, 0, 'ro', 'MarkerFaceColor','r'); xlabel(axQ,'minutes'); ylabel(axQ,'heat to water (kWh)'); title(axQ,'Heat given to the water'); grid(axQ,'on');
    axW = axes(f,'Position',[0.62 0.10 0.17 0.36]); hold(axW,'on'); plot(axW, R{k}.t/60, R{k}.wavg, 'b-', 'LineWidth', 1.4); plot(axW, R{k}.t/60, R{k}.pavg, 'r-', 'LineWidth', 1.4);
    hW = plot(axW, 0, TW0, 'bo', 'MarkerFaceColor','b'); xlabel(axW,'minutes'); ylabel(axW,'temperature (C)'); legend(axW, {'water (mean)','capsules (mean)'}, 'Location','east','FontSize',8); title(axW,'Water and PCM temperature'); grid(axW,'on');
    axM = axes(f,'Position',[0.83 0.10 0.15 0.36]); hold(axM,'on'); plot(axM, R{k}.t/60, R{k}.fm, 'm-', 'LineWidth', 1.4); hM = plot(axM, 0, 1, 'mo', 'MarkerFaceColor','m'); ylim(axM,[0 1.02]); xlabel(axM,'minutes'); ylabel(axM,'liquid fraction'); title(axM,'PCM melted share'); grid(axM,'on');
    htit = annotation(f,'textbox',[0.01 0.93 0.98 0.06],'String','','EdgeColor','none','FontSize',15,'FontWeight','bold');
    hsub = annotation(f,'textbox',[0.01 0.885 0.98 0.04],'String','','EdgeColor','none','FontSize',11,'Color',[.3 .3 .3]);
    hnum = annotation(f,'textbox',[0.02 0.04 0.58 0.19],'String','','EdgeColor','none','FontSize',12);
    vw = VideoWriter(fullfile(vdir, sprintf('assam_criteria_%d_discharge.mp4', k-1)), 'MPEG-4'); vw.FrameRate = 6; vw.Quality = 95; open(vw);
    for j = 1:numel(FRAMES)
        update_tank(hT, D{k}, R{k}, j, cm, TW0, TP0, 'temp'); update_tank(hF, D{k}, R{k}, j, cm, TW0, TP0, 'liq');
        set(hP, 'XData', R{k}.T_i(j,:)); set(hQ, 'XData', FRAMES(j)/60, 'YData', interp1(R{k}.t, R{k}.q, FRAMES(j))); set(hW, 'XData', FRAMES(j)/60, 'YData', R{k}.wavg_i(j)); set(hM, 'XData', FRAMES(j)/60, 'YData', R{k}.fm_i(j));
        set(htit, 'String', sprintf('Assam regime 0  |  %s  |  gain %.1f kWh/yr (%.0f %% of the optimum)', strtrim(D{k}.name), G.g_window_kWh(k), G.pct_of_optimal_gain(k)));
        set(hsub, 'String', sprintf('MATLAB 10-node tank + PCM capsule model, discharge (capsules start melted at 70 C in 30 C water, no sun)   |   t = %d min', FRAMES(j)/60));
        set(hnum, 'String', sprintf('water average %.1f C   (top %.1f C, bottom %.1f C)\ncapsule average %.1f C,  melted share %.2f\nheat given to the water %.2f kWh', R{k}.wavg_i(j), R{k}.T_i(j,N), R{k}.T_i(j,1), R{k}.pavg_i(j), R{k}.fm_i(j), interp1(R{k}.t, R{k}.q, FRAMES(j))));
        writeVideo(vw, getframe(f));
    end
    close(vw); close(f); fprintf('video %d written\n', k-1);
end

% ---------------- 3. comparison videos (all seven side by side) ----------------
if ~exist('RUN_COMPARE', 'var'), RUN_COMPARE = true; end
modes = {'temp','liq'}; for mode = modes(1:2*RUN_COMPARE)
    mode = mode{1};
    f = figure('Visible','off','Position',[50 50 1900 1000],'Color','w'); H = cell(1,NK); cmap = cm;
    for k = 1:NK
        r = floor((k-1)/4); c = mod(k-1,4);
        y0 = 0.54 - r*0.44; ax = axes(f,'Position',[0.01+c*0.245 y0 0.23 0.33]); H{k} = draw_tank(ax, D{k}, W, Ht, N, V_NODE); axis(ax,'equal'); axis(ax,'off'); xlim(ax,[-0.02 W+0.02]); ylim(ax,[-0.03 Ht+0.03]); colormap(ax, cmap);
        if strcmp(mode,'temp'), caxis(ax,[TW0 TP0]); else, caxis(ax,[0 1]); end
        H{k}.title = annotation(f,'textbox',[0.01+c*0.245 y0+0.335 0.23 0.045],'String',sprintf('%s   %.0f %%', strtrim(D{k}.name), G.pct_of_optimal_gain(k)),'EdgeColor','none','FontSize',11,'FontWeight','bold','BackgroundColor',[.92 .92 .94]);
        H{k}.num = annotation(f,'textbox',[0.01+c*0.245 y0-0.045 0.23 0.04],'String','','EdgeColor','none','FontSize',10);
    end
    axC = axes(f,'Position',[0.78 0.06 0.2 0.38]); if strcmp(mode,'temp'), caxis(axC,[TW0 TP0]); lab = 'temperature (C)'; else, caxis(axC,[0 1]); lab = 'capsule liquid fraction'; end
    colormap(axC, cmap); axis(axC,'off'); cbb = colorbar(axC,'Position',[0.80 0.10 0.012 0.30]); cbb.Label.String = lab;
    annotation(f,'textbox',[0.85 0.05 0.14 0.38],'String',sprintf('%% = yearly extra evening heat versus the optimum (100 %%).\n\nSame discharge duty for all seven; only the capsule size, number and arrangement differ.\n\nSimulator output (MATLAB node model).'),'EdgeColor','none','FontSize',10,'Color',[.3 .3 .3]);
    htit = annotation(f,'textbox',[0.01 0.955 0.98 0.04],'String','','EdgeColor','none','FontSize',15,'FontWeight','bold');
    vw = VideoWriter(fullfile(vdir, sprintf('COMPARE_%s_assam_criteria.mp4', mode)), 'MPEG-4'); vw.FrameRate = 6; vw.Quality = 95; open(vw);
    for j = 1:numel(FRAMES)
        for k = 1:NK
            update_tank(H{k}, D{k}, R{k}, j, cm, TW0, TP0, mode);
            set(H{k}.num, 'String', sprintf('water %.1f C   melted %.2f', R{k}.wavg_i(j), R{k}.fm_i(j)));
        end
        if strcmp(mode,'temp'), nm = 'water temperature and capsule temperature'; else, nm = 'capsule liquid fraction'; end
        set(htit, 'String', sprintf('Assam regime 0, all 7 designs side by side: %s     t = %d min after the sun goes off', nm, FRAMES(j)/60));
        writeVideo(vw, getframe(f));
    end
    close(vw); close(f); fprintf('comparison %s written\n', mode);
end

% ---------------- 4. summary figure ----------------
f = figure('Visible','off','Position',[50 50 1800 560],'Color','w'); col = lines(NK);
subplot(1,3,1); hold on; for k = 1:NK, plot(R{k}.t/60, R{k}.wavg, 'Color', col(k,:), 'LineWidth', 1.5); end; grid on; xlabel('minutes'); ylabel('mean water temperature (C)'); title('How the water warms up');
subplot(1,3,2); hold on; for k = 1:NK, plot(R{k}.t/60, R{k}.fm, 'Color', col(k,:), 'LineWidth', 1.5); end; grid on; xlabel('minutes'); ylabel('capsule liquid fraction'); title('How the PCM gives up its heat');
legend(cellfun(@(c) strtrim(c.name), D, 'UniformOutput', false), 'Location', 'southwest', 'FontSize', 8);
subplot(1,3,3); b = bar(G.pct_of_optimal_gain); b.FaceColor = 'flat'; for k = 1:NK, b.CData(k,:) = col(k,:); end; xticklabels(arrayfun(@(k) sprintf('%d', k-1), 1:NK, 'UniformOutput', false)); xlabel('design'); ylabel('% of the optimal yearly gain'); title('Yearly gain (node model, select years)'); grid on;
sgtitle('Assam regime 0: the optimum and six alternative designs, whole-tank discharge (MATLAB 10-node model)');
exportgraphics(f, fullfile(fdir, 'criteria_summary.png'), 'Resolution', 110); close(f);
T = table((0:NK-1)', cellfun(@(c) strtrim(c.name), D, 'UniformOutput', false)', G.g_window_kWh, G.pct_of_optimal_gain, cellfun(@(r) r.wavg(round(end/2)+1), R)', cellfun(@(r) r.wavg(end), R)', cellfun(@(r) r.fm(end), R)', cellfun(@(r) r.q(end), R)', ...
    'VariableNames', {'k','design','g_window_kWh_per_yr','pct_of_optimal','water_C_at_1h','water_C_at_2h','liquid_fraction_at_2h','heat_to_water_kWh_2h'});
writetable(T, fullfile(here, 'criteria_discharge_summary.csv')); disp(T);

% ================= helpers =================
function h = draw_tank(ax, d, W, Ht, N, V_NODE)
hL = Ht/N; hold(ax, 'on'); n = d.n_caps(:); Ro = d.R_in + 0.0008; h.layers = gobjects(N,1); h.caps = cell(N,1);
for i = 1:N
    h.layers(i) = patch(ax, [0 W W 0], [(i-1)*hL (i-1)*hL i*hL i*hL], [0.92 0.92 0.92], 'EdgeColor', [0.75 0.75 0.75]);
end
rectangle(ax, 'Position', [0 0 W Ht], 'EdgeColor', 'k', 'LineWidth', 1.8);
cols = max(1, floor(W/(2*Ro))); rows = max(1, floor(hL/(2*Ro))); stag = ~isempty(strfind(lower(char(d.arrangement)), 'stagger'));
Vc = 4/3*pi*Ro^3;
for i = 1:N
    h.caps{i} = gobjects(0);
    if n(i) <= 0, continue; end
    vf = n(i)*Vc/V_NODE; slots = cols*rows; nd = max(1, round(min(1, vf/0.5)*slots));
    xs = linspace(Ro, W-Ro, cols); ys = (i-1)*hL + linspace(min(Ro, hL/2), max(hL-Ro, hL/2), rows); pos = zeros(0,2);
    for rr = 1:rows
        for cc = 1:cols
            xx = xs(cc); if stag && mod(rr,2) == 0, xx = min(max(xx + (W-2*Ro)/(2*max(cols,2)), Ro), W-Ro); end
            pos(end+1,:) = [xx ys(rr)]; %#ok<AGROW>
        end
    end
    sel = round(linspace(1, size(pos,1), nd)); pos = pos(unique(sel),:);
    for q = 1:size(pos,1)
        h.caps{i}(q) = rectangle(ax, 'Position', [pos(q,1)-Ro pos(q,2)-Ro 2*Ro 2*Ro], 'Curvature', [1 1], 'FaceColor', [0.6 0.6 0.6], 'EdgeColor', 'k', 'LineWidth', 0.6);
    end
end
h.hL = hL;
end

function update_tank(h, d, r, j, cm, lo, hi, mode)
N = numel(h.layers); cidx = @(v, a, b) cm(min(256, max(1, round((v - a)/(b - a)*255) + 1)), :);
for i = 1:N
    if strcmp(mode, 'temp'), set(h.layers(i), 'FaceColor', cidx(r.T_i(j,i), lo, hi)); else, set(h.layers(i), 'FaceColor', [1 1 1]); end
    for q = 1:numel(h.caps{i})
        if d.n_caps(i) <= 0, continue; end
        if strcmp(mode, 'temp'), c = cidx(r.Tp_i(j,i), lo, hi); else, c = cidx(r.f_i(j,i), 0, 1); end
        set(h.caps{i}(q), 'FaceColor', c);
    end
end
end
