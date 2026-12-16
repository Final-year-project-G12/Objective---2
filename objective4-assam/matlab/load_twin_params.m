function P = load_twin_params(cid, pcmOverride, flowMult, plain)
%LOAD_TWIN_PARAMS  Parameter struct of the Assam twin for regime cid (0..2), read ONLY from export/r<cid>/ (no Objective 2/3 code).
%   pcmOverride : struct with any of Tm_C, latent_J_kg, k, cp_s, cp_l (PCM swap study) or [] ; flowMult : multiplies the flow envelope; plain : 1 = water-only tank
if nargin < 2, pcmOverride = []; end
if nargin < 3 || isempty(flowMult), flowMult = 1.0; end
if nargin < 4, plain = 0; end
root = fullfile(fileparts(mfilename('fullpath')), '..', 'export', sprintf('r%d', cid));
J = jsondecode(fileread(fullfile(root, 'plant_params.json')));
if ~isempty(pcmOverride)
    fn = fieldnames(pcmOverride);
    for i = 1:numel(fn), J.pcm.(fn{i}) = pcmOverride.(fn{i}); end
end
P = J; P.plain = plain; P.cid = cid;
P.flows = J.flows(:)'; P.flows(2:4) = P.flows(2:4) * flowMult;
pc = J.pcm;
P.Ts = pc.Tm_C - pc.half_width_K; P.Tl = pc.Tm_C + pc.half_width_K;
P.hs = (pc.cp_s + pc.wall_cp) * P.Ts;
P.span = pc.latent_J_kg + pc.wall_cp * (P.Tl - P.Ts);
P.hl = P.hs + P.span;
P.cp_min = min(pc.cp_s, pc.cp_l) + pc.wall_cp;
if plain
    P.n = 0; P.mw = J.m_w_plain_kg; P.atank = J.a_tank_plain_m2; P.Ax = J.A_x_plain_m2; P.mpcm = 0;
else
    P.n = J.n_caps; P.mw = J.m_w_kg; P.atank = J.a_tank_m2; P.Ax = J.A_x_m2; P.mpcm = J.m_pcm_kg;
end
P.mu = 2.414e-5 * 10^(247.8 / (40 + 273.15 - 140.0));
P.demand = J.demand_kg_per_hour(:)';
P.W = readtable(fullfile(root, 'weather_2023.csv'));
end
