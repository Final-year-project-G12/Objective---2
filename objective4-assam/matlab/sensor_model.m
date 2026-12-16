function [r, ss] = sensor_model(truth, h, cfg, ss)
%SENSOR_MODEL  Noise, one-hour dropouts and faults on T_water, T_pcm, T_ambient and GHI.
%   cfg fields (all optional): noise (0/1), seed, sigmaT (0.3 K), sigmaGr (0.02), sigmaGa (5 W/m2), pdrop (0.005),
%   fault = 'blackout' (NaN for cfg.fhours from cfg.fstart) | 'dead_pyranometer' (GHI reads 0 from fstart) | 'stuck_pyranometer' (GHI frozen from fstart).
%   ss carries the last valid reading and the stuck value between hours.
r = struct('Tw', truth.Tw, 'Tp', truth.Tp, 'Tamb', truth.Tamb, 'GHI', truth.GHI);
if isfield(cfg, 'noise') && cfg.noise
    sT = getf(cfg, 'sigmaT', 0.3); sGr = getf(cfg, 'sigmaGr', 0.02); sGa = getf(cfg, 'sigmaGa', 5.0); pd = getf(cfg, 'pdrop', 0.005);
    % deterministic per (seed, hour): reproducible and independent of the order the hours are visited
    s = RandStream('mt19937ar', 'Seed', mod(getf(cfg, 'seed', 0) * 100003 + h, 2^32 - 1));
    r.Tw = truth.Tw + sT * randn(s); r.Tp = truth.Tp + sT * randn(s); r.Tamb = truth.Tamb + sT * randn(s);
    r.GHI = max(0, truth.GHI * (1 + sGr * randn(s)) + sGa * randn(s));
    drop = rand(s) < pd;
else
    drop = false;
end
if isfield(cfg, 'fault')
    fs = getf(cfg, 'fstart', 0);
    switch cfg.fault
        case 'dead_pyranometer', if h >= fs, r.GHI = 0; end
        case 'stuck_pyranometer'
            if h >= fs
                if isempty(ss.stuck), ss.stuck = r.GHI; end
                r.GHI = ss.stuck;
            end
    end
end
if drop && ~isempty(ss.last), r = ss.last; end
if isfield(cfg, 'fault') && strcmp(cfg.fault, 'blackout') && h >= getf(cfg, 'fstart', 0) && h < getf(cfg, 'fstart', 0) + getf(cfg, 'fhours', 12)
    r = struct('Tw', NaN, 'Tp', NaN, 'Tamb', NaN, 'GHI', NaN);
end
if ~any(isnan([r.Tw r.Tp r.Tamb r.GHI])), ss.last = r; end
end

function v = getf(s, f, d)
if isfield(s, f), v = s.(f); else, v = d; end
end
