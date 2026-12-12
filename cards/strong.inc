* nMOS, D G S, body tied to S. Fixed-temperature DC only.
* Interpolation and clamps are numerical extensions. See model card.
.subckt CELL d g s
Bchannel d s I=1e-6*(
+ pwl(max(0,min(1.85,1*v(g,s))),0,0,1.11,1,1.48,0,1.85,0)*
+ pwl(max(0,min(1.85,1*v(d,s))),0,0,0.01,27.1,0.37,267.055,0.74,309.4,1.11,332.75,1.48,356.1,1.85,356.1) +
+ pwl(max(0,min(1.85,1*v(g,s))),0,0,1.11,0,1.48,1,1.85,0)*
+ pwl(max(0,min(1.85,1*v(d,s))),0,0,0.01,40.9,0.37,613.545,0.74,714.6,1.11,749.65,1.48,784.7,1.85,784.7) +
+ pwl(max(0,min(1.85,1*v(g,s))),0,0,1.11,0,1.48,0,1.85,1)*
+ pwl(max(0,min(1.85,1*v(d,s))),0,0,0.01,47.7,0.37,922.35,0.74,1076.7,1.11,1123.75,1.48,1170.8,1.85,1170.8))
.ends CELL
