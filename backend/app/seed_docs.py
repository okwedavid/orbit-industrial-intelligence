"""Original demonstration knowledge documents for ORBIT.

All text here was written for ORBIT as fictional sample content for a fictional
organisation ("Meridian Precision Works — Demo"). It is clearly labelled as
demonstration material and must NOT be treated as real manufacturer guidance.
"""
from __future__ import annotations

DEMO_DOCS = [
    {
        "title": "MPW-DEMO Centrifugal Coolant Pump CP-200 — Demonstration Maintenance Guide",
        "filename": "cp200_demo_maintenance_guide.md",
        "kind": "manual",
        "text": """[[page:1]]
MERIDIAN PRECISION WORKS - DEMONSTRATION DOCUMENT
Centrifugal Coolant Pump CP-200 — Demonstration Maintenance Guide
Document MPW-DEMO-MG-014, Revision 3 (sample content provided with ORBIT demonstration data).

IMPORTANT NOTICE
This document is fictional. It is shipped with the ORBIT demo environment only. It is not a
manufacturer's manual and must never be used to service real equipment. Always use the OEM
manual supplied with your machine.

1. PURPOSE AND SCOPE
This guide describes the demonstration maintenance workflow for the CP-200 coolant pump as
configured in the ORBIT sample facility. It covers routine checks, vibration monitoring
practice, and the escalation path when ORBIT detects an abnormal trend.

2. RATED OPERATING ENVELOPE (DEMONSTRATION VALUES)
The sample CP-200 record in ORBIT lists a nominal flow of 120 litres per minute, a nominal
discharge pressure of 4.8 bar, and a motor current between 9 and 14 amperes at normal load.
Normal coolant temperature is between 38 and 55 degrees Celsius. These figures exist only in
the demo asset register; confirm every value against the OEM nameplate on a real machine.

3. ROUTINE INSPECTION INTERVAL
The demonstration maintenance schedule assigns a visual and vibration check every 30 days and
a full service every 180 days. The schedule is stored on the asset record and is editable by a
plant manager. ORBIT does not override maintenance intervals recorded in an approved manual.

4. VIBRATION MONITORING PRACTICE
Take vibration readings on the pump bearing housing in the horizontal plane during steady load.
A rising broadband vibration level with a stable process load is a common early indicator of
bearing wear or imbalance. In this demonstration data set the baseline vibration band for a
healthy CP-200 is close to 1.0 to 1.6 millimetres per second RMS.

When ORBIT raises a vibration anomaly it reports a score and the contributing channel. It does
not declare a failure. A maintenance engineer should confirm the reading with a calibrated
instrument, check for loose mountings and cavitation, and only then decide whether to raise a
work order.

5. ESCALATION PATH
Step 1: Acknowledge the anomaly in ORBIT so the team knows it has been seen.
Step 2: Attach the manual confirmation reading to the anomaly before creating a task.
Step 3: Create a maintenance task and assign an engineer. The task must reference the anomaly
or inspection that prompted it.
Step 4: Record the corrective action in the task resolution notes.

No automated action ever stops or starts the pump. ORBIT is advisory software.
""",
    },
    {
        "title": "ORBIT-DEMO SOP — Responding to a Vision Inspection Fail",
        "filename": "orbit_demo_sop_vision_fail.md",
        "kind": "sop",
        "text": """[[page:1]]
MERIDIAN PRECISION WORKS - DEMONSTRATION DOCUMENT
Standard Operating Procedure: Responding to a Vision Inspection "Fail"
SOP MPW-DEMO-SOP-007, Revision 1 (sample content for the ORBIT demo environment).

1. WHEN THIS PROCEDURE APPLIES
Use this procedure whenever an ORBIT Vision inspection returns a decision of "fail" on a
machined metal part, or when the system returns "review" and a quality inspector decides the
part should be treated as suspect.

2. QUARANTINE
Move the part to the quarantine rack marked with a red tag. Do not rework the part until the
inspection has been reviewed in ORBIT by a quality inspector.

3. REVIEW IN ORBIT
Open the inspection record. Check the heatmap and the detected regions. Confirm or reject the
finding. If you reject the finding, record why in the review notes; rejected findings are kept
for model monitoring purposes and are never deleted.

4. SEGREGATION AND TRACEABILITY
If the part is confirmed defective, record the defect class (for example scratch, porosity or
oxidation) in the review. Link the inspection to a maintenance or quality task so the event is
traceable in the maintenance history.

5. FEEDBACK TO THE LINE
If several parts fail with the same defect class in one shift, raise a task against the upstream
machine rather than treating each part in isolation. Recurring scratch defects, for example,
often trace to tooling or handling rather than the final inspection station.

6. LIMITATIONS
The ORBIT Vision model in the demonstration environment was trained on the MSDD public metal
surface defect data set. It may not recognise defect types outside its six trained classes and
it has not been validated for your material, lighting or camera. Treat its output as a screening
aid, not a certificate of quality.
""",
    },
    {
        "title": "ORBIT-DEMO Hydraulic Press H-450 — Leak Detection and Isolation",
        "filename": "h450_demo_leak_procedure.md",
        "kind": "spec",
        "text": """[[page:1]]
MERIDIAN PRECISION WORKS - DEMONSTRATION DOCUMENT
Hydraulic Press H-450 — Leak Detection and Isolation Procedure
Document MPW-DEMO-HP-003, Revision 2 (sample content for the ORBIT demo environment).

1. SAFETY FIRST
Hydraulic systems store energy. Before any physical inspection, isolate the press according to
your site lock-out tag-out procedure and confirm that pressure has been released. This document
does not replace your site safety procedure, your OEM manual, or a qualified person's judgement.

2. RECOGNISING A LEAK
Common indicators in the demonstration data set are a gradual fall in system pressure with a
stable load, an increase in tank temperature, and visible oil mist near the valve block. ORBIT
will raise an anomaly against the pressure channel when the level drifts outside the asset's
baseline band; the pressure-drop scenario in the demo data set shows this pattern.

3. ISOLATION AND CONFIRMATION
Confirm the reported drop with a calibrated gauge at the test point. Compare the observed
pressure against the press record in ORBIT before concluding there is a fault; a genuine leak
will usually show a repeatable drop across several readings.

4. CORRECTIVE WORK
Replace seals and hoses only with approved parts. Record the parts used and the pressure
readings taken after repair in the maintenance task resolution notes. Return the asset status
to operational only after the post-repair reading is steady for one full cycle.

5. WHAT ORBIT DOES NOT DO
ORBIT does not diagnose a specific failed component from pressure data alone and it does not
estimate remaining useful life for this press. Its anomaly score indicates that behaviour has
departed from the machine's baseline; the diagnosis remains with a qualified engineer.
""",
    },
    {
        "title": "ORBIT-DEMO CNC Spindle S-08 — Tool Wear Notes",
        "filename": "s08_demo_tool_wear_notes.md",
        "kind": "manual",
        "text": """[[page:1]]
MERIDIAN PRECISION WORKS - DEMONSTRATION DOCUMENT
CNC Spindle S-08 — Tool Wear and Surface Finish Notes
Document MPW-DEMO-CNC-011, Revision 1 (sample content for the ORBIT demo environment).

1. CONTEXT
This note accompanies the demonstration CNC machining centre S-08 in the ORBIT sample facility.
The spindle carries a 7.5 kilowatt drive and the sample asset record lists a maximum spindle
speed of 12,000 revolutions per minute. These are demonstration values.

2. TOOL WEAR SIGNALS
Dull tooling tends to raise cutting force, which appears as a slow rise in spindle current and a
small rise in vibration. Surface finish defects such as scratch-like marks at the inspection
station can follow tool wear. When vibration and current rise together on S-08, check tool life
before suspecting the spindle bearings.

3. INSPECTION LINKAGE
Each finished housing from S-08 is inspected once per batch in the demo workflow. If an
inspection is flagged, the inspector links the finding to S-08 so the maintenance engineer can
see the inspection and the tool wear history in one place.

4. SPINDLE BEARING CARE
Do not adjust or dismantle spindle bearings without the OEM procedure. The demonstration data
set does not contain spindle bearing failure examples, so ORBIT makes no claim about its ability
to detect them.
""",
    },
]
