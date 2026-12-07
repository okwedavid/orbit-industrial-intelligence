[[page:1]]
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
