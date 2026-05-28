"""Stage 2 QA/QC acceptance-check catalog.

Catalog only. No Stage 2 implementation is included here.
No PT design has been performed at this stage.
"""

from __future__ import annotations


STAGE2_QAQC_CATALOG = [
    {
        "Check_ID": "S2-01",
        "Check_Description": "Service stress check per ACI 318M-19 §24.5.2",
        "Status_Default": "Pending",
    },
    {
        "Check_ID": "S2-02",
        "Check_Description": "Transfer stress check per ACI 318M-19 §24.5.3",
        "Status_Default": "Pending",
    },
    {
        "Check_ID": "S2-03",
        "Check_Description": "Hyperstatic strength combinations per ACI 318M-19 §5.3.11",
        "Status_Default": "Pending",
    },
    {
        "Check_ID": "S2-04",
        "Check_Description": "Two-way shear with fpc per ACI 318M-19 §22.6.5.4",
        "Status_Default": "Pending",
    },
    {
        "Check_ID": "S2-05",
        "Check_Description": "Minimum bonded reinforcement per ACI 318M-19 §8.6.2 and §24.4",
        "Status_Default": "Pending",
    },
    {
        "Check_ID": "S2-06",
        "Check_Description": "Balanced load ratio within target range",
        "Status_Default": "Pending",
    },
    {
        "Check_ID": "S2-07",
        "Check_Description": "Tendon profile minimum radius ≥ 1.5 m",
        "Status_Default": "Pending",
    },
    {
        "Check_ID": "S2-08",
        "Check_Description": "Cover compliance: slab 30 mm, beam 40 mm, opening clearance 100 mm",
        "Status_Default": "Pending",
    },
    {
        "Check_ID": "S2-09",
        "Check_Description": "Anchor zone bursting per ACI 318M-19 §25.9",
        "Status_Default": "Pending",
    },
    {
        "Check_ID": "S2-10",
        "Check_Description": "PT_EQ load pattern integrity: equivalent uplift, anchor P, and anchor P·e all present",
        "Status_Default": "Pending",
    },
]
