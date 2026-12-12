* pMOS, D G S, body tied to S. Fixed-temperature DC only.
* Interpolation and clamps are numerical extensions. See model card.
.subckt CELL d g s
Bchannel d s I=-1e-6*(
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,1,1.48,0,1.85,0)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,0,0.37,4.025,0.74,11.34,1.11,17.895,1.48,24.355,1.85,31.195) +
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,0,1.48,1,1.85,0)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,3.36,0.37,199.345,0.74,279.05,1.11,314.96,1.48,338.045,1.85,356.665) +
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,0,1.48,0,1.85,1)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,5.45,0.37,410.15,0.74,645.18,1.11,731.82,1.48,776.28,1.85,806.11))
.ends CELL
