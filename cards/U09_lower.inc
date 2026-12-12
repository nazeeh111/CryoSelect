* pMOS, D G S, body tied to S. Fixed-temperature DC only.
* Interpolation and clamps are numerical extensions. See model card.
.subckt CELL d g s
Bchannel d s I=-1e-6*(
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,1,1.48,0,1.85,0)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,0,0.37,8.205,0.74,15.615,1.11,20.27,1.48,24.925,1.85,29.105) +
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,0,1.48,1,1.85,0)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,1.555,0.37,114.7,0.74,160.3,1.11,180.915,1.48,194.595,1.85,204.665) +
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,0,1.48,0,1.85,1)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,2.885,0.37,222.81,0.74,360.18,1.11,411.195,1.48,437.13,1.85,455.18))
.ends CELL
