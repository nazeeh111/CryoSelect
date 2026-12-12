* pMOS, D G S, body tied to S. Fixed-temperature DC only.
* Interpolation and clamps are numerical extensions. See model card.
.subckt CELL d g s
Bchannel d s I=-1e-6*(
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,1,1.48,0,1.85,0)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,0.355,0.37,4.975,0.74,13.06,1.11,20.305,1.48,27.445,1.85,35.005) +
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,0,1.48,1,1.85,0)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,4.24,0.37,220.855,0.74,308.95,1.11,348.64,1.48,374.155,1.85,394.735) +
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,0,1.48,0,1.85,1)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,6.55,0.37,453.85,0.74,713.62,1.11,809.38,1.48,858.52,1.85,891.49))
.ends CELL
