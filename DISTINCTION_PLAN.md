# High-mark completion plan — V3

The artefact is intentionally stronger than a visual dashboard. The remaining work is **research evidence**, not more decorative UI.

## Already built

- strict real-data live mode;
- official EA warning polygons;
- live/near-real-time weather, warning, river and rainfall inputs;
- Copernicus DEM terrain input;
- OpenStreetMap emergency/transport context;
- Sentinel-1 catalogue evidence;
- live / scenario / replay modes;
- compound-event simulation;
- explainable model;
- uncertainty view;
- source-health/provenance;
- lower-risk candidate areas;
- road-route exposure analysis;
- alert-only baseline comparator;
- automated tests;
- scenario benchmark;
- historical ML pipeline with baselines, temporal split, calibration and ablation.

## The highest-value work still required before submission

1. **Run the historical experiment on a justified period.**
   - preserve `research/outputs`;
   - record station chosen;
   - record target threshold;
   - record train/test periods.

2. **Interpret the metrics, not only report them.**
   Compare:
   - persistence;
   - rainfall threshold;
   - logistic regression;
   - Random Forest.

3. **Discuss class imbalance.**
   High-level events are uncommon. PR-AUC, precision/recall and confusion matrix matter alongside ROC-AUC.

4. **Use calibration evidence.**
   Explain Brier score and the calibration curve.

5. **Use the ablation results.**
   Answer which information actually adds value:
   - rainfall;
   - hydrology;
   - combination;
   - soil moisture/full model.

6. **Validate live integration.**
   Capture several dashboard values and compare them against original provider payloads with timestamp/source.

7. **Evaluate failure behaviour.**
   Demonstrate:
   - weather unavailable;
   - EA unavailable;
   - OSM unavailable;
   - routing unavailable;
   - no active warnings;
   - replay with no historical warning reconstruction.

8. **Use the baseline comparator.**
   Compare user/task performance between:
   - alert-only baseline;
   - full digital twin.

9. **Conduct usability feedback only under the approved process.**
   Do not manufacture participant results.

10. **Make the viva about decisions and evidence.**
    Be able to justify:
    - why Random Forest;
    - why temporal holdout;
    - why these features;
    - why the target is river-level exceedance;
    - why route output is not official;
    - why Sentinel metadata is not flood detection;
    - how confidence/source health works.

## Avoid these weak claims

Do not write:
- “the system accurately predicts floods” unless supported by your actual results;
- “green means safe”;
- “satellite confirms flooding” when only metadata is present;
- “real-time bus service” for OSM route geometry;
- “optimal emergency route” unless the optimisation claim has been formally demonstrated;
- “AI digital twin validated” merely because unit tests pass.

Prefer:
- model-estimated risk;
- lower-risk candidate;
- mapped bus route;
- road-network route candidate;
- near-real-time public evidence;
- forecast uncertainty;
- historical holdout performance.

## Optional extension only after core evaluation

A genuine Sentinel-1 SAR pre/post-event flood-change experiment can increase remote-sensing depth, but it should not replace the baseline/ablation/calibration/usability work already required.
