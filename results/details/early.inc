* nMOS, D G S, body tied to S. Fixed-temperature DC only.
* Interpolation and clamps are numerical extensions. See model card.
.subckt CELL d g s
Bchannel d s I=1e-6*(
+ pwl(max(0,min(1.85,1*v(g,s))),0,0,1.11,1,1.48,0,1.85,0)*
+ pwl(max(0,min(1.85,1*v(d,s))),0,0,0.01,27.1,0.37,276.2,0.55,301.1,0.74,309.4,1.11,333.9,1.48,356.1,1.85,377.3) +
+ pwl(max(0,min(1.85,1*v(g,s))),0,0,1.11,0,1.48,1,1.85,0)*
+ pwl(max(0,min(1.85,1*v(d,s))),0,0,0.01,40.9,0.37,630.1,0.55,693.475,0.74,714.6,1.11,750.3,1.48,784.7,1.85,806.3) +
+ pwl(max(0,min(1.85,1*v(g,s))),0,0,1.11,0,1.48,0,1.85,1)*
+ pwl(max(0,min(1.85,1*v(d,s))),0,0,0.01,47.7,0.37,884,0.55,1028.525,0.74,1076.7,1.11,1132.6,1.48,1170.8,1.85,1202.1))
.ends CELL
