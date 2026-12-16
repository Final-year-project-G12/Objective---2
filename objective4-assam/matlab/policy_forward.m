function [pump, mode] = policy_forward(pol, obs)
%POLICY_FORWARD  Frozen Objective 3 networks from exported weights (PPO / DQN / SAC), deterministic action, same decoding as the training wrappers.
x = obs(:);
switch pol.algo
    case 'ppo'
        for i = 1:numel(pol.hidden), x = tanh(pol.hidden(i).W * x + pol.hidden(i).b(:)); end
        z = pol.out.W * x + pol.out.b(:);
        [~, i1] = max(z(1:2)); [~, i2] = max(z(3:6)); pump = i1 - 1; mode = i2 - 1;
    case 'dqn'
        for i = 1:numel(pol.layers), x = max(pol.layers(i).W * x + pol.layers(i).b(:), 0); end
        q = pol.out.W * x + pol.out.b(:); [~, a] = max(q); a = a - 1; pump = floor(a / 4); mode = mod(a, 4);
    case 'sac'
        for i = 1:numel(pol.hidden), x = max(pol.hidden(i).W * x + pol.hidden(i).b(:), 0); end
        a = tanh(pol.out.W * x + pol.out.b(:));
        pump = double(a(1) > 0); mode = floor(min(max((a(2) + 1) / 2 * 4, 0), 3.999));
    otherwise
        error('unknown policy %s', pol.algo);
end
end
