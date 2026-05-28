## Stage 2 Architecture Lock

PT equivalent load route:
SAFE area loads using uniform wp upward plus joint forces P and joint moments P·e at anchor-end nodes. No SAFE tendon objects. No SAFE PT design module dependency.

PT_EQ pattern naming:
Use PT_EQ_STAGE2.
Do not overwrite PT_EQ_STAGE1_TEST.

Tendon system:
CCL bonded XF10 and XF20, 12.7 mm bonded strand.
XF10 = 3 strands per duct.
XF20 = 5 strands per duct.
fpu = 1860 MPa.
Aps = 98.7 mm2.
Jacking stress = 1450 MPa.
Jacking force = 146 kN per strand.
fse = 1100 MPa after losses.

Losses:
Immediate losses include elastic shortening, friction, and anchor seating.
Long-term losses include shrinkage, creep, and relaxation.
Losses shall be computed analytically per the governing ACI edition in Stage 2.
Benchmark value from PT_CRITERIA is used for sanity check only.

Equivalent load components:
Equivalent uplift load wp = 8·P·a/L² per profile segment.
Apply equivalent uplift as uniform upward area load on tributary strip.
Apply P and P·e as joint loads at anchor-end nodes where available.
If joint moment application is not reliable through SAFE OAPI, log it as a Stage 2 blocker and do not silently ignore it.

Governing code:
AEB QatarEnergy 1565 project basis = ACI 318M-19.
ACI 318-14 retained for CCL precedent traceability.
ACI 318M-25 retained for office target alignment.
Each Stage 2 clause citation must name the governing edition explicitly.

Reinforcement:
Project reinforcement Fy = 500 MPa governs all flexural and minimum bonded reinforcement checks.
RAM Concept 420 MPa is non-governing reference only.

Safety:
Stage 2 shall not use SAFE tendon objects.
Stage 2 shall not depend on SAFE PT design module.
Stage 2 shall not overwrite Stage 1 test load pattern.
Stage 2 shall not modify real project load patterns or combinations.
