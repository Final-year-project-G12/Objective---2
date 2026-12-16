function obs = build_obs(s, fest, mains, hod, drawNext, fc)
%BUILD_OBS  The 13-field observation the Objective 3 controllers were trained on, built from SENSED values.
%   fest is a melt-fraction ESTIMATE from the sensed PCM temperature (there is no melt-fraction sensor); fc = GHI forecast +1/+2/+3 h (supplied, not sensed).
obs = [(s.Tw - 40) / 20; (s.Tp - 40) / 20; fest; s.GHI / 1000; (s.Tamb - 25) / 10; (mains - 25) / 10; sin(2 * pi * hod / 24); cos(2 * pi * hod / 24); drawNext / 20; ...
       fc(1) / 1000; fc(2) / 1000; fc(3) / 1000; double(s.Tw >= 70.0)];
end
