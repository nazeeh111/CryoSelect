* pMOS, D G S, body tied to S. Fixed-temperature DC only.
* Interpolation and clamps are numerical extensions. See model card.
.subckt CELL d g s
Bchannel d s I=-1e-6*(
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,1,1.48,0,1.85,0)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,0.46,0.37,9.595,0.74,17.785,1.11,22.93,1.48,28.075,1.85,32.695) +
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,0,1.48,1,1.85,0)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,2.245,0.37,127.3,0.74,177.7,1.11,200.485,1.48,215.605,1.85,226.735) +
+ pwl(max(0,min(1.85,-1*v(g,s))),0,0,1.11,0,1.48,0,1.85,1)*
+ pwl(max(0,min(1.85,-1*v(d,s))),0,0,0.01,3.715,0.37,246.79,0.74,398.62,1.11,455.005,1.48,483.67,1.85,503.62))
.ends CELL
